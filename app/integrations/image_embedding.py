"""Image embeddings for visual image search (FR-018, open issue #13: barcode -> visual similarity -> OCR re-rank).

Model: OpenCLIP ViT-B/32 trained on LAION-2B (laion/CLIP-ViT-B-32-laion2B-s34B-b79K, MIT licence), image tower only.
It turns a photo into a 512-number vector; photos of the same product give vectors pointing the same way
(cosine similarity), even when the shot is tilted, blurred or partly hidden. Stored as 2048 bytes (512 float32)
in VERSION_IMAGE.image_vector.

- Runs with numpy alone (no torch): the transformer forward pass is ~60 lines below. ~0.1-0.2 s per photo on a CPU.
- Weights: only the image tower (~350 MB) of the pinned revision is fetched from the authors' Hugging Face page with
  `python -m app.cli download-image-model` into IMAGE_MODEL_DIR (default var/models, never committed). After the
  download, a fixed test picture must give the reference vector recorded below (computed with PyTorch/transformers),
  otherwise the file is refused.
- The model loads once, lazily, on first use. Missing or broken weights never stop the app: get_embedder() returns
  None and the image search runs the basic barcode + OCR level.
- Tests install a fake with set_embedder() (tests/fakes.py).
"""

import json
import logging
import struct
import threading
import urllib.request
from pathlib import Path
from typing import Callable, Protocol

import numpy as np
from PIL import Image, ImageDraw

from app.core.config import get_settings

logger = logging.getLogger(__name__)

REPO = "laion/CLIP-ViT-B-32-laion2B-s34B-b79K"
REVISION = "1a25a446712ba5ee05982a381eed697ef9b435cf"  # pinned commit of the authors' model page
SOURCE_URL = f"https://huggingface.co/{REPO}/resolve/{REVISION}/model.safetensors"
MODEL_FILE = "clip-vit-b-32-laion2b-s34b-b79k-vision.safetensors"
MODEL_NAME = "OpenCLIP ViT-B/32 laion2B-s34B-b79K"
DIM = 512
VECTOR_BYTES = DIM * 4
_TENSOR_PREFIXES = ("vision_model.", "visual_projection.")
_MEAN = np.array([0.48145466, 0.4578275, 0.40821073], dtype=np.float32)
_STD = np.array([0.26862954, 0.26130258, 0.27577711], dtype=np.float32)
_SIZE, _PATCH, _WIDTH, _HEADS, _LAYERS, _EPS = 224, 32, 768, 12, 12, 1e-5
# reference_picture() through transformers' CLIPVisionModelWithProjection at REVISION (first 8 of 512 values)
REFERENCE_VECTOR_HEAD = [0.05367, 0.06594, -0.06217, -0.07246, 0.01113, -0.02744, -0.01572, -0.0167]


class Embedder(Protocol):
    name: str

    def embed(self, image: Image.Image) -> np.ndarray:
        """Unit-length float32 vector of the picture."""


def to_bytes(vector: np.ndarray) -> bytes:
    return np.asarray(vector, dtype="<f4").tobytes()


def from_bytes(blob: bytes | None) -> np.ndarray | None:
    if not blob or len(blob) != VECTOR_BYTES:
        return None
    return np.frombuffer(blob, dtype="<f4")


# --- safetensors (header = 8-byte length + JSON, then raw little-endian tensors) ------------------------------------

def _read_header(read: Callable[[int, int], bytes]) -> tuple[dict, int]:
    (size,) = struct.unpack("<Q", read(0, 8))
    if size > 10_000_000:
        raise ValueError("not a safetensors file")
    return json.loads(read(8, 8 + size)), 8 + size


def load_tensors(path: Path) -> dict[str, np.ndarray]:
    data = path.read_bytes()
    header, start = _read_header(lambda a, b: data[a:b])
    tensors = {}
    for name, meta in header.items():
        if name == "__metadata__":
            continue
        np_dtype = {"F32": "<f4", "F16": "<f2"}.get(meta["dtype"])
        if np_dtype is None:
            raise ValueError(f"{name}: dtype {meta['dtype']} not supported")
        a, b = meta["data_offsets"]
        count = (b - a) // np.dtype(np_dtype).itemsize
        tensor = np.frombuffer(data, dtype=np_dtype, count=count, offset=start + a).reshape(meta["shape"])
        tensors[name] = tensor if np_dtype == "<f4" else tensor.astype(np.float32)
    return tensors


