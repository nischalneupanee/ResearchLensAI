import uuid
from datetime import UTC, datetime
import structlog
from sqlalchemy import create_engine, delete, select
from sqlalchemy.orm import Session, sessionmaker
from app.core.config import get_settings
from app.core.storage import get_storage_backend
from app.modules.auth.models import User  # noqa: F401
from app.modules.documents.models import (
    Document,
    DocumentChunk,
    DocumentVersion,
    ProcessingJob,
)
from app.modules.libraries.models import Library  # noqa: F401
from app.modules.ingestion.chunker import chunk_pages
from app.modules.ingestion.extractor import PermanentPDFError, extract_pdf
from app.worker import celery_app

logger = structlog.get_logger(__name__)

_settings = get_settings()
_sync_engine = create_engine(_settings.database_sync_url, pool_pre_ping=True)
SyncSessionLocal = sessionmaker(bind=_sync_engine, expire_on_commit=False)


def _mark_failed(
    session: Session,
    version: DocumentVersion,
    job: ProcessingJob | None,
    *,
    error_code: str,
    error_message: str,
) -> None:
    now = datetime.now(UTC)
    version.status = "failed"
    version.error_code = error_code
    version.error_message = error_message
    version.processing_completed_at = now
    if job is not None:
        job.status = "failed"
        job.error_code = error_code
        job.error_message = error_message
        job.completed_at = now
    session.commit()


def process_document_version_sync(
    session: Session,
    *,
    version_id: uuid.UUID,
    job_id: uuid.UUID | None = None,
) -> str:
    """Idempotent core ingestion logic (separated from Celery for direct testing)."""
    version = session.execute(
        select(DocumentVersion)
        .where(DocumentVersion.id == version_id)
        .with_for_update()
    ).scalar_one_or_none()

    if version is None:
        logger.warning("ingestion_version_missing", version_id=str(version_id))
        return "missing"

    if version.status == "completed":
        logger.info("ingestion_already_completed", version_id=str(version_id))
        return "already_completed"

    job = (
        session.execute(
            select(ProcessingJob).where(ProcessingJob.id == job_id)
        ).scalar_one_or_none()
        if job_id
        else None
    )

    now = datetime.now(UTC)
    version.status = "processing"
    version.error_code = None
    version.error_message = None
    version.processing_started_at = now
    if job is not None:
        job.status = "processing"
        job.progress_pct = 15
        job.started_at = now
        job.error_code = None
        job.error_message = None
    session.commit()

    storage = get_storage_backend()
    pdf_path = storage.get_local_path(version.storage_key)
    if not pdf_path.is_file():
        _mark_failed(
            session,
            version,
            job,
            error_code="PDF_FILE_MISSING",
            error_message="Stored PDF file could not be found for processing.",
        )
        return "failed"

    try:
        extraction = extract_pdf(pdf_path)
        chunks = chunk_pages(extraction.pages)
        if not chunks:
            raise PermanentPDFError(
                "PDF_SCANNED_NO_TEXT",
                "No usable text chunks could be extracted from the PDF.",
            )

        # Idempotent chunk replacement
        session.execute(
            delete(DocumentChunk).where(
                DocumentChunk.document_version_id == version.id
            )
        )
        for ch in chunks:
            session.add(
                DocumentChunk(
                    user_id=version.user_id,
                    document_version_id=version.id,
                    chunk_index=ch.chunk_index,
                    section_name=ch.section_name,
                    page_start=ch.page_start,
                    page_end=ch.page_end,
                    char_start=ch.char_start,
                    char_end=ch.char_end,
                    content=ch.content,
                    token_count=ch.token_count,
                )
            )

        done_at = datetime.now(UTC)
        version.page_count = extraction.page_count
        version.pdf_metadata = extraction.pdf_metadata
        version.inferred_title = extraction.inferred_title
        version.inferred_abstract = extraction.inferred_abstract
        version.status = "completed"
        version.processing_completed_at = done_at

        document = session.execute(
            select(Document).where(Document.id == version.document_id)
        ).scalar_one_or_none()
        if document is not None:
            document.current_version_id = version.id
            best_title = (
                extraction.pdf_metadata.get("title") or extraction.inferred_title
            )
            if best_title and document.title == version.original_filename:
                document.title = best_title[:500]
            author_str = extraction.pdf_metadata.get("author")
            if author_str and not document.authors:
                document.authors = [
                    a.strip() for a in author_str.split(",") if a.strip()
                ]

        if job is not None:
            job.status = "completed"
            job.progress_pct = 100
            job.completed_at = done_at

        session.commit()
        logger.info(
            "ingestion_completed",
            version_id=str(version.id),
            page_count=extraction.page_count,
            chunk_count=len(chunks),
        )
        # Trigger M3 asynchronous embedding if EMBEDDING_API_KEY is configured
        if get_settings().embedding_api_key:
            try:
                from app.modules.embeddings.tasks import embed_document_version_task

                embed_document_version_task.delay(str(version.id), force=False)
            except Exception as emb_exc:
                logger.warning(
                    "embedding_enqueue_failed",
                    version_id=str(version.id),
                    error=str(emb_exc),
                )
        return "completed"

    except PermanentPDFError as exc:
        session.rollback()
        version = session.execute(
            select(DocumentVersion).where(DocumentVersion.id == version_id)
        ).scalar_one()
        job = (
            session.execute(
                select(ProcessingJob).where(ProcessingJob.id == job_id)
            ).scalar_one_or_none()
            if job_id
            else None
        )
        _mark_failed(
            session,
            version,
            job,
            error_code=exc.code,
            error_message=exc.message,
        )
        logger.warning(
            "ingestion_permanent_failure",
            version_id=str(version_id),
            error_code=exc.code,
        )
        return "failed"


@celery_app.task(bind=True, max_retries=2, default_retry_delay=10)
def ingest_document_version_task(
    self, version_id: str, job_id: str | None = None
) -> str:
    """Celery task entrypoint for PDF ingestion."""
    vid = uuid.UUID(version_id)
    jid = uuid.UUID(job_id) if job_id else None

    with SyncSessionLocal() as session:
        try:
            return process_document_version_sync(
                session, version_id=vid, job_id=jid
            )
        except Exception as exc:
            session.rollback()
            logger.exception("ingestion_transient_error", version_id=version_id)
            if self.request.retries < self.max_retries:
                raise self.retry(exc=exc)
            version = session.execute(
                select(DocumentVersion).where(DocumentVersion.id == vid)
            ).scalar_one_or_none()
            job = (
                session.execute(
                    select(ProcessingJob).where(ProcessingJob.id == jid)
                ).scalar_one_or_none()
                if jid
                else None
            )
            if version is not None:
                _mark_failed(
                    session,
                    version,
                    job,
                    error_code="INGESTION_INTERNAL_ERROR",
                    error_message="PDF processing failed due to an unexpected internal error.",
                )
            return "failed"
