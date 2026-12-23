"""Measure the image search (POST /search/by-image) on tests/fixtures/image_search_eval (FR-018, open issue #13).

Calls the search service directly on the database in DATABASE_URL (the demo data must be loaded) and prints
top-1 / top-3 accuracy, the false-match rate on the "not on the marketplace" images, median latency
and which stage answered (barcode, OCR text, visual similarity, nothing).

    .venv\\Scripts\\python scripts\\eval_image_search.py                # engine from .env (IMAGE_SEARCH_ENGINE)
    .venv\\Scripts\\python scripts\\eval_image_search.py --engine basic  # barcode + OCR only
    .venv\\Scripts\\python scripts\\eval_image_search.py --details      # one line per image

Read-only: the photos are not stored and nothing is written to the database.
"""

import argparse
import csv
import statistics
import sys
import time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EVAL_DIR = ROOT / "tests" / "fixtures" / "image_search_eval"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--engine", choices=["clip", "basic"], help="override IMAGE_SEARCH_ENGINE")
    parser.add_argument("--details", action="store_true", help="print one line per image")
    parser.add_argument("--dir", type=Path, default=EVAL_DIR)
    args = parser.parse_args()

    from app.core.config import get_settings
    from app.core.db import new_session
    from app.modules.imagesearch import service
    from app.shared.storage import IncomingFile

    settings = get_settings()
    if args.engine:
        settings.image_search_engine = args.engine
    rows = list(csv.DictReader((args.dir / "expected.csv").open(encoding="utf-8")))
    top1 = top3 = positives = false_matches = negatives = 0
    latencies: list[float] = []
    stages: Counter[str] = Counter()
    failures: Counter[str] = Counter()
    with new_session() as session:
        getattr(service, "warm_up", lambda _s: None)(session)  # load the model and the vectors once, outside the timing
        for row in rows:
            content = (args.dir / row["file"]).read_bytes()
            start = time.perf_counter()
            result = service.search(session, IncomingFile(content=content, content_type="image/jpeg", filename=row["file"]),
                                    diet=None, avoid=[])
            latencies.append(time.perf_counter() - start)
            ids = [item.product_id for item in result.items]
            stage = f"{result.matched_by or 'NONE'}/{result.engine_used or '-'}"
            stages[stage] += 1
            if row["product_id"]:
                positives += 1
                expected = int(row["product_id"])
                hit1, hit3 = ids[:1] == [expected], expected in ids[:3]
                top1 += hit1
                top3 += hit3
                verdict = "top1" if hit1 else "top3" if hit3 else ("wrong" if ids else "nothing")
                if not hit1:
                    failures[f"{row['kind']}: {verdict} ({stage})"] += 1
            else:
                negatives += 1
                false_matches += bool(ids)
                verdict = "FALSE MATCH" if ids else "ok (no match)"
            if args.details:
                scores = ",".join(f"{s:.2f}" for s in result.scores[:3])
                print(f"{row['file']:<34} want={row['product_id'] or '-':>3} got={ids[:3]!s:<14} {verdict:<13} {stage:<22} "
                      f"{latencies[-1] * 1000:6.0f} ms  {scores}")
    engine = getattr(settings, "image_search_engine", "basic (before v2)")
    print(f"\nengine={engine}  images={len(rows)} (products {positives}, not on marketplace {negatives})")
    print(f"top-1 accuracy   {top1 / positives:6.1%}  ({top1}/{positives})")
    print(f"top-3 accuracy   {top3 / positives:6.1%}  ({top3}/{positives})")
    print(f"false matches    {false_matches / max(negatives, 1):6.1%}  ({false_matches}/{negatives})")
    print(f"median latency   {statistics.median(latencies) * 1000:6.0f} ms  (p90 {sorted(latencies)[int(0.9 * len(latencies))] * 1000:.0f} ms)")
    print("answered by      " + ", ".join(f"{k} {v}" for k, v in stages.most_common()))
    if failures:
        print("misses           " + "; ".join(f"{k} x{v}" for k, v in failures.most_common()))


if __name__ == "__main__":
    sys.exit(main())
