from pathlib import Path

import pytest

from app.agent import Agent
from app.config import Settings
from app.kb import KnowledgeBase
from app.llm import get_llm
from app.websearch import WebResearcher

KB_DIR = Path(__file__).resolve().parents[1] / "kb_docs"


class FakeSearch:
    """Search provider that returns fixed results, so tests never touch the internet."""

    def __init__(self, results):
        self.results = results
        self.queries = []

    def search(self, query, max_results=10):
        self.queries.append(query)
        return self.results


GOOD = {
    "title": "Hand pollinating pumpkins",
    "url": "https://www.agric.wa.gov.au/pumpkin-pollination",
    "snippet": "Pollinate pumpkin flowers by hand in the morning.",
}
BAD = {
    "title": "Random blog",
    "url": "https://blog.example.com/pumpkins",
    "snippet": "Buy my miracle spray.",
}


@pytest.fixture
def settings(tmp_path):
    return Settings(
        provider="fake",
        chroma_dir=str(tmp_path / "chroma"),
        db_path=str(tmp_path / "app.db"),
        kb_dir=str(KB_DIR),
        _env_file=None,
    )


@pytest.fixture
def kb(settings):
    kb = KnowledgeBase(settings)
    kb.ingest()
    return kb


@pytest.fixture
def make_agent(settings, kb):
    def _make(results):
        llm = get_llm(settings)
        search = FakeSearch(results)
        researcher = WebResearcher(settings, llm, provider=search, fetcher=lambda url: f"Page text for {url}")
        return Agent(settings, kb, llm, researcher), search

    return _make
