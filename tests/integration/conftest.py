from __future__ import annotations

import os
import re
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pymysql
import pytest
from pymysql.connections import Connection

from sqadvisor.cli import connect, connect_kwargs

EXAMPLES = Path(__file__).resolve().parents[2] / "examples"
ROOT_DSN = os.environ.get("SQA_TEST_ROOT_DSN", "")
READER_PASSWORD = "ci-reader-pw"

pytestmark = pytest.mark.integration


def run_script(conn: Connection[Any], path: Path) -> None:
    text = re.sub(r"--[^\n]*", "", path.read_text(encoding="utf-8"))
    with conn.cursor() as cur:
        for statement in (s.strip() for s in text.split(";")):
            if statement:
                cur.execute(statement)
                cur.fetchall()
    conn.commit()


def root() -> Connection[Any]:
    kwargs = connect_kwargs(ROOT_DSN)
    kwargs["database"] = None
    return pymysql.connect(**kwargs)


@pytest.fixture(scope="session")
def seeded() -> Iterator[str]:
    """Seed the demo schema, run the workload, create the reader; yield the reader DSN."""
    if not ROOT_DSN:
        pytest.skip("SQA_TEST_ROOT_DSN not set")
    admin = root()
    with admin.cursor() as cur:
        cur.execute("SET GLOBAL log_output = 'TABLE'")
        cur.execute("SET GLOBAL long_query_time = 0")
        cur.execute("SET GLOBAL slow_query_log = 1")
    run_script(admin, EXAMPLES / "seed.sql")
    workload = root()
    run_script(workload, EXAMPLES / "workload.sql")
    workload.close()
    advisor_user = (EXAMPLES / "advisor-user.sql").read_text(encoding="utf-8")
    advisor_user = advisor_user.replace("<strong-password>", READER_PASSWORD)
    with admin.cursor() as cur:
        for statement in re.sub(r"--[^\n]*", "", advisor_user).split(";"):
            if statement.strip():
                cur.execute(statement)
        cur.execute("SET GLOBAL slow_query_log = 0")
    host_part = ROOT_DSN.split("@", 1)[1]
    yield f"mariadb://sqa_reader:{READER_PASSWORD}@{host_part.split('/')[0]}/shop"
    admin.close()


@pytest.fixture
def reader(seeded: str) -> Iterator[Connection[Any]]:
    conn = connect(seeded)
    yield conn
    conn.close()
