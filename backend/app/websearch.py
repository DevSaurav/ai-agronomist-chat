"""Agentic web search, used whenever RAG over the knowledge base fails.

The researcher rewrites the question into a query, searches, keeps only
allow-listed domains, reads the pages, asks the model whether each page helps,
and repeats for a few rounds. It never fetches private or local addresses.
"""
import ipaddress
import re
import socket
import time
from typing import Protocol
from urllib.parse import urlparse

import httpx
from langchain_core.prompts import ChatPromptTemplate

from .config import Settings
from .kb import Hit


class SearchProvider(Protocol):
    def search(self, query: str, max_results: int = 10) -> list[dict]:
        """Return dicts with 'title', 'url', 'snippet'."""


class DuckDuckGoSearch:
    """No API key needed. Needs internet access."""

    def search(self, query: str, max_results: int = 10) -> list[dict]:
        from ddgs import DDGS

        rows = DDGS().text(query, region="au-en", max_results=max_results)
        return [
            {"title": r.get("title", ""), "url": r.get("href", ""), "snippet": r.get("body", "")}
            for r in rows
        ]


class TavilySearch:
    def __init__(self, api_key: str, timeout: float = 10.0):
        self.api_key = api_key
        self.timeout = timeout

    def search(self, query: str, max_results: int = 10) -> list[dict]:
        resp = httpx.post(
            "https://api.tavily.com/search",
            json={"api_key": self.api_key, "query": query, "max_results": max_results},
            timeout=self.timeout,
        )
        resp.raise_for_status()
        return [
            {"title": r.get("title", ""), "url": r.get("url", ""), "snippet": r.get("content", "")}
            for r in resp.json().get("results", [])
        ]


def make_search_provider(settings: Settings) -> SearchProvider:
    if settings.tavily_api_key:
        return TavilySearch(settings.tavily_api_key)
    return DuckDuckGoSearch()


def is_allowed(url: str, allowed_domains: list[str]) -> bool:
    host = (urlparse(url).hostname or "").lower()
    return any(host == d or host.endswith("." + d) for d in allowed_domains)


def is_public_http_url(url: str) -> bool:
    """Block non-http(s) schemes and private, loopback or link-local addresses (SSRF)."""
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        return False
    try:
        for info in socket.getaddrinfo(parsed.hostname, None):
            ip = ipaddress.ip_address(info[4][0])
            if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved:
                return False
    except (socket.gaierror, ValueError):
        return False
    return True


def fetch_text(url: str, timeout: float = 6.0, limit: int = 3000) -> str:
    """Download a page and return plain text (first `limit` characters)."""
    if not is_public_http_url(url):
        return ""
    try:
        resp = httpx.get(url, timeout=timeout, follow_redirects=False)
        if resp.status_code != 200 or "text" not in resp.headers.get("content-type", ""):
            return ""
        html = resp.text[:300_000]
    except httpx.HTTPError:
        return ""
    html = re.sub(r"(?is)<(script|style|nav|footer|header)[^>]*>.*?</\1>", " ", html)
    text = re.sub(r"(?s)<[^>]+>", " ", html)
    return re.sub(r"\s+", " ", text).strip()[:limit]


REWRITE = ChatPromptTemplate.from_template(
    "Write one short web search query (max 12 words) to find reliable agronomy advice "
    "for a small plot holder in Australia. Crop: {crop}. Previous queries tried: {tried}.\n"
    "Question: {question}"
)
GRADE = ChatPromptTemplate.from_template(
    "Does this web page text help answer the farmer's question? Answer YES or NO.\n"
    "Question: {question}\nPage text: {page}"
)


class WebResearcher:
    def __init__(self, settings: Settings, llm, provider: SearchProvider | None = None, fetcher=None):
        self.settings = settings
        self.llm = llm
        self.provider = provider or make_search_provider(settings)
        self.fetcher = fetcher or fetch_text

    def _text(self, message) -> str:
        return (getattr(message, "content", message) or "").strip()

    def run(self, question: str, crop: str) -> list[Hit]:
        deadline = time.monotonic() + self.settings.web_timeout_seconds
        tried: list[str] = []
        kept: list[Hit] = []
        seen: set[str] = set()

        for _ in range(self.settings.web_max_rounds):
            if time.monotonic() > deadline:
                break
            query = self._text(
                (REWRITE | self.llm).invoke(
                    {"crop": crop or "any", "tried": "; ".join(tried) or "none", "question": question}
                )
            ).strip('"')[:200]
            if not query or query in tried:
                break
            tried.append(query)
            try:
                results = self.provider.search(query, max_results=10)
            except Exception:  # network or provider failure: treat as no results
                break
            for r in results:
                url = r.get("url", "")
                if url in seen or not is_allowed(url, self.settings.allowed_domains):
                    continue
                seen.add(url)
                page = self.fetcher(url) or r.get("snippet", "")
                if not page:
                    continue
                verdict = self._text((GRADE | self.llm).invoke({"question": question, "page": page[:1500]}))
                if verdict.upper().startswith("YES"):
                    kept.append(Hit(text=page, source=url, title=r.get("title", url), crop="web", score=0.5))
                if len(kept) >= 3 or time.monotonic() > deadline:
                    break
            if len(kept) >= 2:
                break
        return kept
