from pathlib import Path
import re
import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
import httpx
from openai import OpenAIError
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from app.ai.embeddings import embed_texts
from app.core.config import get_settings
from app.dependencies import AuthContext, CurrentAuth, DbSession, require_roles
from app.models import Document, DocumentChunk, KnowledgeBase
from app.schemas_knowledge import (
    DocumentRead,
    FAQIngestRequest,
    KnowledgeBaseCreate,
    KnowledgeBaseRead,
    KnowledgeSearchRequest,
    KnowledgeSearchResult,
    WebsiteIngestRequest,
)
from app.services.documents import (
    SUPPORTED_EXTENSIONS,
    chunk_text,
    extract_file_text,
    fetch_website_text,
)

router = APIRouter(prefix="/knowledge", tags=["knowledge"])
EditorAuth = Annotated[
    AuthContext,
    Depends(require_roles("organization_admin", "support_manager")),
]


def _get_knowledge_base(db: DbSession, knowledge_base_id: str, organization_id: str) -> KnowledgeBase:
    knowledge_base = db.scalar(
        select(KnowledgeBase).where(
            KnowledgeBase.id == knowledge_base_id,
            KnowledgeBase.organization_id == organization_id,
        )
    )
    if knowledge_base is None:
        raise HTTPException(status_code=404, detail="Knowledge base not found")
    return knowledge_base


def _index_document(
    db: DbSession,
    document: Document,
    text: str,
) -> Document:
    chunks = chunk_text(text)
    if not chunks:
        document.status = "error"
        document.error_message = "No readable text was found in the source"
        db.commit()
        raise HTTPException(status_code=422, detail=document.error_message)
    try:
        vectors = embed_texts(chunks)
    except OpenAIError as exc:
        document.status = "error"
        document.error_message = "Embedding provider failed; retry indexing after checking provider status"
        db.commit()
        raise HTTPException(status_code=502, detail=document.error_message) from exc

    db.add_all(
        [
            DocumentChunk(
                organization_id=document.organization_id,
                document_id=document.id,
                content=content,
                embedding=vector,
                source_metadata={"chunk_index": index},
            )
            for index, (content, vector) in enumerate(zip(chunks, vectors, strict=True))
        ]
    )
    document.status = "ready"
    document.chunk_count = len(chunks)
    document.error_message = None
    db.commit()
    db.refresh(document)
    return document


def _create_document(
    db: DbSession,
    organization_id: str,
    knowledge_base_id: str,
    file_name: str,
    source_type: str,
    text: str,
    source_url: str | None = None,
    storage_key: str | None = None,
) -> Document:
    document = Document(
        organization_id=organization_id,
        knowledge_base_id=knowledge_base_id,
        file_name=file_name,
        source_type=source_type,
        source_url=source_url,
        storage_key=storage_key,
        status="processing",
    )
    db.add(document)
    db.flush()
    return _index_document(db, document, text)


@router.get("/bases", response_model=list[KnowledgeBaseRead])
def list_knowledge_bases(auth: CurrentAuth, db: DbSession) -> list[KnowledgeBase]:
    return list(
        db.scalars(
            select(KnowledgeBase)
            .where(KnowledgeBase.organization_id == auth.organization_id)
            .order_by(KnowledgeBase.created_at.desc())
        )
    )


@router.post("/bases", response_model=KnowledgeBaseRead, status_code=status.HTTP_201_CREATED)
def create_knowledge_base(
    payload: KnowledgeBaseCreate,
    auth: EditorAuth,
    db: DbSession,
) -> KnowledgeBase:
    knowledge_base = KnowledgeBase(
        organization_id=auth.organization_id,
        name=payload.name.strip(),
    )
    db.add(knowledge_base)
    db.commit()
    db.refresh(knowledge_base)
    return knowledge_base


@router.get("/documents", response_model=list[DocumentRead])
def list_documents(
    auth: CurrentAuth,
    db: DbSession,
    knowledge_base_id: str | None = None,
) -> list[Document]:
    statement = select(Document).where(Document.organization_id == auth.organization_id)
    if knowledge_base_id:
        _get_knowledge_base(db, knowledge_base_id, auth.organization_id)
        statement = statement.where(Document.knowledge_base_id == knowledge_base_id)
    return list(db.scalars(statement.order_by(Document.created_at.desc())))


