"""FR-018 image search: exact product (barcode / OCR) + similar products (open issue #13).

The image model is replaced by tests.fakes.FakeEmbedder: each uploaded photo has a chosen 512-number vector, so a
search photo can be made "close" to one product's photo and "far" from another. Similar products are compared with
product photos (face OTHER) only, never with the labels. The real model is checked separately at the end (skipped when
its weights are not downloaded)."""

import numpy as np
import pytest
from PIL import Image
from sqlalchemy import select, update

from app.integrations import image_embedding
from app.models import Product, ProductVersion, Seller, VersionImage
from app.modules.imagesearch import service, similar, vectors
from tests.fakes import unit
from tests.integration.test_image_search import barcode_png, by_image
from tests.order_factories import FAR
from tests.product_factories import active_seller, create_product, decide, mandatory_statuses, product_reference, upload_image

A, B, C = 0, 1, 2  # axes: one "look" per product
LABEL = 60  # every label looks alike (one shared design), whatever the product


def visual_product(client, h, ref, ocr, emb, axis: int | None, name: str, approve: bool = True, **content) -> int:
    """A product with a FRONT label and an INGREDIENTS photo in the shared label design, plus (axis given) a product
    photo (OTHER) that looks like `axis`; approved and stocked."""
    product = create_product(client, h, ref, product_name=name, **content)
    pid, vid = product["product_id"], product["latest_version"]["version_id"]
    faces = ("FRONT", "INGREDIENTS") + (("OTHER",) if axis is not None else ())
    for face in faces:
        vector = unit((axis, 1.0), (50 + axis, 0.2)) if face == "OTHER" else unit((LABEL, 1.0), (LABEL + 1, 0.1))
        data = emb.photo(vector)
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


@pytest.fixture
def type_vectors():
    """Product-type text vectors without the text model: soy sauce looks like axis A, chili sauce like axis B."""
    similar.set_type_vectors({"soy_sauce": np.stack([unit((A, 1.0), (40, 2.6))]),
                              "chili_sauce": np.stack([unit((B, 1.0), (41, 2.6))])})
    yield
    similar.set_type_vectors(None)


def ids(body) -> list[int]:
    return [i["product_id"] for i in body["items"]]


def similar_ids(body) -> list[int]:
    return [s["item"]["product_id"] for s in body["similar"]]


def test_approval_stores_a_vector_for_every_photo_of_the_version(client, session, two_shops, fake_ocr, fake_embedder):
    t = two_shops
    pid = visual_product(client, t["h1"], t["ref"], fake_ocr, fake_embedder, A, "Nước tương nấm")
    blobs = session.scalars(select(VersionImage.image_vector).join(ProductVersion, ProductVersion.version_id == VersionImage.version_id)
                            .where(ProductVersion.product_id == pid)).all()
    assert len(blobs) == 3 and all(len(b) == image_embedding.VECTOR_BYTES == 2048 for b in blobs)  # fits VARBINARY(2048)
    assert max(image_embedding.from_bytes(b) @ unit((A, 1.0)) for b in blobs) > 0.9
    # a version waiting for review has no vectors yet: they are made on approval
    pending = visual_product(client, t["h1"], t["ref"], fake_ocr, fake_embedder, B, "Tương ớt", approve=False)
    assert session.scalars(select(VersionImage.image_vector).join(ProductVersion, ProductVersion.version_id == VersionImage.version_id)
                           .where(ProductVersion.product_id == pending)).all() == [None, None, None]


