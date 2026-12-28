"""Where slow statements come from: performance_schema digests or the slow query log."""

from __future__ import annotations

import re
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pymysql.connections import Connection

from sqadvisor.fingerprint import fingerprint
from sqadvisor.model import QueryStat

SYSTEM_SCHEMAS = ("performance_schema", "information_schema", "mysql", "sys")
_READ_PREFIX = re.compile(r"^\s*(\(\s*)*(select|with)\b", re.I)
_SYSTEM_REF = re.compile(r"\b(information_schema|performance_schema|mysql|sys)`?\s*\.", re.I)
_PICO_PER_MS = 1_000_000_000

DIGEST_SQL = """
SELECT SCHEMA_NAME, DIGEST, DIGEST_TEXT, COUNT_STAR, SUM_TIMER_WAIT,
       SUM_ROWS_EXAMINED, SUM_ROWS_SENT, SUM_NO_INDEX_USED + SUM_NO_GOOD_INDEX_USED,
       SUM_CREATED_TMP_DISK_TABLES
FROM performance_schema.events_statements_summary_by_digest
WHERE DIGEST_TEXT IS NOT NULL
  AND (SCHEMA_NAME IS NULL OR SCHEMA_NAME NOT IN %s)
  AND (%s IS NULL OR SCHEMA_NAME = %s)
ORDER BY SUM_TIMER_WAIT DESC
LIMIT %s
"""

SAMPLE_SQL = """
SELECT SQL_TEXT FROM performance_schema.{table}
WHERE DIGEST = %s AND SQL_TEXT IS NOT NULL
ORDER BY TIMER_WAIT DESC LIMIT 1
"""

SLOW_TABLE_SQL = """
SELECT db, CONVERT(sql_text USING utf8mb4), TIME_TO_SEC(query_time) * 1000,
       rows_sent, rows_examined
FROM mysql.slow_log
WHERE (%s IS NULL OR db = %s)
ORDER BY start_time DESC
LIMIT %s
"""


def is_read_statement(sql: str) -> bool:
    """A SELECT/WITH statement that does not read system schemas (the tool's own queries)."""
    return bool(_READ_PREFIX.match(sql)) and not _SYSTEM_REF.search(sql)


def performance_schema_enabled(conn: Connection[Any]) -> bool:
    with conn.cursor() as cur:
        cur.execute("SELECT @@GLOBAL.performance_schema")
        row = cur.fetchone()
    return bool(row and int(row[0]))


def _sample_for_digest(conn: Connection[Any], digest: str) -> str | None:
    for table in ("events_statements_history_long", "events_statements_history"):
        with conn.cursor() as cur:
            cur.execute(SAMPLE_SQL.format(table=table), (digest,))
            row = cur.fetchone()
        if row and row[0] and not str(row[0]).endswith("..."):
            return str(row[0])
    return None


def read_digests(conn: Connection[Any], schema: str | None, limit: int) -> list[QueryStat]:
    """Top read statements by total time from ``events_statements_summary_by_digest``."""
    with conn.cursor() as cur:
        cur.execute(DIGEST_SQL, (SYSTEM_SCHEMAS, schema, schema, limit * 4))
        rows = cur.fetchall()
    stats: list[QueryStat] = []
    for row in rows:
        text = str(row[2])
        if not is_read_statement(text):
            continue
        digest = str(row[1])
        stats.append(
            QueryStat(
                fingerprint=text,
                schema=row[0],
                calls=int(row[3]),
                total_ms=int(row[4]) / _PICO_PER_MS,
                rows_examined=int(row[5]),
                rows_sent=int(row[6]),
                no_index_used=int(row[7]),
                tmp_disk_tables=int(row[8]),
                sample=_sample_for_digest(conn, digest),
                source="performance_schema",
                digest=digest,
            )
        )
        if len(stats) == limit:
            break
    return stats


@dataclass(frozen=True)
class SlowEntry:
    schema: str | None
    sql: str
    query_ms: float
    rows_sent: int
    rows_examined: int


def aggregate(entries: Iterable[SlowEntry], source: str, limit: int) -> list[QueryStat]:
    """Group slow-log entries by fingerprint; keep the slowest entry as the sample."""
    groups: dict[tuple[str | None, str], QueryStat] = {}
    slowest: dict[tuple[str | None, str], float] = {}
    for entry in entries:
        if not is_read_statement(entry.sql):
            continue
        key = (entry.schema, fingerprint(entry.sql))
        stat = groups.get(key)
        if stat is None:
            stat = groups[key] = QueryStat(key[1], entry.schema, 0, 0.0, source=source)
        stat.calls += 1
        stat.total_ms += entry.query_ms
        stat.rows_examined += entry.rows_examined
        stat.rows_sent += entry.rows_sent
        if entry.query_ms >= slowest.get(key, -1.0):
            slowest[key] = entry.query_ms
            stat.sample = entry.sql
    return sorted(groups.values(), key=lambda s: s.total_ms, reverse=True)[:limit]


def read_slow_log_table(conn: Connection[Any], schema: str | None, limit: int) -> list[QueryStat]:
    """Read ``mysql.slow_log`` (server started with ``log_output=TABLE``)."""
    with conn.cursor() as cur:
        cur.execute(SLOW_TABLE_SQL, (schema, schema, 50_000))
        rows = cur.fetchall()
    entries = (
        SlowEntry(r[0] or None, str(r[1]), float(r[2] or 0), int(r[3]), int(r[4])) for r in rows
    )
    return aggregate(entries, "slow_log_table", limit)


_QUERY_TIME = re.compile(
    r"Query_time:\s*([\d.]+)\s+Lock_time:\s*[\d.]+\s+Rows_sent:\s*(\d+)\s+Rows_examined:\s*(\d+)"
)
_SCHEMA = re.compile(r"\bSchema:\s*(\S+)")
_USE = re.compile(r"^use\s+`?([^`;\s]+)`?;\s*$", re.I)


def parse_slow_log(lines: Iterable[str]) -> Iterator[SlowEntry]:
    """Parse the MariaDB/MySQL slow query log file format."""
    schema: str | None = None
    stats: tuple[float, int, int] | None = None
    sql_lines: list[str] = []

    def flush() -> Iterator[SlowEntry]:
        if stats and sql_lines:
            yield SlowEntry(schema, "\n".join(sql_lines).strip(), *stats)

    for raw in lines:
        line = raw.rstrip("\n")
        if line.startswith("# Time:") or line.startswith("# User@Host:"):
            yield from flush()
            sql_lines, stats = [], None
            continue
        if line.startswith("#"):
            if match := _SCHEMA.search(line):
                schema = match.group(1) or None
            if match := _QUERY_TIME.search(line):
                stats = (float(match.group(1)) * 1000, int(match.group(2)), int(match.group(3)))
            continue
        if match := _USE.match(line.strip()):
            schema = match.group(1)
            continue
        if line.upper().startswith("SET TIMESTAMP="):
            continue
        if line.strip():
            sql_lines.append(line)
    yield from flush()


def read_slow_log_file(path: Path, schema: str | None, limit: int) -> list[QueryStat]:
    with path.open(encoding="utf-8", errors="replace") as handle:
        entries = [e for e in parse_slow_log(handle) if schema is None or e.schema == schema]
    return aggregate(entries, "slow_log_file", limit)
