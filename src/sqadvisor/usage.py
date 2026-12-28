"""Which columns a SELECT filters, joins, sorts and groups on, per table."""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field
from typing import Any

import sqlglot
from sqlglot import exp
from sqlglot.errors import ParseError

from sqadvisor.fingerprint import digest_to_parseable

_RANGE = (exp.GT, exp.GTE, exp.LT, exp.LTE, exp.Between)


@dataclass
class ColumnUsage:
    equality: list[str] = field(default_factory=list)
    range: list[str] = field(default_factory=list)
    order: list[str] = field(default_factory=list)
    group: list[str] = field(default_factory=list)
    join: list[str] = field(default_factory=list)

    @staticmethod
    def _add(target: list[str], column: str) -> None:
        if column not in target:
            target.append(column)


def _conjuncts(node: Any) -> Iterator[exp.Expression]:
    if node is None:
        return
    if isinstance(node, exp.Paren):
        yield from _conjuncts(node.this)
    elif isinstance(node, exp.And):
        yield from _conjuncts(node.left)
        yield from _conjuncts(node.right)
    else:
        yield node


class _Resolver:
    def __init__(self, select: exp.Select, columns: Mapping[str, set[str]]) -> None:
        self.aliases: dict[str, str] = {}
        for table in select.find_all(exp.Table):
            self.aliases[table.alias_or_name.lower()] = table.name.lower()
        self.tables = sorted(set(self.aliases.values()))
        self.columns = {t.lower(): {c.lower() for c in cols} for t, cols in columns.items()}

    def table_of(self, column: exp.Column) -> str | None:
        if column.table:
            return self.aliases.get(column.table.lower())
        if len(self.tables) == 1:
            return self.tables[0]
        owners = [t for t in self.tables if column.name.lower() in self.columns.get(t, set())]
        return owners[0] if len(owners) == 1 else None


def _prefix_like(node: exp.Like) -> bool:
    pattern = node.expression
    return isinstance(pattern, exp.Literal) and not str(pattern.this).startswith(("%", "_"))


def _classify(
    predicate: exp.Expression, resolver: _Resolver, usage: dict[str, ColumnUsage]
) -> None:
    def record(column: exp.Expression, kind: str) -> None:
        if not isinstance(column, exp.Column):
            return
        table = resolver.table_of(column)
        if table:
            ColumnUsage._add(
                getattr(usage.setdefault(table, ColumnUsage()), kind), column.name.lower()
            )

    if isinstance(predicate, (exp.EQ, exp.NullSafeEQ, exp.Is)):
        left, right = predicate.this, predicate.expression
        both_columns = isinstance(left, exp.Column) and isinstance(right, exp.Column)
        record(left, "join" if both_columns else "equality")
        record(right, "join" if both_columns else "equality")
    elif isinstance(predicate, exp.In):
        record(predicate.this, "equality")
    elif isinstance(predicate, _RANGE):
        record(predicate.this, "range")
        if not isinstance(predicate, exp.Between):
            record(predicate.expression, "range")
    elif isinstance(predicate, exp.Like) and _prefix_like(predicate):
        record(predicate.this, "range")


def analyze_select(
    sql: str, table_columns: Mapping[str, set[str]] | None = None
) -> dict[str, ColumnUsage]:
    """Return per-table column usage of the outermost SELECT. Empty dict if unparseable."""
    try:
        tree = sqlglot.parse_one(digest_to_parseable(sql), read="mysql")
    except ParseError:
        return {}
    select = tree if isinstance(tree, exp.Select) else tree.find(exp.Select)
    if select is None:
        return {}
    resolver = _Resolver(select, table_columns or {})
    usage: dict[str, ColumnUsage] = {}
    where = select.args.get("where")
    for predicate in _conjuncts(where.this if where else None):
        _classify(predicate, resolver, usage)
    for join in select.args.get("joins") or []:
        for predicate in _conjuncts(join.args.get("on")):
            _classify(predicate, resolver, usage)
    _record_list(select.args.get("order"), resolver, usage, "order")
    _record_list(select.args.get("group"), resolver, usage, "group")
    return usage


def _record_list(
    node: exp.Expression | None, resolver: _Resolver, usage: dict[str, ColumnUsage], kind: str
) -> None:
    if node is None:
        return
    for item in node.expressions:
        column = item.this if isinstance(item, exp.Ordered) else item
        if isinstance(column, exp.Column) and (table := resolver.table_of(column)):
            target = getattr(usage.setdefault(table, ColumnUsage()), kind)
            ColumnUsage._add(target, column.name.lower())


def table_aliases(sql: str) -> dict[str, str]:
    """Map alias (and name) -> table name, e.g. ``{"o": "orders", "orders": "orders"}``."""
    try:
        tree = sqlglot.parse_one(digest_to_parseable(sql), read="mysql")
    except ParseError:
        return {}
    aliases: dict[str, str] = {}
    for table in tree.find_all(exp.Table):
        aliases[table.name.lower()] = table.name.lower()
        aliases[table.alias_or_name.lower()] = table.name.lower()
    return aliases


def tables_in(sql: str) -> list[str]:
    try:
        tree = sqlglot.parse_one(digest_to_parseable(sql), read="mysql")
    except ParseError:
        return []
    return sorted({t.name.lower() for t in tree.find_all(exp.Table)})
