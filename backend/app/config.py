"""Settings, read from environment variables or a .env file."""
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # "ollama" = local models, "openai" = cloud, "fake" = offline tests and demos
    provider: str = "fake"

    ollama_base_url: str = "http://localhost:11434"
    ollama_chat_model: str = "llama3.1:8b"
    ollama_embed_model: str = "nomic-embed-text"

    openai_api_key: str = ""
    openai_chat_model: str = "gpt-4o-mini"
    openai_embed_model: str = "text-embedding-3-small"

    chroma_dir: str = "./data/chroma"
    kb_dir: str = "./kb_docs"
    db_path: str = "./data/app.db"

    # RAG
    retrieval_k: int = 4
    min_similarity: float = 0.25  # below this, RAG counts as failed

    # Agentic web search (used whenever RAG fails)
    web_search_enabled: bool = True
    web_max_rounds: int = 3
    web_timeout_seconds: float = 15.0
    # A result is kept only if its host ends with one of these suffixes.
    web_allowed_domains: str = (
        "gov.au,edu.au,csiro.au,fao.org,cgiar.org,ipm.ucanr.edu,extension.org"
    )
    tavily_api_key: str = ""  # optional; DuckDuckGo is used when empty

    # Security (prototype only: replace with real auth, see README)
    reviewer_key: str = "dev-reviewer"
    cors_origins: str = "http://localhost:5173"

    @property
    def allowed_domains(self) -> list[str]:
        return [d.strip().lower() for d in self.web_allowed_domains.split(",") if d.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
