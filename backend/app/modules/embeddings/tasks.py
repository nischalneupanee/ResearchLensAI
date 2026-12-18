import uuid
import structlog
from app.modules.embeddings.service import embed_document_version_sync
from app.modules.ingestion.tasks import SyncSessionLocal
from app.worker import celery_app

logger = structlog.get_logger(__name__)


@celery_app.task(bind=True, max_retries=3, default_retry_delay=15)
def embed_document_version_task(
    self, version_id: str, force: bool = False
) -> str:
    """Celery task for idempotent batch embedding of a DocumentVersion."""
    vid = uuid.UUID(version_id)
    with SyncSessionLocal() as session:
        try:
            return embed_document_version_sync(
                session, version_id=vid, force=force
            )
        except Exception as exc:
            logger.warning("embedding_task_retry", version_id=version_id, error=str(exc))
            if self.request.retries < self.max_retries:
                raise self.retry(exc=exc)
            return "failed"
