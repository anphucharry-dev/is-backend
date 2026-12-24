"""CLIP text tower in numpy: English descriptions -> vectors in the same space as the photos (FR-018 similar products).

Same model and pinned revision as app/integrations/image_embedding.py (OpenCLIP ViT-B/32 laion2B-s34B-b79K, MIT).
Used only to embed the product-type descriptions of app/modules/imagesearch/product_types.py ("text prototypes").

- `python -m app.cli download-image-model` also fetches the text tower (254 MB as float32 at the source; stored as
  float16, ~127 MB) and the tokenizer files (vocab.json, merges.txt) into IMAGE_MODEL_DIR, then checks a reference
  vector recorded with PyTorch/transformers.
- The prototypes are computed once and cached in IMAGE_MODEL_DIR (a few KB, keyed by a hash of the descriptions); the
  text tower is loaded only to (re)compute them and is released afterwards, so a running backend does not keep it
  in memory.
"""

import functools
import hashlib
import json
import logging
import re
import threading
import urllib.request
from pathlib import Path

import numpy as np

from app.core.config import get_settings
from app.integrations import image_embedding as ie

logger = logging.getLogger(__name__)

TEXT_MODEL_FILE = "clip-vit-b-32-laion2b-s34b-b79k-text-f16.safetensors"
VOCAB_FILE, MERGES_FILE = "clip-vocab.json", "clip-merges.txt"
_PREFIXES = ("text_model.", "text_projection.")
_WIDTH, _HEADS, _LAYERS, _CONTEXT, _EPS = 512, 8, 12, 77, 1e-5
REFERENCE_TEXT = "a photo of soy sauce"
# REFERENCE_TEXT through transformers' CLIPTextModelWithProjection at REVISION (first 8 of 512 values)
REFERENCE_TEXT_HEAD = [-0.01177, -0.00047, 0.01208, -0.00358, 0.00669, -0.04447, -0.00613, 0.01171]


# --- tokenizer (CLIP byte-level BPE; enough for plain English descriptions) -------------------------------------------

@functools.cache
def _byte_to_unicode() -> dict[int, str]:
    bs = list(range(ord("!"), ord("~") + 1)) + list(range(ord("¡"), ord("¬") + 1)) + list(range(ord("®"), ord("ÿ") + 1))
    cs = bs[:]
    n = 0
    for b in range(256):
        if b not in bs:
            bs.append(b)
            cs.append(256 + n)
            n += 1
    return dict(zip(bs, map(chr, cs), strict=True))


class Tokenizer:
    _pattern = re.compile(r"'s|'t|'re|'ve|'m|'ll|'d|[a-z]+|[0-9]|[^\sa-z0-9]+")

    def __init__(self, vocab_path: Path, merges_path: Path):
        self.encoder: dict[str, int] = json.loads(vocab_path.read_text(encoding="utf-8"))
        lines = merges_path.read_text(encoding="utf-8").split("\n")[1:49152 - 256 - 2 + 1]
        self.ranks = {tuple(line.split()): i for i, line in enumerate(lines) if line}
        self.sot, self.eot = self.encoder["<|startoftext|>"], self.encoder["<|endoftext|>"]

    def _bpe(self, token: str) -> list[str]:
        word = list(token[:-1]) + [token[-1] + "</w>"]
        while len(word) > 1:
            pairs = {(word[i], word[i + 1]) for i in range(len(word) - 1)}
            best = min(pairs, key=lambda p: self.ranks.get(p, 1 << 30))
            if best not in self.ranks:
                break
            merged, i = [], 0
            while i < len(word):
                if i < len(word) - 1 and (word[i], word[i + 1]) == best:
                    merged.append(word[i] + word[i + 1])
                    i += 2
                else:
                    merged.append(word[i])
                    i += 1
            word = merged
        return word

    def encode(self, text: str) -> list[int]:
        b2u = _byte_to_unicode()
        ids = [self.sot]
        for piece in self._pattern.findall(" ".join(text.lower().split())):
            ids += [self.encoder[t] for t in self._bpe("".join(b2u[b] for b in piece.encode("utf-8")))]
        return ids[:_CONTEXT - 1] + [self.eot]


# --- the text tower --------------------------------------------------------------------------------------------------

