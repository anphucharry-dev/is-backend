"""FR-018 image search v2 (open issue #13): barcode -> visual similarity -> OCR re-rank.

The image model is replaced by tests.fakes.FakeEmbedder: each uploaded photo has a chosen 512-number vector, so a
search photo can be made "close" to one product and "far" from another. The real model is checked separately at the
end (skipped when its weights are not downloaded)."""

import numpy as np
import pytest
from PIL import Image
from sqlalchemy import select, update

from app.integrations import image_embedding
from app.models import Product, ProductVersion, Seller, VersionImage
from app.modules.imagesearch import service, vectors
from tests.fakes import unit
from tests.integration.test_image_search import barcode_png, by_image
from tests.order_factories import FAR
from tests.product_factories import active_seller, create_product, decide, mandatory_statuses, product_reference, upload_image

A, B, C = 0, 1, 2  # axes: one "look" per product


def visual_product(client, h, ref, ocr, emb, axis: int, name: str, approve: bool = True, **content) -> int:
    """A product whose FRONT label and INGREDIENTS photo both look like `axis`; approved and stocked."""
    product = create_product(client, h, ref, product_name=name, **content)
    pid, vid = product["product_id"], product["latest_version"]["version_id"]
    for face in ("FRONT", "INGREDIENTS"):
        data = emb.photo(unit((axis, 1.0), (50 + axis, 0.2 if face == "FRONT" else 0.4)))
        ocr.texts[data] = name if face == "FRONT" else "Thành phần: nước, đậu nành"
        assert upload_image(client, h, vid, face, data).status_code == 201
    assert client.post(f"/sellers/me/versions/{vid}/submit", headers=h).status_code == 200
    if approve:
        assert decide(client, vid, "APPROVE").status_code == 200
        r = client.post(f"/sellers/me/products/{pid}/batches", headers=h,
                        json={"batch_code": f"B{pid}", "expiry_date": FAR, "quantity_on_hand": 5})
        assert r.status_code == 201, r.text
    return pid


@pytest.fixture
def two_shops(client, session, fake_ocr, fake_embedder):
    ref = product_reference(session)
    s1, h1 = active_seller(client, session, ref)
    s2, h2 = active_seller(client, session, ref, email="b@example.com", shop_name="Bếp Xanh", tax_code="0312345679")
    return {"ref": ref, "s1": s1, "h1": h1, "s2": s2, "h2": h2}


def ids(body) -> list[int]:
    return [i["product_id"] for i in body["items"]]


def test_approval_stores_a_vector_for_every_photo_of_the_version(client, session, two_shops, fake_ocr, fake_embedder):
    t = two_shops
    pid = visual_product(client, t["h1"], t["ref"], fake_ocr, fake_embedder, A, "Nước tương nấm")
    blobs = session.scalars(select(VersionImage.image_vector).join(ProductVersion, ProductVersion.version_id == VersionImage.version_id)
                            .where(ProductVersion.product_id == pid)).all()
    assert len(blobs) == 2 and all(len(b) == image_embedding.VECTOR_BYTES == 2048 for b in blobs)  # fits VARBINARY(2048)
    assert image_embedding.from_bytes(blobs[0]) @ unit((A, 1.0)) > 0.9
    # a version waiting for review has no vectors yet: they are made on approval
    pending = visual_product(client, t["h1"], t["ref"], fake_ocr, fake_embedder, B, "Tương ớt", approve=False)
    assert session.scalars(select(VersionImage.image_vector).join(ProductVersion, ProductVersion.version_id == VersionImage.version_id)
                           .where(ProductVersion.product_id == pending)).all() == [None, None]


def test_a_photo_that_looks_like_a_product_returns_the_closest_candidates_best_first(client, session, two_shops, fake_ocr, fake_embedder):
    t = two_shops
    pa = visual_product(client, t["h1"], t["ref"], fake_ocr, fake_embedder, A, "Nước tương nấm")
    pb = visual_product(client, t["h2"], t["ref"], fake_ocr, fake_embedder, B, "Tương ớt chay")
    visual_product(client, t["h2"], t["ref"], fake_ocr, fake_embedder, C, "Muối tiêu chanh")
    photo = fake_embedder.photo(unit((A, 0.9), (B, 0.55)))  # mostly A, somewhat B, nothing of C
    body = by_image(client, photo).json()
    assert body["matched_by"] == "VISUAL" and body["message"] is None
    assert ids(body) == [pa, pb]  # C is below the floor, so not offered
    assert body["total"] == 2 and body["scores"][0] > body["scores"][1] >= service.VISUAL_FLOOR
    assert body["items"][0]["shop"]["shop_name"] == "Chay An" and body["items"][0]["display_image_id"] is not None


