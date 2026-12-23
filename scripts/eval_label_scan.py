"""Per-field accuracy of the label scan (app/modules/sellers/label_scan.py) on docs/demo-data/ocr-labels.

    .venv\\Scripts\\python -m scripts.eval_label_scan             both halves
    .venv\\Scripts\\python -m scripts.eval_label_scan --tune      only the 5 tuning products, every mistake printed

clean = the front and ingredients photos together, and the combined label; degraded = the tilted, blurred and dim photos.
A field is right when it equals expected.json, ignoring capitals and spacing (accents and punctuation count). A fact the
label does not print is right when nothing is suggested. Rules are tuned on the "tune" products only; the "test"
products, three of them in designs the tuning never sees, give the reported numbers."""

import argparse
import json
import os
import re
import sys
import unicodedata
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

DIR = Path(__file__).resolve().parents[1] / "docs" / "demo-data" / "ocr-labels"
SHOTS = {"clean": [("front", "ingredients"), ("combined",)],
         "tilted": [("combined_tilted",)], "blurred": [("combined_blurred",)], "dim": [("combined_dim",)]}


def same(a: str | None, b: str | None) -> bool:
    def flat(v: str | None) -> str:
        return re.sub(r"\s+", " ", unicodedata.normalize("NFC", v or "")).strip(" .").casefold()
    return flat(a) == flat(b)


def _scan(key: str, names: tuple[str, ...], items):
    from app.modules.sellers.label_scan import scan_label
    from app.shared.storage import IncomingFile

    files = []
    for name in names:
        path = next(p for p in (DIR / f"{key}_{name}.png", DIR / f"{key}_{name}.jpg") if p.is_file())
        files.append(IncomingFile(path.read_bytes(), "image/png" if path.suffix == ".png" else "image/jpeg", path.name))
    return scan_label(files, items)


def evaluate(splits: set[str], verbose: bool = False) -> dict:
    """(split, condition) -> field -> [right, wrong value suggested, left empty, total]."""
    from app.modules.sellers.label_scan import FIELDS

    answers = json.loads((DIR / "expected.json").read_text(encoding="utf-8"))
    jobs = [(key, a, cond, names) for key, a in answers.items() if a["split"] in splits for cond, shots in SHOTS.items() for names in shots]
    items = list(enumerate(next(iter(answers.values()))["fields"]["avoid_status"], 1))
    os.environ.setdefault("OMP_THREAD_LIMIT", "1")  # one Tesseract per photo, several photos at once
    with ThreadPoolExecutor(max_workers=max(2, (os.cpu_count() or 4) // 2)) as pool:
        results = list(pool.map(lambda j: _scan(j[0], j[3], items), jobs))
    table: dict = defaultdict(lambda: defaultdict(lambda: [0, 0, 0, 0]))
    for (key, a, cond, names), got in zip(jobs, results, strict=True):
        want = a["fields"]
        pairs = [(f, want[f], got["fields"].get(f, {}).get("value")) for f in FIELDS]
        pairs += [("avoid_status", want["avoid_status"][x["item_name"]], x["status"]) for x in got["avoid_items"]]
        for name, expected, value in pairs:
            cell = table[a["split"], cond][name]
            ok = same(expected, value)
            cell[0] += ok
            cell[1] += (not ok) and bool(value) and value != "UNKNOWN"
            cell[2] += (not ok) and (not value or value == "UNKNOWN")
            cell[3] += 1
            if verbose and not ok:
                print(f"{key} {'+'.join(names):<20} {name:<20} want {expected!r}\n{'':<44}got  {value!r}")
    return table


def summary(table: dict, split: str, conditions: tuple[str, ...]) -> dict[str, list[int]]:
    rows: dict[str, list[int]] = {}
    for cond in conditions:
        for name, cell in table[split, cond].items():
            rows[name] = [x + y for x, y in zip(rows.get(name, [0] * 4), cell, strict=True)]
    return rows


def show(table: dict, split: str) -> None:
    columns = {"clean": ("clean",), "degraded": ("tilted", "blurred", "dim"), "tilted": ("tilted",), "blurred": ("blurred",), "dim": ("dim",)}
    data = {c: summary(table, split, conds) for c, conds in columns.items()}
    print(f"\n[{split}]  right / total (wrong value suggested)")
    print(f"{'field':<22}" + "".join(f"{c:>18}" for c in columns))
    for name in data["clean"]:
        print(f"{name:<22}" + "".join(f"{f'{v[0]}/{v[3]} ({v[1]})':>18}" for v in (data[c][name] for c in columns)))
    for title, keep in (("form fields", lambda n: n != "avoid_status"), ("with avoid items", lambda n: True)):
        cells = []
        for c in columns:
            right, wrong, total = (sum(v[i] for n, v in data[c].items() if keep(n)) for i in (0, 1, 3))
            cells.append(f"{f'{100 * right / total:.1f}% ({wrong})':>18}")
        print(f"{title:<22}" + "".join(cells))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--tune", action="store_true")
    args = parser.parse_args()
    splits = ["tune"] if args.tune else ["tune", "test"]
    table = evaluate(set(splits), verbose=args.tune)
    for split in splits:
        show(table, split)
    return 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
