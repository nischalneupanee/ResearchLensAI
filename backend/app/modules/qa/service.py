import json
import time
import uuid
from typing import Callable
import litellm
import structlog
from fastapi import status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.config import Settings, get_settings
from app.core.errors import AppError
from app.core.llm import get_chat_provider_config
from app.modules.embeddings.service import EmbedderFn, call_litellm_embeddings, embed_query_text
from app.modules.libraries.repository import LibraryRepository
from app.modules.qa.citation_validator import validate_qa_output
from app.modules.qa.models import AnalysisRun, QAMessage, QAThread
from app.modules.qa.prompts import (
    PROMPT_VERSION,
    QA_SYSTEM_PROMPT,
    build_qa_user_message,
)
from app.modules.qa.schemas import (
    AskQuestionRequest,
    EvidencePassageRead,
    QAAnswerResponse,
)
from app.modules.retrieval.service import HybridRetriever

logger = structlog.get_logger(__name__)

ChatCompleterFn = Callable[[str, str, str, str, str | None], tuple[dict, int, int]]


def call_litellm_chat_json(
    system_prompt: str,
    user_prompt: str,
    model: str,
    api_key: str,
    api_base: str | None,
) -> tuple[dict, int, int]:
    """Call LiteLLM chat completion requesting JSON output."""
    kwargs: dict = {
        "model": model,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        "api_key": api_key,
        "temperature": 0.1,
        "response_format": {"type": "json_object"},
    }
    if api_base:
        kwargs["api_base"] = api_base

    resp = litellm.completion(**kwargs)
    content = resp.choices[0].message.content or "{}"
    usage = getattr(resp, "usage", None)
    in_tok = int(getattr(usage, "prompt_tokens", 0) or 0)
    out_tok = int(getattr(usage, "completion_tokens", 0) or 0)

    try:
        parsed = json.loads(content)
    except json.JSONDecodeError as exc:
        raise AppError(
            code="QA_INVALID_MODEL_OUTPUT",
            message="The language model returned an invalid response format.",
            status_code=status.HTTP_502_BAD_GATEWAY,
        ) from exc
    return parsed, in_tok, out_tok