def test_a_photo_like_some_product_photos_returns_similar_products_best_first(client, session, two_shops, fake_ocr, fake_embedder):
    t = two_shops
    pa = visual_product(client, t["h1"], t["ref"], fake_ocr, fake_embedder, A, "Nước tương nấm")
    pb = visual_product(client, t["h2"], t["ref"], fake_ocr, fake_embedder, B, "Tương ớt chay")
    visual_product(client, t["h2"], t["ref"], fake_ocr, fake_embedder, C, "Muối tiêu chanh")
    photo = fake_embedder.photo(unit((A, 0.9), (B, 0.7)))  # mostly A, somewhat B, nothing of C; no text to read
    body = by_image(client, photo).json()
    assert body["items"] == [] and body["matched_by"] is None and body["message"] is None
    assert similar_ids(body) == [pa, pb]  # C is below the floor, so not offered
    first = body["similar"][0]
    assert 1 >= first["similarity"] > body["similar"][1]["similarity"] >= similar.IMAGE_FLOOR
    assert first["item"]["shop"]["shop_name"] == "Chay An" and first["item"]["display_image_id"] is not None


def test_labels_are_never_compared_only_product_photos(client, session, two_shops, fake_ocr, fake_embedder):
    t = two_shops
    visual_product(client, t["h1"], t["ref"], fake_ocr, fake_embedder, A, "Nước tương nấm")
    no_photo = visual_product(client, t["h2"], t["ref"], fake_ocr, fake_embedder, None, "Tương ớt chay")
    label_shot = fake_embedder.photo(unit((LABEL, 1.0), (LABEL + 1, 0.1)))  # identical to every stored label
    body = by_image(client, label_shot).json()
    assert body["similar"] == [] and body["message"] == service.NOT_FOUND_MESSAGE
    assert no_photo not in similar_ids(body)


def test_a_photo_unlike_every_product_finds_nothing(client, session, two_shops, fake_ocr, fake_embedder):
    t = two_shops
    visual_product(client, t["h1"], t["ref"], fake_ocr, fake_embedder, A, "Nước tương nấm")
    body = by_image(client, fake_embedder.photo(unit((C, 0.8), (A, 0.45)))).json()  # cosine ~0.48 with A's photo
    assert body["items"] == [] and body["similar"] == [] and body["matched_by"] is None
    assert body["message"] == service.NOT_FOUND_MESSAGE and "tương tự" in service.NOT_FOUND_MESSAGE


def test_the_product_type_finds_similar_products_even_without_a_product_photo(client, session, two_shops, fake_ocr,
                                                                             fake_embedder, type_vectors):
    t = two_shops
    pa = visual_product(client, t["h1"], t["ref"], fake_ocr, fake_embedder, None, "Nước tương nấm")  # soy sauce, no photo
    pb = visual_product(client, t["h2"], t["ref"], fake_ocr, fake_embedder, B, "Tương ớt chay")  # chili sauce
    visual_product(client, t["h2"], t["ref"], fake_ocr, fake_embedder, C, "Muối tiêu chanh")  # seasoning, no type vector
    soy_photo = fake_embedder.photo(unit((A, 1.0), (40, 1.0)))  # half like the soy-sauce description
    body = by_image(client, soy_photo).json()
    assert similar_ids(body) == [pa]
    assert body["similar"][0]["similarity"] >= similar.FLOOR
    chili_photo = fake_embedder.photo(unit((B, 1.0), (41, 0.6)))  # like product B's photo and the chili description
    assert similar_ids(by_image(client, chili_photo).json())[0] == pb


def test_an_exact_match_is_shown_first_and_left_out_of_similar(client, session, two_shops, fake_ocr, fake_embedder):
    t = two_shops
    pa = visual_product(client, t["h1"], t["ref"], fake_ocr, fake_embedder, A, "Nước tương nấm")
    pb = visual_product(client, t["h2"], t["ref"], fake_ocr, fake_embedder, B, "Tương ớt chay")
    photo = fake_embedder.photo(unit((A, 0.9), (B, 0.7)))
    fake_ocr.texts[photo] = "TƯƠNG ỚT CHAY\n250 ml"  # the pack of B is readable
    body = by_image(client, photo).json()
    assert (body["matched_by"], ids(body)) == ("TEXT", [pb]) and body["message"] is None
    assert similar_ids(body) == [pa]  # B is the exact match, not repeated among the similar ones
    assert "tuong" in body["detected_keywords"]


