from sqadvisor.indexes import is_covered, redundant_indexes, suggest_columns, suggest_index
from sqadvisor.model import Index, Plan, PlanTable, QueryStat, Severity
from sqadvisor.rules import (
    Thresholds,
    index_findings,
    plan_findings,
    schema_findings,
    stat_findings,
)
from sqadvisor.usage import ColumnUsage


def _idx(name: str, *cols: str, unique: bool = False, kind: str = "BTREE") -> Index:
    return Index("customers", name, cols, unique, kind)


def test_redundant_and_duplicate_indexes() -> None:
    indexes = [
        _idx("PRIMARY", "id", unique=True),
        _idx("idx_email", "email"),
        _idx("idx_email_dup", "email"),
        _idx("idx_email_name", "email", "name"),
        _idx("uq_email", "email", unique=True),
        _idx("ft_name", "name", kind="FULLTEXT"),
        _idx("idx_name", "name"),
    ]
    pairs = redundant_indexes(indexes)
    # The unique constraint, PRIMARY, the wider index and non-B-tree indexes are kept.
    assert {r.name for r, _ in pairs} == {"idx_email", "idx_email_dup"}
    assert all(r.columns == c.columns[: len(r.columns)] for r, c in pairs)


def test_exact_duplicates_keep_first_name() -> None:
    pairs = redundant_indexes([_idx("b_idx", "x"), _idx("a_idx", "x")])
    assert [(r.name, c.name) for r, c in pairs] == [("b_idx", "a_idx")]


def test_suggest_columns_rules() -> None:
    assert suggest_columns(ColumnUsage(["a", "b"], [], ["c"])) == ["a", "b", "c"]
    assert suggest_columns(ColumnUsage(["a"], ["r1", "r2"], ["c"])) == ["a", "r1"]
    assert suggest_columns(ColumnUsage([], [], [], ["g"])) == ["g"]
    assert suggest_columns(ColumnUsage()) == []
    # join keys lead only when the table has no local filter
    assert suggest_columns(ColumnUsage([], ["d"], [], [], ["fk"])) == ["d"]
    assert suggest_columns(ColumnUsage(join=["fk"])) == ["fk"]


def test_is_covered_any_equality_order() -> None:
    existing = [Index("t", "i", ("b", "a", "c", "d"), False)]
    assert is_covered(["a", "b", "c"], ["a", "b"], existing)
    assert not is_covered(["a", "c"], ["a"], existing)


def test_suggest_index_ddl() -> None:
    usage = ColumnUsage(["customer_id", "status"], [], ["created_at"])
    ddl = suggest_index("orders", usage, {})
    assert ddl == (
        "ALTER TABLE `orders` ADD INDEX `idx_orders_customer_id_status_created_at` "
        "(`customer_id`, `status`, `created_at`);"
    )
    covered = {"orders": [Index("orders", "x", ("status", "customer_id", "created_at"), False)]}
    assert suggest_index("orders", usage, covered) is None


def test_plan_findings() -> None:
    plan = Plan([PlanTable("orders", "ALL", None, (), 200_000, 1.0)], filesort=True, temporary=True)
    rules = {(f.rule, f.severity) for f in plan_findings(plan, Thresholds())}
    assert rules == {
        ("FULL_TABLE_SCAN", Severity.HIGH),
        ("FILESORT", Severity.MEDIUM),
        ("TEMPORARY_TABLE", Severity.MEDIUM),
    }
    hashed = Plan([PlanTable("orders", "hash_ALL", None, (), 20_000, 1.0)])
    assert [f.rule for f in plan_findings(hashed, Thresholds())] == ["FULL_TABLE_SCAN"]
    small = Plan([PlanTable("t", "ALL", None, (), 10, 100.0)])
    assert plan_findings(small, Thresholds()) == []


def test_stat_findings() -> None:
    stat = QueryStat("select ...", "shop", 10, 100.0, 200_000, 100, 4, 2)
    rules = {f.rule for f in stat_findings(stat, Thresholds())}
    assert rules == {"ROWS_EXAMINED_RATIO", "NO_INDEX_USED", "TMP_DISK_TABLE"}


def test_index_findings_only_when_plan_shows_a_problem() -> None:
    usage = {"orders": ColumnUsage(["customer_id"], [], [])}
    stat = QueryStat("q", "shop", 1, 1.0)
    good = Plan([PlanTable("orders", "ref", "idx", ("idx",), 3, 100.0)])
    bad = Plan([PlanTable("orders", "ALL", None, (), 5000, 10.0)])
    assert index_findings(stat, good, usage, {}) == []
    (finding,) = index_findings(stat, bad, usage, {})
    assert finding.rule == "MISSING_COMPOSITE_INDEX"
    assert finding.suggestion and "`customer_id`" in finding.suggestion


def test_schema_findings() -> None:
    indexes = {"customers": [_idx("idx_email", "email"), _idx("idx_email_name", "email", "name")]}
    findings = schema_findings(indexes, [("customers", "idx_country")])
    assert [(f.rule, f.title) for f in findings] == [
        ("REDUNDANT_INDEX", "Redundant index `customers`.`idx_email`"),
        ("UNUSED_INDEX", "Unused index `customers`.`idx_country`"),
    ]
    assert findings[0].suggestion == "ALTER TABLE `customers` DROP INDEX `idx_email`;"
