"""SA-45 - embedding clients. The model is configured, never hard-coded in the pipeline.

``OllamaEmbedder`` calls Ollama's native /api/embed. ``FakeEmbedder`` gives deterministic
vectors for tests (no network, no model). No API key is read here; if a hosted provider is
added later its key must come from an environment variable, never from a file.
"""
from __future__ import annotations

import hashlib
import math
from typing import Protocol

import httpx


class EmbeddingError(Exception):
    pass


class Embedder(Protocol):
    model: str

    def embed(self, texts: list[str]) -> list[list[float]]: ...


class OllamaEmbedder:
    def __init__(self, base_url: str, model: str, timeout_seconds: int = 120, batch_size: int = 16):
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout_seconds = timeout_seconds
        self.batch_size = batch_size

    def embed(self, texts: list[str]) -> list[list[float]]:
        vectors: list[list[float]] = []
        try:
            with httpx.Client(timeout=self.timeout_seconds, follow_redirects=False) as client:
                for start in range(0, len(texts), self.batch_size):
                    batch = texts[start:start + self.batch_size]
                    vectors.extend(self._embed_batch(client, batch))
        except httpx.HTTPStatusError as exc:
            detail = exc.response.text[:200].replace("\n", " ")
            raise EmbeddingError(f"HTTP {exc.response.status_code} from Ollama: {detail}") from exc
        except httpx.HTTPError as exc:
            raise EmbeddingError(f"Embedding service unavailable: {exc.__class__.__name__}") from exc
        dims = {len(v) for v in vectors}
        if len(dims) > 1:
            raise EmbeddingError("Inconsistent embedding dimensions")
        return vectors

    def _embed_batch(self, client: httpx.Client, batch: list[str]) -> list[list[float]]:
        response = client.post(f"{self.base_url}/api/embed", json={"model": self.model, "input": batch})
        if response.status_code == 404 and "not found" not in response.text.lower().replace("page not found", ""):
            # Old Ollama (before /api/embed): one text per call on /api/embeddings.
            out = []
            for text in batch:
                r = client.post(f"{self.base_url}/api/embeddings", json={"model": self.model, "prompt": text})
                r.raise_for_status()
                out.append(r.json().get("embedding"))
            if not all(isinstance(v, list) for v in out):
                raise EmbeddingError("Unexpected embedding response")
            return out
        response.raise_for_status()
        data = response.json().get("embeddings")
        if not isinstance(data, list) or len(data) != len(batch):
            raise EmbeddingError("Unexpected embedding response")
        return data


class FakeEmbedder:
    """Deterministic bag-of-words hashing vectors: similar texts give similar vectors."""

    def __init__(self, dimensions: int = 64, model: str = "fake-hash"):
        self.dimensions = dimensions
        self.model = model

    def embed(self, texts: list[str]) -> list[list[float]]:
        out = []
        for text in texts:
            vec = [0.0] * self.dimensions
            for word in text.lower().split():
                h = int(hashlib.sha256(word.encode("utf-8")).hexdigest(), 16)
                vec[h % self.dimensions] += 1.0
            norm = math.sqrt(sum(x * x for x in vec)) or 1.0
            out.append([x / norm for x in vec])
        return out


def cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    return dot / (na * nb) if na and nb else 0.0
