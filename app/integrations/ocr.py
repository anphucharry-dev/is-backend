"""OCR adapter for label photos (UC02 step 3; Decisions 2026-12-15, #21).

OCR is a hint for the moderator, never a decision (Tab 9). Three engines:
- TesseractEngine: the Tesseract command line with Vietnamese data (`-l vie`), output as TSV
  so every word keeps its box. Used when OCR_ENGINE=tesseract and the program is found.
- no engine (read() returns None): every expected field of the photo is stored UNREADABLE.
- tests install a fake engine with set_engine() (tests/fakes.py).

Install on Windows: see README "OCR (Tesseract)".
"""

import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from app.core.config import get_settings

_WINDOWS_DEFAULT = Path(r"C:\Program Files\Tesseract-OCR\tesseract.exe")


@dataclass(frozen=True)
class OcrWord:
    text: str
    left: int
    top: int
    width: int
    height: int
    conf: float  # 0–100 as Tesseract reports it
    line: tuple[int, int, int]  # (block, paragraph, line) so words can be joined into lines


@dataclass(frozen=True)
class OcrResult:
    words: list[OcrWord]
    engine: str

    @property
    def text(self) -> str:
        lines: dict[tuple[int, int, int], list[str]] = {}
        for w in self.words:
            lines.setdefault(w.line, []).append(w.text)
        return "\n".join(" ".join(ws) for ws in lines.values())


class OcrEngine(Protocol):
    name: str

    def read(self, content: bytes, suffix: str) -> OcrResult | None:
        """Words read from the image, or None when the engine cannot run."""


class TesseractEngine:
    name = "tesseract"

    def __init__(self, command: str, language: str = "vie", timeout: float = 60, tessdata_dir: str | None = None,
                 page_mode: int | None = None):
        self.command = command
        self.page_mode = page_mode  # Tesseract --psm; 11 (sparse text) suits a label somewhere in a webcam frame
        self.tessdata_dir = tessdata_dir
        self.language = language
        self.timeout = timeout

    def read(self, content: bytes, suffix: str) -> OcrResult | None:
        with tempfile.TemporaryDirectory(prefix="ocr-") as tmp:
            image = Path(tmp) / f"label{suffix}"
            image.write_bytes(content)
            try:
                extra = ["--tessdata-dir", self.tessdata_dir] if self.tessdata_dir else []
                if self.page_mode is not None:
                    extra += ["--psm", str(self.page_mode)]
                done = subprocess.run([self.command, str(image), "stdout", "-l", self.language, *extra, "tsv"],
                                      capture_output=True, timeout=self.timeout, check=False)
            except (OSError, subprocess.TimeoutExpired):
                return None
        if done.returncode != 0:
            return None
        return OcrResult(words=parse_tsv(done.stdout.decode("utf-8", errors="replace")), engine=self.name)


def parse_tsv(tsv: str) -> list[OcrWord]:
    words = []
    rows = tsv.splitlines()
    for row in rows[1:]:
        cols = row.split("\t")
        if len(cols) < 12 or cols[0] != "5" or not cols[11].strip():
            continue
        try:
            words.append(OcrWord(text=cols[11].strip(), left=int(cols[6]), top=int(cols[7]), width=int(cols[8]),
                                 height=int(cols[9]), conf=max(float(cols[10]), 0.0),
                                 line=(int(cols[2]), int(cols[3]), int(cols[4]))))
        except ValueError:
            continue
    return words


class _NoEngine:
    name = "none"

    def read(self, content: bytes, suffix: str) -> OcrResult | None:
        return None


def find_tesseract(configured: str | None) -> str | None:
    if configured:
        return configured if Path(configured).is_file() or shutil.which(configured) else None
    found = shutil.which("tesseract")
    if found:
        return found
    return str(_WINDOWS_DEFAULT) if _WINDOWS_DEFAULT.is_file() else None


_override: OcrEngine | None = None


def set_engine(engine: OcrEngine | None) -> None:
    """Tests replace the engine; None goes back to the configured one."""
    global _override
    _override = engine


def get_engine(page_mode: int | None = None) -> OcrEngine:
    """The configured engine. page_mode is Tesseract's --psm (None = its default, a whole page)."""
    if _override is not None:
        return _override
    settings = get_settings()
    if settings.ocr_engine == "tesseract":
        command = find_tesseract(settings.tesseract_cmd)
        if command:
            return TesseractEngine(command, settings.ocr_language, tessdata_dir=settings.tessdata_dir, page_mode=page_mode)
    return _NoEngine()
