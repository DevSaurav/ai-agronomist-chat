"""Knowledge base: ingest Markdown files into Chroma and search them."""
from dataclasses import dataclass
from pathlib import Path

from langchain_chroma import Chroma
from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter

from .config import Settings
from .llm import get_embeddings


@dataclass
class Hit:
    text: str
    source: str
    title: str
    crop: str
    score: float


def _parse_front_matter(raw: str) -> tuple[dict, str]:
    """Tiny front-matter reader: lines like 'crop: tomato' between '---' fences."""
    meta: dict[str, str] = {}
    if raw.startswith("---"):
        _, header, body = raw.split("---", 2)
        for line in header.strip().splitlines():
            if ":" in line:
                key, value = line.split(":", 1)
                meta[key.strip()] = value.strip()
        return meta, body.strip()
    return meta, raw.strip()


class KnowledgeBase:
    def __init__(self, settings: Settings):
        self.settings = settings
        # Separate collection per provider, because embeddings are not compatible.
        self.store = Chroma(
            collection_name=f"kb_{settings.provider}",
            embedding_function=get_embeddings(settings),
            persist_directory=settings.chroma_dir,
            collection_metadata={"hnsw:space": "cosine"},
        )

    def ingest(self) -> int:
        """Re-index every .md file in the knowledge-base folder. Returns chunk count."""
        splitter = RecursiveCharacterTextSplitter(chunk_size=800, chunk_overlap=100)
        chunks: list[Document] = []
        for path in sorted(Path(self.settings.kb_dir).glob("*.md")):
            meta, body = _parse_front_matter(path.read_text(encoding="utf-8"))
            for i, piece in enumerate(splitter.split_text(body)):
                chunks.append(
                    Document(
                        page_content=piece,
                        metadata={
                            "source": path.name,
                            "title": meta.get("title", path.stem),
                            "crop": meta.get("crop", "general").lower(),
                            "region": meta.get("region", ""),
                            "chunk": i,
                        },
                    )
                )
        # Start clean so deleted files disappear from the index.
        existing = self.store.get()
        if existing.get("ids"):
            self.store.delete(ids=existing["ids"])
        if chunks:
            ids = [f"{c.metadata['source']}-{c.metadata['chunk']}" for c in chunks]
            self.store.add_documents(chunks, ids=ids)
        return len(chunks)

    def search(self, question: str, crop: str | None = None) -> list[Hit]:
        """Top chunks for the question, filtered to the crop (plus 'general' docs)."""
        flt = None
        if crop:
            flt = {"crop": {"$in": [crop.lower(), "general"]}}
        results = self.store.similarity_search_with_relevance_scores(
            question, k=self.settings.retrieval_k, filter=flt
        )
        return [
            Hit(
                text=doc.page_content,
                source=doc.metadata.get("source", ""),
                title=doc.metadata.get("title", ""),
                crop=doc.metadata.get("crop", ""),
                score=float(score),
            )
            for doc, score in results
        ]
