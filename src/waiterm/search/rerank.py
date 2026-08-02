"""
Étape 2 (Ranking) : ré-ordonne les documents pré-recherchés par similarité
sémantique locale (sentence-transformers + cosine similarity), sans dépendre
d'un service de rerank distant.

Le modèle d'embeddings est chargé une seule fois (paresseux) et réutilisé.
"""
from __future__ import annotations

import asyncio

import numpy as np

from waiterm.config import settings
from waiterm.logging_setup import logger


class LocalReranker:
    def __init__(self, model_name: str | None = None) -> None:
        self.model_name = model_name or settings.embedding_model
        self._model = None

    def _load(self):
        if self._model is None:
            from sentence_transformers import SentenceTransformer

            logger.info("Chargement du modèle d'embeddings: %s", self.model_name)
            self._model = SentenceTransformer(self.model_name)
        return self._model

    def _rerank_sync(self, query: str, documents: list[dict], top_n: int) -> list[dict]:
        if not documents:
            return []
        model = self._load()
        corpus = [f'{d.get("title", "")}. {d.get("text", "")}' for d in documents]

        query_emb = model.encode([query], normalize_embeddings=True)[0]
        doc_embs = model.encode(corpus, normalize_embeddings=True)

        scores = doc_embs @ query_emb  # cosine similarity (vecteurs normalisés)
        order = np.argsort(-scores)

        ranked = []
        for idx in order[:top_n]:
            doc = dict(documents[idx])
            doc["relevance_score"] = float(scores[idx])
            ranked.append(doc)
        return ranked

    async def rerank(
        self, query: str, documents: list[dict], top_n: int | None = None
    ) -> list[dict]:
        top_n = top_n or settings.max_context_docs
        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(
            None, self._rerank_sync, query, documents, top_n
        )
