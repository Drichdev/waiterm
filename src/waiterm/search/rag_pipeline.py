from __future__ import annotations

from waiterm.config import settings
from waiterm.llm.base import LLMProvider
from waiterm.logging_setup import logger
from waiterm.search.rerank import LocalReranker
from waiterm.search.web_search import web_search
from waiterm.search.wikipedia_search import wikipedia_presearch

SYSTEM_PROMPT = (
    "Tu es un assistant intégré à un terminal. Réponds de façon concise et "
    "précise, en te basant uniquement sur le contexte fourni. Si la réponse "
    "n'est pas dans le contexte, dis-le clairement plutôt que d'inventer."
)


class RagPipeline:
    def __init__(self, llm: LLMProvider, reranker: LocalReranker | None = None) -> None:
        self.llm = llm
        self.reranker = reranker or LocalReranker()

    async def _build_context(self, query: str) -> list[dict]:
        docs = await wikipedia_presearch(query)

        if settings.enable_web_fallback and len(docs) < 3:
            logger.info("Peu de résultats Wikipédia (%d), complément web.", len(docs))
            docs += await web_search(query, top_n=5)

        if not docs:
            return []

        ranked = await self.reranker.rerank(query, docs, top_n=settings.max_context_docs)

        # On écarte les sources dont le score sémantique est trop faible :
        # mieux vaut répondre "pas trouvé" qu'afficher des liens hors-sujet
        # (ex: une recherche mal formulée qui ne renvoie que du bruit).
        confident = [d for d in ranked if d.get("relevance_score", 0.0) >= settings.min_relevance_score]
        return confident

    @staticmethod
    def _format_context(ranked_docs: list[dict]) -> str:
        blocks = []
        for i, d in enumerate(ranked_docs, start=1):
            text = d.get("text", "")[:1000]
            blocks.append(f'[{i}] {d.get("title", "?")} ({d.get("url", "")})\n{text}')
        return "\n\n".join(blocks)

    async def answer(self, query: str) -> dict:
        """
        Retourne un dict avec :
          - answer : texte généré par le LLM
          - sources : liste des documents utilisés (titre, url, score)
        """
        ranked_docs = await self._build_context(query)

        if not ranked_docs:
            return {
                "answer": "Aucune source suffisamment pertinente trouvée pour cette question.",
                "sources": [],
            }

        context = self._format_context(ranked_docs)
        prompt = f"Contexte:\n{context}\n\nQuestion: {query}\n\nRéponse:"

        answer_text = await self.llm.generate(prompt, system=SYSTEM_PROMPT)

        return {
            "answer": answer_text,
            "sources": [
                {"title": d["title"], "url": d.get("url", ""), "score": d.get("relevance_score", 0.0)}
                for d in ranked_docs
            ],
        }

    async def generate_shell_command(self, natural_language: str, os_hint: str = "") -> str:
        """Traduit une demande en langage naturel en UNE commande shell (mode GENERATE_CMD)."""
        system = (
            "Tu traduis une demande en langage naturel en UNE SEULE commande shell "
            "valide, sans explication, sans markdown, sans guillemets englobants. "
            f"Système cible: {os_hint or 'inconnu, reste POSIX si possible'}."
        )
        raw = await self.llm.generate(natural_language, system=system)
        # Nettoyage basique : on ne garde que la première ligne non vide
        for line in raw.strip().splitlines():
            line = line.strip().strip("`")
            if line:
                return line
        return raw.strip()
