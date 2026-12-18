import uuid
from datetime import datetime
from enum import Enum
from pydantic import BaseModel, ConfigDict, Field
from app.modules.workflows.provenance import ProvenanceReference


class ComparisonStatus(str, Enum):
    REPORTED = "Reported in source"
    PARTIALLY_REPORTED = "Partially reported"
    NOT_REPORTED = "Not reported"
    CONFLICTING = "Conflicting information across source passages"
    UNABLE_TO_DETERMINE = "Unable to determine from the supplied text"


COMPARISON_DIMENSIONS: list[tuple[str, str]] = [
    ("research_objective", "Research objective and problem statement"),
    ("research_questions", "Research questions or hypotheses"),
    ("research_domain", "Research domain and context"),
    ("methodology", "Methodology and research design"),
    ("datasets", "Dataset and data sources"),
    ("sample_size", "Sample size, where reported"),
    ("models_algorithms", "Models, algorithms, or experimental methods"),
    ("experimental_setup", "Experimental setup"),
    ("evaluation_metrics", "Evaluation metrics"),
    ("quantitative_results", "Quantitative results"),
    ("main_findings", "Main findings"),
    ("limitations", "Reported limitations"),
    ("future_work", "Future work, where explicitly reported"),
]

DIMENSION_KEYS = {k for k, _ in COMPARISON_DIMENSIONS}


class ComparisonCellRead(BaseModel):
    dimension_key: str
    dimension_label: str
    status: ComparisonStatus
    summary: str
    evidence: list[ProvenanceReference] = Field(default_factory=list)
    rejected_reference_count: int = 0


class ComparisonSynthesisRead(BaseModel):
    shared_objectives: list[str] = Field(default_factory=list)
    common_methodologies: list[str] = Field(default_factory=list)
    methodological_differences: list[str] = Field(default_factory=list)
    dataset_and_setup_differences: list[str] = Field(default_factory=list)
    findings_comparison: list[str] = Field(default_factory=list)
    reported_limitations: list[str] = Field(default_factory=list)
    inconsistencies: list[str] = Field(default_factory=list)
    further_investigation: list[str] = Field(default_factory=list)
    evidence_limitations_note: str | None = None


class ComparisonSourceRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    document_id: uuid.UUID
    document_version_id: uuid.UUID
    document_title: str
    position: int


class ComparisonCreateRequest(BaseModel):
    title: str = Field(min_length=2, max_length=250)
    library_id: uuid.UUID | None = None
    document_ids: list[uuid.UUID] = Field(min_length=2)
    run_immediately: bool = True


class ComparisonRead(BaseModel):
    id: uuid.UUID
    title: str
    library_id: uuid.UUID | None
    analysis_run_id: uuid.UUID | None
    status: str
    sources: list[ComparisonSourceRead]
    dimensions: list[dict[str, str]]
    matrix_data: dict
    synthesis_data: dict
    error_message: str | None
    created_at: datetime
    updated_at: datetime
