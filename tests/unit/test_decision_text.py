"""The sentence on the moderator's page and the one the server stores are the same (one fixture for both)."""

import json
from pathlib import Path

from app.modules.sellers.decision_text import MAX, sentence

CASES = json.loads((Path(__file__).resolve().parents[2] / "frontend/src/lib/decisionSentences.fixture.json").read_text(encoding="utf-8"))


def test_the_shared_cases():
    for c in CASES:
        assert sentence(c["decision"], c["granted"], c["refused"], c["kept"]) == c["text"]


def test_names_too_long_for_the_column_become_counts():
    text = sentence("APPROVE", ["x" * 100] * 4, ["y" * 100] * 2, [])
    assert text == "Duyệt hồ sơ: cấp 4 nhóm hàng; chưa cấp 2 nhóm hàng." and len(text) <= MAX
