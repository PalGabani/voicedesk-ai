import re

from fastapi import HTTPException
from openai import OpenAIError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.embeddings import embed_texts
from app.core.config import get_settings
from app.models import Document, DocumentChunk, KnowledgeBase
from app.schemas_knowledge import KnowledgeSearchResult


def search_tenant_knowledge(
    db: Session,
    organization_id: str,
    query: str,
    knowledge_base_id: str | list[str] | None,
    top_k: int,
) -> list[KnowledgeSearchResult]:
    statement = (
        select(DocumentChunk, Document)
        .join(Document, Document.id == DocumentChunk.document_id)
        .where(
            DocumentChunk.organization_id == organization_id,
            Document.organization_id == organization_id,
            Document.status == "ready",
        )
    )
    if isinstance(knowledge_base_id, list):
        knowledge_bases = set(
            db.scalars(
                select(KnowledgeBase.id).where(
                    KnowledgeBase.id.in_(knowledge_base_id),
                    KnowledgeBase.organization_id == organization_id,
                )
            )
        )
        if knowledge_bases != set(knowledge_base_id):
            raise HTTPException(status_code=404, detail="Knowledge base not found")
        statement = statement.where(Document.knowledge_base_id.in_(knowledge_base_id))
    elif knowledge_base_id:
        knowledge_base = db.scalar(
            select(KnowledgeBase.id).where(
                KnowledgeBase.id == knowledge_base_id,
                KnowledgeBase.organization_id == organization_id,
            )
        )
        if knowledge_base is None:
            raise HTTPException(status_code=404, detail="Knowledge base not found")
        statement = statement.where(Document.knowledge_base_id == knowledge_base_id)

    rows = db.execute(statement).all()
    if not rows:
        return []
    settings = get_settings()
    query_vector: list[float] | None = None
    if settings.openai_api_key:
        try:
            query_vector = embed_texts([query])[0]
        except OpenAIError as exc:
            raise HTTPException(status_code=502, detail="Embedding provider could not process the query") from exc

    if query_vector is not None and db.get_bind().dialect.name == "postgresql":
        distance = DocumentChunk.embedding.op("<=>")(query_vector)
        vector_rows = db.execute(
            statement.add_columns(distance.label("distance"))
            .where(DocumentChunk.embedding.is_not(None))
            .order_by(distance)
            .limit(top_k)
        ).all()
        results = [
            KnowledgeSearchResult(
                document_id=document.id,
                document_name=document.file_name,
                content=chunk.content,
                score=max(0.0, 1.0 - float(distance_value)),
                source_url=document.source_url,
            )
            for chunk, document, distance_value in vector_rows
        ]
        return [result for result in results if result.score >= 0.15]

    query_terms = set(re.findall(r"\w+", query.lower()))
    scored: list[tuple[float, DocumentChunk, Document]] = []
    for chunk, document in rows:
        if query_vector is not None and chunk.embedding:
            dot = sum(left * right for left, right in zip(query_vector, chunk.embedding, strict=True))
            norm_left = sum(value * value for value in query_vector) ** 0.5
            norm_right = sum(value * value for value in chunk.embedding) ** 0.5
            score = dot / (norm_left * norm_right) if norm_left and norm_right else 0.0
        else:
            terms = set(re.findall(r"\w+", chunk.content.lower()))
            score = len(query_terms & terms) / max(len(query_terms), 1)
        scored.append((score, chunk, document))

    scored.sort(key=lambda result: result[0], reverse=True)
    return [
        KnowledgeSearchResult(
            document_id=document.id,
            document_name=document.file_name,
            content=chunk.content,
            score=score,
            source_url=document.source_url,
        )
        for score, chunk, document in scored[:top_k]
        if score >= 0.05
    ]
