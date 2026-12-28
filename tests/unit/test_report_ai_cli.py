import json

import httpx
import pytest

from sqadvisor.ai import AIError, explain_report
from sqadvisor.cli import connect_kwargs, main
from sqadvisor.model import Finding, Plan, PlanTable, QueryReport, QueryStat, Report, Severity
from sqadvisor.report import to_json, to_markdown


def _report() -> Report:
    stat = QueryStat(
        "select id from orders where customer_id = ?",
        "shop",
        4,
        40.0,
        80_000,
        40,
        sample="SELECT id FROM orders WHERE customer_id = 42",
    )
    finding = Finding("FILESORT", Severity.MEDIUM, "Sort", "detail", suggestion="ALTER ...;")
    plan = Plan([PlanTable("orders", "ALL", None, (), 20000, 5.0)], filesort=True)
    return Report(
        "11.4.4-MariaDB",
        "shop",
        "2026-12-29T00:00:00+00:00",
        ["x"],
        [QueryReport(stat, plan, [finding])],
        [Finding("UNUSED_INDEX", Severity.LOW, "Unused", "d")],
    )


def test_markdown_contains_sample_plan_and_findings() -> None:
    text = to_markdown(_report())
    assert "customer_id = 42" in text
    assert "Plan: orders:ALL(no key) · filesort" in text
    assert "**[MEDIUM] FILESORT**" in text
    assert "## Schema-level findings" in text
    assert "medium 1, low 1" in text


def test_redacted_output_has_no_literals() -> None:
    assert "42" not in to_markdown(_report(), include_samples=False)
    data = json.loads(to_json(_report(), include_samples=False))
    assert data["queries"][0]["stat"]["sample"] is None
    assert data["queries"][0]["stat"]["avg_ms"] == 10.0
    assert data["queries"][0]["findings"][0]["severity"] == "medium"
    assert data["summary"]["low"] == 1


def test_ai_explain_sends_redacted_report() -> None:
    seen: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen.update(json.loads(request.content))
        assert request.headers["Authorization"] == "Bearer k"
        assert str(request.url) == "https://ai-hub.hitechcloud.vn/gateway/v1/chat/completions"
        return httpx.Response(200, json={"choices": [{"message": {"content": " Giải thích "}}]})

    env = {"HITECHCLOUD_AI_KEY": "k", "HITECHCLOUD_AI_CHAT_MODEL": "m"}
    client = httpx.Client(transport=httpx.MockTransport(handler))
    assert explain_report("report", "vi", env, client) == "Giải thích"
    assert seen["model"] == "m"


def test_ai_requires_config_and_handles_errors() -> None:
    with pytest.raises(AIError):
        explain_report("r", env={})
    client = httpx.Client(transport=httpx.MockTransport(lambda _: httpx.Response(500)))
    env = {"HITECHCLOUD_AI_KEY": "k", "HITECHCLOUD_AI_CHAT_MODEL": "m"}
    with pytest.raises(AIError, match="500"):
        explain_report("r", env=env, client=client)


def test_connect_kwargs_tls() -> None:
    kwargs = connect_kwargs("mariadb://ad%40min:p%40ss@db.example:3307/shop?ssl_ca=/ca.pem")
    assert kwargs["user"] == "ad@min" and kwargs["password"] == "p@ss"
    assert kwargs["ssl"] == {"ca": "/ca.pem"} and kwargs["ssl_verify_identity"] is True
    with pytest.raises(ValueError):
        connect_kwargs("postgres://x@y/z")


def test_cli_requires_dsn(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("SQA_DSN", raising=False)
    assert main([]) == 2
    assert "SQA_DSN" in capsys.readouterr().err
