"""Read-only guard: only a single plain SELECT (or WITH ... SELECT / UNION) is accepted."""

from __future__ import annotations

import sqlglot
from sqlglot import exp
from sqlglot.errors import ParseError

# Functions with side effects or that can stall the server when ANALYZE executes the query.
_FORBIDDEN_FUNCTIONS = frozenset(
    {
        "sleep",
        "benchmark",
        "get_lock",
        "release_lock",
        "release_all_locks",
        "load_file",
        "master_pos_wait",
        "master_gtid_wait",
        "nextval",
        "setval",
        "lastval",
    }
)


class UnsafeQueryError(ValueError):
    """The statement is not a plain read-only SELECT."""


def _function_name(func: exp.Func) -> str:
    return str(func.name if isinstance(func, exp.Anonymous) else func.sql_name()).lower()


def ensure_select(sql: str) -> str:
    """Return the statement without a trailing semicolon, or raise :class:`UnsafeQueryError`."""
    text = sql.strip().rstrip(";").strip()
    if not text:
        raise UnsafeQueryError("empty statement")
    try:
        statements = [s for s in sqlglot.parse(text, read="mysql") if s is not None]
    except ParseError as exc:
        raise UnsafeQueryError(f"cannot parse statement, refusing: {exc}") from exc
    if len(statements) != 1:
        raise UnsafeQueryError("exactly one statement is allowed")
    tree = statements[0]
    if not isinstance(tree, (exp.Select, exp.Union)):
        raise UnsafeQueryError(f"only SELECT is allowed, got {tree.key.upper()}")
    for select in tree.find_all(exp.Select):
        if select.args.get("into") is not None:
            raise UnsafeQueryError("SELECT ... INTO is not allowed")
        if select.args.get("locks"):
            raise UnsafeQueryError(
                "locking reads (FOR UPDATE / LOCK IN SHARE MODE) are not allowed"
            )
    if any(True for _ in tree.find_all(exp.PropertyEQ)):
        raise UnsafeQueryError("variable assignment (:=) is not allowed")
    for func in tree.find_all(exp.Func):
        if _function_name(func) in _FORBIDDEN_FUNCTIONS:
            raise UnsafeQueryError(f"function {_function_name(func).upper()}() is not allowed")
    return text
