from types import SimpleNamespace

import pytest

from app.agents.base import nodes
from scripts.ingestion import legal


def test_split_article_into_numbered_clauses_keeps_hierarchy():
    article = {
        "document_id": "law-1",
        "document_name": "Luật mẫu",
        "chapter_number": "I",
        "chapter_title": "Quy định chung",
        "section_number": None,
        "section_title": None,
        "article_number": 1,
        "article_title": "Phạm vi điều chỉnh",
        "content": "Câu dẫn.\n1. Nội dung khoản một.\n2. Nội dung khoản hai.",
        "page_start": 1,
        "page_end": 1,
    }

    chunks = legal.split_article_into_clauses(article)

    assert [chunk["clause_number"] for chunk in chunks] == [1, 2]
    assert chunks[0]["parent_id"] == "law-1:article:1"
    assert chunks[0]["text"].startswith("Chương I. Quy định chung\nĐiều 1.")
    assert "Câu dẫn." in chunks[1]["content"]


def test_search_legal_uses_notebook_vector_names_and_maps_evidence(monkeypatch):
    captured = {}

    class Vector:
        def __init__(self):
            self.indices = _Array([1, 3])
            self.values = _Array([0.4, 0.6])

        def tolist(self):
            return [0.1, 0.2]

    class DenseModel:
        def query_embed(self, _query):
            return iter([Vector()])

    class SparseModel:
        def query_embed(self, _query):
            return iter([Vector()])

    class Client:
        def query_points(self, **kwargs):
            captured.update(kwargs)
            return SimpleNamespace(points=[SimpleNamespace(
                id="point-1", score=0.75,
                payload={
                    "document_id": "law-1", "document_name": "Luật mẫu",
                    "article_number": 2, "clause_number": 1,
                    "text": "Điều 2. Nội dung",
                },
            )])

    monkeypatch.setattr(legal, "_get_client", lambda: Client())
    monkeypatch.setattr(legal, "_get_models", lambda: (DenseModel(), SparseModel()))

    results = legal.search_legal("điều kiện kết hôn", top_k=3)

    assert [prefetch.using for prefetch in captured["prefetch"]] == ["dense", "bm25"]
    assert captured["collection_name"] == legal.COLLECTION_NAME
    assert results[0]["title"] == "Luật mẫu - Điều 2, khoản 1"
    assert results[0]["passage"] == "Điều 2. Nội dung"


class _Array(list):
    def tolist(self):
        return list(self)


@pytest.mark.asyncio
async def test_legal_node_runs_search_off_event_loop_and_emits_result(monkeypatch):
    captured = {}
    events = []

    def fake_search(query, top_k, filters):
        captured.update(query=query, top_k=top_k, filters=filters)
        return [{"source_type": "legal", "passage": "Nội dung"}]

    async def fake_emit(event):
        events.append(event)

    monkeypatch.setattr(nodes, "search_legal", fake_search)
    monkeypatch.setattr(nodes, "emit", fake_emit)
    result = await nodes.legal_retrieval({
        "rewritten_query": "Điều kiện kết hôn",
        "entities": {"legal_metadata_filter": {"article_number": 8}},
    })

    assert captured == {
        "query": "Điều kiện kết hôn", "top_k": 8,
        "filters": {"article_number": 8},
    }
    assert result["legal_results"][0]["passage"] == "Nội dung"
    assert [event.type for event in events] == ["progress", "result"]
