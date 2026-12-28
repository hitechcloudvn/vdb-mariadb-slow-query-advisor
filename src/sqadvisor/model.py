"""Data model shared by sources, rules and reports."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum


class Severity(str, Enum):
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    INFO = "info"


SEVERITY_ORDER = {Severity.HIGH: 0, Severity.MEDIUM: 1, Severity.LOW: 2, Severity.INFO: 3}


@dataclass
class QueryStat:
    """Aggregated statistics for one statement fingerprint."""

    fingerprint: str
    schema: str | None
    calls: int
    total_ms: float
    rows_examined: int = 0
    rows_sent: int = 0
    no_index_used: int = 0
    tmp_disk_tables: int = 0
    sample: str | None = None
    source: str = "digest"
    digest: str | None = None

    @property
    def avg_ms(self) -> float:
        return self.total_ms / self.calls if self.calls else 0.0


@dataclass(frozen=True)
class PlanTable:
    table: str
    access_type: str
    key: str | None
    possible_keys: tuple[str, ...]
    rows: int
    filtered: float
    r_rows: float | None = None


@dataclass
class Plan:
    tables: list[PlanTable] = field(default_factory=list)
    filesort: bool = False
    temporary: bool = False
    analyzed: bool = False


@dataclass(frozen=True)
class Index:
    table: str
    name: str
    columns: tuple[str, ...]
    unique: bool
    index_type: str = "BTREE"


@dataclass
class Finding:
    rule: str
    severity: Severity
    title: str
    detail: str
    table: str | None = None
    suggestion: str | None = None


@dataclass
class QueryReport:
    stat: QueryStat
    plan: Plan | None
    findings: list[Finding]
    note: str | None = None


@dataclass
class Report:
    server_version: str
    schema: str | None
    generated_at: str
    sources: list[str]
    queries: list[QueryReport]
    schema_findings: list[Finding]

    def all_findings(self) -> list[Finding]:
        found = [f for q in self.queries for f in q.findings]
        return found + self.schema_findings
