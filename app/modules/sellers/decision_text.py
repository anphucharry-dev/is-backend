"""The decision on an application in one sentence. frontend/src/lib/reviewView.ts builds the same sentence for the page;
frontend/src/lib/decisionSentences.fixture.json holds the cases both are tested with."""

HEAD = {"APPROVE": "Duyệt hồ sơ", "REQUEST_MORE": "Yêu cầu bổ sung hồ sơ", "REJECT": "Từ chối hồ sơ"}
MAX = 500  # SELLER_DECISION.reason


def sentence(decision: str, granted: list[str], refused: list[str], kept: list[str]) -> str:
    parts = [("cấp", granted), ("chưa cấp", refused), ("giữ nguyên", kept)]
    if decision != "APPROVE":  # nothing is granted, and what the shop already has is not touched
        parts = [("chưa cấp", refused)]
    parts = [(verb, names) for verb, names in parts if names]
    full = "; ".join(f"{verb} {', '.join(names)}" for verb, names in parts)
    text = HEAD[decision] + (f": {full}" if full else "") + "."
    if len(text) <= MAX:
        return text
    return HEAD[decision] + ": " + "; ".join(f"{verb} {len(names)} nhóm hàng" for verb, names in parts) + "."