def fetch_tensors(prefixes: tuple[str, ...], progress: Callable[[int, int], None] | None = None) -> dict[str, np.ndarray]:
    """The F32 tensors whose names start with prefixes, read from the pinned file with HTTP range requests
    (only those bytes are downloaded)."""
    def read(a: int, b: int) -> bytes:
        req = urllib.request.Request(SOURCE_URL, headers={"Range": f"bytes={a}-{b - 1}", "User-Agent": "is-backend-image-search"})
        with urllib.request.urlopen(req, timeout=60) as resp:
            body = resp.read()
        if len(body) != b - a:
            raise OSError(f"expected {b - a} bytes, got {len(body)} (the server ignored the range request?)")
        return body

    header, data_start = _read_header(read)
    wanted = {k: v for k, v in header.items() if k.startswith(prefixes) and v.get("dtype") == "F32"}  # skips position_ids
    lo = min(v["data_offsets"][0] for v in wanted.values())
    hi = max(v["data_offsets"][1] for v in wanted.values())
    chunks, step = [], 16 * 1024 * 1024
    for a in range(lo, hi, step):
        chunks.append(read(data_start + a, data_start + min(a + step, hi)))
        if progress:
            progress(min(a + step, hi) - lo, hi - lo)
    blob = b"".join(chunks)
    return {name: np.frombuffer(blob, dtype="<f4", count=(meta["data_offsets"][1] - meta["data_offsets"][0]) // 4,
                                offset=meta["data_offsets"][0] - lo).reshape(meta["shape"])
            for name, meta in wanted.items()}


def write_safetensors(path: Path, tensors: dict[str, np.ndarray], dtype: str = "F32") -> None:
    """A safetensors file of the tensors, stored as F32 or F16."""
    np_dtype = {"F32": "<f4", "F16": "<f2"}[dtype]
    out_header, parts, offset = {"__metadata__": {"source": SOURCE_URL}}, [], 0
    for name in sorted(tensors):
        data = np.ascontiguousarray(tensors[name], dtype=np_dtype).tobytes()
        out_header[name] = {"dtype": dtype, "shape": list(tensors[name].shape), "data_offsets": [offset, offset + len(data)]}
        parts.append(data)
        offset += len(data)
    header_bytes = json.dumps(out_header).encode()
    header_bytes += b" " * (-len(header_bytes) % 8)
    with path.open("wb") as f:
        f.write(struct.pack("<Q", len(header_bytes)))
        f.write(header_bytes)
        for part in parts:
            f.write(part)


def download_model(dest_dir: Path | None = None, progress: Callable[[int, int], None] | None = None) -> Path:
    """Fetch only the image-tower tensors of the pinned file, write them as a small safetensors file, then check the
    reference vector. Returns the path. Raises on any failure (nothing is kept)."""
    dest_dir = Path(dest_dir or get_settings().image_model_dir)
    dest_dir.mkdir(parents=True, exist_ok=True)
    target = dest_dir / MODEL_FILE
    tmp = target.with_suffix(".part")
    write_safetensors(tmp, fetch_tensors(_TENSOR_PREFIXES, progress))
    try:
        check_reference(ClipImageEncoder(tmp))
    except Exception:
        tmp.unlink(missing_ok=True)
        raise
    tmp.replace(target)
    return target


# --- the image tower in numpy ----------------------------------------------------------------------------------------

def _erf(x: np.ndarray) -> np.ndarray:
    # Abramowitz & Stegun 7.1.26, |error| < 1.5e-7: exact GELU without scipy
    sign = np.sign(x)
    x = np.abs(x)
    t = 1.0 / (1.0 + 0.3275911 * x)
    y = 1.0 - (((((1.061405429 * t - 1.453152027) * t) + 1.421413741) * t - 0.284496736) * t + 0.254829592) * t * np.exp(-x * x)
    return sign * y


def _gelu(x: np.ndarray) -> np.ndarray:
    return 0.5 * x * (1.0 + _erf(x / np.float32(np.sqrt(2.0))))


def _layer_norm(x: np.ndarray, w: np.ndarray, b: np.ndarray) -> np.ndarray:
    mean = x.mean(-1, keepdims=True)
    var = ((x - mean) ** 2).mean(-1, keepdims=True)
    return (x - mean) / np.sqrt(var + _EPS) * w + b


def pixels(image: Image.Image) -> np.ndarray:
    """224x224 RGB, the whole frame squeezed (no centre crop: a label's brand band and name must stay in)."""
    rgb = image.convert("RGB").resize((_SIZE, _SIZE), Image.Resampling.BICUBIC)
    return (np.asarray(rgb, dtype=np.float32) / 255.0 - _MEAN) / _STD


class _Copies(dict):
    """tensors[name] as a copy that owns its memory (see ClipImageEncoder.__init__)."""
    def __getitem__(self, name: str) -> np.ndarray:
        return np.array(super().__getitem__(name), copy=True)


