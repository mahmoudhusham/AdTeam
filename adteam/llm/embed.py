"""Text embeddings: Ollama (`nomic-embed-text`) in real runs, a hashed bag-of-words in tests."""

from __future__ import annotations

import hashlib
import re

import httpx
import numpy as np

from adteam.config import Settings


class Embedder:
    name = "base"

    def embed(self, texts: list[str]) -> np.ndarray:  # pragma: no cover - abstract
        raise NotImplementedError


class OllamaEmbedder(Embedder):
    def __init__(self, model: str, base_url: str | None):
        self.model = model
        self.base = (base_url or "http://localhost:11434").rstrip("/")
        self.name = f"ollama:{model}"

    def embed(self, texts: list[str]) -> np.ndarray:
        r = httpx.post(f"{self.base}/api/embed", json={"model": self.model, "input": texts}, timeout=300)
        r.raise_for_status()
        return np.array(r.json()["embeddings"], dtype=float)


class FakeEmbedder(Embedder):
    """Deterministic and offline: words hash into 256 signed buckets. Shared words -> similar."""

    name = "fake"
    dim = 256

    def embed(self, texts: list[str]) -> np.ndarray:
        out = np.zeros((len(texts), self.dim))
        for i, t in enumerate(texts):
            for w in re.findall(r"[a-z']+", t.lower()):
                h = int.from_bytes(hashlib.md5(w.encode()).digest()[:4], "little")
                out[i, h % self.dim] += 1.0 if (h >> 8) & 1 else -1.0
        return out


def make_embedder(settings: Settings, backend: str | None = None) -> Embedder:
    tm = settings.embed
    if backend == "fake" or tm.provider == "fake":
        return FakeEmbedder()
    return OllamaEmbedder(tm.model, tm.base_url or settings.ollama_url)
