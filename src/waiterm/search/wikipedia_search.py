from __future__ import annotations

import asyncio
import re
import urllib.parse

import requests

from waiterm.config import settings
from waiterm.logging_setup import logger

TIMEOUT = 8
HEADERS = {"User-Agent": "waiterm/0.1 (local terminal assistant)"}

_STOPWORDS = {
    # anglais
    "what", "whats", "what's", "who", "whos", "who's", "when", "where", "why",
    "how", "is", "are", "was", "were", "do", "does", "did", "the", "a", "an",
    "of", "in", "on", "for", "to", "please", "tell", "me", "about",
    # français
    "qu", "qu'est", "qu'est-ce", "quest", "quest-ce", "que", "qui", "quoi",
    "quand", "comment", "pourquoi", "où", "ou", "est", "sont", "était",
    "étaient", "le", "la", "les", "un", "une", "des", "de", "du", "au", "aux",
    "ce", "cette", "ces", "explique", "explique-moi", "dis-moi", "peux-tu",
    "peux", "tu",
}
_PUNCT_RE = re.compile(r"[?!.,;:'\"’\-]")


def _clean_query(query: str) -> str:
    """Retire ponctuation + mots de liaison pour une recherche plein-texte plus précise."""
    no_punct = _PUNCT_RE.sub(" ", query.lower())
    # Les apostrophes/tirets éclatent les contractions ("what's" -> "what" "s",
    # "qu'est" -> "qu" "est") : on garde uniquement les fragments de 2+
    # caractères pour ignorer ces résidus sans signification isolée.
    words = [w for w in no_punct.split() if len(w) > 1 and w not in _STOPWORDS]
    cleaned = " ".join(words).strip()
    # Si le nettoyage a tout enlevé (ex: requête entièrement faite de mots de
    # liaison), on retombe sur la requête originale plutôt que de chercher "".
    return cleaned if cleaned else query.strip()


def _search_titles(query: str, lang: str, top_n: int) -> list[str]:
    url = f"https://{lang}.wikipedia.org/w/api.php"
    params = {
        "action": "query",
        "list": "search",
        "srsearch": query,
        "srlimit": top_n,
        "format": "json",
    }
    resp = requests.get(url, params=params, headers=HEADERS, timeout=TIMEOUT)
    resp.raise_for_status()
    data = resp.json()
    return [item["title"] for item in data.get("query", {}).get("search", [])]


def _fetch_summary(title: str, lang: str) -> dict | None:
    encoded = urllib.parse.quote(title.replace(" ", "_"))
    url = f"https://{lang}.wikipedia.org/api/rest_v1/page/summary/{encoded}"
    resp = requests.get(url, headers=HEADERS, timeout=TIMEOUT)
    if resp.status_code != 200:
        return None
    data = resp.json()
    if data.get("type") == "disambiguation":
        return None
    extract = data.get("extract", "")
    if not extract:
        return None
    page_url = data.get("content_urls", {}).get("desktop", {}).get("page", "")
    return {
        "title": data.get("title", title),
        "text": extract,
        "url": page_url or f"https://{lang}.wikipedia.org/wiki/{encoded}",
        "source": "wikipedia",
        "lang": lang,
    }


def _search_lang(query: str, lang: str, top_n: int) -> list[dict]:
    try:
        titles = _search_titles(query, lang, top_n)
    except requests.RequestException as e:
        logger.warning("Erreur recherche Wikipédia (%s): %s", lang, e)
        return []

    docs: list[dict] = []
    for title in titles:
        try:
            doc = _fetch_summary(title, lang)
        except requests.RequestException as e:
            logger.debug("Résumé Wikipédia ignoré (%s): %s", title, e)
            continue
        if doc:
            docs.append(doc)
    return docs


def _search_sync(query: str, lang: str, top_n: int) -> list[dict]:
    cleaned = _clean_query(query)
    if cleaned != query.strip():
        logger.info("Requête Wikipédia nettoyée: %r -> %r", query, cleaned)

    languages = [lang]
    if lang != "en":
        languages.append("en")

    seen_titles: set[str] = set()
    docs: list[dict] = []
    for target_lang in languages:
        for doc in _search_lang(cleaned, target_lang, top_n):
            key = f"{target_lang}:{doc['title'].lower()}"
            if key not in seen_titles:
                seen_titles.add(key)
                docs.append(doc)

    return docs


async def wikipedia_presearch(
    query: str, lang: str | None = None, top_n: int | None = None
) -> list[dict]:
    lang = lang or settings.wiki_lang
    top_n = top_n or settings.max_presearch_docs
    loop = asyncio.get_running_loop()
    return await loop.run_in_executor(None, _search_sync, query, lang, top_n)
