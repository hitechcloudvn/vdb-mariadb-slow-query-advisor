"""Index inventory, redundant/unused index detection and composite index suggestions."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Mapping, Sequence
from typing import Any

from pymysql.connections import Connection

from sqadvisor.model import Index
from sqadvisor.usage import ColumnUsage

MAX_INDEX_COLUMNS = 5

INDEX_SQL = """
SELECT TABLE_NAME, INDEX_NAME, NON_UNIQUE, INDEX_TYPE, COLUMN_NAME, SUB_PART
FROM information_schema.STATISTICS
WHERE TABLE_SCHEMA = %s
ORDER BY TABLE_NAME, INDEX_NAME, SEQ_IN_INDEX
"""

COLUMNS_SQL = """
SELECT TABLE_NAME, COLUMN_NAME FROM information_schema.COLUMNS WHERE TABLE_SCHEMA = %s
"""

UNUSED_SQL = """
SELECT u.OBJECT_NAME, u.INDEX_NAME
FROM performance_schema.table_io_waits_summary_by_index_usage u
JOIN information_schema.STATISTICS s
  ON s.TABLE_SCHEMA = u.OBJECT_SCHEMA AND s.TABLE_NAME = u.OBJECT_NAME
 AND s.INDEX_NAME = u.INDEX_NAME AND s.SEQ_IN_INDEX = 1
WHERE u.OBJECT_SCHEMA = %s AND u.INDEX_NAME IS NOT NULL AND u.INDEX_NAME <> 'PRIMARY'
  AND u.COUNT_STAR = 0 AND s.NON_UNIQUE = 1
ORDER BY u.OBJECT_NAME, u.INDEX_NAME
"""


def load_indexes(conn: Connection[Any], schema: str) -> dict[str, list[Index]]:
    with conn.cursor() as cur:
        cur.execute(INDEX_SQL, (schema,))
        rows = cur.fetchall()
    parts: dict[tuple[str, str], list[Any]] = defaultdict(list)
    meta: dict[tuple[str, str], tuple[bool, str]] = {}
    for table, name, non_unique, index_type, column, sub_part in rows:
        key = (str(table).lower(), str(name))
        parts[key].append(f"{column}({sub_part})".lower() if sub_part else str(column).lower())
        meta[key] = (not int(non_unique), str(index_type))
    result: dict[str, list[Index]] = defaultdict(list)
    for (table, name), columns in parts.items():
        unique, index_type = meta[(table, name)]
        result[table].append(Index(table, name, tuple(columns), unique, index_type))
    return dict(result)


def load_columns(conn: Connection[Any], schema: str) -> dict[str, set[str]]:
    with conn.cursor() as cur:
        cur.execute(COLUMNS_SQL, (schema,))
        rows = cur.fetchall()
    columns: dict[str, set[str]] = defaultdict(set)
    for table, column in rows:
        columns[str(table).lower()].add(str(column).lower())
    return dict(columns)


def unused_indexes(conn: Connection[Any], schema: str) -> list[tuple[str, str]]:
    """Non-unique secondary indexes with zero reads since server start (performance_schema)."""
    with conn.cursor() as cur:
        cur.execute(UNUSED_SQL, (schema,))
        return [(str(t), str(i)) for t, i in cur.fetchall()]


def _makes_redundant(idx: Index, other: Index) -> bool:
    """Is ``idx`` redundant because of ``other`` (same table, leftmost prefix)?"""
    if idx is other or idx.table != other.table or idx.name == "PRIMARY":
        return False
    if other.columns[: len(idx.columns)] != idx.columns:
        return False
    if idx.columns != other.columns:
        return not idx.unique  # a shorter unique index still enforces a constraint
    # Exact duplicates: keep PRIMARY, then unique, then the alphabetically first name.
    other_rank = (other.name != "PRIMARY", not other.unique, other.name)
    idx_rank = (True, not idx.unique, idx.name)
    return other_rank < idx_rank


def redundant_indexes(indexes: Sequence[Index]) -> list[tuple[Index, Index]]:
    """Pairs ``(redundant, covered_by)`` among B-tree indexes of the same table."""
    btree = [i for i in indexes if i.index_type.upper() in {"BTREE", "HASH"}]
    pairs: list[tuple[Index, Index]] = []
    for idx in btree:
        cover = next((o for o in btree if _makes_redundant(idx, o)), None)
        if cover is not None:
            pairs.append((idx, cover))
    return pairs


def leading_equality(usage: ColumnUsage) -> list[str]:
    """Local equality filters; join columns only when the table has no local filter.

    A table with its own filters usually drives the join, so its index should
    serve those filters; a table reached only through a join needs the join key.
    """
    if usage.equality or usage.range:
        return list(usage.equality)
    return list(usage.join)


def suggest_columns(usage: ColumnUsage) -> list[str]:
    """Equality columns first, then ORDER BY (if no range) or the first range column."""
    columns = leading_equality(usage)
    tail: list[str]
    if usage.order and not usage.range:
        tail = usage.order
    elif usage.range:
        tail = usage.range[:1]
    else:
        tail = usage.group
    columns += [c for c in tail if c not in columns]
    return columns[:MAX_INDEX_COLUMNS]


def is_covered(columns: Sequence[str], equality: Sequence[str], existing: Sequence[Index]) -> bool:
    """True if an existing index starts with the equality columns (any order) then the rest."""
    eq = set(equality) & set(columns)
    rest = [c for c in columns if c not in eq]
    for index in existing:
        cols = [c.split("(")[0] for c in index.columns]
        if len(cols) < len(columns):
            continue
        if set(cols[: len(eq)]) == eq and cols[len(eq) : len(columns)] == rest:
            return True
    return False


def index_name(table: str, columns: Sequence[str]) -> str:
    return f"idx_{table}_{'_'.join(columns)}"[:64]


def suggestion_ddl(table: str, columns: Sequence[str]) -> str:
    cols = ", ".join(f"`{c}`" for c in columns)
    return f"ALTER TABLE `{table}` ADD INDEX `{index_name(table, columns)}` ({cols});"


def suggest_index(
    table: str, usage: ColumnUsage, existing: Mapping[str, Sequence[Index]]
) -> str | None:
    columns = suggest_columns(usage)
    if not columns or is_covered(columns, leading_equality(usage), existing.get(table, ())):
        return None
    return suggestion_ddl(table, columns)