@router.post("/documents", response_model=DocumentRead, status_code=status.HTTP_201_CREATED)
def upload_document(
    auth: EditorAuth,
    db: DbSession,
    knowledge_base_id: str,
    file: Annotated[UploadFile, File()],
) -> Document:
    _get_knowledge_base(db, knowledge_base_id, auth.organization_id)
    original_name = Path((file.filename or "upload").replace("\\", "/")).name
    extension = Path(original_name).suffix.lower()
    if extension not in SUPPORTED_EXTENSIONS:
        raise HTTPException(status_code=415, detail="Only PDF, DOCX, TXT, Markdown, and CSV are supported")
    settings = get_settings()
    data = file.file.read(settings.max_upload_bytes + 1)
    if len(data) > settings.max_upload_bytes:
        raise HTTPException(status_code=413, detail="Uploaded file exceeds the configured size limit")
    try:
        text = extract_file_text(original_name, data)
    except (ValueError, OSError) as exc:
        raise HTTPException(status_code=422, detail="The uploaded document could not be extracted") from exc

    storage_key = f"{uuid.uuid4()}{extension}"
    upload_directory = Path(settings.upload_dir)
    upload_directory.mkdir(parents=True, exist_ok=True)
    (upload_directory / storage_key).write_bytes(data)
    try:
        return _create_document(
            db,
            auth.organization_id,
            knowledge_base_id,
            original_name,
            extension.lstrip("."),
            text,
            storage_key=storage_key,
        )
    except (HTTPException, SQLAlchemyError):
        (upload_directory / storage_key).unlink(missing_ok=True)
        raise


@router.post("/websites", response_model=DocumentRead, status_code=status.HTTP_201_CREATED)
def ingest_website(
    payload: WebsiteIngestRequest,
    auth: EditorAuth,
    db: DbSession,
) -> Document:
    _get_knowledge_base(db, payload.knowledge_base_id, auth.organization_id)
    url = str(payload.url)
    try:
        text = fetch_website_text(url)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=502, detail="The website could not be retrieved") from exc
    return _create_document(
        db,
        auth.organization_id,
        payload.knowledge_base_id,
        url,
        "website",
        text,
        source_url=url,
    )


@router.post("/faqs", response_model=DocumentRead, status_code=status.HTTP_201_CREATED)
def ingest_faqs(
    payload: FAQIngestRequest,
    auth: EditorAuth,
    db: DbSession,
) -> Document:
    _get_knowledge_base(db, payload.knowledge_base_id, auth.organization_id)
    text = "\n\n".join(f"Q: {item.question}\nA: {item.answer}" for item in payload.items)
    return _create_document(
        db,
        auth.organization_id,
        payload.knowledge_base_id,
        payload.title,
        "faq",
        text,
    )


@router.delete("/documents/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_document(document_id: str, auth: EditorAuth, db: DbSession) -> None:
    document = db.scalar(
        select(Document).where(
            Document.id == document_id,
            Document.organization_id == auth.organization_id,
        )
    )
    if document is None:
        raise HTTPException(status_code=404, detail="Document not found")
    storage_key = document.storage_key
    db.delete(document)
    db.commit()
    if storage_key:
        path = Path(get_settings().upload_dir) / storage_key
        path.unlink(missing_ok=True)


@router.post("/search", response_model=list[KnowledgeSearchResult])
def search_knowledge(
    payload: KnowledgeSearchRequest,
    auth: CurrentAuth,
    db: DbSession,
) -> list[KnowledgeSearchResult]:
    statement = (
        select(DocumentChunk, Document)
        .join(Document, Document.id == DocumentChunk.document_id)
        .where(
            DocumentChunk.organization_id == auth.organization_id,
            Document.organization_id == auth.organization_id,
            Document.status == "ready",
        )
    )
    if payload.knowledge_base_id:
        _get_knowledge_base(db, payload.knowledge_base_id, auth.organization_id)
        statement = statement.where(Document.knowledge_base_id == payload.knowledge_base_id)

    rows = db.execute(statement).all()
    if not rows:
        return []
    settings = get_settings()
    query_vector: list[float] | None = None
    if settings.openai_api_key:
        try:
            query_vector = embed_texts([payload.query])[0]
        except OpenAIError as exc:
            raise HTTPException(status_code=502, detail="Embedding provider could not process the query") from exc

    if query_vector is not None and db.get_bind().dialect.name == "postgresql":
        distance = DocumentChunk.embedding.op("<=>")(query_vector)
        vector_rows = db.execute(
            statement.add_columns(distance.label("distance"))
            .where(DocumentChunk.embedding.is_not(None))
            .order_by(distance)
            .limit(payload.top_k)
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

    query_terms = set(re.findall(r"\w+", payload.query.lower()))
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
        for score, chunk, document in scored[: payload.top_k]
        if score >= 0.05
    ]
