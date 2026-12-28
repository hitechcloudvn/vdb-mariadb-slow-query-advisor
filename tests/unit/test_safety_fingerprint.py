import pytest

from sqadvisor.fingerprint import digest_to_parseable, fingerprint
from sqadvisor.safety import UnsafeQueryError, ensure_select


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT * FROM orders WHERE id = 1;",
        "WITH x AS (SELECT 1 AS a) SELECT a FROM x",
        "SELECT a FROM t UNION SELECT b FROM u",
        "select count(*) from orders o join customers c on c.id = o.customer_id",
    ],
)
def test_accepts_plain_reads(sql: str) -> None:
    assert ensure_select(sql) == sql.rstrip(";")


@pytest.mark.parametrize(
    "sql",
    [
        "DELETE FROM orders",
        "UPDATE orders SET status = 'x'",
        "INSERT INTO t VALUES (1)",
        "DROP TABLE orders",
        "SELECT 1; DELETE FROM orders",
        "SELECT * FROM orders FOR UPDATE",
        "SELECT * FROM orders LOCK IN SHARE MODE",
        "SELECT id INTO @x FROM orders",
        "SELECT SLEEP(10)",
        "SELECT BENCHMARK(1000000, MD5('a'))",
        "SELECT LOAD_FILE('/etc/hosts')",
        "SELECT @a := 1",
        "",
    ],
)
def test_refuses_everything_else(sql: str) -> None:
    with pytest.raises(UnsafeQueryError):
        ensure_select(sql)


def test_fingerprint_replaces_literals() -> None:
    sql = "SELECT * FROM t WHERE id IN (1, 2,3) AND name = 'O''Brien' AND x > 1.5e3 -- c\n"
    assert fingerprint(sql) == "select * from t where id in (?) and name = ? and x > ?"


def test_fingerprint_keeps_identifiers_with_digits() -> None:
    assert fingerprint("SELECT col1 FROM t2 WHERE a = 0x1F") == "select col1 from t2 where a = ?"


def test_digest_text_is_made_parseable() -> None:
    assert (
        digest_to_parseable("SELECT * FROM t WHERE a IN (...)") == "SELECT * FROM t WHERE a IN (?)"
    )
