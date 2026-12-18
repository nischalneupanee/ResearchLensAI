import uuid
from datetime import datetime
from pydantic import BaseModel, ConfigDict


class DocumentVersionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    document_id: uuid.UUID
    version_number: int
    original_filename: str
    file_size_bytes: int
    sha256_hash: str
    page_count: int | None
    embedding_model: str
    embedding_dimensions: int
    status: str
    error_code: str | None
    error_message: str | None
    pdf_metadata: dict
    inferred_title: str | None
    inferred_abstract: str | None
    processing_started_at: datetime | None
    processing_completed_at: datetime | None
    created_at: datetime


class ProcessingJobRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    document_version_id: uuid.UUID
    job_type: str
    status: str
    progress_pct: int
    error_code: str | None
    error_message: str | None
    started_at: datetime | None
    completed_at: datetime | None
    created_at: datetime


class DocumentSummaryRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    library_id: uuid.UUID
    title: str
    short_citation: str | None
    authors: list
    publication_year: int | None
    venue: str | None
    current_version_id: uuid.UUID | None
    latest_version_status: str | None = None
    page_count: int | None = None
    error_code: str | None = None
    error_message: str | None = None
    created_at: datetime


class PaginatedDocumentsResponse(BaseModel):
    items: list[DocumentSummaryRead]
    total: int
    limit: int
    offset: int


class DocumentDetailRead(BaseModel):
    id: uuid.UUID
    library_id: uuid.UUID
    title: str
    short_citation: str | None
    authors: list
    publication_year: int | None
    venue: str | None
    current_version_id: uuid.UUID | None
    created_at: datetime
    updated_at: datetime
    latest_version: DocumentVersionRead | None
    latest_job: ProcessingJobRead | None
    chunk_count: int


class DocumentStatusRead(BaseModel):
    document_id: uuid.UUID
    version_id: uuid.UUID
    status: str
    progress_pct: int
    page_count: int | None
    error_code: str | None
    error_message: str | None


class DocumentUploadResponse(BaseModel):
    document: DocumentSummaryRead
    version: DocumentVersionRead
    job: ProcessingJobRead


class DocumentChunkRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    chunk_index: int
    section_name: str
    page_start: int
    page_end: int
    char_start: int
    char_end: int
    content: str
    token_count: int


class PaginatedChunksResponse(BaseModel):
    items: list[DocumentChunkRead]
    total: int
    limit: int
    offset: int
