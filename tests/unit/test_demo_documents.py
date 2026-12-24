"""Simulated papers (scripts/demo_documents.py), their manifest and test cases, and the dataset export."""

import csv
import io
import re
import zipfile
from datetime import date

import pytest
from PIL import Image

from app.core.config import get_settings
from scripts import demo_documents as docs
from scripts import export_dataset as export

SEED = (docs.ROOT / "db" / "seed" / "02_reference_data.sql").read_text(encoding="utf-8")


def _manifest() -> list[dict]:
    with (docs.OUT / "manifest.csv").open(encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def _said(paper: docs.Paper) -> str:
    parts = []
    for block in paper.body:
        parts += [" ".join(" ".join(r) for r in block[2])] if block[0] == "t" else list(block[1:])
    return " ".join(parts)


def test_the_manifest_lists_every_file_with_all_eleven_document_types_of_the_seed():
    rows = _manifest()
    on_disk = {p.relative_to(docs.OUT).as_posix() for d in ("sellers", "products", "cases") for p in (docs.OUT / d).iterdir()}
    assert {r["file"] for r in rows} == on_disk and len(rows) == len(on_disk)
    seed_types = set(re.findall(r"\('([^']+)',\s+'(?:SELLER|PRODUCT)'", SEED))
    assert len(seed_types) == 11 and {r["type"] for r in rows} == seed_types == set(docs.SLUG)
    has_expiry = set(re.findall(r"\('([^']+)',\s+'(?:SELLER|PRODUCT)',\s+'\w+',\s+TRUE", SEED))
    assert has_expiry == docs.HAS_EXPIRY and all(bool(r["expiry_date"]) == (r["type"] in has_expiry) for r in rows)
    for key in (f"p{i:02d}" for i in range(1, 43)):
        assert {f"products/{key}_{s}.{e}" for s in ("tu-cong-bo", "kiem-nghiem") for e in ("pdf", "png")} <= on_disk


def test_the_papers_say_what_the_catalogue_says_and_valid_ones_last_through_2027():
    for paper in docs.standard_papers():
        text = _said(paper)
        owner = docs.sellers().get(paper.owner) or docs.products()[paper.owner]
        shop = owner if "tax_code" in owner else docs.sellers()[owner["seller"]]
        assert shop["tax_code"] in text or paper.type_name == docs.TEST_REPORT, paper.stem
        if "product_name" in owner:
            assert owner["product_name"] in text and owner["pack_size"] in text, paper.stem
            if paper.type_name in (docs.DECLARATION, docs.TEST_REPORT):
                assert owner["ingredients_text"] in text, paper.stem
        else:
            assert owner["address"] in text and owner["representative_name"].lower() in text.lower(), paper.stem
        assert paper.number.startswith("MP-") and "mô phỏng" in paper.issuer + text
        assert paper.expiry_date is None or paper.expiry_date >= date(2027, 12, 31)


@pytest.mark.parametrize("stem", ["sellers/sontra_attp", "products/p11_kiem-nghiem"])
def test_the_committed_files_are_one_page_pdf_and_png(stem):
    pdf = (docs.OUT / f"{stem}.pdf").read_bytes()
    assert pdf.startswith(b"%PDF-1.4") and pdf.rstrip().endswith(b"%%EOF") and pdf.count(b"/Type /Page ") == 1
    with Image.open(docs.OUT / f"{stem}.png") as im:
        assert im.size == (docs.W, docs.H)


def test_drawing_twice_gives_the_same_bytes_with_the_dates_asked_for():
    a, one = docs.pdf_for(docs.ATTP, "hatsen", date(2027, 3, 1), date(2027, 5, 10))
    docs.pdf_for.cache_clear()
    b, two = docs.pdf_for(docs.ATTP, "hatsen", date(2027, 3, 1), date(2027, 5, 10))
    assert one == two and "10/05/2027" in _said(a) and a.number == b.number


def test_the_oversize_file_is_a_readable_image_just_above_the_limit(tmp_path):
    file = docs.oversize(tmp_path)
    limit = get_settings().max_upload_bytes
    assert limit < file.stat().st_size < limit * 1.1
    with Image.open(file) as im:
        im.load()


def test_every_file_named_in_the_test_cases_exists_and_every_form_value_is_written_out():
    text = (docs.OUT / "TEST_CASES.md").read_text(encoding="utf-8")
    names = set(re.findall(r"`((?:sellers|products|cases)/[^`]+)`", text))
    assert len(names) >= 15 and all((docs.OUT / n).is_file() for n in names), names
    for s in docs.HAND_SELLERS:
        assert all(s[k] in text for k in ("shop_name", "email", "phone", "legal_name", "tax_code", "representative_name",
                                          "representative_id_no", "address"))
    cases = re.findall(r"^\| (TC\d\d) ", text.split("## Các ca")[1], re.M)
    assert cases == [f"TC{i:02d}" for i in range(1, 20)]
    # A tax code belongs to one approved shop, so the shops these cases approve must all differ.
    approved = [*docs.HAND_SELLERS, *docs.CASE_SELLERS]
    assert len({s["tax_code"] for s in approved}) == len(approved) and all(s["tax_code"] in text for s in approved)


def test_the_export_has_the_catalogue_photos_papers_and_no_secrets(tmp_path):
    openpyxl = pytest.importorskip("openpyxl")
    counts = export.build(tmp_path / "d.zip")
    with zipfile.ZipFile(tmp_path / "d.zip") as z:
        names = {n.removeprefix("san-chay-dataset/") for n in z.namelist()}
        assert len(names) == counts["total"] and z.testzip() is None
        assert {"README.md", "TU-DIEN-DU-LIEU.md", "danh-muc/san-chay.json", "danh-muc/san_pham.csv", "giay-to/manifest.csv",
                "giay-to/TEST_CASES.md", "anh-san-pham/CREDITS.md", "bai-viet/blog_posts.json"} <= names
        assert sum(n.startswith("anh-san-pham/") and n.endswith(".jpg") for n in names) == 42
        assert not any(n.endswith((".sql", ".env", ".dump")) for n in names)
        book = openpyxl.load_workbook(io.BytesIO(z.read("san-chay-dataset/danh-muc/san-chay.xlsx")))
        assert book.sheetnames == ["san_pham", "nha_ban", "lo_hang"] and book["san_pham"].max_row == 43
        dictionary = z.read("san-chay-dataset/TU-DIEN-DU-LIEU.md").decode()
        header = z.read("san-chay-dataset/danh-muc/san_pham.csv").decode("utf-8-sig").splitlines()[0].split(",")
        assert all(f"| {c} |" in dictionary for c in header)
