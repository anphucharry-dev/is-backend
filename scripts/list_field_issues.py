"""Every message the field checks give on the products of a database, as a Markdown table, to judge false alarms.

    .venv\\Scripts\\python -m scripts.qa_stack run -- python -m scripts.list_field_issues

Reads only; uses DATABASE_URL of the environment (above: the QA stack's test database)."""

import sys
from collections import Counter

from sqlalchemy import select

from app.core.db import new_session
from app.models import Product
from app.modules.products import field_checks, rules


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    seen: Counter[str] = Counter()
    clean: Counter[str] = Counter()
    rows = []
    with new_session() as session:
        for product in session.scalars(select(Product).order_by(Product.product_id)):
            version = rules.latest_version(session, product.product_id)
            seen[version.review_status] += 1
            found = field_checks.version_issues(session, version, product)
            clean[version.review_status] += not found
            rows += [(version.review_status, version.product_name, i.label, i.severity, i.message, i.suggested_value or "") for i in found]
        session.rollback()
    for status, n in seen.items():
        print(f"- {status}: {n} products, {clean[status]} without any message")
    print("\n| Status | Product | Field | Severity | Message | Suggested value |\n|---|---|---|---|---|---|")
    for row in sorted(rows):
        print("| " + " | ".join(x.replace("|", "/") for x in row) + " |")


if __name__ == "__main__":
    main()