def test_a_photo_unlike_every_product_is_not_found(client, session, two_shops, fake_ocr, fake_embedder):
    t = two_shops
    visual_product(client, t["h1"], t["ref"], fake_ocr, fake_embedder, A, "Nước tương nấm")
    body = by_image(client, fake_embedder.photo(unit((C, 0.8), (A, 0.45)))).json()  # cosine ~0.48 with A's photos
    assert body["items"] == [] and body["matched_by"] is None and body["message"] == service.NOT_FOUND_MESSAGE
    assert "rõ nhãn" in service.NOT_FOUND_MESSAGE


def test_the_name_read_in_the_photo_moves_a_candidate_up_and_confirms_a_weaker_look(client, session, two_shops, fake_ocr, fake_embedder):
    t = two_shops
    pa = visual_product(client, t["h1"], t["ref"], fake_ocr, fake_embedder, A, "Nước tương nấm")
    pb = visual_product(client, t["h2"], t["ref"], fake_ocr, fake_embedder, B, "Tương ớt chay")
    photo = fake_embedder.photo(unit((A, 0.62), (B, 0.6), (C, 0.5)))  # A and B both ~0.6: neither is sure on its own
    assert by_image(client, photo).json()["items"] == []  # without readable text, not confident enough
    fake_ocr.texts[photo] = "TƯƠNG ỚT CHAY\n250 ml"  # the photo as sent is read when the levelled copy gives nothing
    body = by_image(client, photo).json()
    assert body["matched_by"] == "VISUAL" and ids(body)[0] == pb and pa in ids(body)
    assert "tuong" in body["detected_keywords"]


def test_a_barcode_still_wins_before_the_look(client, session, two_shops, fake_ocr, fake_embedder):
    t = two_shops
    code_photo, code = barcode_png("200000000321")
    visual_product(client, t["h1"], t["ref"], fake_ocr, fake_embedder, A, "Nước tương nấm")
    pb = visual_product(client, t["h2"], t["ref"], fake_ocr, fake_embedder, B, "Tương ớt chay", barcode=code)
    body = by_image(client, code_photo).json()
    assert (body["matched_by"], ids(body)) == ("BARCODE", [pb])


def test_visual_matches_obey_purchasability_and_the_diet_and_avoid_filters(client, session, two_shops, fake_ocr, fake_embedder):
    t = two_shops
    ref = t["ref"]
    pa = visual_product(client, t["h1"], ref, fake_ocr, fake_embedder, A, "Nước tương nấm", diet_type="VEGETARIAN")
    pb = visual_product(client, t["h2"], ref, fake_ocr, fake_embedder, B, "Tương ớt chay",
                        avoid_statuses=mandatory_statuses(ref, "ABSENT", milk="MAY_CONTAIN"))
    photo = fake_embedder.photo(unit((A, 0.8), (B, 0.75)))
    assert ids(by_image(client, photo).json()) == [pa, pb]
    assert ids(by_image(client, photo, diet="VEGAN").json()) == [pb]  # VEGETARIAN is not offered in Vegan mode
    assert ids(by_image(client, photo, avoid=ref["ai_milk"]).json()) == [pa]  # only ABSENT passes an avoid filter
    session.execute(update(Product).where(Product.product_id == pa).values(seller_hidden=True))
    session.execute(update(Seller).where(Seller.seller_id == t["s2"]).values(selling_status="TEMP_SUSPENDED"))
    session.commit()
    assert by_image(client, photo).json()["items"] == []  # hidden product, shop that cannot sell


def test_a_new_draft_keeps_the_vectors_of_the_copied_photos(client, session, two_shops, fake_ocr, fake_embedder):
    t = two_shops
    pid = visual_product(client, t["h1"], t["ref"], fake_ocr, fake_embedder, A, "Nước tương nấm")
    r = client.post(f"/sellers/me/products/{pid}/versions", headers=t["h1"])
    assert r.status_code == 201, r.text
    draft_vectors = session.scalars(select(VersionImage.image_vector).where(VersionImage.version_id == r.json()["version_id"])).all()
    assert len(draft_vectors) == 2 and all(v is not None for v in draft_vectors)


def test_rebuild_fills_missing_vectors_and_recomputes_on_request(client, session, two_shops, fake_ocr, fake_embedder):
    t = two_shops
    pid = visual_product(client, t["h1"], t["ref"], fake_ocr, fake_embedder, A, "Nước tương nấm")
    image_ids = session.scalars(select(VersionImage.image_id).join(ProductVersion, ProductVersion.version_id == VersionImage.version_id)
                                .where(ProductVersion.product_id == pid)).all()
    session.execute(update(VersionImage).where(VersionImage.image_id == image_ids[0]).values(image_vector=None))
    session.commit()
    assert vectors.rebuild(session) == (1, 0)
    assert vectors.rebuild(session) == (0, 0)
    assert vectors.rebuild(session, everything=True) == (2, 0)


