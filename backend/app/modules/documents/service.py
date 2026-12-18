import uuid
from pathlib import Path
from fastapi import UploadFile, status
from app.core.config import get_settings
from app.core.errors import AppError
from app.core.storage import StorageBackend
from app.modules.documents.models import Document, DocumentVersion, ProcessingJob
from app.modules.documents.repository import DocumentRepository
from app.modules.documents.schemas import (
    DocumentDetailRead,
    DocumentStatusRead,
    DocumentSummaryRead,
    DocumentUploadResponse,
    DocumentVersionRead,
    PaginatedChunksResponse,
    PaginatedDocumentsResponse,
    ProcessingJobRead,
)
from app.modules.ingestion.tasks import ingest_document_version_task
from app.modules.ingestion.validator import validate_pdf_upload
from app.modules.libraries.repository import LibraryRepository


class DocumentService:
    """Ownership-enforced document upload, lifecycle, and access service."""

    def __init__(
        self,
        doc_repo: DocumentRepository,
        lib_repo: LibraryRepository,
        storage: StorageBackend,
    ) -> None:
        self.doc_repo = doc_repo
        self.lib_repo = lib_repo
        self.storage = storage
        self.settings = get_settings()

    async def _require_owned_library(
        self, library_id: uuid.UUID, user_id: uuid.UUID
    ) -> None:
        row = await self.lib_repo.get_for_user(library_id, user_id)
        if row is None:
            raise AppError(
                code="LIBRARY_NOT_FOUND",
                message="Research library not found.",
                status_code=status.HTTP_404_NOT_FOUND,
            )

    async def _require_owned_document(
        self, document_id: uuid.UUID, user_id: uuid.UUID
    ) -> Document:
        doc = await self.doc_repo.get_for_user(document_id, user_id)
        if doc is None:
            raise AppError(
                code="DOCUMENT_NOT_FOUND",
                message="Research document not found.",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        return doc

    def _enqueue_ingestion(self, version_id: uuid.UUID, job_id: uuid.UUID) -> str | None:
        try:
            async_result = ingest_document_version_task.delay(
                str(version_id), str(job_id)
            )
            return async_result.id
        except Exception:
            return None

    async def upload_new_document(
        self,
        *,
        library_id: uuid.UUID,
        user_id: uuid.UUID,
        file: UploadFile,
    ) -> DocumentUploadResponse:
        await self._require_owned_library(library_id, user_id)

        header = await file.read(16)
        safe_name = validate_pdf_upload(file.filename, file.content_type, header)
        await file.seek(0)

        doc_id = uuid.uuid4()
        version_id = uuid.uuid4()
        storage_key = f"{user_id}/{doc_id}/{version_id}.pdf"

        size_bytes, sha256_hex = self.storage.save_stream(
            storage_key, file.file, self.settings.max_upload_size_bytes
        )

        try:
            existing = await self.doc_repo.find_version_by_sha256_in_library(
                library_id, user_id, sha256_hex
            )
            if existing is not None:
                self.storage.delete(storage_key)
                raise AppError(
                    code="DUPLICATE_DOCUMENT",
                    message="This exact PDF has already been uploaded to this library.",
                    status_code=status.HTTP_409_CONFLICT,
                    details={"existing_document_id": str(existing.document_id)},
                )

            doc = Document(
                id=doc_id,
                user_id=user_id,
                library_id=library_id,
                title=safe_name,
            )
            version = DocumentVersion(
                id=version_id,
                user_id=user_id,
                document_id=doc_id,
                version_number=1,
                original_filename=safe_name,
                storage_key=storage_key,
                file_size_bytes=size_bytes,
                sha256_hash=sha256_hex,
                embedding_model=self.settings.embedding_model,
                embedding_dimensions=self.settings.embedding_dimensions,
                status="queued",
            )
            job = ProcessingJob(
                user_id=user_id,
                document_version_id=version_id,
                job_type="pdf_ingestion",
                status="queued",
                progress_pct=0,
            )
            self.doc_repo.session.add(doc)
            self.doc_repo.session.add(version)
            self.doc_repo.session.add(job)
            await self.doc_repo.session.commit()
            await self.doc_repo.session.refresh(doc)
            await self.doc_repo.session.refresh(version)
            await self.doc_repo.session.refresh(job)
        except Exception:
            await self.doc_repo.session.rollback()
            self.storage.delete(storage_key)
            raise

        task_id = self._enqueue_ingestion(version.id, job.id)
        if task_id:
            job.celery_task_id = task_id
            await self.doc_repo.session.commit()
            await self.doc_repo.session.refresh(job)

        summary = DocumentSummaryRead.model_validate(doc)
        summary.latest_version_status = version.status
        summary.page_count = version.page_count
        return DocumentUploadResponse(
            document=summary,
            version=DocumentVersionRead.model_validate(version),
            job=ProcessingJobRead.model_validate(job),
        )

    async def upload_new_version(
        self,
        *,
        document_id: uuid.UUID,
        user_id: uuid.UUID,
        file: UploadFile,
    ) -> DocumentUploadResponse:
        doc = await self._require_owned_document(document_id, user_id)
        header = await file.read(16)
        safe_name = validate_pdf_upload(file.filename, file.content_type, header)
        await file.seek(0)

        latest = await self.doc_repo.get_latest_version_for_document(
            document_id, user_id
        )
        next_num = (latest.version_number + 1) if latest else 1
        version_id = uuid.uuid4()
        storage_key = f"{user_id}/{document_id}/{version_id}.pdf"

        size_bytes, sha256_hex = self.storage.save_stream(
            storage_key, file.file, self.settings.max_upload_size_bytes
        )

        try:
            dup = await self.doc_repo.find_version_by_sha256_for_document(
                document_id, user_id, sha256_hex
            )
            if dup is not None:
                self.storage.delete(storage_key)
                raise AppError(
                    code="DUPLICATE_VERSION",
                    message="This exact PDF already exists as a version of this document.",
                    status_code=status.HTTP_409_CONFLICT,
                )

            version = DocumentVersion(
                id=version_id,
                user_id=user_id,
                document_id=document_id,
                version_number=next_num,
                original_filename=safe_name,
                storage_key=storage_key,
                file_size_bytes=size_bytes,
                sha256_hash=sha256_hex,
                embedding_model=self.settings.embedding_model,
                embedding_dimensions=self.settings.embedding_dimensions,
                status="queued",
            )
            job = ProcessingJob(
                user_id=user_id,
                document_version_id=version_id,
                job_type="pdf_ingestion",
                status="queued",
                progress_pct=0,
            )
            self.doc_repo.session.add(version)
            self.doc_repo.session.add(job)
            await self.doc_repo.session.commit()
            await self.doc_repo.session.refresh(version)
            await self.doc_repo.session.refresh(job)
        except Exception:
            await self.doc_repo.session.rollback()
            self.storage.delete(storage_key)
            raise

        task_id = self._enqueue_ingestion(version.id, job.id)
        if task_id:
            job.celery_task_id = task_id
            await self.doc_repo.session.commit()
            await self.doc_repo.session.refresh(job)

        summary = DocumentSummaryRead.model_validate(doc)
        summary.latest_version_status = version.status
        return DocumentUploadResponse(
            document=summary,
            version=DocumentVersionRead.model_validate(version),
            job=ProcessingJobRead.model_validate(job),
        )

    async def list_library_documents(
        self,
        *,
        library_id: uuid.UUID,
        user_id: uuid.UUID,
        limit: int = 20,
        offset: int = 0,
    ) -> PaginatedDocumentsResponse:
        await self._require_owned_library(library_id, user_id)
        docs, total = await self.doc_repo.list_by_library_for_user(
            library_id, user_id, limit=limit, offset=offset
        )
        items: list[DocumentSummaryRead] = []
        for d in docs:
            latest = await self.doc_repo.get_latest_version_for_document(d.id, user_id)
            summary = DocumentSummaryRead.model_validate(d)
            if latest is not None:
                summary.latest_version_status = latest.status
                summary.page_count = latest.page_count
                summary.error_code = latest.error_code
                summary.error_message = latest.error_message
            items.append(summary)
        return PaginatedDocumentsResponse(
            items=items, total=total, limit=limit, offset=offset
        )

    async def get_document_detail(
        self, document_id: uuid.UUID, user_id: uuid.UUID
    ) -> DocumentDetailRead:
        doc = await self._require_owned_document(document_id, user_id)
        latest = await self.doc_repo.get_latest_version_for_document(
            document_id, user_id
        )
        latest_job = (
            await self.doc_repo.get_latest_job_for_version(latest.id, user_id)
            if latest
            else None
        )
        chunk_count = 0
        if latest is not None:
            _, chunk_count = await self.doc_repo.list_chunks_for_version(
                latest.id, user_id, limit=1, offset=0
            )
        return DocumentDetailRead(
            id=doc.id,
            library_id=doc.library_id,
            title=doc.title,
            short_citation=doc.short_citation,
            authors=doc.authors,
            publication_year=doc.publication_year,
            venue=doc.venue,
            current_version_id=doc.current_version_id,
            created_at=doc.created_at,
            updated_at=doc.updated_at,
            latest_version=DocumentVersionRead.model_validate(latest) if latest else None,
            latest_job=ProcessingJobRead.model_validate(latest_job) if latest_job else None,
            chunk_count=chunk_count,
        )

    async def get_document_status(
        self, document_id: uuid.UUID, user_id: uuid.UUID
    ) -> DocumentStatusRead:
        await self._require_owned_document(document_id, user_id)
        latest = await self.doc_repo.get_latest_version_for_document(
            document_id, user_id
        )
        if latest is None:
            raise AppError(
                code="VERSION_NOT_FOUND",
                message="No version found for document.",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        job = await self.doc_repo.get_latest_job_for_version(latest.id, user_id)
        return DocumentStatusRead(
            document_id=document_id,
            version_id=latest.id,
            status=latest.status,
            progress_pct=job.progress_pct if job else 0,
            page_count=latest.page_count,
            error_code=latest.error_code,
            error_message=latest.error_message,
        )

    async def list_versions(
        self, document_id: uuid.UUID, user_id: uuid.UUID
    ) -> list[DocumentVersionRead]:
        await self._require_owned_document(document_id, user_id)
        versions = await self.doc_repo.list_versions_for_document(
            document_id, user_id
        )
        return [DocumentVersionRead.model_validate(v) for v in versions]

    async def list_chunks(
        self,
        document_id: uuid.UUID,
        user_id: uuid.UUID,
        *,
        version_id: uuid.UUID | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> PaginatedChunksResponse:
        doc = await self._require_owned_document(document_id, user_id)
        target_version_id = version_id or doc.current_version_id
        if target_version_id is None:
            latest = await self.doc_repo.get_latest_version_for_document(
                document_id, user_id
            )
            target_version_id = latest.id if latest else None

        if target_version_id is None:
            return PaginatedChunksResponse(items=[], total=0, limit=limit, offset=offset)

        ver = await self.doc_repo.get_version_for_user(
            target_version_id, document_id, user_id
        )
        if ver is None:
            raise AppError(
                code="VERSION_NOT_FOUND",
                message="Document version not found.",
                status_code=status.HTTP_404_NOT_FOUND,
            )

        items, total = await self.doc_repo.list_chunks_for_version(
            ver.id, user_id, limit=limit, offset=offset
        )
        return PaginatedChunksResponse(
            items=items, total=total, limit=limit, offset=offset
        )

    async def get_pdf_file_for_download(
        self,
        document_id: uuid.UUID,
        user_id: uuid.UUID,
        version_id: uuid.UUID | None = None,
    ) -> tuple[Path, str]:
        doc = await self._require_owned_document(document_id, user_id)
        target_version_id = version_id or doc.current_version_id
        if target_version_id is None:
            latest = await self.doc_repo.get_latest_version_for_document(
                document_id, user_id
            )
            target_version_id = latest.id if latest else None

        if target_version_id is None:
            raise AppError(
                code="VERSION_NOT_FOUND",
                message="No PDF version available for download.",
                status_code=status.HTTP_404_NOT_FOUND,
            )

        version = await self.doc_repo.get_version_for_user(
            target_version_id, document_id, user_id
        )
        if version is None:
            raise AppError(
                code="VERSION_NOT_FOUND",
                message="Document version not found.",
                status_code=status.HTTP_404_NOT_FOUND,
            )

        file_path = self.storage.get_local_path(version.storage_key)
        if not file_path.is_file():
            raise AppError(
                code="PDF_FILE_MISSING",
                message="Stored PDF file is unavailable.",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        return file_path, version.original_filename

    async def retry_failed_document(
        self, document_id: uuid.UUID, user_id: uuid.UUID
    ) -> DocumentStatusRead:
        await self._require_owned_document(document_id, user_id)
        latest = await self.doc_repo.get_latest_version_for_document(
            document_id, user_id
        )
        if latest is None:
            raise AppError(
                code="VERSION_NOT_FOUND",
                message="No version found for document.",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        if latest.status != "failed":
            raise AppError(
                code="RETRY_NOT_ELIGIBLE",
                message="Only failed document versions can be retried.",
                status_code=status.HTTP_409_CONFLICT,
            )

        latest.status = "queued"
        latest.error_code = None
        latest.error_message = None
        job = ProcessingJob(
            user_id=user_id,
            document_version_id=latest.id,
            job_type="pdf_ingestion",
            status="queued",
            progress_pct=0,
        )
        self.doc_repo.session.add(job)
        await self.doc_repo.session.commit()
        await self.doc_repo.session.refresh(job)

        task_id = self._enqueue_ingestion(latest.id, job.id)
        if task_id:
            job.celery_task_id = task_id
            await self.doc_repo.session.commit()

        return DocumentStatusRead(
            document_id=document_id,
            version_id=latest.id,
            status=latest.status,
            progress_pct=0,
            page_count=latest.page_count,
            error_code=None,
            error_message=None,
        )

    async def delete_document(
        self, document_id: uuid.UUID, user_id: uuid.UUID
    ) -> None:
        doc = await self._require_owned_document(document_id, user_id)
        versions = await self.doc_repo.list_versions_for_document(
            document_id, user_id
        )
        storage_keys = [v.storage_key for v in versions]

        await self.doc_repo.session.delete(doc)
        await self.doc_repo.session.commit()

        for key in storage_keys:
            self.storage.delete(key)
