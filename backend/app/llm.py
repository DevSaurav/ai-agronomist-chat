"""Model providers. One setting (PROVIDER) switches local, cloud or fake models."""
import hashlib
import math
import re

from langchain_core.embeddings import Embeddings
from langchain_core.messages import AIMessage
from langchain_core.runnables import RunnableLambda

from .config import Settings


class HashEmbeddings(Embeddings):
    """Deterministic bag-of-words embeddings. Offline, for tests and demos only."""

    def __init__(self, dim: int = 256):
        self.dim = dim

    def _embed(self, text: str) -> list[float]:
        vec = [0.0] * self.dim
        for token in re.findall(r"[a-z0-9]+", text.lower()):
            if len(token) < 3:
                continue
            idx = int(hashlib.md5(token.encode()).hexdigest(), 16) % self.dim
            vec[idx] += 1.0
        norm = math.sqrt(sum(v * v for v in vec)) or 1.0
        return [v / norm for v in vec]

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self._embed(t) for t in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._embed(text)


def _fake_chat(prompt) -> AIMessage:
    """Stand-in chat model: answers 'YES' to grading prompts, else echoes the context."""
    text = prompt.to_string() if hasattr(prompt, "to_string") else str(prompt)
    if "Answer YES or NO" in text:
        return AIMessage(content="YES")
    if "Write one short web search query" in text:
        question = text.split("Question:")[-1].strip().splitlines()[0]
        return AIMessage(content=question)
    context = text.split("Context:")[-1].split("Question:")[0].strip()
    first = context.splitlines()[0] if context else "no context"
    return AIMessage(
        content=f"(fake model) Based on the sources: {first[:300]} See [1]."
    )


def get_embeddings(settings: Settings) -> Embeddings:
    if settings.provider == "ollama":
        from langchain_ollama import OllamaEmbeddings

        return OllamaEmbeddings(
            model=settings.ollama_embed_model, base_url=settings.ollama_base_url
        )
    if settings.provider == "openai":
        from langchain_openai import OpenAIEmbeddings

        return OpenAIEmbeddings(
            model=settings.openai_embed_model, api_key=settings.openai_api_key
        )
    return HashEmbeddings()


def get_llm(settings: Settings):
    if settings.provider == "ollama":
        from langchain_ollama import ChatOllama

        return ChatOllama(
            model=settings.ollama_chat_model,
            base_url=settings.ollama_base_url,
            temperature=0.2,
        )
    if settings.provider == "openai":
        from langchain_openai import ChatOpenAI

        return ChatOpenAI(
            model=settings.openai_chat_model,
            api_key=settings.openai_api_key,
            temperature=0.2,
        )
    return RunnableLambda(_fake_chat)