class ResearchQAService:
    """Evidence-grounded RAG Q&A service with deterministic citation validation."""

    def __init__(
        self,
        session: AsyncSession,
        *,
        settings: Settings | None = None,
        embedder: EmbedderFn | None = None,
        completer: ChatCompleterFn | None = None,
    ) -> None:
        self.session = session
        self.settings = settings or get_settings()
        self.lib_repo = LibraryRepository(session)
        self.retriever = HybridRetriever(session, self.settings)
        self.embedder = embedder or call_litellm_embeddings
        self.completer = completer or call_litellm_chat_json

    async def ask(
        self,
        *,
        user_id: uuid.UUID,
        payload: AskQuestionRequest,
    ) -> QAAnswerResponse:
        t0 = time.monotonic()
        lib = await self.lib_repo.get_for_user(payload.library_id, user_id)
        if lib is None:
            raise AppError(
                code="LIBRARY_NOT_FOUND",
                message="Research library not found.",
                status_code=status.HTTP_404_NOT_FOUND,
            )

        version_ids = await self.retriever.resolve_scoped_versions(
            user_id=user_id,
            library_id=payload.library_id,
            document_ids=payload.document_ids,
        )
        if not version_ids:
            raise AppError(
                code="NO_READY_DOCUMENTS",
                message="No completed documents are available in the selected scope.",
                status_code=status.HTTP_400_BAD_REQUEST,
            )

        # Resolve or create QAThread
        if payload.thread_id is not None:
            thread = (
                await self.session.execute(
                    select(QAThread).where(
                        QAThread.id == payload.thread_id,
                        QAThread.user_id == user_id,
                        QAThread.library_id == payload.library_id,
                    )
                )
            ).scalar_one_or_none()
            if thread is None:
                raise AppError(
                    code="THREAD_NOT_FOUND",
                    message="Q&A thread not found.",
                    status_code=status.HTTP_404_NOT_FOUND,
                )
        else:
            thread = QAThread(
                user_id=user_id,
                library_id=payload.library_id,
                title=payload.question.strip()[:120],
                scoped_version_ids=[str(v) for v in version_ids],
            )
            self.session.add(thread)
            await self.session.flush()

        # Embed query (if embedding key configured; otherwise lexical-only fallback)
        query_vector, embed_model = embed_query_text(
            payload.question, settings=self.settings, embedder=self.embedder
        )
        retrieved = await self.retriever.retrieve(
            user_id=user_id,
            query=payload.question,
            query_vector=query_vector,
            version_ids=version_ids,
            embedding_model=embed_model,
        )

        # Sufficiency gate: abstain cleanly when no chunks pass relevance thresholds
        if not retrieved:
            latency_ms = int((time.monotonic() - t0) * 1000)
            summary = (
                "The uploaded documents in the selected scope do not contain "
                "sufficient relevant evidence to answer this question."
            )
            run = AnalysisRun(
                user_id=user_id,
                workflow_type="qa",
                model_name=self.settings.chat_model,
                prompt_version=PROMPT_VERSION,
                latency_ms=latency_ms,
                status="abstained",
                metadata_json={"reason": "no_relevant_chunks", "retrieved_count": 0},
            )
            self.session.add(run)
            await self.session.flush()

            msg = QAMessage(
                user_id=user_id,
                thread_id=thread.id,
                analysis_run_id=run.id,
                question=payload.question.strip(),
                answer_text=summary,
                source_supported_facts=[],
                interpretation=None,
                insufficient_evidence=True,
                citations=[],
                retrieved_evidence=[],
            )
            self.session.add(msg)
            await self.session.commit()

            return QAAnswerResponse(
                thread_id=thread.id,
                message_id=msg.id,
                analysis_run_id=run.id,
                question=msg.question,
                answer_summary=summary,
                source_supported_facts=[],
                interpretation=None,
                insufficient_evidence=True,
                citations=[],
                supporting_evidence=[],
            )

        chat_cfg = get_chat_provider_config(self.settings)
        user_prompt = build_qa_user_message(payload.question, retrieved)
        raw_output, in_tok, out_tok = self.completer(
            QA_SYSTEM_PROMPT,
            user_prompt,
            chat_cfg.model,
            chat_cfg.api_key,
            chat_cfg.api_base,
        )

        validated = validate_qa_output(raw_output, retrieved)
        latency_ms = int((time.monotonic() - t0) * 1000)

        run_status = "abstained" if validated.insufficient_evidence else "completed"
        run = AnalysisRun(
            user_id=user_id,
            workflow_type="qa",
            model_name=chat_cfg.model,
            prompt_version=PROMPT_VERSION,
            input_tokens=in_tok,
            output_tokens=out_tok,
            latency_ms=latency_ms,
            status=run_status,
            metadata_json={
                "retrieved_count": len(retrieved),
                "verified_citation_count": len(validated.citations),
                "rejected_citation_count": validated.rejected_citation_count,
                "excluded_claim_count": validated.excluded_claim_count,
            },
        )
        self.session.add(run)
        await self.session.flush()

        evidence_passages = [
            EvidencePassageRead(
                chunk_id=ch.chunk_id,
                document_id=ch.document_id,
                document_title=ch.document_title,
                document_version_id=ch.document_version_id,
                section_name=ch.section_name,
                page_start=ch.page_start,
                page_end=ch.page_end,
                content=ch.content,
                dense_score=ch.dense_score,
                lexical_score=ch.lexical_score,
                rrf_score=ch.rrf_score,
            )
            for ch in retrieved
        ]

        msg = QAMessage(
            user_id=user_id,
            thread_id=thread.id,
            analysis_run_id=run.id,
            question=payload.question.strip(),
            answer_text=validated.answer_summary,
            source_supported_facts=[
                f.model_dump(mode="json") for f in validated.source_supported_facts
            ],
            interpretation=validated.interpretation,
            insufficient_evidence=validated.insufficient_evidence,
            citations=[c.model_dump(mode="json") for c in validated.citations],
            retrieved_evidence=[e.model_dump(mode="json") for e in evidence_passages],
        )
        self.session.add(msg)
        await self.session.commit()

        return QAAnswerResponse(
            thread_id=thread.id,
            message_id=msg.id,
            analysis_run_id=run.id,
            question=msg.question,
            answer_summary=validated.answer_summary,
            source_supported_facts=validated.source_supported_facts,
            interpretation=validated.interpretation,
            insufficient_evidence=validated.insufficient_evidence,
            citations=validated.citations,
            supporting_evidence=evidence_passages,
        )
