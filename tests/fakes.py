"""Fakes for tests.

FakeOcr (app/integrations/ocr.py) "reads" the text registered for the exact bytes of an uploaded image, one OcrWord
per word with made-up boxes.
FakeEmbedder (app/integrations/image_embedding.py) returns the vector registered for a picture's pixels; any other
picture gets its own random unit vector (unrelated pictures are then almost orthogonal, cosine near 0)."""

import hashlib
import io

import numpy as np
from PIL import Image

from app.integrations.image_embedding import DIM
from app.integrations.ocr import OcrResult, OcrWord


class FakeOcr:
    name = "fake"

    def __init__(self) -> None:
        self.texts: dict[bytes, str] = {}
        self.calls = 0

    def image(self, text: str, tag: str = "") -> bytes:
        """Bytes of a fake PNG whose OCR result is `text`."""
        content = b"\x89PNG\r\n\x1a\nfake-label " + f"{len(self.texts)}{tag}".encode()
        self.texts[content] = text
        return content

    def read(self, content: bytes, suffix: str) -> OcrResult | None:
        self.calls += 1
        text = self.texts.get(content)
        if text is None:
            return OcrResult(words=[], engine=self.name)
        words = []
        for li, line in enumerate(text.splitlines()):
            x = 10
            for token in line.split():
                words.append(OcrWord(text=token, left=x, top=20 + 40 * li, width=12 * len(token), height=30, conf=90.0,
                                     line=(1, 1, li)))
                x += 12 * len(token) + 8
        return OcrResult(words=words, engine=self.name)


def _pixels_key(image: Image.Image) -> str:
    return hashlib.sha256(image.convert("RGB").tobytes()).hexdigest()


def unit(*parts: tuple[int, float]) -> np.ndarray:
    """A unit vector made of (axis, weight) parts, e.g. unit((0, 0.9), (1, 0.3))."""
    v = np.zeros(DIM, dtype=np.float32)
    for axis, weight in parts:
        v[axis] = weight
    return v / np.linalg.norm(v)


class FakeEmbedder:
    name = "fake-clip"

    def __init__(self) -> None:
        self.vectors: dict[str, np.ndarray] = {}
        self.calls = 0
        self._made = 0

    def photo(self, vector: np.ndarray, size: tuple[int, int] = (48, 36)) -> bytes:
        """Bytes of a real (tiny) PNG whose vector is `vector`."""
        self._made += 1
        rng = np.random.default_rng(self._made)
        image = Image.fromarray(rng.integers(0, 255, (size[1], size[0], 3), dtype=np.uint8), "RGB")
        self.vectors[_pixels_key(image)] = np.asarray(vector, dtype=np.float32)
        buf = io.BytesIO()
        image.save(buf, "PNG")
        return buf.getvalue()

    def embed(self, image: Image.Image) -> np.ndarray:
        self.calls += 1
        key = _pixels_key(image)
        if key in self.vectors:
            return self.vectors[key]
        v = np.random.default_rng(int(key[:12], 16)).normal(size=DIM).astype(np.float32)
        return v / np.linalg.norm(v)
