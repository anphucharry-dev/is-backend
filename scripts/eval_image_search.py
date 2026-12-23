"""Measure the image search (POST /search/by-image) (FR-018, open issue #13).

Calls the search service directly on the database in DATABASE_URL (the demo data must be loaded, with image
vectors: python -m app.cli rebuild-image-vectors) and prints top-1 / top-3 accuracy, the false-match rate,
median latency and which stage answered (barcode, OCR text, visual similarity, nothing).

Two query sets:

* synthetic (default): tests/fixtures/image_search_eval, webcam-like copies of the catalogue's own images
  ("synthetic, same-source": the indexed image is in the query, so it over-states accuracy).
* --holdout: leakage-free. For every buyable product with 2+ approved photos, each photo in turn is held out:
  its vector is removed (inside a transaction that is rolled back) and that photo is the query, as it is and as a
  webcam-like shot. False matches: the product's FRONT label while the whole product is removed from the
  catalogue; any answer is wrong.

    .venv\\Scripts\\python scripts\\eval_image_search.py                # engine from .env (IMAGE_SEARCH_ENGINE)
    .venv\\Scripts\\python scripts\\eval_image_search.py --engine basic  # barcode + OCR only
    .venv\\Scripts\\python scripts\\eval_image_search.py --holdout      # leakage-free run
    .venv\\Scripts\\python scripts\\eval_image_search.py --sweep        # VISUAL_ACCEPT / VISUAL_FLOOR at +-0.05
    .venv\\Scripts\\python scripts\\eval_image_search.py --details      # one line per image

Read-only: the photos are not stored and nothing is written to the database.
"""

import argparse
import csv
import functools
import importlib.util
import io
import random
import statistics
import sys
import time
from collections import Counter
from collections.abc import Callable, Iterator
from contextlib import contextmanager, nullcontext
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EVAL_DIR = ROOT / "tests" / "fixtures" / "image_search_eval"
SWEEP = [(0.62, 0.50), (0.57, 0.50), (0.67, 0.50), (0.62, 0.45), (0.62, 0.55)]  # (VISUAL_ACCEPT, VISUAL_FLOOR)


@dataclass
class Query:
    name: str
    content: bytes
    content_type: str
    expected: int | None  # None: must not match
    kind: str
    setup: Callable[[], object] = nullcontext  # context manager around the search (hold-out / removal)


@dataclass
class Stats:
    top1: int = 0
    top3: int = 0
    positives: int = 0
    false_matches: int = 0
    negatives: int = 0
    latencies: list[float] = field(default_factory=list)
    stages: Counter[str] = field(default_factory=Counter)
    failures: Counter[str] = field(default_factory=Counter)
    by_kind: dict[str, list[int]] = field(default_factory=dict)  # kind -> [top1, top3, n]


def synthetic_queries(folder: Path) -> list[Query]:
    rows = list(csv.DictReader((folder / "expected.csv").open(encoding="utf-8")))
    return [Query(r["file"], (folder / r["file"]).read_bytes(), "image/jpeg",
                  int(r["product_id"]) if r["product_id"] else None, r["kind"]) for r in rows]


@functools.cache
def _generator():
    spec = importlib.util.spec_from_file_location("make_eval", ROOT / "scripts" / "make_image_search_eval.py")
    assert spec and spec.loader
    gen = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(gen)
    return gen


def _webcam_shot(path: Path, rng: random.Random) -> bytes:
    """The same webcam-like degradation as the synthetic set, applied to a photo that is NOT in the index."""
    from PIL import Image
    gen = _generator()
    shot = gen.webcam(gen.place(Image.open(path), rng, rng.uniform(0.75, 0.95)), rng)
    out = io.BytesIO()
    shot.convert("RGB").resize(gen.FRAME, Image.Resampling.BILINEAR).save(out, "JPEG", quality=40)
    return out.getvalue()


