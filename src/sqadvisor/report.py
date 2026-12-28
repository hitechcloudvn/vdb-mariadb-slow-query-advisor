"""Markdown and JSON renderers."""

from __future__ import annotations

import json
from dataclasses import asdict
from enum import Enum
from typing import Any

from sqadvisor.fingerprint import redact
from sqadvisor.model import SEVERITY_ORDER, Finding, Plan, Report


def _jsonable(value: Any) -> Any:
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, dict):
        return {k: _jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(v) for v in value]
    return value


def summary(report: Report) -> dict[str, int]:
    counts = {s.value: 0 for s in SEVERITY_ORDER}
    for finding in report.all_findings():
        counts[finding.severity.value] += 1
    return counts


def to_dict(report: Report, include_samples: bool = True) -> dict[str, Any]:
    data: dict[str, Any] = _jsonable(asdict(report))
    for query, original in zip(data["queries"], report.queries, strict=True):
        query["stat"]["avg_ms"] = round(original.stat.avg_ms, 3)
        if not include_samples:
            query["stat"]["sample"] = None
            query["stat"]["fingerprint"] = redact(original.stat.fingerprint)
    data["summary"] = summary(report)
    return data


def to_json(report: Report, include_samples: bool = True) -> str:
    return json.dumps(to_dict(report, include_samples), ensure_ascii=False, indent=2) + "\n"


def _finding_md(finding: Finding) -> list[str]:
    lines = [f"- **[{finding.severity.value.upper()}] {finding.rule}** — {finding.title}"]
    lines.append(f"  - {finding.detail}")
    if finding.suggestion:
        lines.append(f"  - Suggestion: `{finding.suggestion}`")
    return lines


def _plan_md(plan: Plan) -> str:
    tables = ", ".join(f"{t.table}:{t.access_type}({t.key or 'no key'})" for t in plan.tables)
    flags = [
        name for name, on in (("filesort", plan.filesort), ("temporary", plan.temporary)) if on
    ]
    return f"Plan: {tables}" + "".join(f" · {flag}" for flag in flags)


def to_markdown(report: Report, include_samples: bool = True) -> str:
    counts = summary(report)
    out = [
        "# Slow query advisor report",
        "",
        f"- Server: `{report.server_version}`",
        f"- Schema: `{report.schema or 'all'}`",
        f"- Sources: {', '.join(report.sources) or 'none'}",
        f"- Generated: {report.generated_at}",
        "- Findings: " + ", ".join(f"{k} {v}" for k, v in counts.items()),
        "",
        "Suggestions are never executed by this tool. Review and test them on a replica first.",
        "",
    ]
    for number, query in enumerate(report.queries, start=1):
        stat = query.stat
        shown = stat.sample if include_samples and stat.sample else redact(stat.fingerprint)
        out += [
            f"## {number}. `{stat.schema or '-'}` — {stat.calls} calls, "
            f"avg {stat.avg_ms:.2f} ms, total {stat.total_ms:.1f} ms",
            "",
            "```sql",
            shown,
            "```",
            "",
            f"Rows examined/sent: {stat.rows_examined}/{stat.rows_sent} · source: {stat.source}",
            "",
        ]
        if query.plan:
            out += [_plan_md(query.plan), ""]
        if query.note:
            out += [f"_Note: {query.note}_", ""]
        for finding in sorted(query.findings, key=lambda f: SEVERITY_ORDER[f.severity]):
            out += _finding_md(finding)
        out.append("")
    if report.schema_findings:
        out += ["## Schema-level findings", ""]
        for finding in report.schema_findings:
            out += _finding_md(finding)
        out.append("")
    return "\n".join(out).rstrip() + "\n"
