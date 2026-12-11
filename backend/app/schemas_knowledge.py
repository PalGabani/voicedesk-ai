from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, HttpUrl


class KnowledgeBaseCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)


class KnowledgeBaseRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    created_at: datetime


class DocumentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    knowledge_base_id: str
    file_name: str
    source_type: str
    source_url: str | None
    status: str
    error_message: str | None
    chunk_count: int
    created_at: datetime


class WebsiteIngestRequest(BaseModel):
    knowledge_base_id: str
    url: HttpUrl


class FAQItem(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    answer: str = Field(min_length=1, max_length=6000)


class FAQIngestRequest(BaseModel):
    knowledge_base_id: str
    title: str = Field(min_length=2, max_length=160)
    items: list[FAQItem] = Field(min_length=1, max_length=100)


class KnowledgeSearchRequest(BaseModel):
    query: str = Field(min_length=2, max_length=2000)
    knowledge_base_id: str | None = None
    top_k: int = Field(default=5, ge=1, le=10)


class KnowledgeSearchResult(BaseModel):
    document_id: str
    document_name: str
    content: str
    score: float
    source_url: str | None
