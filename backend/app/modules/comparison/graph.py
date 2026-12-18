import json
from typing import TypedDict
from langgraph.graph import END, StateGraph
from app.modules.comparison.prompts import (
    PAPER_EXTRACTION_SYSTEM_PROMPT,
    SYNTHESIS_SYSTEM_PROMPT,
    build_paper_extraction_prompt,
)
from app.modules.comparison.schemas import (
    COMPARISON_DIMENSIONS,
    ComparisonCellRead,
    ComparisonStatus,
    ComparisonSynthesisRead,
)
from app.modules.qa.service import ChatCompleterFn
from app.modules.retrieval.service import RetrievedChunk
from app.modules.workflows.provenance import validate_evidence_references

_VALID_STATUS_VALUES = {s.value for s in ComparisonStatus}


class ComparisonPaperInput(TypedDict):
    document_id: str
    document_version_id: str
    document_title: str


class ComparisonGraphState(TypedDict):
    papers: list[ComparisonPaperInput]
    chunks_by_version: dict[str, list[RetrievedChunk]]
    model_name: str
    api_key: str
    api_base: str | None
    raw_extractions: dict[str, dict]
    validated_matrix: dict[str, dict[str, dict]]
    synthesis_data: dict
    input_tokens: int
    output_tokens: int
    error: str | None


def build_comparison_graph(completer: ChatCompleterFn):
    """Build a typed LangGraph StateGraph for multi-paper comparison."""

    def extract_per_paper(state: ComparisonGraphState) -> dict:
        if state.get("error"):
            return {}
        raw_extractions: dict[str, dict] = {}
        in_tok = state.get("input_tokens", 0)
        out_tok = state.get("output_tokens", 0)

        for paper in state["papers"]:
            vid = paper["document_version_id"]
            chunks = state["chunks_by_version"].get(vid, [])
            if not chunks:
                raw_extractions[vid] = {"dimensions": {}}
                continue

            user_prompt = build_paper_extraction_prompt(
                paper["document_title"], chunks
            )
            parsed, it, ot = completer(
                PAPER_EXTRACTION_SYSTEM_PROMPT,
                user_prompt,
                state["model_name"],
                state["api_key"],
                state.get("api_base"),
            )
            raw_extractions[vid] = parsed
            in_tok += it
            out_tok += ot

        return {
            "raw_extractions": raw_extractions,
            "input_tokens": in_tok,
            "output_tokens": out_tok,
        }

    def validate_and_normalize(state: ComparisonGraphState) -> dict:
        if state.get("error"):
            return {}
        matrix: dict[str, dict[str, dict]] = {
            dim_key: {} for dim_key, _ in COMPARISON_DIMENSIONS
        }

        for paper in state["papers"]:
            vid = paper["document_version_id"]
            chunks = state["chunks_by_version"].get(vid, [])
            allowed = {str(c.chunk_id): c for c in chunks}
            raw_dims = (state["raw_extractions"].get(vid) or {}).get("dimensions") or {}

            for dim_key, dim_label in COMPARISON_DIMENSIONS:
                raw_cell = raw_dims.get(dim_key) or {}
                raw_status = str(raw_cell.get("status") or "").strip()
                if raw_status not in _VALID_STATUS_VALUES:
                    raw_status = ComparisonStatus.UNABLE_TO_DETERMINE.value

                summary = str(raw_cell.get("summary") or "").strip()
                prov = validate_evidence_references(
                    raw_cell.get("evidence") or [],
                    allowed,
                )

                # If model claimed reported/partial but provided zero valid references,
                # downgrade to Unable to determine rather than keeping ungrounded claims.
                if (
                    raw_status
                    in (
                        ComparisonStatus.REPORTED.value,
                        ComparisonStatus.PARTIALLY_REPORTED.value,
                        ComparisonStatus.CONFLICTING.value,
                    )
                    and not prov.valid_references
                ):
                    raw_status = ComparisonStatus.UNABLE_TO_DETERMINE.value
                    summary = (
                        "Unable to verify from the supplied passages (no valid source reference)."
                    )
                elif raw_status == ComparisonStatus.NOT_REPORTED.value and not summary:
                    summary = "Not reported in the supplied passages."

                cell = ComparisonCellRead(
                    dimension_key=dim_key,
                    dimension_label=dim_label,
                    status=ComparisonStatus(raw_status),
                    summary=summary or "Not reported in the supplied passages.",
                    evidence=prov.valid_references,
                    rejected_reference_count=prov.rejected_count,
                )
                matrix[dim_key][vid] = cell.model_dump(mode="json")

        return {"validated_matrix": matrix}

    def synthesize_cross_paper(state: ComparisonGraphState) -> dict:
        if state.get("error"):
            return {}
        compact_input = {
            "papers": state["papers"],
            "matrix": {
                dim_key: {
                    vid: {
                        "status": cell["status"],
                        "summary": cell["summary"],
                    }
                    for vid, cell in row.items()
                }
                for dim_key, row in state["validated_matrix"].items()
            },
        }
        parsed, it, ot = completer(
            SYNTHESIS_SYSTEM_PROMPT,
            json.dumps(compact_input, indent=2),
            state["model_name"],
            state["api_key"],
            state.get("api_base"),
        )
        synthesis = ComparisonSynthesisRead.model_validate(parsed)
        return {
            "synthesis_data": synthesis.model_dump(mode="json"),
            "input_tokens": state.get("input_tokens", 0) + it,
            "output_tokens": state.get("output_tokens", 0) + ot,
        }

    graph = StateGraph(ComparisonGraphState)
    graph.add_node("extract_per_paper", extract_per_paper)
    graph.add_node("validate_and_normalize", validate_and_normalize)
    graph.add_node("synthesize_cross_paper", synthesize_cross_paper)

    graph.set_entry_point("extract_per_paper")
    graph.add_edge("extract_per_paper", "validate_and_normalize")
    graph.add_edge("validate_and_normalize", "synthesize_cross_paper")
    graph.add_edge("synthesize_cross_paper", END)

    return graph.compile()
