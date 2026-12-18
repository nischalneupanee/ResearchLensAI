import uuid
from datetime import datetime
from pydantic import BaseModel, ConfigDict, Field
from app.modules.qa.citation_validator import VerifiedCitation, VerifiedFact


class AskQuestionRequest(BaseModel):
    library_id: uuid.UUID
    question: str = Field(min_length=3, max_length=2000)
    document_ids: list[uuid.UUID] | None = None
    thread_id: uuid.UUID | None = None


class EvidencePassageRead(BaseModel):
    chunk_id: uuid.UUID
    document_id: uuid.UUID
    document_title: str
    document_version_id: uuid.UUID
    section_name: str
    page_start: int
    page_end: int
    content: str
    dense_score: float | None = None
    lexical_score: float | None = None
    rrf_score: float = 0.0


class QAAnswerResponse(BaseModel):
    thread_id: uuid.UUID
    message_id: uuid.UUID
    analysis_run_id: uuid.UUID
    question: str
    answer_summary: str
    source_supported_facts: list[VerifiedFact]
    interpretation: str | None
    insufficient_evidence: bool
    citations: list[VerifiedCitation]
    supporting_evidence: list[EvidencePassageRead]


class AnalysisRunRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    workflow_type: str
    model_name: str
    prompt_version: str
    input_tokens: int
    output_tokens: int
    latency_ms: int
    status: str
    metadata_json: dict
    created_at: datetime


class QAThreadRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    library_id: uuid.UUID
    title: str
    scoped_version_ids: list
    created_at: datetime


class QAMessageRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    thread_id: uuid.UUID
    analysis_run_id: uuid.UUID | None
    question: str
    answer_text: str
    source_supported_facts: list
    interpretation: str | None
    insufficient_evidence: bool
    citations: list
    created_at: datetime
