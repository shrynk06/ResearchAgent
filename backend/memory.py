"""
ChromaDB memory layer (LOCAL — no API costs)

Uses SentenceTransformers instead of OpenAI embeddings.
"""

import hashlib
import logging
import time

import chromadb
from sentence_transformers import SentenceTransformer

logger = logging.getLogger(__name__)

CHROMA_PATH = "./chroma_db"
COLLECTION  = "research_memory"

# Distance thresholds (cosine distance: 0 = identical, 1 = orthogonal)
#
# NOVELTY_THRESHOLD: if the closest stored doc is further than this,
#   the question is considered novel → go to web or LLM.
#   Must be LESS than MAX_DISTANCE.
#
# MAX_DISTANCE: when building the results list, discard any doc
#   whose distance exceeds this (too weakly related to be useful).
NOVELTY_THRESHOLD = 0.35
MAX_DISTANCE      = 0.60
assert NOVELTY_THRESHOLD < MAX_DISTANCE, (
    f"NOVELTY_THRESHOLD must be < MAX_DISTANCE; got {NOVELTY_THRESHOLD} >= {MAX_DISTANCE}"
)


# ── Singletons ────────────────────────────────────────────────────────────────
# Create client + collection ONCE at import time instead of on every call.
# Previously _get_collection() instantiated a new PersistentClient per request,
# which is slow and risks SQLite file-locking under concurrent load.

from typing import Optional

_chroma_client: Optional[chromadb.PersistentClient] = None
_collection: Optional[chromadb.Collection] = None
_model: Optional[SentenceTransformer] = None


def _get_model() -> SentenceTransformer:
    global _model
    if _model is None:
        _model = SentenceTransformer("all-MiniLM-L6-v2")
    return _model


def _get_collection() -> chromadb.Collection:
    global _chroma_client, _collection
    if _collection is None:
        _chroma_client = chromadb.PersistentClient(path=CHROMA_PATH)
        _collection = _chroma_client.get_or_create_collection(
            name=COLLECTION,
            metadata={"hnsw:space": "cosine"},
        )
        logger.info("ChromaDB collection '%s' opened at %s", COLLECTION, CHROMA_PATH)
    return _collection


# ── Embedding ─────────────────────────────────────────────────────────────────

def _embed(text: str) -> list[float]:
    return _get_model().encode(text).tolist()


# ── Novelty check ─────────────────────────────────────────────────────────────

def check_novelty(question: str) -> tuple[bool, list[dict]]:
    """
    Returns (is_novel, existing_results).

    is_novel=True  → no close match found; caller should fetch fresh content.
    is_novel=False → similar content exists; existing_results is non-empty.
    """
    try:
        collection = _get_collection()

        if collection.count() == 0:
            return True, []

        query_embedding = _embed(question)

        results = collection.query(
            query_embeddings=[query_embedding],
            n_results=3,
            include=["documents", "metadatas", "distances"],
        )

        docs      = results["documents"][0]
        metadatas = results["metadatas"][0]
        distances = results["distances"][0]

        if not docs:
            return True, []

        if distances[0] > NOVELTY_THRESHOLD:
            return True, []

        existing = []
        for doc, meta, dist in zip(docs, metadatas, distances):
            if dist > MAX_DISTANCE:
                continue
            existing.append({
                "content": doc,
                "topic": meta.get("topic", "unknown"),
                "relevance": round((1 - dist) * 100, 1),
            })

        return False, existing

    except Exception:
        logger.exception("ChromaDB novelty check failed; treating question as novel")
        return True, []


# ── Query memory ──────────────────────────────────────────────────────────────

def query_memory(question: str, n_results: int = 3) -> list[dict]:
    try:
        collection = _get_collection()

        if collection.count() == 0:
            return []

        query_embedding = _embed(question)

        results = collection.query(
            query_embeddings=[query_embedding],
            n_results=n_results,
            include=["documents", "metadatas", "distances"],
        )

        output = []
        for doc, meta, dist in zip(
            results["documents"][0],
            results["metadatas"][0],
            results["distances"][0],
        ):
            if dist > MAX_DISTANCE:
                continue
            output.append({
                "content": doc,
                "topic": meta.get("topic", "unknown"),
                "relevance": round((1 - dist) * 100, 1),
            })

        return output

    except Exception:
        logger.exception("ChromaDB query failed for question: %r", question[:80])
        return []


# ── Save to memory ────────────────────────────────────────────────────────────

def save_to_memory(topic: str, content: str) -> str:
    try:
        collection = _get_collection()

        topic = topic.strip().lower()[:100]

        # Stable ID based on content, not time — prevents duplicate saves
        doc_id = hashlib.md5(
            f"{topic}{content[:200]}".encode()
        ).hexdigest()

        # Skip if already stored
        if collection.get(ids=[doc_id])["ids"]:
            logger.info("ChromaDB: duplicate skipped for topic %r (id: %s)", topic[:50], doc_id[:8])
            return doc_id

        embedding = _embed(f"{topic}\n\n{content[:1000]}")

        collection.add(
            ids=[doc_id],
            embeddings=[embedding],
            documents=[content],
            metadatas=[{
                "topic": topic,
                "timestamp": str(time.time()),
            }],
        )

        logger.info("ChromaDB: saved topic %r (id: %s)", topic[:50], doc_id[:8])
        return doc_id

    except Exception:
        logger.exception("ChromaDB save failed for topic: %r", topic[:50])
        return ""