from typing import TypedDict
from langgraph.graph import END, StateGraph
from app.modules.literature_review.prompts import (
    OUTLINE_SYSTEM_PROMPT,
    SECTION_DRAFT_SYSTEM_PROMPT,
    build_outline_prompt,
    build_section_draft_prompt,
)
from app.modules.literature_review.schemas import OutlineItem
from app.modules.qa.service import ChatCompleterFn
from app.modules.retrieval.service import RetrievedChunk
from app.modules.workflows.provenance import validate_evidence_references


class OutlineGraphState(TypedDict):
    topic: str
    research_question: str
    scope_notes: str | None
    target_length: str
    sources: list[dict]
    evidence_chunks: list[RetrievedChunk]
    model_name: str
    api_key: str
    api_base: str | None
    outline: list[dict]
    input_tokens: int
    output_tokens: int


class SectionDraftGraphState(TypedDict):
    topic: str
    research_question: str
    section_heading: str
    section_description: str
    target_length: str
    evidence_chunks: list[RetrievedChunk]
    model_name: str
    api_key: str
    api_base: str | None
    raw_content: str
    raw_citations: list[dict]
    validated_citations: list[dict]
    input_tokens: int
    output_tokens: int


def build_outline_graph(completer: ChatCompleterFn):
    """Build LangGraph StateGraph for adaptive literature review outlining."""

    def generate_outline_node(state: OutlineGraphState) -> dict:
        prompt = build_outline_prompt(
            topic=state["topic"],
            research_question=state["research_question"],
            scope_notes=state.get("scope_notes"),
            target_length=state["target_length"],
            sources=state["sources"],
            evidence_chunks=state["evidence_chunks"],
        )
        parsed, it, ot = completer(
            OUTLINE_SYSTEM_PROMPT,
            prompt,
            state["model_name"],
            state["api_key"],
            state.get("api_base"),
        )
        raw_items = parsed.get("outline") or []
        validated = [
            OutlineItem.model_validate(item).model_dump(mode="json")
            for item in raw_items
        ]
        return {
            "outline": validated,
            "input_tokens": it,
            "output_tokens": ot,
        }

    graph = StateGraph(OutlineGraphState)
    graph.add_node("generate_outline", generate_outline_node)
    graph.set_entry_point("generate_outline")
    graph.add_edge("generate_outline", END)
    return graph.compile()


def build_section_draft_graph(completer: ChatCompleterFn):
    """Build LangGraph StateGraph for section drafting + deterministic provenance validation."""

    def draft_node(state: SectionDraftGraphState) -> dict:
        prompt = build_section_draft_prompt(
            topic=state["topic"],
            research_question=state["research_question"],
            section_heading=state["section_heading"],
            section_description=state["section_description"],
            target_length=state["target_length"],
            evidence_chunks=state["evidence_chunks"],
        )
        parsed, it, ot = completer(
            SECTION_DRAFT_SYSTEM_PROMPT,
            prompt,
            state["model_name"],
            state["api_key"],
            state.get("api_base"),
        )
        return {
            "raw_content": str(parsed.get("content") or "").strip(),
            "raw_citations": parsed.get("citations") or [],
            "input_tokens": it,
            "output_tokens": ot,
        }

    def validate_citations_node(state: SectionDraftGraphState) -> dict:
        allowed = {str(c.chunk_id): c for c in state["evidence_chunks"]}
        prov = validate_evidence_references(state["raw_citations"], allowed)
        return {
            "validated_citations": [
                ref.model_dump(mode="json") for ref in prov.valid_references
            ]
        }

    graph = StateGraph(SectionDraftGraphState)
    graph.add_node("draft_section", draft_node)
    graph.add_node("validate_citations", validate_citations_node)
    graph.set_entry_point("draft_section")
    graph.add_edge("draft_section", "validate_citations")
    graph.add_edge("validate_citations", END)
    return graph.compile()
