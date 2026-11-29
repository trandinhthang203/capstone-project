"""Chunk, index, and search legal documents in Qdrant.

This module is the script version of ``ingestion_legal.ipynb``.  It keeps the
ingestion and runtime retrieval configuration in one place so vector names,
embedding models, and collection names cannot drift apart.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import uuid
from collections.abc import Iterator, Sequence
from pathlib import Path
from typing import Any

from qdrant_client import QdrantClient, models


DENSE_VECTOR_NAME = "dense"
SPARSE_VECTOR_NAME = "bm25"
SPARSE_MODEL_NAME = "Qdrant/bm25"
COLLECTION_NAME = os.getenv("QDRANT_LEGAL_COLLECTION", "legal_knowledge_hybrid")
DENSE_MODEL_NAME = os.getenv(
    "QDRANT_LEGAL_DENSE_MODEL",
    "intfloat/multilingual-e5-base",
)
PAYLOAD_INDEXES = {
    "parent_id": models.PayloadSchemaType.KEYWORD,
    "document_id": models.PayloadSchemaType.KEYWORD,
    "chapter_number": models.PayloadSchemaType.KEYWORD,
    "section_number": models.PayloadSchemaType.INTEGER,
    "article_number": models.PayloadSchemaType.INTEGER,
    "clause_number": models.PayloadSchemaType.INTEGER,
}
FILTER_FIELDS = frozenset(PAYLOAD_INDEXES)
REQUIRED_CHUNK_FIELDS = {
    "chunk_id", "parent_id", "document_id", "document_name",
    "chapter_number", "chapter_title", "section_number", "section_title",
    "article_number", "article_title", "clause_number", "content",
    "page_start", "page_end", "text",
}

CLAUSE_PATTERN = re.compile(r"^[ \t]*(\d+)\.[ \t]+", re.MULTILINE)
HEADER_FOOTER_PATTERN = re.compile(
    r"^[ \t]*(?:\d+[ \t]+)?CÔNG BÁO/Số[^\n]*$", re.MULTILINE
)
TITLE_CONTINUATION = {
    14: 1, 15: 1, 16: 1, 23: 1, 26: 2, 30: 1, 32: 2, 39: 1,
    41: 1, 49: 1, 57: 1, 60: 1, 66: 1, 67: 1, 77: 1, 79: 1,
    83: 1, 86: 1, 87: 1, 93: 1, 94: 1, 99: 1, 100: 1, 109: 1,
    121: 1, 122: 1, 123: 1, 125: 1, 130: 2,
}

_client: QdrantClient | None = None
_dense_model: Any = None
_sparse_model: Any = None


def _get_client() -> QdrantClient:
    global _client
    if _client is None:
        url = os.getenv("QDRANT_URL", "")
        api_key = os.getenv("QDRANT_API_KEY") or None
        _client = QdrantClient(url=url, api_key=api_key, timeout=60) if url else QdrantClient(":memory:")
    return _client


def _get_models() -> tuple[Any, Any]:
    global _dense_model, _sparse_model
    if _dense_model is None or _sparse_model is None:
        from fastembed import SparseTextEmbedding, TextEmbedding

        _dense_model = TextEmbedding(DENSE_MODEL_NAME)
        _sparse_model = SparseTextEmbedding(SPARSE_MODEL_NAME)
    return _dense_model, _sparse_model


def normalize_text(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def clean_content(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = HEADER_FOOTER_PATTERN.sub("", text)
    return "\n".join(line.strip() for line in text.splitlines() if line.strip())


def preprocess_article(article: dict[str, Any]) -> dict[str, Any]:
    result = article.copy()
    number = int(result["article_number"])
    content = clean_content(str(result["content"]))
    continuation_lines = TITLE_CONTINUATION.get(number, 0)
    if continuation_lines:
        lines = content.splitlines()
        result["article_title"] = normalize_text(
            f'{result["article_title"]} {" ".join(lines[:continuation_lines])}'
        )
        content = "\n".join(lines[continuation_lines:])
    if number == 133:
        content = content.split("Luật này đã được Quốc hội", 1)[0].strip()
    result["content"] = content
    return result


def _enrich_context(chunk: dict[str, Any]) -> str:
    parts: list[str] = []
    if chunk.get("chapter_title"):
        parts.append(f'Chương {chunk["chapter_number"]}. {chunk["chapter_title"]}')
    if chunk.get("section_title"):
        parts.append(f'Mục {chunk["section_number"]}. {chunk["section_title"]}')
    parts.append(f'Điều {chunk["article_number"]}. {chunk["article_title"]}')
    parts.append(chunk["content"])
    return "\n".join(parts)


def _create_chunk(
    article: dict[str, Any], clause_number: int | None,
    clause_content: str, article_intro: str = "",
) -> dict[str, Any]:
    parent_id = f'{article["document_id"]}:article:{article["article_number"]}'
    unique_key = parent_id + (f":clause:{clause_number}" if clause_number is not None else "")
    content = "\n".join(
        value for value in (normalize_text(article_intro), normalize_text(clause_content)) if value
    )
    chunk = {
        "chunk_id": str(uuid.uuid5(uuid.NAMESPACE_URL, unique_key)),
        "parent_id": parent_id,
        "document_id": article["document_id"],
        "document_name": article["document_name"],
        "chapter_number": article.get("chapter_number"),
        "chapter_title": article.get("chapter_title"),
        "section_number": article.get("section_number"),
        "section_title": article.get("section_title"),
        "article_number": article["article_number"],
        "article_title": article["article_title"],
        "clause_number": clause_number,
        "content": content,
        "page_start": article.get("page_start"),
        "page_end": article.get("page_end"),
    }
    chunk["text"] = _enrich_context(chunk)
    return chunk


def split_article_into_clauses(article: dict[str, Any]) -> list[dict[str, Any]]:
    article = preprocess_article(article)
    content = str(article["content"]).strip()
    if not content:
        raise ValueError(f'Điều {article["article_number"]} không có nội dung')
    matches = list(CLAUSE_PATTERN.finditer(content))
    if not matches:
        return [_create_chunk(article, None, content)]
    numbers = [int(match.group(1)) for match in matches]
    if numbers != list(range(1, len(matches) + 1)):
        raise ValueError(f'Điều {article["article_number"]} có thứ tự khoản bất thường: {numbers}')
    intro = content[:matches[0].start()].strip()
    return [
        _create_chunk(
            article,
            int(match.group(1)),
            content[match.start():(matches[index + 1].start() if index + 1 < len(matches) else len(content))],
            intro,
        )
        for index, match in enumerate(matches)
    ]


def chunk_document(input_path: str | Path, output_path: str | Path) -> list[dict[str, Any]]:
    with Path(input_path).open(encoding="utf-8") as stream:
        articles = json.load(stream)
    if not isinstance(articles, list) or not articles:
        raise ValueError("JSON đầu vào phải là một danh sách điều luật không rỗng")
    chunks = [chunk for article in articles for chunk in split_article_into_clauses(article)]
    output = Path(output_path)
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", encoding="utf-8") as stream:
        json.dump(chunks, stream, ensure_ascii=False, indent=2)
    return chunks


def load_chunks(path: str | Path) -> list[dict[str, Any]]:
    with Path(path).open(encoding="utf-8") as stream:
        chunks = json.load(stream)
    if not isinstance(chunks, list) or not chunks:
        raise ValueError("JSON chunks phải là một danh sách không rỗng")
    seen: set[str] = set()
    for chunk in chunks:
        missing = REQUIRED_CHUNK_FIELDS - set(chunk)
        if missing:
            raise ValueError(f"Chunk thiếu trường: {', '.join(sorted(missing))}")
        chunk_id = str(uuid.UUID(str(chunk["chunk_id"])))
        if chunk_id in seen:
            raise ValueError(f"chunk_id bị trùng: {chunk_id}")
        if not isinstance(chunk["text"], str) or not chunk["text"].strip():
            raise ValueError(f"Chunk không có text: {chunk_id}")
        seen.add(chunk_id)
    return chunks


def _batches(items: Sequence[Any], size: int) -> Iterator[Sequence[Any]]:
    for start in range(0, len(items), size):
        yield items[start:start + size]


def _ensure_collection(client: QdrantClient, dense_size: int) -> None:
    if not client.collection_exists(COLLECTION_NAME):
        client.create_collection(
            collection_name=COLLECTION_NAME,
            vectors_config={DENSE_VECTOR_NAME: models.VectorParams(size=dense_size, distance=models.Distance.COSINE)},
            sparse_vectors_config={SPARSE_VECTOR_NAME: models.SparseVectorParams(modifier=models.Modifier.IDF)},
        )
    for field, schema in PAYLOAD_INDEXES.items():
        client.create_payload_index(
            collection_name=COLLECTION_NAME, field_name=field,
            field_schema=schema, wait=True,
        )


def index_chunks(chunks: Sequence[dict[str, Any]], batch_size: int = 32) -> dict[str, Any]:
    if batch_size < 1:
        raise ValueError("batch_size phải lớn hơn 0")
    client = _get_client()
    dense_model, sparse_model = _get_models()
    indexed = 0
    collection_ready = False
    for batch in _batches(chunks, batch_size):
        texts = [str(chunk["text"]) for chunk in batch]
        dense_vectors = list(dense_model.passage_embed(texts))
        sparse_vectors = list(sparse_model.passage_embed(texts))
        if not dense_vectors:
            continue
        if not collection_ready:
            _ensure_collection(client, len(dense_vectors[0]))
            collection_ready = True
        points = []
        for chunk, dense, sparse in zip(batch, dense_vectors, sparse_vectors, strict=True):
            payload = {**chunk, "embedding_model": DENSE_MODEL_NAME, "sparse_embedding_model": SPARSE_MODEL_NAME}
            points.append(models.PointStruct(
                id=str(uuid.UUID(str(chunk["chunk_id"]))),
                vector={
                    DENSE_VECTOR_NAME: dense.tolist(),
                    SPARSE_VECTOR_NAME: models.SparseVector(indices=sparse.indices.tolist(), values=sparse.values.tolist()),
                },
                payload=payload,
            ))
        client.upsert(collection_name=COLLECTION_NAME, points=points, wait=True)
        indexed += len(points)
    return {"collection": COLLECTION_NAME, "indexed": indexed}


def _build_filter(filters: dict[str, Any] | None) -> models.Filter | None:
    if not filters:
        return None
    invalid = set(filters) - FILTER_FIELDS
    if invalid:
        raise ValueError(f"Trường lọc pháp lý không hợp lệ: {', '.join(sorted(invalid))}")
    conditions = []
    for field, value in filters.items():
        match = models.MatchAny(any=value) if isinstance(value, list) else models.MatchValue(value=value)
        conditions.append(models.FieldCondition(key=field, match=match))
    return models.Filter(must=conditions)


def search_legal(
    query: str, top_k: int = 8, filters: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    query = query.strip()
    if not query:
        raise ValueError("query không được để trống")
    if top_k < 1:
        raise ValueError("top_k phải lớn hơn 0")
    client = _get_client()
    dense_model, sparse_model = _get_models()
    dense = list(dense_model.query_embed(query))[0]
    sparse = list(sparse_model.query_embed(query))[0]
    result = client.query_points(
        collection_name=COLLECTION_NAME,
        prefetch=[
            models.Prefetch(query=dense.tolist(), using=DENSE_VECTOR_NAME, filter=_build_filter(filters), limit=max(top_k, 50)),
            models.Prefetch(
                query=models.SparseVector(indices=sparse.indices.tolist(), values=sparse.values.tolist()),
                using=SPARSE_VECTOR_NAME, filter=_build_filter(filters), limit=max(top_k, 50),
            ),
        ],
        query=models.FusionQuery(fusion=models.Fusion.RRF),
        limit=top_k, with_payload=True, with_vectors=False,
    )
    evidence = []
    for point in result.points:
        payload = point.payload or {}
        article = payload.get("article_number")
        clause = payload.get("clause_number")
        location = f"Điều {article}" if article is not None else ""
        if clause is not None:
            location += f", khoản {clause}"
        title = " - ".join(filter(None, [str(payload.get("document_name") or "Văn bản pháp luật"), location]))
        evidence.append({
            "source_type": "legal",
            "document_id": str(payload.get("document_id") or point.id),
            "title": title,
            "passage": str(payload.get("text") or payload.get("content") or ""),
            "url": str(payload.get("source_url") or payload.get("url") or ""),
            "score": float(point.score or 0),
            "metadata": payload,
        })
    return evidence


def main() -> int:
    parser = argparse.ArgumentParser(description="Chunk/index/search dữ liệu văn bản pháp luật")
    commands = parser.add_subparsers(dest="command", required=True)
    chunk_parser = commands.add_parser("chunk")
    chunk_parser.add_argument("input", type=Path)
    chunk_parser.add_argument("output", type=Path)
    index_parser = commands.add_parser("index")
    index_parser.add_argument("input", type=Path)
    index_parser.add_argument("--batch-size", type=int, default=32)
    search_parser = commands.add_parser("search")
    search_parser.add_argument("query")
    search_parser.add_argument("--top-k", type=int, default=8)
    args = parser.parse_args()
    if args.command == "chunk":
        print({"chunks": len(chunk_document(args.input, args.output)), "output": str(args.output)})
    elif args.command == "index":
        print(index_chunks(load_chunks(args.input), args.batch_size))
    else:
        print(json.dumps(search_legal(args.query, args.top_k), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
