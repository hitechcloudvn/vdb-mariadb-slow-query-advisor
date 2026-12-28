"""Collect statements, explain them and apply the rules."""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pymysql
from pymysql.connections import Connection

from sqadvisor import indexes as idx
from sqadvisor import sources
from sqadvisor.model import Index, Plan, QueryReport, QueryStat, Report
from sqadvisor.plan import explain
from sqadvisor.rules import (
    Thresholds,
    index_findings,
    plan_findings,
    schema_findings,
    stat_findings,
)
from sqadvisor.safety import UnsafeQueryError
from sqadvisor.usage import analyze_select, table_aliases


@dataclass(frozen=True)
class Options:
    schema: str | None = None
    limit: int = 20
    use_digest: bool = True
    use_slow_table: bool = False
    slow_log_file: Path | None = None
    analyze: bool = False
    max_statement_seconds: float = 5.0
    thresholds: Thresholds = field(default_factory=Thresholds)


def open_read_only(conn: Connection[Any]) -> None:
    """Every transaction of this session is READ ONLY: writes fail at the server."""
    with conn.cursor() as cur:
        cur.execute("SET SESSION TRANSACTION READ ONLY")


def _server_version(conn: Connection[Any]) -> str:
    with conn.cursor() as cur:
        cur.execute("SELECT VERSION()")
        row = cur.fetchone()
    return str(row[0]) if row else "unknown"


def collect(conn: Connection[Any], opts: Options) -> tuple[list[QueryStat], list[str]]:
    stats: list[QueryStat] = []
    used: list[str] = []
    if opts.use_digest and sources.performance_schema_enabled(conn):
        stats += sources.read_digests(conn, opts.schema, opts.limit)
        used.append("performance_schema")
    if opts.use_slow_table:
        stats += sources.read_slow_log_table(conn, opts.schema, opts.limit)
        used.append("mysql.slow_log")
    if opts.slow_log_file:
        stats += sources.read_slow_log_file(opts.slow_log_file, opts.schema, opts.limit)
        used.append(str(opts.slow_log_file))
    stats.sort(key=lambda s: s.total_ms, reverse=True)
    return stats[: opts.limit], used


class _SchemaCache:
    def __init__(self, conn: Connection[Any]) -> None:
        self._conn = conn
        self._indexes: dict[str, dict[str, list[Index]]] = {}
        self._columns: dict[str, dict[str, set[str]]] = {}

    def indexes(self, schema: str) -> dict[str, list[Index]]:
        if schema not in self._indexes:
            self._indexes[schema] = idx.load_indexes(self._conn, schema)
        return self._indexes[schema]

    def columns(self, schema: str) -> dict[str, set[str]]:
        if schema not in self._columns:
            self._columns[schema] = idx.load_columns(self._conn, schema)
        return self._columns[schema]


def _explain_sample(
    conn: Connection[Any], stat: QueryStat, opts: Options
) -> tuple[Plan | None, str | None]:
    if not stat.sample:
        return None, "no sample with literal values available; plan not checked"
    try:
        plan = explain(conn, stat.sample, stat.schema, opts.analyze, opts.max_statement_seconds)
    except UnsafeQueryError as exc:
        return None, f"sample refused by read-only guard: {exc}"
    except pymysql.MySQLError as exc:
        return None, f"EXPLAIN failed: {exc.args[-1] if exc.args else exc}"
    return plan, None


def resolve_aliases(plan: Plan, aliases: dict[str, str]) -> Plan:
    """EXPLAIN shows aliases (``o``); rules work on real table names (``orders``)."""
    tables = [replace(t, table=aliases.get(t.table.lower(), t.table)) for t in plan.tables]
    return replace(plan, tables=tables)


def review_query(
    conn: Connection[Any], stat: QueryStat, opts: Options, cache: _SchemaCache
) -> QueryReport:
    plan, note = _explain_sample(conn, stat, opts)
    if plan and stat.sample:
        plan = resolve_aliases(plan, table_aliases(stat.sample))
    findings = stat_findings(stat, opts.thresholds)
    if plan:
        findings += plan_findings(plan, opts.thresholds)
    if stat.schema:
        columns = cache.columns(stat.schema)
        usage = analyze_select(stat.sample or stat.fingerprint, columns)
        known = {table: use for table, use in usage.items() if table in columns}
        findings += index_findings(stat, plan, known, cache.indexes(stat.schema))
    return QueryReport(stat, plan, findings, note)


def run(conn: Connection[Any], opts: Options) -> Report:
    open_read_only(conn)
    stats, used = collect(conn, opts)
    cache = _SchemaCache(conn)
    queries = [review_query(conn, stat, opts, cache) for stat in stats]
    schema_level = []
    if opts.schema:
        unused = (
            idx.unused_indexes(conn, opts.schema)
            if sources.performance_schema_enabled(conn)
            else []
        )
        schema_level = schema_findings(cache.indexes(opts.schema), unused)
    return Report(
        server_version=_server_version(conn),
        schema=opts.schema,
        generated_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        sources=used,
        queries=queries,
        schema_findings=schema_level,
    )