class ClipImageEncoder:
    name = "clip"

    def __init__(self, path: Path):
        # Every kept array is a copy, so the file buffer (351 MB) is freed when __init__ ends: a view into it
        # would keep the whole buffer alive next to the transposed copies (measured: ~700 MB instead of ~350 MB).
        loaded = load_tensors(path)
        t = _Copies(loaded)
        p = "vision_model."
        self.patch = loaded[p + "embeddings.patch_embedding.weight"].reshape(_WIDTH, -1).T.copy()  # (3*32*32, 768)
        self.cls = t[p + "embeddings.class_embedding"]
        self.pos = t[p + "embeddings.position_embedding.weight"]
        self.pre = (t[p + "pre_layrnorm.weight"], t[p + "pre_layrnorm.bias"])
        self.post = (t[p + "post_layernorm.weight"], t[p + "post_layernorm.bias"])
        self.proj = t["visual_projection.weight"].T.copy()  # (768, 512)
        self.layers = []
        for i in range(_LAYERS):
            q = f"{p}encoder.layers.{i}."
            qkv_w = np.concatenate([t[q + f"self_attn.{n}_proj.weight"] for n in "qkv"]).T.copy()
            qkv_b = np.concatenate([t[q + f"self_attn.{n}_proj.bias"] for n in "qkv"])
            self.layers.append((
                (t[q + "layer_norm1.weight"], t[q + "layer_norm1.bias"]), qkv_w, qkv_b,
                t[q + "self_attn.out_proj.weight"].T.copy(), t[q + "self_attn.out_proj.bias"],
                (t[q + "layer_norm2.weight"], t[q + "layer_norm2.bias"]),
                t[q + "mlp.fc1.weight"].T.copy(), t[q + "mlp.fc1.bias"], t[q + "mlp.fc2.weight"].T.copy(), t[q + "mlp.fc2.bias"],
            ))

    def embed(self, image: Image.Image) -> np.ndarray:
        x = pixels(image)  # (224, 224, 3)
        g = _SIZE // _PATCH
        # patches in (channel, row, col) order, as the convolution weights expect
        patches = x.transpose(2, 0, 1).reshape(3, g, _PATCH, g, _PATCH).transpose(1, 3, 0, 2, 4).reshape(g * g, -1)
        h = np.concatenate([self.cls[None, :], patches @ self.patch]) + self.pos
        h = _layer_norm(h, *self.pre)
        n, hd = h.shape[0], _WIDTH // _HEADS
        for ln1, qkv_w, qkv_b, out_w, out_b, ln2, fc1_w, fc1_b, fc2_w, fc2_b in self.layers:
            qkv = _layer_norm(h, *ln1) @ qkv_w + qkv_b
            q, k, v = (qkv[:, i * _WIDTH:(i + 1) * _WIDTH].reshape(n, _HEADS, hd).transpose(1, 0, 2) for i in range(3))
            att = (q @ k.transpose(0, 2, 1)) / np.float32(np.sqrt(hd))
            att = np.exp(att - att.max(-1, keepdims=True))
            att /= att.sum(-1, keepdims=True)
            h = h + (att @ v).transpose(1, 0, 2).reshape(n, _WIDTH) @ out_w + out_b
            h = h + _gelu(_layer_norm(h, *ln2) @ fc1_w + fc1_b) @ fc2_w + fc2_b
        vec = _layer_norm(h[0], *self.post) @ self.proj
        return (vec / np.linalg.norm(vec)).astype(np.float32)


def reference_picture() -> Image.Image:
    """A fixed synthetic picture whose vector was recorded with the original PyTorch model (REFERENCE_VECTOR_HEAD)."""
    img = Image.new("RGB", (320, 240), (240, 236, 220))
    d = ImageDraw.Draw(img)
    d.rectangle((20, 20, 300, 80), fill=(31, 122, 76))
    d.ellipse((60, 100, 200, 220), fill=(200, 40, 40))
    for x in range(210, 300, 7):
        d.rectangle((x, 110, x + 3, 210), fill=(0, 0, 0))
    return img


def check_reference(encoder: ClipImageEncoder) -> None:
    head = encoder.embed(reference_picture())[:8]
    if not np.allclose(head, REFERENCE_VECTOR_HEAD, atol=2e-3):
        raise ValueError(f"the model file does not reproduce the reference vector: {np.round(head, 5).tolist()}")


# --- one lazily loaded embedder per process --------------------------------------------------------------------------

_override: Embedder | None = None
_loaded: Embedder | None = None
_failed_for: Path | None = None
_lock = threading.Lock()


def set_embedder(embedder: Embedder | None) -> None:
    """Tests replace the embedder; None goes back to the configured one."""
    global _override
    _override = embedder


def model_path() -> Path:
    return Path(get_settings().image_model_dir) / MODEL_FILE


def get_embedder() -> Embedder | None:
    """The embedder, or None when IMAGE_SEARCH_ENGINE=basic or the weights are missing / unreadable."""
    global _loaded, _failed_for
    if _override is not None:
        return _override
    if get_settings().image_search_engine != "clip":
        return None
    if _loaded is not None:
        return _loaded
    path = model_path()
    if not path.is_file() or _failed_for == path:
        return None
    with _lock:
        if _loaded is None:
            try:
                _loaded = ClipImageEncoder(path)
            except Exception:  # a broken file must never break the search: fall back to the basic level
                logger.exception("Image model %s could not be loaded; image search uses barcode + OCR only", path)
                _failed_for = path
                return None
    return _loaded


def embed_file(path: Path) -> bytes | None:
    """Vector bytes of a stored photo, or None (no embedder, unreadable file)."""
    embedder = get_embedder()
    if embedder is None:
        return None
    try:
        with Image.open(path) as img:
            return to_bytes(embedder.embed(img))
    except (OSError, ValueError, Image.DecompressionBombError):
        logger.warning("Could not compute the image vector of %s", path)
        return None