class ClipTextEncoder:
    def __init__(self, model_path: Path, vocab_path: Path, merges_path: Path):
        t = ie.load_tensors(model_path)
        p = "text_model."
        self.tokenizer = Tokenizer(vocab_path, merges_path)
        self.token = t[p + "embeddings.token_embedding.weight"]
        self.pos = t[p + "embeddings.position_embedding.weight"]
        self.final = (t[p + "final_layer_norm.weight"], t[p + "final_layer_norm.bias"])
        self.proj = t["text_projection.weight"].T.copy()
        self.layers = []
        for i in range(_LAYERS):
            q = f"{p}encoder.layers.{i}."
            self.layers.append((
                (t[q + "layer_norm1.weight"], t[q + "layer_norm1.bias"]),
                np.concatenate([t[q + f"self_attn.{n}_proj.weight"] for n in "qkv"]).T.copy(),
                np.concatenate([t[q + f"self_attn.{n}_proj.bias"] for n in "qkv"]),
                t[q + "self_attn.out_proj.weight"].T.copy(), t[q + "self_attn.out_proj.bias"],
                (t[q + "layer_norm2.weight"], t[q + "layer_norm2.bias"]),
                t[q + "mlp.fc1.weight"].T.copy(), t[q + "mlp.fc1.bias"], t[q + "mlp.fc2.weight"].T.copy(), t[q + "mlp.fc2.bias"],
            ))

    def embed(self, text: str) -> np.ndarray:
        ids = self.tokenizer.encode(text)
        n, hd = len(ids), _WIDTH // _HEADS
        h = self.token[ids] + self.pos[:n]
        causal = np.triu(np.full((n, n), -np.inf, dtype=np.float32), 1)
        for ln1, qkv_w, qkv_b, out_w, out_b, ln2, fc1_w, fc1_b, fc2_w, fc2_b in self.layers:
            qkv = ie._layer_norm(h, *ln1) @ qkv_w + qkv_b
            q, k, v = (qkv[:, i * _WIDTH:(i + 1) * _WIDTH].reshape(n, _HEADS, hd).transpose(1, 0, 2) for i in range(3))
            att = (q @ k.transpose(0, 2, 1)) / np.float32(np.sqrt(hd)) + causal
            att = np.exp(att - att.max(-1, keepdims=True))
            att /= att.sum(-1, keepdims=True)
            h = h + (att @ v).transpose(1, 0, 2).reshape(n, _WIDTH) @ out_w + out_b
            h = h + ie._gelu(ie._layer_norm(h, *ln2) @ fc1_w + fc1_b) @ fc2_w + fc2_b
        vec = ie._layer_norm(h[n - 1], *self.final) @ self.proj  # the end-of-text token
        return (vec / np.linalg.norm(vec)).astype(np.float32)


def check_reference(encoder: ClipTextEncoder) -> None:
    head = encoder.embed(REFERENCE_TEXT)[:8]
    if not np.allclose(head, REFERENCE_TEXT_HEAD, atol=2e-3):
        raise ValueError(f"text model check failed: {np.round(head, 5).tolist()} != {REFERENCE_TEXT_HEAD}")


# --- files -----------------------------------------------------------------------------------------------------------

def _dir() -> Path:
    return Path(get_settings().image_model_dir)


def files_present(dest_dir: Path | None = None) -> bool:
    d = Path(dest_dir or _dir())
    return all((d / f).is_file() for f in (TEXT_MODEL_FILE, VOCAB_FILE, MERGES_FILE))


def download(dest_dir: Path | None = None, progress=None) -> Path:
    """Text tower (stored as float16) + tokenizer files of the pinned revision; checked against the reference."""
    d = Path(dest_dir or _dir())
    d.mkdir(parents=True, exist_ok=True)
    for name, remote in ((VOCAB_FILE, "vocab.json"), (MERGES_FILE, "merges.txt")):
        req = urllib.request.Request(f"https://huggingface.co/{ie.REPO}/resolve/{ie.REVISION}/{remote}",
                                     headers={"User-Agent": "is-backend-image-search"})
        with urllib.request.urlopen(req, timeout=60) as resp:
            (d / name).write_bytes(resp.read())
    target = d / TEXT_MODEL_FILE
    tmp = target.with_suffix(".part")
    ie.write_safetensors(tmp, ie.fetch_tensors(_PREFIXES, progress), dtype="F16")
    try:
        check_reference(ClipTextEncoder(tmp, d / VOCAB_FILE, d / MERGES_FILE))
    except Exception:
        tmp.unlink(missing_ok=True)
        raise
    tmp.replace(target)
    return target


# --- prototypes ------------------------------------------------------------------------------------------------------

_lock = threading.Lock()
_cache: dict[str, dict[str, np.ndarray]] = {}


def prototypes(descriptions: dict[str, tuple[str, ...]]) -> dict[str, np.ndarray] | None:
    """key -> unit vector (mean of its descriptions' vectors). Cached in memory and in IMAGE_MODEL_DIR; None when the
    text model is not downloaded and nothing is cached."""
    digest = hashlib.sha256(json.dumps([ie.REVISION, sorted(descriptions.items())]).encode()).hexdigest()[:16]
    if digest in _cache:
        return _cache[digest]
    with _lock:
        if digest in _cache:
            return _cache[digest]
        cache_file = _dir() / f"text-prototypes-{digest}.npz"
        if cache_file.is_file():
            with np.load(cache_file) as data:
                result = {k: data[k].astype(np.float32) for k in data.files}
        elif files_present():
            try:
                encoder = ClipTextEncoder(_dir() / TEXT_MODEL_FILE, _dir() / VOCAB_FILE, _dir() / MERGES_FILE)
            except Exception:
                logger.exception("CLIP text model could not be loaded; similar products use photos only")
                return None
            result = {}
            for key, texts in descriptions.items():
                v = np.mean([encoder.embed(t) for t in texts], axis=0)
                result[key] = (v / np.linalg.norm(v)).astype(np.float32)
            del encoder  # the text tower is not kept in memory
            np.savez(cache_file, **result)
        else:
            return None
        _cache[digest] = result
        return result
