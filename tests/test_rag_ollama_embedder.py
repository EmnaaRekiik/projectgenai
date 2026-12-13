"""OllamaEmbedder: error messages and fallback for old Ollama versions (no network)."""
import httpx
import pytest

from app.rag import embeddings as emb


def run(handler, texts=("a", "b")):
    real = httpx.Client
    emb.httpx.Client = lambda **kwargs: real(transport=httpx.MockTransport(handler))
    try:
        return emb.OllamaEmbedder("http://x", "m").embed(list(texts))
    finally:
        emb.httpx.Client = real


def test_ok():
    assert run(lambda r: httpx.Response(200, json={"embeddings": [[1, 0], [0, 1]]})) == [[1, 0], [0, 1]]


def test_missing_model_gives_readable_error():
    body = {"error": 'model "m" not found, try pulling it first'}
    with pytest.raises(emb.EmbeddingError, match="404.*not found"):
        run(lambda r: httpx.Response(404, json=body))


def test_old_ollama_falls_back_to_previous_endpoint():
    def handler(request):
        if request.url.path == "/api/embed":
            return httpx.Response(404, text="404 page not found")
        return httpx.Response(200, json={"embedding": [1, 2, 3]})

    assert run(handler) == [[1, 2, 3], [1, 2, 3]]
