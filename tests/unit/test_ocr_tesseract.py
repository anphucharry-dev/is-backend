"""The real OCR engine on the demo label of p41 (docs/demo-data/labels). Skipped when Tesseract
with Vietnamese data is not installed (README "OCR (Tesseract)")."""

import subprocess
from pathlib import Path

import pytest

from app.core.config import get_settings
from app.integrations.ocr import TesseractEngine, find_tesseract
from app.modules.products import label
from app.modules.products.field_checks import Avoid, Photo, label_check

LABELS = Path(__file__).resolve().parents[2] / "docs" / "demo-data" / "labels"
COMMAND = find_tesseract(None)
TESSDATA = get_settings().tessdata_dir


def _has_vie(command: str | None) -> bool:
    if command is None:
        return False
    try:
        out = subprocess.run([command, "--list-langs", *(["--tessdata-dir", TESSDATA] if TESSDATA else [])], capture_output=True, timeout=30, check=False)
    except OSError:
        return False
    return "vie" in out.stdout.decode(errors="replace").split()


pytestmark = pytest.mark.skipif(not _has_vie(COMMAND), reason="Tesseract with Vietnamese data (vie) is not installed")


def test_p41_label_shows_milk_and_conflicts_with_a_vegan_declaration():
    engine = TesseractEngine(COMMAND, tessdata_dir=TESSDATA)
    texts = []
    for face, name in (("FRONT", "p41_front.png"), ("INGREDIENTS", "p41_ingredients.png")):
        result = engine.read((LABELS / name).read_bytes(), ".png")
        assert result is not None and result.words
        text, _ = label.read_fields(face, result)
        texts.append(text)
    check = label_check([Photo("OTHER", t, []) for t in texts], "VEGAN", [Avoid(2, "Sữa", True, True, "ABSENT"), Avoid(1, "Trứng", True, True, "ABSENT")])
    assert [c.item_name for c in check.avoid_conflicts] == ["Sữa"]


def test_p04_label_has_no_conflict():
    engine = TesseractEngine(COMMAND)
    texts = [label.read_fields(face, engine.read((LABELS / f"p04_{face.lower()}.png").read_bytes(), ".png"))[0]
             for face in ("FRONT", "INGREDIENTS")]
    items = [Avoid(i, name, True, True, "ABSENT") for i, name in enumerate(("Trứng", "Sữa", "Mật ong"), 1)]
    check = label_check([Photo("OTHER", t, []) for t in texts], "VEGAN", items)
    assert check.avoid_conflicts == []
