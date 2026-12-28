from pathlib import Path

from sqadvisor.sources import SlowEntry, aggregate, is_read_statement, parse_slow_log

SLOW_LOG = """\
/usr/sbin/mariadbd, Version: 11.4.4-MariaDB-log. started with:
Tcp port: 3306  Unix socket: /run/mysqld/mysqld.sock
Time                Id Command  Argument
# Time: 261229  1:02:03
# User@Host: app[app] @ localhost []
# Thread_id: 5  Schema: shop  QC_hit: No
# Query_time: 0.250000  Lock_time: 0.000100  Rows_sent: 10  Rows_examined: 20000
# Rows_affected: 0  Bytes_sent: 512
SET timestamp=1798500123;
SELECT id FROM orders
WHERE customer_id = 42 ORDER BY created_at DESC LIMIT 10;
# User@Host: app[app] @ localhost []
# Thread_id: 5  Schema: shop  QC_hit: No
# Query_time: 0.500000  Lock_time: 0.000100  Rows_sent: 10  Rows_examined: 20000
SET timestamp=1798500124;
SELECT id FROM orders WHERE customer_id = 7 ORDER BY created_at DESC LIMIT 10;
# User@Host: app[app] @ localhost []
# Query_time: 0.010000  Lock_time: 0.000000  Rows_sent: 0  Rows_examined: 0
use other;
UPDATE orders SET status = 'paid' WHERE id = 1;
"""


def test_parse_slow_log_entries() -> None:
    entries = list(parse_slow_log(SLOW_LOG.splitlines(keepends=True)))
    assert len(entries) == 3
    first = entries[0]
    assert first.schema == "shop"
    assert first.query_ms == 250.0
    assert first.rows_examined == 20000
    assert first.sql.startswith("SELECT id FROM orders\nWHERE customer_id = 42")
    assert entries[2].schema == "other"


def test_aggregate_groups_by_fingerprint_and_keeps_slowest(tmp_path: Path) -> None:
    entries = list(parse_slow_log(SLOW_LOG.splitlines()))
    stats = aggregate(entries, "slow_log_file", 10)
    assert len(stats) == 1  # the UPDATE is not a read statement
    stat = stats[0]
    assert stat.calls == 2
    assert stat.total_ms == 750.0
    assert stat.avg_ms == 375.0
    assert stat.sample is not None and "customer_id = 7" in stat.sample


def test_aggregate_limit() -> None:
    entries = [SlowEntry("s", f"SELECT {i} FROM t{i}", float(i), 1, 1) for i in range(5)]
    assert [s.total_ms for s in aggregate(entries, "x", 2)] == [4.0, 3.0]


def test_is_read_statement_skips_system_schemas() -> None:
    assert is_read_statement("  (SELECT 1)")
    assert is_read_statement("WITH a AS (SELECT 1) SELECT * FROM a")
    assert not is_read_statement("SELECT * FROM `information_schema` . `STATISTICS`")
    assert not is_read_statement("SELECT * FROM performance_schema.events_statements_history")
    assert not is_read_statement("INSERT INTO t SELECT 1")