def test_without_the_model_the_search_is_the_basic_level_and_vectors_stay_empty(client, session, fake_ocr, tmp_path, monkeypatch):
    from app.core.config import get_settings

    settings = get_settings()
    assert settings.image_search_engine == "basic" and image_embedding.get_embedder() is None
    monkeypatch.setattr(settings, "image_search_engine", "clip")
    monkeypatch.setattr(settings, "image_model_dir", tmp_path)  # no weights there
    assert image_embedding.get_embedder() is None
    with pytest.raises(RuntimeError):
        vectors.rebuild(session)
    (tmp_path / image_embedding.MODEL_FILE).write_bytes(b"not a model")  # a broken file is logged, never raised
    assert image_embedding.get_embedder() is None


def test_vector_bytes_round_trip():
    v = unit((3, 1.0), (7, 2.0))
    assert image_embedding.from_bytes(image_embedding.to_bytes(v)).tolist() == pytest.approx(v.tolist())
    assert image_embedding.from_bytes(b"short") is None and image_embedding.from_bytes(None) is None


def test_deskew_finds_the_tilt_of_a_label_photo():
    from tests.integration.test_image_search import LABELS

    label = Image.open(LABELS / "p01_front.png").convert("RGB")
    for tilt in (-12, 7):
        tilted = label.rotate(tilt, resample=Image.Resampling.BICUBIC, expand=True, fillcolor=(255, 255, 255))
        assert abs(service.deskew_angle(tilted) + tilt) <= 1.5


# --- the real model (skipped when `python -m app.cli download-image-model` has not been run) -------------------------

def _real_model():
    path = image_embedding.model_path()
    if not path.is_file():
        pytest.skip("image model not downloaded (python -m app.cli download-image-model)")
    return image_embedding.ClipImageEncoder(path)


def test_the_numpy_encoder_reproduces_the_reference_vector_of_the_original_model():
    encoder = _real_model()
    image_embedding.check_reference(encoder)  # recorded with PyTorch/transformers at the pinned revision
    v = encoder.embed(image_embedding.reference_picture())
    assert v.shape == (512,) and v.dtype == np.float32 and abs(float(np.linalg.norm(v)) - 1) < 1e-5


def test_the_real_model_recognises_a_webcam_shot_of_a_demo_label():
    from tests.integration.test_image_search import LABELS

    encoder = _real_model()
    shot = Image.open(LABELS.parents[2] / "tests" / "fixtures" / "image_search_eval" / "p03_cam_label.jpg")
    stored = {key: encoder.embed(Image.open(LABELS / f"{key}_front.png")) for key in ("p01", "p02", "p03", "p04")}
    q = encoder.embed(shot)
    assert max(stored, key=lambda k: float(stored[k] @ q)) == "p03"


def test_with_the_model_downloaded_the_search_never_opens_a_network_connection(client, fake_ocr, monkeypatch):
    """Offline: loading the model and searching read only var/models and the database (loopback). Any other
    connection, e.g. to huggingface.co, fails the test."""
    import socket

    from app.core.config import get_settings
    from tests.integration.test_image_search import LABELS

    _real_model()
    real_connect = socket.socket.connect
    outside: list[object] = []

    def loopback_only(sock, address):
        host = address[0] if isinstance(address, tuple) else address
        if host not in ("127.0.0.1", "::1", "localhost"):
            outside.append(address)
            raise OSError(f"network blocked in this test: {address}")
        return real_connect(sock, address)

    def no_dns(host, *args, **kwargs):
        if host not in ("127.0.0.1", "::1", "localhost"):
            outside.append(host)
            raise OSError(f"DNS blocked in this test: {host}")
        return real_getaddrinfo(host, *args, **kwargs)

    real_getaddrinfo = socket.getaddrinfo
    monkeypatch.setattr(socket.socket, "connect", loopback_only)
    monkeypatch.setattr(socket, "getaddrinfo", no_dns)
    monkeypatch.setattr(get_settings(), "image_search_engine", "clip")
    monkeypatch.setattr(image_embedding, "_loaded", None)
    monkeypatch.setattr(image_embedding, "_failed_for", None)

    assert isinstance(image_embedding.get_embedder(), image_embedding.ClipImageEncoder)
    shot = (LABELS.parents[2] / "tests" / "fixtures" / "image_search_eval" / "p03_cam_label.jpg").read_bytes()
    r = by_image(client, shot, "image/jpeg")
    assert r.status_code == 200, r.text
    assert outside == []
