from __future__ import annotations

import asyncio

from waiterm.logging_setup import logger


def _search_sync(query: str, top_n: int) -> list[dict]:
    from duckduckgo_search import DDGS

    docs: list[dict] = []
    try:
        with DDGS() as ddgs:
            for r in ddgs.text(query, max_results=top_n):
                docs.append(
                    {
                        "title": r.get("title", ""),
                        "text": r.get("body", ""),
                        "url": r.get("href", ""),
                        "source": "web",
                    }
                )
    except Exception as e:  # noqa: BLE001
        logger.warning("Erreur recherche web (DuckDuckGo): %s", e)
    return docs


async def web_search(query: str, top_n: int = 5) -> list[dict]:
    loop = asyncio.get_running_loop()
    return await loop.run_in_executor(None, _search_sync, query, top_n)
