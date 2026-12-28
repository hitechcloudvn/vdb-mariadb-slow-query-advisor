"""Run EXPLAIN / ANALYZE FORMAT=JSON inside a read-only transaction and summarise the plan."""

from __future__ import annotations

import json
from collections.abc import Iterator
from typing import Any

from pymysql.connections import Connection

from sqadvisor.model import Plan, PlanTable
from sqadvisor.safety import ensure_select


def _walk(node: Any) -> Iterator[tuple[str, Any]]:
    if isinstance(node, dict):
        for key, value in node.items():
            yield key, value
            yield from _walk(value)
    elif isinstance(node, list):
        for item in node:
            yield from _walk(item)


def summarize(plan_json: dict[str, Any], analyzed: bool = False) -> Plan:
    """Extract per-table access and filesort/temporary-table flags from MariaDB JSON plans."""
    plan = Plan(analyzed=analyzed)
    for key, value in _walk(plan_json):
        if key == "table" and isinstance(value, dict) and "table_name" in value:
            r_rows = value.get("r_rows")
            plan.tables.append(
                PlanTable(
                    table=str(value["table_name"]),
                    access_type=str(value.get("access_type", "")),
                    key=value.get("key"),
                    possible_keys=tuple(value.get("possible_keys", ()) or ()),
                    rows=int(value.get("rows", 0) or 0),
                    filtered=float(value.get("filtered", 100) or 100),
                    r_rows=float(r_rows) if r_rows is not None else None,
                )
            )
        elif key == "filesort" or (key == "using_filesort" and value is True):
            plan.filesort = True
        elif key == "temporary_table" or (key == "using_temporary_table" and value is True):
            plan.temporary = True
    return plan


def explain(
    conn: Connection[Any],
    sql: str,
    schema: str | None = None,
    analyze: bool = False,
    max_statement_seconds: float = 5.0,
) -> Plan:
    """Explain a SELECT. ``analyze=True`` executes it (bounded by ``max_statement_time``)."""
    statement = ensure_select(sql)
    if schema:
        conn.select_db(schema)
    verb = "ANALYZE" if analyze else "EXPLAIN"
    timeout = float(max_statement_seconds)
    query = f"SET STATEMENT max_statement_time={timeout:g} FOR {verb} FORMAT=JSON {statement}"
    with conn.cursor() as cur:
        cur.execute("START TRANSACTION READ ONLY")
        try:
            cur.execute(query)
            row = cur.fetchone()
        finally:
            cur.execute("ROLLBACK")
    if not row:
        raise RuntimeError(f"{verb} returned no plan")
    return summarize(json.loads(row[0]), analyzed=analyze)
