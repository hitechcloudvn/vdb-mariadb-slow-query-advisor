"""vdb-sqa: read-only slow query and index advisor for MariaDB."""

from __future__ import annotations

import argparse
import os
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, unquote, urlsplit

import pymysql
from pymysql.connections import Connection

from sqadvisor import __version__
from sqadvisor.advisor import Options, open_read_only, run
from sqadvisor.ai import AIError, explain_report
from sqadvisor.plan import explain
from sqadvisor.report import to_json, to_markdown
from sqadvisor.safety import UnsafeQueryError


def connect_kwargs(dsn: str) -> dict[str, Any]:
    """``mariadb://user:pass@host:3306/db?ssl_ca=/path/ca.pem``; TLS verified when ssl_ca set."""
    parts = urlsplit(dsn)
    if parts.scheme not in {"mariadb", "mysql"} or not parts.hostname:
        raise ValueError("DSN must look like mariadb://user:password@host:3306/db")
    query = {k: v[-1] for k, v in parse_qs(parts.query).items()}
    kwargs: dict[str, Any] = {
        "host": parts.hostname,
        "port": parts.port or 3306,
        "user": unquote(parts.username or ""),
        "password": unquote(parts.password or ""),
        "database": parts.path.strip("/") or None,
        "charset": "utf8mb4",
        "connect_timeout": 10,
        "autocommit": True,
    }
    if ca := query.get("ssl_ca"):
        kwargs.update(ssl={"ca": ca}, ssl_verify_cert=True, ssl_verify_identity=True)
    return kwargs


def connect(dsn: str) -> Connection[Any]:
    return pymysql.connect(**connect_kwargs(dsn))


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="vdb-sqa", description=__doc__)
    p.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    p.add_argument("--dsn", default=os.environ.get("SQA_DSN"), help="or env SQA_DSN")
    p.add_argument("--schema", help="limit to one schema (enables index checks)")
    p.add_argument("--limit", type=int, default=20)
    p.add_argument("--no-digest", action="store_true", help="skip performance_schema digests")
    p.add_argument("--slow-log-table", action="store_true", help="read mysql.slow_log")
    p.add_argument("--slow-log", type=Path, help="slow query log file to parse")
    p.add_argument("--analyze", action="store_true", help="use ANALYZE (executes the SELECT)")
    p.add_argument("--max-seconds", type=float, default=5.0, help="max_statement_time for ANALYZE")
    p.add_argument("--format", choices=["md", "json"], default="md")
    p.add_argument("--redact", action="store_true", help="hide literal values in the output")
    p.add_argument("--ai", action="store_true", help="explain via HiTechCloud AI gateway")
    p.add_argument("--lang", choices=["vi", "en"], default="vi")
    p.add_argument("--explain", metavar="SQL", help="only explain one SELECT and exit")
    p.add_argument("-o", "--output", type=Path, help="write report to file")
    return p


def _emit(text: str, output: Path | None) -> None:
    if output:
        output.write_text(text, encoding="utf-8")
    else:
        sys.stdout.write(text)


def _options(args: argparse.Namespace) -> Options:
    return Options(
        schema=args.schema,
        limit=args.limit,
        use_digest=not args.no_digest,
        use_slow_table=args.slow_log_table,
        slow_log_file=args.slow_log,
        analyze=args.analyze,
        max_statement_seconds=args.max_seconds,
    )


def _main(args: argparse.Namespace) -> None:
    if not args.dsn:
        raise ValueError("pass --dsn or set SQA_DSN")
    conn = connect(args.dsn)
    try:
        open_read_only(conn)
        if args.explain:
            plan = explain(conn, args.explain, args.schema, args.analyze, args.max_seconds)
            _emit(f"{plan}\n", args.output)
            return
        report = run(conn, _options(args))
    finally:
        conn.close()
    keep = not args.redact
    text = to_json(report, keep) if args.format == "json" else to_markdown(report, keep)
    if args.ai:
        explanation = explain_report(to_markdown(report, include_samples=False), args.lang)
        text += f"\n## AI explanation\n\n{explanation}\n"
    _emit(text, args.output)


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        _main(args)
    except (ValueError, UnsafeQueryError, AIError, pymysql.MySQLError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
