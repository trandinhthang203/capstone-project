"""Retrieval helpers used outside graph nodes.

Legal indexing/search lives in ``scripts.ingestion.legal`` so ingestion and
runtime always share the same Qdrant configuration.
"""

from __future__ import annotations

import asyncio
from typing import Any

from sqlalchemy.orm import joinedload

from app.db.session import SessionLocal
from app.models.procedure import Procedure
from app.models.procedure_group import ProcedureGroup, ProcedureGroupStatus
from scripts.ingestion.legal import search_legal


def _details(code: str, role: str) -> list[dict[str, Any]]:
    with SessionLocal() as db:
        query = (
            db.query(Procedure)
            .join(ProcedureGroup)
            .options(joinedload(Procedure.procedure_group))
            .filter(ProcedureGroup.code == code)
        )
        if role.upper() not in {"EDITOR", "ADMIN"}:
            query = query.filter(ProcedureGroup.status == ProcedureGroupStatus.PUBLISHED)
        rows = query.order_by(Procedure.updated_at.desc()).limit(2).all()
        return [
            {
                "source_type": "procedure",
                "document_id": str(row.id),
                "procedure_code": row.procedure_group.code,
                "title": row.name,
                "passage": "\n".join(
                    filter(None, [row.description, row.steps, row.requirements, row.results])
                ),
                "url": row.page_url or row.procedure_group.page_url or "",
                "metadata": {"field": row.field, "authority": row.executing_authority},
            }
            for row in rows
        ]


async def retrieve_procedures(
    query: str, role: str, top_k: int = 5,
) -> list[dict[str, Any]]:
    from scripts.ingestion.indexing import search_procedures

    filters = None if role.upper() in {"EDITOR", "ADMIN"} else {"status": "published"}
    hits = await asyncio.to_thread(search_procedures, query, top_k, filters)
    groups = await asyncio.gather(
        *(asyncio.to_thread(_details, str(hit["code"]), role) for hit in hits if hit.get("code"))
    )
    scores = {str(hit.get("code")): float(hit.get("score") or 0) for hit in hits}
    evidence = [item for group in groups for item in group]
    for item in evidence:
        item["score"] = scores.get(item["procedure_code"], 0)
    return evidence[:top_k]


async def retrieve_legal(
    query: str, entities: dict[str, Any], top_k: int = 8,
) -> list[dict[str, Any]]:
    filters = entities.get("legal_metadata_filter") if isinstance(entities, dict) else None
    return await asyncio.to_thread(search_legal, query, top_k, filters)
