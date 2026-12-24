"""Measure the image search (POST /search/by-image) (FR-018, open issue #13).

Calls the search service directly on the database in DATABASE_URL (the demo data must be loaded, with image
vectors: python -m app.cli rebuild-image-vectors). Two things are measured apart:

* exact product ("Đúng sản phẩm này", items): top-1 / top-3, false matches. Only expected when the pack (barcode or
  text) is visible: label shots.
* similar products ("Sản phẩm tương tự", similar).

Query sets:

* synthetic (default): tests/fixtures/image_search_eval, webcam-like copies of the catalogue's own images
  ("synthetic, same-source": the indexed image is in the query, so it over-states accuracy).
* --holdout: leakage-free exact search. For every buyable product with 2+ approved photos, each photo in turn is held
  out: its vector is removed (inside a transaction that is rolled back) and that photo is the query, as it is and as
  a webcam-like shot. False matches: the product's FRONT label while the whole product is removed from the catalogue.
* --external: similar products on photos from outside the catalogue (Pexels, tests/fixtures/image_search_external,
  downloaded by scripts/fetch_image_search_external.py). hit@3 by product TYPE (at least one of the first 3 similar
  products has a relevant type), precision@3, and the share of unrelated photos (car, dog...) that return nothing.
  The floor is chosen on the "tune" half and reported on the "test" half, for each step (image only, + text
  prototypes, type-first, ...).

    .venv\\Scripts\\python scripts\\eval_image_search.py                # engine from .env (IMAGE_SEARCH_ENGINE)
    .venv\\Scripts\\python scripts\\eval_image_search.py --engine basic  # exact search only
    .venv\\Scripts\\python scripts\\eval_image_search.py --holdout      # leakage-free exact search
    .venv\\Scripts\\python scripts\\eval_image_search.py --external     # similar products, steps table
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
EXTERNAL_LIST = ROOT / "tests" / "fixtures" / "image_search_external" / "photos.csv"
EXTERNAL_DIR = ROOT / "var" / "eval" / "image_search_external"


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
    similar_top3: int = 0  # expected product among the first 3 similar products (exact match not counted)
    anything: int = 0  # negatives with any exact or similar result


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
        similar = [s.item.product_id for s in result.similar]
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
            stats.similar_top3 += q.expected in similar[:3]
            verdict = "top1" if hit1 else "top3" if hit3 else ("wrong" if ids else "nothing")
            if not hit1:
                stats.failures[f"{q.kind}: {verdict} ({stage})"] += 1
        else:
            stats.negatives += 1
            stats.false_matches += bool(ids)
            stats.anything += bool(ids or similar)
            kind[0] += bool(ids)
            verdict = "FALSE MATCH" if ids else "ok (no match)"
        if details:
            sims = ",".join(f"{s.item.product_id}:{s.similarity:.2f}" for s in result.similar[:3])
            print(f"{q.name:<34} want={q.expected or '-'!s:>3} got={ids[:3]!s:<14} {verdict:<13} {stage:<22} "
                  f"{stats.latencies[-1] * 1000:6.0f} ms  similar {sims}")
    return stats


def pct(a: int, b: int) -> str:
    return f"{a / max(b, 1):6.1%}  ({a}/{b})"


def report(stats: Stats, engine: str, label: str) -> None:
    lat = sorted(stats.latencies)
    print(f"\nset={label}  engine={engine}  queries={len(lat)} (products {stats.positives}, must not match {stats.negatives})")
    print(f"exact top-1      {pct(stats.top1, stats.positives)}")
    print(f"exact top-3      {pct(stats.top3, stats.positives)}")
    print(f"exact false      {pct(stats.false_matches, stats.negatives)}")
    print(f"similar top-3    {pct(stats.similar_top3, stats.positives)}  (the product itself among the first 3 similar)")
    print(f"negatives with any result (exact or similar) {pct(stats.anything, stats.negatives)}")
    print(f"median latency   {statistics.median(lat) * 1000:6.0f} ms  (p90 {lat[int(0.9 * len(lat))] * 1000:.0f} ms)")
    print("answered by      " + ", ".join(f"{k} {v}" for k, v in stats.stages.most_common()))
    print("by kind          " + "; ".join(
        f"{k}: {'false' if k.startswith(('absent', 'negative')) else 'top-1'} {v[0]}/{v[2]}"
        + ("" if k.startswith(("absent", "negative")) else f", top-3 {v[1]}/{v[2]}")
        for k, v in sorted(stats.by_kind.items())))
    if stats.failures:
        print("misses           " + "; ".join(f"{k} x{v}" for k, v in stats.failures.most_common()))


# --- external photos: similar products by type -----------------------------------------------------------------------

def external_rows() -> list[dict]:
    rows = list(csv.DictReader(EXTERNAL_LIST.open(encoding="utf-8")))
    missing = [r["file"] for r in rows if not (EXTERNAL_DIR / r["file"]).is_file()]
    if missing:
        sys.exit(f"{len(missing)} photos missing in {EXTERNAL_DIR}: run scripts/fetch_image_search_external.py")
    return rows


def external_scores(session, rows: list[dict]) -> dict[str, list[list[tuple[int, float]]]]:
    """For every step, per photo: (product_id, score) of every buyable product, best first, before any floor."""
    import numpy as np
    from PIL import Image

    from app.integrations import image_embedding
    from app.modules.imagesearch import similar
    from app.modules.imagesearch.product_types import type_of
    from app.modules.products import catalog

    embedder = image_embedding.get_embedder()
    vectors = similar.type_vectors()
    if embedder is None or vectors is None:
        sys.exit("needs IMAGE_SEARCH_ENGINE=clip and python -m app.cli download-image-model")
    items = catalog.search(session, q=None, barcode=None, category_id=None, diet=None, avoid=[], sort="relevance",
                           page=1, page_size=100_000).items
    types = {i.product_id: type_of(i.product_name) for i in items}
    mean = {k: (v.mean(0) / np.linalg.norm(v.mean(0))) for k, v in vectors.items()}
    scale, wi, wt = similar.TEXT_SCALE, similar.IMAGE_WEIGHT, similar.TEXT_WEIGHT
    steps: dict[str, list[list[tuple[int, float]]]] = {}

    def add(step: str, scores: dict[int, float]) -> None:
        steps.setdefault(step, []).append(sorted(scores.items(), key=lambda kv: (-kv[1], kv[0])))

    for r in rows:
        q = embedder.embed(Image.open(EXTERNAL_DIR / r["file"]).convert("RGB"))
        photo = similar.photo_similarity(session, q, list(types))
        add("0. image only (product photos)", photo)
        text_mean = {pid: scale * float(mean[t] @ q) for pid, t in types.items() if t in mean}
        add("a1. + text, mean of descriptions", {pid: wi * photo[pid] + wt * text_mean[pid]
                                                 for pid in photo if pid in text_mean})
        final = similar.score_products(session, q, items)
        add("a2. + text, best description, text alone without photo (kept)", final)
        type_score = {k: float((v @ q).max()) for k, v in vectors.items()}
        ranked_types = sorted(type_score, key=lambda k: -type_score[k])
        for k in (1, 2):
            add(f"b. type-first, top-{k} type(s) on a2", {pid: s for pid, s in final.items() if types[pid] in ranked_types[:k]})
    return steps


def external_metrics(rows: list[dict], ranked: list[list[tuple[int, float]]], types: dict[int, str | None],
                     split: str, floor: float) -> tuple[float, float, float, int, int]:
    """hit@3 by type, precision@3, share of unrelated photos with nothing, food photos, unrelated photos."""
    hit = prec = n = empty = neg = 0
    for r, scores in zip(rows, ranked, strict=True):
        if r["split"] != split:
            continue
        top = [pid for pid, s in scores if s >= floor][:3]
        if not r["relevant_types"]:
            neg += 1
            empty += not top
            continue
        relevant = set(r["relevant_types"].split("|"))
        good = [types.get(pid) in relevant for pid in top]
        n += 1
        hit += any(good)
        prec += sum(good) / 3
    return hit / max(n, 1), prec / max(n, 1), empty / max(neg, 1), n, neg


def tune_floor(rows, ranked, types) -> float:
    """Highest (hit@3 + unrelated-empty) on the tune half, then precision@3, then the higher floor."""
    candidates = sorted({round(s, 3) for scores in ranked for _, s in scores[:3]} | {0.0})

    def key(f: float):
        h, p, e, _, _ = external_metrics(rows, ranked, types, "tune", f)
        return (round(h + e, 6), round(p, 6), f)
    return max(candidates, key=key)


def report_external(session, details: bool) -> None:
    from app.modules.imagesearch import similar
    from app.modules.imagesearch.product_types import type_of
    from app.modules.products import catalog

    rows = external_rows()
    steps = external_scores(session, rows)
    items = catalog.search(session, q=None, barcode=None, category_id=None, diet=None, avoid=[], sort="relevance",
                           page=1, page_size=100_000).items
    types = {i.product_id: type_of(i.product_name) for i in items}
    names = {i.product_id: i.product_name for i in items}
    print(f"external photos: {sum(r['split'] == 'tune' for r in rows)} tune, {sum(r['split'] == 'test' for r in rows)} test "
          f"(of them unrelated: {sum(not r['relevant_types'] for r in rows)})")
    print(f"{'step':<66} floor   TEST hit@3 (type)   p@3     unrelated -> nothing   (tune hit@3, unrelated)")
    for step, ranked in steps.items():
        floor = tune_floor(rows, ranked, types)
        h, p, e, n, neg = external_metrics(rows, ranked, types, "test", floor)
        th, _, te, tn, tneg = external_metrics(rows, ranked, types, "tune", floor)
        print(f"{step:<66} {floor:.3f}  {h:6.1%} ({round(h * n)}/{n})      {p:5.1%}   {e:6.1%} ({round(e * neg)}/{neg})"
              f"          ({th:.0%}, {te:.0%})")
    final = steps["a2. + text, best description, text alone without photo (kept)"]
    print(f"\nin service: FLOOR={similar.FLOOR}; at that floor on TEST: hit@3 {external_metrics(rows, final, types, 'test', similar.FLOOR)[0]:.1%}, "
          f"unrelated -> nothing {external_metrics(rows, final, types, 'test', similar.FLOOR)[2]:.1%}")
    neg_best = [scores[0][1] for r, scores in zip(rows, final, strict=True) if not r["relevant_types"]]
    pos_best = [scores[0][1] for r, scores in zip(rows, final, strict=True) if r["relevant_types"]]
    print(f"margin: best unrelated photo {max(neg_best):.3f}, weakest food photo {min(pos_best):.3f}")
    if details:
        for r, scores in zip(rows, final, strict=True):
            top = [f"{names[pid][:22]} ({types[pid]}) {s:.2f}" for pid, s in scores[:3] if s >= similar.FLOOR]
            print(f"{r['split']:<4} {r['pexels_id']:>9} {r['relevant_types'] or 'UNRELATED ' + r['unrelated']:<34} -> {'; '.join(top) or 'nothing'}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--engine", choices=["clip", "basic"], help="override IMAGE_SEARCH_ENGINE")
    parser.add_argument("--holdout", action="store_true", help="leakage-free run on the database's own photos")
    parser.add_argument("--external", action="store_true", help="similar products on the external Pexels photos")
    parser.add_argument("--details", action="store_true", help="print one line per image")
    parser.add_argument("--dir", type=Path, default=EVAL_DIR)
    args = parser.parse_args()

    from app.core.config import get_settings
    from app.core.db import new_session
    from app.modules.imagesearch import similar

    settings = get_settings()
    if args.engine:
        settings.image_search_engine = args.engine
    label = "holdout (leakage-free)" if args.holdout else "synthetic, same-source"
    with new_session() as session:
        similar.warm_up()  # load the model once, outside the timing
        if args.external:
            report_external(session, args.details)
            return
        queries = holdout_queries(session) if args.holdout else synthetic_queries(args.dir)
        report(run(session, queries, args.details), settings.image_search_engine, label)
        session.rollback()


if __name__ == "__main__":
    sys.exit(main())