def test_a_barcode_is_an_exact_match(client, session, two_shops, fake_ocr, fake_embedder):
    t = two_shops
    code_photo, code = barcode_png("200000000321")
    visual_product(client, t["h1"], t["ref"], fake_ocr, fake_embedder, A, "Nước tương nấm")
    pb = visual_product(client, t["h2"], t["ref"], fake_ocr, fake_embedder, B, "Tương ớt chay", barcode=code)
    body = by_image(client, code_photo).json()
    assert (body["matched_by"], ids(body)) == ("BARCODE", [pb]) and pb not in similar_ids(body)


def test_similar_products_obey_purchasability_and_the_diet_and_avoid_filters(client, session, two_shops, fake_ocr, fake_embedder):
    t = two_shops
    ref = t["ref"]
    pa = visual_product(client, t["h1"], ref, fake_ocr, fake_embedder, A, "Nước tương nấm", diet_type="VEGETARIAN")
    pb = visual_product(client, t["h2"], ref, fake_ocr, fake_embedder, B, "Tương ớt chay",
                        avoid_statuses=mandatory_statuses(ref, "ABSENT", milk="MAY_CONTAIN"))
    photo = fake_embedder.photo(unit((A, 0.8), (B, 0.75)))
    assert similar_ids(by_image(client, photo).json()) == [pa, pb]
    assert similar_ids(by_image(client, photo, diet="VEGAN").json()) == [pb]  # VEGETARIAN is not offered in Vegan mode
    assert similar_ids(by_image(client, photo, avoid=ref["ai_milk"]).json()) == [pa]  # only ABSENT passes an avoid filter
    session.execute(update(Product).where(Product.product_id == pa).values(seller_hidden=True))
    session.execute(update(Seller).where(Seller.seller_id == t["s2"]).values(selling_status="TEMP_SUSPENDED"))
    session.commit()
    assert by_image(client, photo).json()["similar"] == []  # hidden product, shop that cannot sell


def test_at_most_eight_similar_products_one_per_product(client, session, two_shops, fake_ocr, fake_embedder):
    t = two_shops
    made = [visual_product(client, t["h1"], t["ref"], fake_ocr, fake_embedder, A, f"Nước tương số {n}") for n in range(9)]
    body = by_image(client, fake_embedder.photo(unit((A, 1.0), (50, 0.2)))).json()
    assert len(body["similar"]) == similar.MAX_SIMILAR == 8
    assert len(set(similar_ids(body))) == 8 and set(similar_ids(body)) <= set(made)


def test_a_new_draft_keeps_the_vectors_of_the_copied_photos(client, session, two_shops, fake_ocr, fake_embedder):
    t = two_shops
    pid = visual_product(client, t["h1"], t["ref"], fake_ocr, fake_embedder, A, "Nước tương nấm")
    r = client.post(f"/sellers/me/products/{pid}/versions", headers=t["h1"])
    assert r.status_code == 201, r.text
    draft_vectors = session.scalars(select(VersionImage.image_vector).where(VersionImage.version_id == r.json()["version_id"])).all()
    assert len(draft_vectors) == 3 and all(v is not None for v in draft_vectors)


def test_rebuild_fills_missing_vectors_and_recomputes_on_request(client, session, two_shops, fake_ocr, fake_embedder):
    t = two_shops
    pid = visual_product(client, t["h1"], t["ref"], fake_ocr, fake_embedder, A, "Nước tương nấm")
    image_ids = session.scalars(select(VersionImage.image_id).join(ProductVersion, ProductVersion.version_id == VersionImage.version_id)
                                .where(ProductVersion.product_id == pid)).all()
    session.execute(update(VersionImage).where(VersionImage.image_id == image_ids[0]).values(image_vector=None))
    session.commit()
    assert vectors.rebuild(session) == (1, 0)
    assert vectors.rebuild(session) == (0, 0)
    assert vectors.rebuild(session, everything=True) == (3, 0)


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