def holdout_queries(session) -> list[Query]:
    from sqlalchemy import select

    from app.models import ProductVersion, VersionImage
    from app.models.enums import ReviewStatus
    from app.modules.imagesearch import service
    from app.modules.products import catalog
    from app.shared import storage

    items = catalog.search(session, q=None, barcode=None, category_id=None, diet=None, avoid=[], sort="relevance",
                           page=1, page_size=100_000).items
    images: dict[int, list[VersionImage]] = {}
    for pid, image in session.execute(
            select(ProductVersion.product_id, VersionImage)
            .join(VersionImage, VersionImage.version_id == ProductVersion.version_id)
            .where(ProductVersion.review_status == ReviewStatus.APPROVED.value,
                   ProductVersion.product_id.in_([i.product_id for i in items]),
                   VersionImage.image_vector.is_not(None))
            .order_by(VersionImage.image_id)).all():
        images.setdefault(pid, []).append(image)

    @contextmanager
    def held_out(image: VersionImage) -> Iterator[None]:
        nested = session.begin_nested()
        image.image_vector = None
        session.flush()
        try:
            yield
        finally:
            nested.rollback()  # the vector is back

    class _Without:
        """catalog with one product removed (the 'not on the marketplace' case)."""
        def __init__(self, pid: int) -> None:
            self.pid = pid

        def __getattr__(self, name: str):
            return getattr(catalog, name)

        def search(self, *args, **kwargs):
            page = catalog.search(*args, **kwargs)
            kept = [i for i in page.items if i.product_id != self.pid]
            return page.model_copy(update={"items": kept, "total": page.total - (len(page.items) - len(kept))})

    @contextmanager
    def removed(pid: int) -> Iterator[None]:
        service.catalog = _Without(pid)
        try:
            yield
        finally:
            service.catalog = catalog

    rng = random.Random(20261224)
    queries: list[Query] = []
    for pid, photos in sorted(images.items()):
        if len(photos) < 2:
            continue
        for image in photos:
            path, media_type = storage.resolve(image.file_url)
            face = image.face.lower()
            setup = (lambda image=image: held_out(image))
            queries.append(Query(f"p{pid}_{face}_clean", path.read_bytes(), media_type, pid, f"{face} clean", setup))
            queries.append(Query(f"p{pid}_{face}_cam", _webcam_shot(path, rng), "image/jpeg", pid, f"{face} webcam", setup))
        front = next((i for i in photos if i.face == "FRONT"), photos[0])
        path, media_type = storage.resolve(front.file_url)
        gone = (lambda pid=pid: removed(pid))
        queries.append(Query(f"p{pid}_absent_clean", path.read_bytes(), media_type, None, "absent clean", gone))
        queries.append(Query(f"p{pid}_absent_cam", _webcam_shot(path, rng), "image/jpeg", None, "absent webcam", gone))
    return queries


def run(session, queries: list[Query], details: bool) -> Stats:
    from app.modules.imagesearch import service
    from app.shared.storage import IncomingFile

    stats = Stats()
    for q in queries:
        with q.setup():
            start = time.perf_counter()
            result = service.search(session, IncomingFile(content=q.content, content_type=q.content_type, filename=q.name),
                                    diet=None, avoid=[])
            stats.latencies.append(time.perf_counter() - start)
        ids = [item.product_id for item in result.items]
        stage = f"{result.matched_by or 'NONE'}/{result.engine_used or '-'}"
        stats.stages[stage] += 1
        kind = stats.by_kind.setdefault(q.kind, [0, 0, 0])
        kind[2] += 1
        if q.expected is not None:
            stats.positives += 1
            hit1, hit3 = ids[:1] == [q.expected], q.expected in ids[:3]
            stats.top1 += hit1
            stats.top3 += hit3
            kind[0] += hit1
            kind[1] += hit3
            verdict = "top1" if hit1 else "top3" if hit3 else ("wrong" if ids else "nothing")
            if not hit1:
                stats.failures[f"{q.kind}: {verdict} ({stage})"] += 1
        else:
            stats.negatives += 1
            stats.false_matches += bool(ids)
            kind[0] += bool(ids)
            verdict = "FALSE MATCH" if ids else "ok (no match)"
        if details:
            scores = ",".join(f"{s:.2f}" for s in result.scores[:3])
            print(f"{q.name:<34} want={q.expected or '-'!s:>3} got={ids[:3]!s:<14} {verdict:<13} {stage:<22} "
                  f"{stats.latencies[-1] * 1000:6.0f} ms  {scores}")
    return stats


