"""Fake OCR engine for tests (app/integrations/ocr.py). It "reads" the text registered for
the exact bytes of an uploaded image, one OcrWord per word with made-up boxes."""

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
