"""Label scan for the seller's product form (app/modules/sellers/label_scan.py)."""

import json

import pytest
from PIL import Image

from app.integrations.ocr import OcrResult, OcrWord
from app.modules.sellers import label_scan as scan
from app.modules.sellers.label_scan import Reading, Scan
from app.shared.storage import IncomingFile
from scripts import eval_label_scan as evaluation
from tests.product_factories import active_seller, product_reference
from tests.unit.test_ocr_tesseract import COMMAND, _has_vie

ITEMS = list(enumerate(["Trứng", "Sữa", "Mật ong", "Hành", "Tỏi", "Hẹ", "Kiệu", "Đậu phộng", "Đậu nành", "Gluten (lúa mì)"], 1))
LABELS = evaluation.DIR


def page(*lines: tuple[str, int] | str) -> OcrResult:
    """OCR words of text lines from top to bottom; a tuple gives the letter height (30 by default)."""
    words, y = [], 20
    for i, line in enumerate(lines):
        text, size = (line, 30) if isinstance(line, str) else line
        x = 40
        for token in text.split():
            words.append(OcrWord(token, x, y, size // 2 * len(token), size, 92.0, (1, 1, i)))
            x += size // 2 * len(token) + size // 3
        y += round(size * 1.4)
    return OcrResult(words, "fake")


def read(*lines) -> dict[str, str]:
    return {k: r.value for k, r in scan._read_page(page(*lines))[0].items()}


def statuses(ingredients="", warnings="", free_from="") -> dict[str, str]:
    s = Scan(fields={k: Reading(v, 90) for k, v in (("ingredients_text", ingredients), ("warnings_text", warnings)) if v}, free_from=free_from)
    return {a["item_name"]: a["status"] for a in scan.avoid_suggestions(s, ITEMS)}


def test_values_run_over_several_lines_until_the_next_heading():
    got = read("Thành phần: Gạo lứt, đậu đỏ,", "mè đen, muối biển", "và đường.", "Bảo quản: Nơi khô ráo,", "thoáng mát.",
               "Nhà sản xuất: Cơ sở An Lạc", "(mô phỏng)", "Xuất xứ: Việt Nam", "HSD: 12/2027")
    assert got["ingredients_text"] == "Gạo lứt, đậu đỏ, mè đen, muối biển và đường"
    assert got["storage_instructions"] == "Nơi khô ráo, thoáng mát"
    assert got["manufacturer"] == "Cơ sở An Lạc (mô phỏng)" and got["origin"] == "Việt Nam"


def test_the_name_is_the_largest_text_and_the_brand_stands_above_it():
    got = read(("AN LẠC", 44), ("BÁNH GẠO LỨT", 72), ("RONG BIỂN", 70), ("THUẦN CHAY", 38), "Khối lượng tịnh: 200 g", "Thành phần: Gạo lứt",
               "Bảo quản: Nơi khô ráo")
    assert got["product_name"] == "BÁNH GẠO LỨT RONG BIỂN" and got["brand"] == "AN LẠC" and got["diet_type"] == "VEGAN"
    tidy = scan._tidy("product_name", Reading(got["product_name"], 90))
    assert tidy.value == "Bánh gạo lứt rong biển"
    assert scan._tidy("pack_size", Reading("Hộp 20 gói x 25g", 90)).value == "20 gói x 25 g"
    assert scan._tidy("manufacturer", Reading("CÔNG TY TNHH SEN VÀNG", 90)).value == "Công Ty TNHH Sen Vàng"


def test_a_page_of_plain_text_gives_no_name():
    assert "product_name" not in read("Thành phần: Gạo", "Bảo quản: Nơi khô ráo", "Xuất xứ: Việt Nam", "Dùng trong ngày")


def test_avoid_items_follow_the_words_of_the_label_and_silence_is_unknown():
    s = statuses("Bột mì, hành tím, sữa yến mạch, đậu nành", "Có thể chứa vết đậu phộng và trứng", "Không chứa tỏi, hẹ, kiệu.")
    assert s == {"Trứng": "MAY_CONTAIN", "Sữa": "UNKNOWN", "Mật ong": "UNKNOWN", "Hành": "PRESENT", "Tỏi": "ABSENT", "Hẹ": "ABSENT",
                 "Kiệu": "ABSENT", "Đậu phộng": "MAY_CONTAIN", "Đậu nành": "PRESENT", "Gluten (lúa mì)": "PRESENT"}
    assert set(statuses("Gạo, nước").values()) == {"UNKNOWN"}
    assert statuses("Gạo", "Chứa sữa")["Sữa"] == "UNKNOWN"            # only the ingredient list gives PRESENT
    assert statuses("Gạo, sữa bột", free_from="Không chứa sữa")["Sữa"] == "PRESENT"  # a contradiction is never ABSENT
    assert statuses("Gạo", free_from="KHÔNG NGŨ VỊ TÂN")["Hành"] == "ABSENT"
    assert statuses("Gạo", free_from="Không chất bảo quản")["Sữa"] == "UNKNOWN"


def test_uncertain_text_is_left_out_and_reported(monkeypatch):
    weak = OcrResult([OcrWord(w.text, w.left, w.top, w.width, w.height, 52.0, w.line) for w in page("Bảo quản: Nơi khô ráo", "Xuất xứ: Việt Nam").words], "fake")

    class Engine:
        name = "fake"

        def read(self, content, suffix):
            return weak
    monkeypatch.setattr(scan.ocr, "get_engine", lambda page_mode=None: Engine())
    got = scan.read_photo(Image.new("RGB", (400, 300), "white"))
    assert got.fields == {} and got.uncertain == {"storage_instructions", "origin"}


def test_two_photos_are_merged_field_by_field():
    front = Scan(fields={"product_name": Reading("Bún gạo", 90), "brand": Reading("Moc Lan", 70)}, uncertain={"origin"})
    back = Scan(fields={"brand": Reading("Mộc Lan", 88), "origin": Reading("Việt Nam", 95)}, free_from="Không chứa gluten.")
    both = scan.merge([front, back])
    assert {k: r.value for k, r in both.fields.items()} == {"product_name": "Bún gạo", "brand": "Mộc Lan", "origin": "Việt Nam"}
    assert both.uncertain == set() and both.free_from == "Không chứa gluten."


def test_accents_are_repaired_only_with_evidence():
    assert scan.repair_accents("dâu thực vật") == "dầu thực vật"
    assert scan.repair_accents("mô phỏng") == "mô phỏng" and scan.repair_accents("xanh lục bảo") == "xanh lục bảo"


def test_the_endpoint_needs_a_seller_and_images(client, session, fake_ocr):
    ref = product_reference(session)
    photo = (LABELS / "q01_front.png").read_bytes()
    files = [("files", ("a.png", photo, "image/png"))]
    assert client.post("/ocr/label-scan", files=files).status_code == 401
    _, h = active_seller(client, session, ref)
    body = client.post("/ocr/label-scan", headers=h, files=files).json()
    assert body["fields"] == {"barcode": {"value": "2000000900018", "confidence": 1.0}}  # the fake engine reads no words
    assert "product_name" in body["unread"] and {a["status"] for a in body["avoid_items"]} == {"UNKNOWN"}
    r = client.post("/ocr/label-scan", headers=h, files=[("files", ("a.pdf", b"%PDF-1.4", "application/pdf"))])
    assert r.status_code == 422 and r.json()["error"]["code"] == "BAD_FILE_TYPE"
    r = client.post("/ocr/label-scan", headers=h, files=files * 6)
    assert r.status_code == 422 and r.json()["error"]["code"] == "TOO_MANY_FILES"
    r = client.post("/ocr/label-scan", headers=h, files=[("files", ("a.png", b"not an image", "image/png"))])
    assert r.status_code == 422 and r.json()["error"]["code"] == "BAD_IMAGE"


@pytest.mark.skipif(not _has_vie(COMMAND), reason="Tesseract with Vietnamese data (vie) is not installed")
def test_a_real_label_photo_fills_the_form(monkeypatch):
    from app.integrations import ocr
    from app.modules.sellers import label_scan
    from tests.unit.test_ocr_tesseract import TESSDATA

    monkeypatch.setattr(ocr, "get_engine", lambda page_mode=None: ocr.TesseractEngine(COMMAND, tessdata_dir=TESSDATA, page_mode=page_mode))
    want = json.loads((LABELS / "expected.json").read_text(encoding="utf-8"))["q03"]["fields"]
    files = [IncomingFile((LABELS / f"q03_{f}.png").read_bytes(), "image/png", f) for f in ("front", "ingredients")]
    got = label_scan.scan_label(files, ITEMS)
    wrong = {k for k in scan.FIELDS if not evaluation.same(want[k], got["fields"].get(k, {}).get("value"))}
    assert len(wrong) <= 1, {k: got["fields"].get(k) for k in wrong}
    assert {a["item_name"]: a["status"] for a in got["avoid_items"]} == want["avoid_status"]