def pct(a: int, b: int) -> str:
    return f"{a / max(b, 1):6.1%}  ({a}/{b})"


def report(stats: Stats, engine: str, label: str) -> None:
    lat = sorted(stats.latencies)
    print(f"\nset={label}  engine={engine}  queries={len(lat)} (products {stats.positives}, must not match {stats.negatives})")
    print(f"top-1 accuracy   {pct(stats.top1, stats.positives)}")
    print(f"top-3 accuracy   {pct(stats.top3, stats.positives)}")
    print(f"false matches    {pct(stats.false_matches, stats.negatives)}")
    print(f"median latency   {statistics.median(lat) * 1000:6.0f} ms  (p90 {lat[int(0.9 * len(lat))] * 1000:.0f} ms)")
    print("answered by      " + ", ".join(f"{k} {v}" for k, v in stats.stages.most_common()))
    print("by kind          " + "; ".join(
        f"{k}: {'false' if k.startswith(('absent', 'negative')) else 'top-1'} {v[0]}/{v[2]}"
        + ("" if k.startswith(("absent", "negative")) else f", top-3 {v[1]}/{v[2]}")
        for k, v in sorted(stats.by_kind.items())))
    if stats.failures:
        print("misses           " + "; ".join(f"{k} x{v}" for k, v in stats.failures.most_common()))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--engine", choices=["clip", "basic"], help="override IMAGE_SEARCH_ENGINE")
    parser.add_argument("--holdout", action="store_true", help="leakage-free run on the database's own photos")
    parser.add_argument("--accept", type=float, help="override VISUAL_ACCEPT")
    parser.add_argument("--floor", type=float, help="override VISUAL_FLOOR")
    parser.add_argument("--sweep", action="store_true", help="VISUAL_ACCEPT / VISUAL_FLOOR at +-0.05, one row each")
    parser.add_argument("--details", action="store_true", help="print one line per image")
    parser.add_argument("--dir", type=Path, default=EVAL_DIR)
    args = parser.parse_args()

    from app.core.config import get_settings
    from app.core.db import new_session
    from app.modules.imagesearch import service

    settings = get_settings()
    if args.engine:
        settings.image_search_engine = args.engine
    if args.accept is not None:
        service.VISUAL_ACCEPT = args.accept
    if args.floor is not None:
        service.VISUAL_FLOOR = args.floor
    label = "holdout (leakage-free)" if args.holdout else "synthetic, same-source"
    with new_session() as session:
        service.warm_up(session)  # load the model once, outside the timing
        queries = holdout_queries(session) if args.holdout else synthetic_queries(args.dir)
        if not args.sweep:
            report(run(session, queries, args.details), settings.image_search_engine, label)
            return
        print(f"set={label}  engine={settings.image_search_engine}  queries={len(queries)}")
        print("accept  floor   top-1            top-3            false matches")
        for accept, floor in SWEEP:
            service.VISUAL_ACCEPT, service.VISUAL_FLOOR = accept, floor
            stats = run(session, queries, False)
            print(f"{accept:.2f}    {floor:.2f}    {pct(stats.top1, stats.positives)}  {pct(stats.top3, stats.positives)}  "
                  f"{pct(stats.false_matches, stats.negatives)}", flush=True)
        session.rollback()


if __name__ == "__main__":
    sys.exit(main())
