"""Normalise SQL text so that statements differing only in literals group together."""

from __future__ import annotations

import re

_COMMENTS = re.compile(r"/\*.*?\*/|(?:--|#)[^\n]*", re.S)
_STRINGS = re.compile(r"'(?:[^'\\]|\\.|'')*'|\"(?:[^\"\\]|\\.)*\"")
_NUMBERS = re.compile(r"(?<![\w`])-?\b\d+(?:\.\d+)?(?:e[+-]?\d+)?\b", re.I)
_HEX = re.compile(r"\b0x[0-9a-f]+\b", re.I)
_LISTS = re.compile(r"\(\s*\?(?:\s*,\s*\?)*\s*\)")
_SPACES = re.compile(r"\s+")


def fingerprint(sql: str) -> str:
    """Lower-case, strip comments and replace literals with ``?``.

    ``SELECT * FROM t WHERE id IN (1, 2) AND name = 'x'`` becomes
    ``select * from t where id in (?) and name = ?``.
    """
    text = _COMMENTS.sub(" ", sql)
    text = _STRINGS.sub("?", text)
    text = _HEX.sub("?", text)
    text = _NUMBERS.sub("?", text)
    text = _LISTS.sub("(?)", text)
    return _SPACES.sub(" ", text).strip().rstrip(";").strip().lower()


def digest_to_parseable(digest_text: str) -> str:
    """Make performance_schema DIGEST_TEXT parseable (``IN (...)`` -> ``IN (?)``)."""
    return re.sub(r"\(\s*\.\.\.\s*\)", "(?)", digest_text).replace("?, ...", "?")


def redact(sql: str) -> str:
    """Remove every literal value (used before text leaves the machine)."""
    return fingerprint(sql)
