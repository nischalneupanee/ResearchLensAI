import io
from docx import Document as DocxDocument
from app.modules.literature_review.models import (
    LiteratureReview,
    LiteratureReviewSection,
    LiteratureReviewSource,
)


def _format_reference_entry(idx: int, src: LiteratureReviewSource) -> str:
    authors = (
        ", ".join(str(a) for a in src.authors_json)
        if src.authors_json
        else "Authors not reported"
    )
    year = str(src.publication_year) if src.publication_year else "Year not reported"
    venue = src.venue if src.venue else "Venue not reported"
    return f"[{idx}] {authors} ({year}). {src.document_title}. {venue}."


def export_review_markdown(
    review: LiteratureReview,
    sources: list[LiteratureReviewSource],
    sections: list[LiteratureReviewSection],
) -> str:
    """Render saved literature review sections and exclusive source bibliography to Markdown."""
    lines: list[str] = [
        f"# {review.title}",
        "",
        f"**Topic:** {review.topic}",
        f"**Research Question:** {review.research_question}",
        "",
    ]

    for sec in sections:
        lines.append(f"## {sec.heading}")
        lines.append("")
        lines.append(sec.content.strip() or "_No content drafted._")
        lines.append("")
        if sec.citations_json:
            cit_labels = [
                f"[{c.get('document_title', 'Source')}, p. {c.get('page_number', '?')}]"
                for c in sec.citations_json
                if isinstance(c, dict)
            ]
            if cit_labels:
                lines.append(f"*Supporting citations:* {', '.join(cit_labels)}")
                lines.append("")

    lines.append("## References")
    lines.append("")
    for idx, src in enumerate(sources, start=1):
        lines.append(_format_reference_entry(idx, src))

    return "\n".join(lines).strip() + "\n"


def export_review_docx(
    review: LiteratureReview,
    sources: list[LiteratureReviewSource],
    sections: list[LiteratureReviewSection],
) -> bytes:
    """Render saved literature review sections and exclusive source bibliography to DOCX."""
    doc = DocxDocument()
    doc.add_heading(review.title, level=0)
    doc.add_paragraph(f"Topic: {review.topic}")
    doc.add_paragraph(f"Research Question: {review.research_question}")

    for sec in sections:
        doc.add_heading(sec.heading, level=1)
        for para in (sec.content or "").split("\n\n"):
            if para.strip():
                doc.add_paragraph(para.strip())
        if sec.citations_json:
            cit_labels = [
                f"[{c.get('document_title', 'Source')}, p. {c.get('page_number', '?')}]"
                for c in sec.citations_json
                if isinstance(c, dict)
            ]
            if cit_labels:
                p = doc.add_paragraph()
                run = p.add_run(f"Supporting citations: {', '.join(cit_labels)}")
                run.italic = True

    doc.add_heading("References", level=1)
    for idx, src in enumerate(sources, start=1):
        doc.add_paragraph(_format_reference_entry(idx, src))

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()
