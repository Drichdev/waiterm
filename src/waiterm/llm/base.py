from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import AsyncIterator


class LLMProvider(ABC):
    @abstractmethod
    async def generate(self, prompt: str, *, system: str | None = None) -> str:
        """Génère une réponse complète (bloquant côté modèle, awaitable côté appelant)."""
        raise NotImplementedError

    @abstractmethod
    async def stream(
        self, prompt: str, *, system: str | None = None
    ) -> AsyncIterator[str]:
        """Génère la réponse token par token / chunk par chunk."""
        raise NotImplementedError
        yield  # pragma: no cover
