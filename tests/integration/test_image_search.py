"""FR-018 image search at the basic level (IMAGE_SEARCH_ENGINE=basic or no model: barcode + OCR; the visual step is in
test_image_search_visual.py).
POST /search/by-image: a barcode in the photo is an exact match (BARCODE); otherwise the OCR text of the photo is matched
against what a buyer can buy (TEXT). The purchasability and the diet / avoid filters are those of the text search."""

import io
import subprocess
from pathlib import Path

import pytest
import zxingcpp
from PIL import Image, ImageDraw
from sqlalchemy import update

from app.core.config import get_settings
from app.integrations import ocr
from app.models import Seller
from app.modules.imagesearch.service import NOT_FOUND_MESSAGE
from tests.order_factories import on_sale
from tests.product_factories import active_seller, mandatory_statuses, product_reference

LABELS = Path(__file__).resolve().parents[2] / "docs" / "demo-data" / "labels"
FRONT_01 = (LABELS / "p01_front.png").read_bytes()  # demo label "Nước tương đậu nành lên men tự nhiên"
NAME = "Nước tương đậu nành lên men tự nhiên"
LABEL_TEXT = "AN LẠC\nNước tương đậu nành\nlên men tự nhiên\n500 ml\nTHUẦN CHAY\nDỮ LIỆU MÔ PHỎNG - KHÔNG PHẢI SẢN PHẨM THẬT"


def barcode_png(digits12: str) -> tuple[bytes, str]:
    """A scannable EAN-13 photo (the demo label images carry no machine-readable code) and the 13 digits it encodes."""
    code = zxingcpp.write_barcode(zxingcpp.BarcodeFormat.EAN13, digits12)
    buf = io.BytesIO()
    Image.fromarray(code.to_image() if hasattr(code, "to_image") else code).save(buf, "PNG")
    return buf.getvalue(), zxingcpp.read_barcodes(Image.open(io.BytesIO(buf.getvalue())))[0].text


def by_image(client, data: bytes, content_type: str = "image/png", **params):
    return client.post("/search/by-image", params=params, files={"photo": ("anh.png", data, content_type)})


def shop(client, session, ocr, **content):
    ref = product_reference(session)
    seller_id, h = active_seller(client, session, ref)
    pid = on_sale(client, h, ref, ocr, product_name=NAME, **content)
    return ref, seller_id, pid


def test_a_barcode_in_the_photo_is_an_exact_match(client, session, fake_ocr):
    photo, code = barcode_png("200000000123")
    ref, _, pid = shop(client, session, fake_ocr, barcode=code)
    on_sale(client, active_seller(client, session, ref, email="b@example.com", shop_name="Bếp Xanh", tax_code="0312345679")[1], ref, fake_ocr,
            product_name="Tương ớt", barcode="2000000009999")
    r = by_image(client, photo)
    assert r.status_code == 200, r.text
    body = r.json()
    assert (body["matched_by"], body["message"], body["total"]) == ("BARCODE", None, 1)
    assert [i["product_id"] for i in body["items"]] == [pid]
    assert fake_ocr.calls == 4  # the four label photos of the products; the search photo was never sent to OCR


def test_without_a_barcode_the_label_text_is_matched_to_a_product(client, session, fake_ocr):
    ref, _, pid = shop(client, session, fake_ocr)
    on_sale(client, active_seller(client, session, ref, email="b@example.com", shop_name="Bếp Xanh", tax_code="0312345679")[1], ref, fake_ocr,
            product_name="Tương ớt")
    fake_ocr.texts[FRONT_01] = LABEL_TEXT
    body = by_image(client, FRONT_01).json()
    assert (body["matched_by"], body["message"]) == ("TEXT", None)
    assert [i["product_id"] for i in body["items"]] == [pid]  # the other shop's "Tương ớt" is not a match


def test_ocr_mistakes_and_missing_accents_still_match_but_noise_alone_does_not(client, session, fake_ocr):
    _, _, pid = shop(client, session, fake_ocr)
    fake_ocr.texts[FRONT_01] = "AN LAC\nNuoc tuong dau nanh\nlen men tu nhien\n500 m1"
    assert [i["product_id"] for i in by_image(client, FRONT_01).json()["items"]] == [pid]
    other = FRONT_01 + b"\x00"  # a different photo (PNG ignores trailing bytes)
    fake_ocr.texts[other] = "DỮ LIỆU MÔ PHỎNG - KHÔNG PHẢI SẢN PHẨM THẬT\n500 ml\nTHUẦN CHAY"
    assert by_image(client, other).json()["items"] == []


def test_nothing_found_is_an_empty_list_with_the_message(client, session, fake_ocr):
    # The buyer reads this message, so it must be real Vietnamese text, not an empty or placeholder string.
    assert isinstance(NOT_FOUND_MESSAGE, str) and NOT_FOUND_MESSAGE.strip() and "Không" in NOT_FOUND_MESSAGE
    shop(client, session, fake_ocr)
    body = by_image(client, FRONT_01).json()  # the fake OCR reads nothing from this photo
    assert body == {"matched_by": None, "message": NOT_FOUND_MESSAGE, "items": [], "total": 0, "similar": [],
                    "detected_text": None, "detected_keywords": [], "engine_used": "fake"}
    photo, _ = barcode_png("200000000987")  # a code no product has, and no readable text
    assert by_image(client, photo).json()["message"] == NOT_FOUND_MESSAGE


