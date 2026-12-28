"""Optional explanation of a redacted report by the HiTechCloud AI gateway (chat endpoint)."""

from __future__ import annotations

import os
from collections.abc import Mapping

import httpx

DEFAULT_URL = "https://ai-hub.hitechcloud.vn/gateway/v1"

PROMPTS = {
    "vi": (
        "Bạn là DBA MariaDB. Hãy giải thích báo cáo dưới đây cho lập trình viên bằng tiếng Việt: "
        "ưu tiên vấn đề mức HIGH, nêu lý do và cách kiểm chứng (EXPLAIN, thử trên bản sao). "
        "Không bịa thêm bảng hoặc cột không có trong báo cáo."
    ),
    "en": (
        "You are a MariaDB DBA. Explain the report below to developers in English: prioritise "
        "HIGH findings, give the reasoning and how to verify (EXPLAIN, test on a replica). "
        "Do not invent tables or columns that are not in the report."
    ),
}


class AIError(RuntimeError):
    pass


def explain_report(
    redacted_markdown: str,
    lang: str = "vi",
    env: Mapping[str, str] | None = None,
    client: httpx.Client | None = None,
) -> str:
    """Send a report with all literals removed to ``/chat/completions``."""
    env = os.environ if env is None else env
    key = env.get("HITECHCLOUD_AI_KEY", "")
    model = env.get("HITECHCLOUD_AI_CHAT_MODEL", "")
    if not key or not model:
        raise AIError(
            "set HITECHCLOUD_AI_KEY and HITECHCLOUD_AI_CHAT_MODEL (list models: GET /models)"
        )
    url = env.get("HITECHCLOUD_AI_URL", DEFAULT_URL).rstrip("/") + "/chat/completions"
    payload = {
        "model": model,
        "temperature": 0.2,
        "messages": [
            {"role": "system", "content": PROMPTS.get(lang, PROMPTS["en"])},
            {"role": "user", "content": redacted_markdown},
        ],
    }
    http = client or httpx.Client(timeout=120)
    try:
        response = http.post(url, json=payload, headers={"Authorization": f"Bearer {key}"})
    except httpx.HTTPError as exc:
        raise AIError(f"gateway request failed: {exc}") from exc
    if response.status_code >= 400:
        raise AIError(f"gateway HTTP {response.status_code}: {response.text[:300]}")
    try:
        return str(response.json()["choices"][0]["message"]["content"]).strip()
    except (KeyError, IndexError, TypeError, ValueError) as exc:
        raise AIError("unexpected gateway response") from exc
