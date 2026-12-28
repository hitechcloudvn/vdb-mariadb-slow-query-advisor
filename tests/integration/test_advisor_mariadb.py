from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pymysql
import pytest
from pymysql.connections import Connection

from sqadvisor.advisor import Options, open_read_only, run
from sqadvisor.cli import main
from sqadvisor.model import Report
from sqadvisor.plan import explain
from sqadvisor.safety import UnsafeQueryError

pytestmark = pytest.mark.integration

ORDERS_INDEX = (
    "ALTER TABLE `orders` ADD INDEX `idx_orders_customer_id_status_created_at` "
    "(`customer_id`, `status`, `created_at`);"
)


def _rules(report: Report) -> dict[str, set[str]]:
    found: dict[str, set[str]] = {}
    for query in report.queries:
        text = (query.stat.sample or query.stat.fingerprint).lower()
        found.setdefault(text, set()).update(f.rule for f in query.findings)
    return found


def _query(report: Report, needle: str) -> set[str]:
    for text, rules in _rules(report).items():
        if needle in text:
            return rules
    raise AssertionError(f"{needle!r} not in report: {list(_rules(report))}")


def _describe(report: Report, needle: str) -> str:
    for query in report.queries:
        if needle in (query.stat.sample or query.stat.fingerprint).lower():
            return f"sample={query.stat.sample!r} plan={query.plan} note={query.note}"
    return "query not found"


def test_session_is_read_only(reader: Connection[Any]) -> None:
    open_read_only(reader)
    with reader.cursor() as cur, pytest.raises(pymysql.MySQLError):
        cur.execute("START TRANSACTION")
        cur.execute(
            "INSERT INTO orders (customer_id, status, total, created_at) VALUES (1, 'x', 1, NOW())"
        )
    reader.rollback()


def test_explain_refuses_writes(reader: Connection[Any]) -> None:
    with pytest.raises(UnsafeQueryError):
        explain(reader, "DELETE FROM orders", "shop")


def test_explain_and_analyze(reader: Connection[Any]) -> None:
    sql = "SELECT id FROM orders WHERE customer_id = 42 ORDER BY created_at DESC LIMIT 5"
    plan = explain(reader, sql, "shop")
    assert plan.filesort
    assert plan.tables[0].access_type == "ALL"
    analyzed = explain(reader, sql, "shop", analyze=True)
    assert analyzed.analyzed and analyzed.tables[0].r_rows is not None


def test_digest_report_has_known_findings(reader: Connection[Any]) -> None:
    report = run(reader, Options(schema="shop", limit=10))
    assert report.sources == ["performance_schema"]
    q1 = _query(report, "status = 'paid'")
    assert {"FULL_TABLE_SCAN", "FILESORT", "MISSING_COMPOSITE_INDEX"} <= q1
    suggestions = {f.suggestion for q in report.queries for f in q.findings}
    assert ORDERS_INDEX in suggestions
    assert "TEMPORARY_TABLE" in _query(report, "group by")
    join_rules = _query(report, "join")
    assert "MISSING_COMPOSITE_INDEX" in join_rules, _describe(report, "join")
    schema = {(f.rule, f.title) for f in report.schema_findings}
    assert ("REDUNDANT_INDEX", "Duplicate index `customers`.`idx_email_dup`") in schema or (
        "REDUNDANT_INDEX",
        "Duplicate index `customers`.`idx_email`",
    ) in schema
    assert ("UNUSED_INDEX", "Unused index `customers`.`idx_country`") in schema


def test_slow_log_table_source(reader: Connection[Any]) -> None:
    report = run(reader, Options(schema="shop", use_digest=False, use_slow_table=True))
    assert report.sources == ["mysql.slow_log"]
    q1 = _query(report, "status = 'paid'")
    assert "MISSING_COMPOSITE_INDEX" in q1
    paid = next(q for q in report.queries if "status = 'paid'" in (q.stat.sample or ""))
    assert paid.stat.calls == 3


def test_cli_json_report(seeded: str, tmp_path: Path) -> None:
    out = tmp_path / "report.json"
    assert main(["--dsn", seeded, "--schema", "shop", "--format", "json", "-o", str(out)]) == 0
    data = json.loads(out.read_text(encoding="utf-8"))
    assert data["summary"]["high"] >= 1
    assert main(["--dsn", seeded, "--explain", "UPDATE orders SET total = 0"]) == 2
