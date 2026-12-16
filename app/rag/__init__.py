"""RAG building blocks (Sprint 2, Membre 2): chunking and embeddings.

Nothing here touches the database or the pgvector extension. The vector column and the
index are added by a separate additive migration once the embedding model (and therefore
its dimension) has been chosen with scripts/compare_embeddings.py.
"""