def test_the_barcode_match_obeys_purchasability_and_the_diet_and_avoid_filters(client, session, fake_ocr):
    photo, code = barcode_png("200000000456")
    ref = product_reference(session)
    seller_id, h = active_seller(client, session, ref)
    pid = on_sale(client, h, ref, fake_ocr, product_name=NAME, barcode=code,
                  avoid_statuses=mandatory_statuses(ref, "ABSENT", milk="MAY_CONTAIN"))
    assert [i["product_id"] for i in by_image(client, photo).json()["items"]] == [pid]
    assert [i["product_id"] for i in by_image(client, photo, diet="VEGAN").json()["items"]] == [pid]  # may-contain milk still passes Vegan
    assert by_image(client, photo, avoid=ref["ai_milk"]).json()["items"] == []  # only ABSENT passes an avoid filter
    assert [i["product_id"] for i in by_image(client, photo, avoid=ref["ai_egg"]).json()["items"]] == [pid]
    assert by_image(client, photo, avoid=999999).status_code == 422  # unknown avoid item, as in the text search
    session.execute(update(Seller).where(Seller.seller_id == seller_id).values(selling_status="TEMP_SUSPENDED"))
    session.commit()
    assert by_image(client, photo).json()["items"] == []  # a shop that cannot sell is not found by photo either


def test_the_text_match_obeys_the_same_filters(client, session, fake_ocr):
    ref = product_reference(session)
    _, h = active_seller(client, session, ref)
    pid = on_sale(client, h, ref, fake_ocr, product_name=NAME, diet_type="VEGETARIAN")
    fake_ocr.texts[FRONT_01] = LABEL_TEXT
    assert [i["product_id"] for i in by_image(client, FRONT_01).json()["items"]] == [pid]
    assert [i["product_id"] for i in by_image(client, FRONT_01, diet="NON_VEGAN").json()["items"]] == [pid]
    assert by_image(client, FRONT_01, diet="VEGAN").json()["items"] == []


def test_only_real_images_are_accepted(client, session):
    for ctype, data, code in (("text/plain", b"hello", "BAD_FILE_TYPE"), ("application/pdf", b"%PDF-1.4 x", "BAD_FILE_TYPE"),
                              ("image/png", b"", "BAD_FILE_SIZE"), ("image/png", b"not really a picture", "BAD_IMAGE")):
        r = by_image(client, data, ctype)
        assert (r.status_code, r.json()["error"]["code"]) == (422, code)
    assert client.post("/search/by-image").json()["error"]["code"] == "VALIDATION_ERROR"


# --- the real demo label photos: real barcode decoder, real Tesseract (no fake on the search side) -------------------------

def real_label(key: str = "p01") -> bytes:
    return (LABELS / f"{key}_front.png").read_bytes()


def test_a_demo_label_photo_is_found_by_its_real_barcode(client, session, fake_ocr):
    ref = product_reference(session)
    _, h = active_seller(client, session, ref)
    pid = on_sale(client, h, ref, fake_ocr, product_name=NAME, barcode="2000000000015")  # p01 in docs/demo-data/demo_catalog.json
    on_sale(client, active_seller(client, session, ref, email="b@example.com", shop_name="Bếp Xanh", tax_code="0312345679")[1], ref,
            fake_ocr, product_name="Tương ớt", barcode="2000000000022")
    ocr.set_engine(None)  # the photo is never read by OCR: the printed code answers
    body = by_image(client, real_label("p01")).json()
    assert (body["matched_by"], [i["product_id"] for i in body["items"]]) == ("BARCODE", [pid])


def _tesseract():
    command = ocr.find_tesseract(get_settings().tesseract_cmd)
    if command is None:
        return None
    langs = subprocess.run([command, "--list-langs", *(["--tessdata-dir", get_settings().tessdata_dir] if get_settings().tessdata_dir else [])],
                           capture_output=True, check=False).stdout.decode(errors="replace").split()
    return ocr.TesseractEngine(command, tessdata_dir=get_settings().tessdata_dir) if "vie" in langs else None


def test_a_demo_label_photo_without_a_readable_code_is_found_by_real_ocr_text(client, session, fake_ocr):
    engine = _tesseract()
    if engine is None:
        pytest.skip("Tesseract with Vietnamese data (vie) is not installed")
    ref = product_reference(session)
    _, h = active_seller(client, session, ref)
    pid = on_sale(client, h, ref, fake_ocr, product_name=NAME, barcode="2000000000015")
    on_sale(client, active_seller(client, session, ref, email="b@example.com", shop_name="Bếp Xanh", tax_code="0312345679")[1], ref,
            fake_ocr, product_name="Tương ớt", barcode="2000000000022")
    label = Image.open(io.BytesIO(real_label("p01"))).convert("RGB")
    ImageDraw.Draw(label).rectangle((60, 430, 640, 625), fill=label.getpixel((5, 500)))  # a tilted shot where the code is not readable
    out = io.BytesIO()
    label.save(out, "PNG")
    ocr.set_engine(engine)
    body = by_image(client, out.getvalue()).json()
    assert (body["matched_by"], [i["product_id"] for i in body["items"]]) == ("TEXT", [pid])

