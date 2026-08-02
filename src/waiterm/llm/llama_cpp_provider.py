from __future__ import annotations

import os
from collections.abc import AsyncIterator

from waiterm.config import settings
from waiterm.llm.base import LLMProvider
from waiterm.llm.model_manager import ModelSpec, ensure_model
from waiterm.logging_setup import logger


class LlamaCppProvider(LLMProvider):
    def __init__(self, model_name: str | None = None) -> None:
        self.model_name = model_name or settings.default_model
        self._llm = None  # instance llama_cpp.Llama, chargée à la demande
        self._spec: ModelSpec | None = None

    def set_model(self, model_name: str) -> None:
        """Change le modèle actif ; le nouveau modèle sera chargé au prochain appel."""
        if model_name != self.model_name:
            self.model_name = model_name
            self._llm = None
            self._spec = None

    def _load(self) -> None:
        if self._llm is not None:
            return
        from llama_cpp import Llama  # import différé : coûteux, pas nécessaire au démarrage UI

        path, spec = ensure_model(self.model_name)
        self._spec = spec
        logger.info("Chargement du modèle LLM en mémoire: %s", path)
        self._llm = Llama(
            model_path=str(path),
            n_ctx=settings.llm_ctx_size,
            n_threads=settings.llm_n_threads or os.cpu_count(),
            n_gpu_layers=settings.llm_n_gpu_layers,
            chat_format=spec.chat_format,
            verbose=False,
        )
        logger.info("Modèle chargé.")

    def _build_messages(self, prompt: str, system: str | None) -> list[dict]:
        messages = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})
        return messages

    async def generate(self, prompt: str, *, system: str | None = None) -> str:
        import asyncio

        loop = asyncio.get_running_loop()

        def _run() -> str:
            self._load()
            result = self._llm.create_chat_completion(
                messages=self._build_messages(prompt, system),
                max_tokens=settings.llm_max_tokens,
                temperature=settings.llm_temperature,
            )
            return result["choices"][0]["message"]["content"]

        return await loop.run_in_executor(None, _run)

    async def stream(
        self, prompt: str, *, system: str | None = None
    ) -> AsyncIterator[str]:
        import asyncio
        import queue
        import threading

        self._load()
        q: queue.Queue[str | None] = queue.Queue()

        def _worker() -> None:
            try:
                for chunk in self._llm.create_chat_completion(
                    messages=self._build_messages(prompt, system),
                    max_tokens=settings.llm_max_tokens,
                    temperature=settings.llm_temperature,
                    stream=True,
                ):
                    delta = chunk["choices"][0]["delta"].get("content")
                    if delta:
                        q.put(delta)
            finally:
                q.put(None)

        threading.Thread(target=_worker, daemon=True).start()

        loop = asyncio.get_running_loop()
        while True:
            item = await loop.run_in_executor(None, q.get)
            if item is None:
                break
            yield item
