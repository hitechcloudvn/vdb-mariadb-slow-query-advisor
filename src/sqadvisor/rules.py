"""Rule-based findings for one statement and for a schema."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from sqadvisor.indexes import redundant_indexes, suggest_index
from sqadvisor.model import Finding, Index, Plan, QueryStat, Severity
from sqadvisor.usage import ColumnUsage

# MariaDB reports a join-buffered full scan as "hash_ALL" (block hash join).
FULL_SCAN_TYPES = frozenset({"ALL", "hash_ALL"})
INDEX_SCAN_TYPES = frozenset({"index", "hash_index"})


@dataclass(frozen=True)
class Thresholds:
    full_scan_rows: int = 1000
    large_scan_rows: int = 100_000
    examined_per_sent: float = 100.0
    min_examined_per_call: int = 1000


def plan_findings(plan: Plan, limits: Thresholds) -> list[Finding]:
    findings: list[Finding] = []
    for table in plan.tables:
        rows = int(table.r_rows) if table.r_rows is not None else table.rows
        if table.access_type in FULL_SCAN_TYPES and rows >= limits.full_scan_rows:
            severity = Severity.HIGH if rows >= limits.large_scan_rows else Severity.MEDIUM
            findings.append(
                Finding(
                    "FULL_TABLE_SCAN",
                    severity,
                    f"Full table scan on `{table.table}`",
                    f"access_type={table.access_type}, ~{rows} rows read; possible_keys: "
                    f"{', '.join(table.possible_keys) or 'none'}",
                    table.table,
                )
            )
        elif table.access_type in INDEX_SCAN_TYPES and rows >= limits.full_scan_rows:
            findings.append(
                Finding(
                    "FULL_INDEX_SCAN",
                    Severity.MEDIUM,
                    f"Full index scan on `{table.table}`",
                    f"access_type=index using `{table.key}`, ~{rows} entries read",
                    table.table,
                )
            )
    if plan.filesort:
        findings.append(
            Finding(
                "FILESORT",
                Severity.MEDIUM,
                "Sort not served by an index (filesort)",
                "ORDER BY/GROUP BY needs an extra sort pass; an index ending with the sort "
                "columns can remove it.",
            )
        )
    if plan.temporary:
        findings.append(
            Finding(
                "TEMPORARY_TABLE",
                Severity.MEDIUM,
                "Temporary table used",
                "GROUP BY/DISTINCT/UNION materialises rows in a temporary table.",
            )
        )
    return findings


def stat_findings(stat: QueryStat, limits: Thresholds) -> list[Finding]:
    findings: list[Finding] = []
    per_call = stat.rows_examined / stat.calls if stat.calls else 0
    ratio = stat.rows_examined / max(stat.rows_sent, 1)
    if per_call >= limits.min_examined_per_call and ratio >= limits.examined_per_sent:
        findings.append(
            Finding(
                "ROWS_EXAMINED_RATIO",
                Severity.MEDIUM,
                "Reads far more rows than it returns",
                f"{stat.rows_examined} rows examined for {stat.rows_sent} sent "
                f"(~{ratio:.0f}x, {per_call:.0f} per call)",
            )
        )
    if stat.no_index_used:
        findings.append(
            Finding(
                "NO_INDEX_USED",
                Severity.MEDIUM,
                "Executions without a usable index",
                f"{stat.no_index_used} of {stat.calls} executions used no (good) index",
            )
        )
    if stat.tmp_disk_tables:
        findings.append(
            Finding(
                "TMP_DISK_TABLE",
                Severity.HIGH,
                "Temporary tables spilled to disk",
                f"{stat.tmp_disk_tables} on-disk temporary tables created",
            )
        )
    return findings


def _needs_index(table: str, plan: Plan | None, stat: QueryStat) -> bool:
    if plan is None:
        return stat.no_index_used > 0
    scan_types = FULL_SCAN_TYPES | INDEX_SCAN_TYPES
    scanned = any(t.table == table and t.access_type in scan_types for t in plan.tables)
    return scanned or plan.filesort or plan.temporary


def index_findings(
    stat: QueryStat,
    plan: Plan | None,
    usage: Mapping[str, ColumnUsage],
    indexes: Mapping[str, Sequence[Index]],
) -> list[Finding]:
    findings: list[Finding] = []
    for table, columns in usage.items():
        if not _needs_index(table, plan, stat):
            continue
        ddl = suggest_index(table, columns, indexes)
        if ddl:
            findings.append(
                Finding(
                    "MISSING_COMPOSITE_INDEX",
                    Severity.HIGH,
                    f"Candidate composite index for `{table}`",
                    "Equality columns first, then ORDER BY (or one range column). "
                    f"Equality: {columns.equality or '-'}; range: {columns.range or '-'}; "
                    f"order: {columns.order or '-'}. Test on a replica before applying.",
                    table,
                    ddl,
                )
            )
    return findings


def schema_findings(
    indexes: Mapping[str, Sequence[Index]], unused: Sequence[tuple[str, str]]
) -> list[Finding]:
    findings: list[Finding] = []
    for table in sorted(indexes):
        for redundant, cover in redundant_indexes(indexes[table]):
            kind = "Duplicate" if redundant.columns == cover.columns else "Redundant"
            findings.append(
                Finding(
                    "REDUNDANT_INDEX",
                    Severity.MEDIUM,
                    f"{kind} index `{table}`.`{redundant.name}`",
                    f"({', '.join(redundant.columns)}) is a leftmost prefix of "
                    f"`{cover.name}` ({', '.join(cover.columns)}); it costs writes and memory.",
                    table,
                    f"ALTER TABLE `{table}` DROP INDEX `{redundant.name}`;",
                )
            )
    for table, name in unused:
        findings.append(
            Finding(
                "UNUSED_INDEX",
                Severity.LOW,
                f"Unused index `{table}`.`{name}`",
                "No reads recorded by performance_schema since server start. Check a full "
                "business cycle (and replicas) before dropping.",
                table,
                f"ALTER TABLE `{table}` DROP INDEX `{name}`;",
            )
        )
    return findings
