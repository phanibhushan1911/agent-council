from __future__ import annotations

import re
from html import unescape
from urllib.parse import urlparse

import httpx

from app.schemas import SourceItem


def _is_http_url(url: str) -> bool:
    parsed = urlparse(url)
    return parsed.scheme in {"http", "https"} and bool(parsed.netloc)


def _strip_html(html: str) -> str:
    no_scripts = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", html, flags=re.IGNORECASE | re.DOTALL)
    no_tags = re.sub(r"<[^>]+>", " ", no_scripts)
    compact = re.sub(r"\s+", " ", no_tags)
    return unescape(compact).strip()


async def collect_sources(
    *,
    searxng_base_url: str,
    query: str,
    num_results: int,
    timeout_seconds: float,
    max_source_chars: int,
) -> list[SourceItem]:
    async with httpx.AsyncClient(timeout=httpx.Timeout(timeout_seconds)) as client:
        search_response = await client.get(
            f"{searxng_base_url.rstrip('/')}/search",
            params={"q": query, "format": "json"},
        )
        search_response.raise_for_status()
        payload = search_response.json()
        candidates = payload.get("results", [])
        sources: list[SourceItem] = []
        for candidate in candidates:
            if len(sources) >= num_results:
                break
            url = str(candidate.get("url", "")).strip()
            if not _is_http_url(url):
                continue
            title = str(candidate.get("title", "")).strip() or url
            snippet = str(candidate.get("content", "")).strip()
            extracted = await _fetch_source_excerpt(
                client=client,
                url=url,
                timeout_seconds=timeout_seconds,
                max_chars=max_source_chars,
            )
            combined = (snippet + " " + extracted).strip()
            if not combined:
                combined = "No excerpt available."
            sources.append(
                SourceItem(
                    id=f"S{len(sources) + 1}",
                    title=title[:200],
                    url=url,
                    snippet=combined[:max_source_chars],
                )
            )
        return sources


async def _fetch_source_excerpt(
    *,
    client: httpx.AsyncClient,
    url: str,
    timeout_seconds: float,
    max_chars: int,
) -> str:
    try:
        response = await client.get(
            url,
            timeout=httpx.Timeout(timeout_seconds),
            follow_redirects=True,
            headers={"User-Agent": "AgentCouncil/0.1 (+local)"},
        )
        if response.status_code >= 400:
            return ""
        content_type = response.headers.get("content-type", "").lower()
        body = response.text[:250000]
        if "html" in content_type or "<html" in body[:500].lower():
            text = _strip_html(body)
        else:
            text = re.sub(r"\s+", " ", body).strip()
        return text[:max_chars]
    except Exception:
        return ""
