import uuid
from datetime import datetime
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field


class LiteratureReviewCreateRequest(BaseModel):
    title: str = Field(min_length=2, max_length=300)
    library_id: uuid.UUID | None = None
    document_ids: list[uuid.UUID] = Field(min_length=2)
    topic: str = Field(min_length=3, max_length=1000)
    research_question: str = Field(min_length=3, max_length=1500)
    scope_notes: str | None = Field(default=None, max_length=2000)
    target_length: Literal["short", "medium", "comprehensive"] = "medium"


class OutlineItem(BaseModel):
    heading: str = Field(min_length=2, max_length=250)
    description: str = Field(default="", max_length=1000)
    focus_document_ids: list[str] = Field(default_factory=list)


class OutlineUpdateRequest(BaseModel):
    outline: list[OutlineItem] = Field(min_length=1, max_length=12)


class SectionUpdateRequest(BaseModel):
    heading: str | None = Field(default=None, min_length=2, max_length=250)
    content: str = Field(min_length=1)


class AuditFinding(BaseModel):
    severity: Literal["error", "warning"]
    category: str
    section_heading: str
    message: str
    check_type: Literal["deterministic", "semantic_llm"] = "deterministic"


class GroundingAuditReport(BaseModel):
    passed: bool
    deterministic_checks_run: list[str]
    semantic_review_performed: bool
    total_sections_audited: int
    total_citations_checked: int
    valid_reference_count: int
    quote_verified_count: int
    findings: list[AuditFinding] = Field(default_factory=list)
    limitation_note: str


class LiteratureReviewSourceRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    document_id: uuid.UUID
    document_version_id: uuid.UUID
    document_title: str
    authors_json: list
    publication_year: int | None
    venue: str | None
    position: int


class LiteratureReviewSectionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    section_order: int
    heading: str
    content: str
    citations_json: list
    is_user_edited: bool
    updated_at: datetime


class LiteratureReviewRead(BaseModel):
    id: uuid.UUID
    title: str
    library_id: uuid.UUID | None
    analysis_run_id: uuid.UUID | None
    topic: str
    research_question: str
    scope_notes: str | None
    target_length: str
    status: str
    sources: list[LiteratureReviewSourceRead]
    outline_json: list
    evidence_count: int
    sections: list[LiteratureReviewSectionRead]
    grounding_audit_json: dict
    error_message: str | None
    created_at: datetime
    updated_at: datetime
