from sqadvisor.advisor import resolve_aliases
from sqadvisor.plan import summarize
from sqadvisor.usage import analyze_select, table_aliases, tables_in

# Shape of MariaDB 11.x EXPLAIN FORMAT=JSON for a filtered + sorted full scan.
PLAN = {
    "query_block": {
        "select_id": 1,
        "cost": 3.1,
        "nested_loop": [
            {
                "read_sorted_file": {
                    "filesort": {
                        "sort_key": "orders.created_at desc",
                        "table": {
                            "table_name": "orders",
                            "access_type": "ALL",
                            "rows": 20000,
                            "filtered": 2.5,
                            "attached_condition": "orders.customer_id = 42",
                        },
                    }
                }
            }
        ],
    }
}

GROUP_PLAN = {
    "query_block": {
        "select_id": 1,
        "filesort": {
            "sort_key": "orders.`status`",
            "temporary_table": {
                "table": {
                    "table_name": "orders",
                    "access_type": "index",
                    "key": "PRIMARY",
                    "possible_keys": ["PRIMARY"],
                    "rows": 20000,
                    "r_rows": 20000,
                }
            },
        },
    }
}


def test_summarize_full_scan_with_filesort() -> None:
    plan = summarize(PLAN)
    assert plan.filesort and not plan.temporary
    (table,) = plan.tables
    assert (table.table, table.access_type, table.rows, table.key) == ("orders", "ALL", 20000, None)


def test_summarize_temporary_and_analyze_rows() -> None:
    plan = summarize(GROUP_PLAN, analyzed=True)
    assert plan.temporary and plan.filesort and plan.analyzed
    assert plan.tables[0].r_rows == 20000.0
    assert plan.tables[0].possible_keys == ("PRIMARY",)


def test_usage_equality_range_order() -> None:
    usage = analyze_select(
        "SELECT id FROM orders WHERE customer_id = 42 AND status IN ('a','b') "
        "AND created_at > '2026-01-01' ORDER BY created_at DESC"
    )
    orders = usage["orders"]
    assert orders.equality == ["customer_id", "status"]
    assert orders.range == ["created_at"]
    assert orders.order == ["created_at"]


def test_usage_resolves_aliases_and_joins() -> None:
    usage = analyze_select(
        "SELECT c.email FROM orders o JOIN customers c ON c.id = o.customer_id "
        "WHERE o.created_at >= ? AND email LIKE 'ab%'",
        {"customers": {"id", "email"}, "orders": {"id", "customer_id", "created_at"}},
    )
    assert usage["orders"].join == ["customer_id"]
    assert usage["orders"].range == ["created_at"]
    assert usage["customers"].join == ["id"]
    assert usage["customers"].range == ["email"]


def test_usage_from_digest_text_and_group_by() -> None:
    usage = analyze_select("SELECT `status` , COUNT ( * ) FROM `orders` GROUP BY `status`")
    assert usage["orders"].group == ["status"]
    assert analyze_select("SELECT * FROM t WHERE a IN (...)")["t"].equality == ["a"]


def test_usage_unparseable_is_empty() -> None:
    assert analyze_select("THIS IS NOT SQL (") == {}
    assert tables_in("THIS IS NOT SQL (") == []
    assert tables_in("SELECT * FROM a JOIN b ON a.x = b.x") == ["a", "b"]


def test_plan_aliases_are_resolved() -> None:
    aliases = table_aliases("SELECT * FROM orders o JOIN customers ON customers.id = o.customer_id")
    assert aliases == {"orders": "orders", "o": "orders", "customers": "customers"}
    plan = resolve_aliases(summarize(PLAN), {"orders": "orders"})
    assert plan.tables[0].table == "orders"
    renamed = resolve_aliases(summarize(PLAN), {"orders": "big_orders"})
    assert renamed.tables[0].table == "big_orders"
