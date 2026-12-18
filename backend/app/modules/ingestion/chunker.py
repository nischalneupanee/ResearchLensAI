import re
from dataclasses import dataclass
from app.core.config import Settings, get_settings
from app.modules.ingestion.extractor import PageContent

SECTION_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"^(?:\d+\.?\s+)?abstract\b", re.I), "Abstract"),
    (re.compile(r"^(?:\d+\.?\s+)?introduction\b", re.I), "Introduction"),
    (re.compile(r"^(?:\d+\.?\s+)?background\b", re.I), "Background"),
    (re.compile(r"^(?:\d+\.?\s+)?related\s+work\b", re.I), "Related Work"),
    (
        re.compile(
            r"^(?:\d+\.?\s+)?(?:methodology|methods?|approach|proposed\s+method)\b",
            re.I,
        ),
        "Methodology",
    ),
    (
        re.compile(
            r"^(?:\d+\.?\s+)?(?:experiments?|experimental\s+setup|evaluation)\b",
            re.I,
        ),
        "Experiments",
    ),
    (re.compile(r"^(?:\d+\.?\s+)?results?\b", re.I), "Results"),
    (re.compile(r"^(?:\d+\.?\s+)?discussion\b", re.I), "Discussion"),
    (re.compile(r"^(?:\d+\.?\s+)?conclusions?\b", re.I), "Conclusion"),
    (re.compile(r"^(?:\d+\.?\s+)?references\b", re.I), "References"),
    (re.compile(r"^(?:appendix|appendices)\b", re.I), "Appendix"),
]


@dataclass(frozen=True)
class TextChunk:
    chunk_index: int
    section_name: str
    page_start: int
    page_end: int
    char_start: int
    char_end: int
    content: str
    token_count: int


def estimate_tokens(text: str) -> int:
    """Deterministic token count approximation without model calls."""
    words = len(text.split())
    return max(1, int(round(words * 1.3))) if words > 0 else 0


def _detect_section(paragraph: str) -> str | None:
    first_line = paragraph.splitlines()[0].strip() if paragraph else ""
    if not first_line or len(first_line) > 80:
        return None
    for pattern, label in SECTION_PATTERNS:
        if pattern.match(first_line):
            return label
    return None


@dataclass(frozen=True)
class _Segment:
    page_number: int
    section_name: str
    text: str
    char_start: int
    char_end: int


def _split_oversized_paragraph(
    para: str, max_tokens: int
) -> list[str]:
    """Split an oversized paragraph on sentence boundaries if it exceeds max_tokens."""
    if estimate_tokens(para) <= max_tokens:
        return [para]

    sentences = re.split(r"(?<=[.!?])\s+", para)
    parts: list[str] = []
    current: list[str] = []
    current_tokens = 0
    for sent in sentences:
        sent_tokens = estimate_tokens(sent)
        if current and current_tokens + sent_tokens > max_tokens:
            parts.append(" ".join(current))
            current = [sent]
            current_tokens = sent_tokens
        else:
            current.append(sent)
            current_tokens += sent_tokens
    if current:
        parts.append(" ".join(current))
    return parts


def chunk_pages(
    pages: list[PageContent],
    settings: Settings | None = None,
) -> list[TextChunk]:
    """Create section-aware, page-indexed overlapping chunks from extracted pages."""
    cfg = settings or get_settings()
    target_tokens = cfg.chunk_target_tokens
    overlap_tokens = cfg.chunk_overlap_tokens
    min_tokens = cfg.chunk_min_tokens

    segments: list[_Segment] = []
    current_section = "Front Matter"
    global_offset = 0

    for page in pages:
        if not page.text.strip():
            continue
        paragraphs = [p.strip() for p in re.split(r"\n\s*\n", page.text) if p.strip()]
        # Also split when a section heading appears on its own line inside a block
        expanded_paragraphs: list[str] = []
        for para in paragraphs:
            lines = para.splitlines()
            buf: list[str] = []
            for ln in lines:
                if _detect_section(ln.strip()) and buf:
                    expanded_paragraphs.append("\n".join(buf).strip())
                    buf = [ln]
                else:
                    buf.append(ln)
            if buf:
                expanded_paragraphs.append("\n".join(buf).strip())

        for para in expanded_paragraphs:
            detected = _detect_section(para)
            if detected:
                current_section = detected
            for piece in _split_oversized_paragraph(para, target_tokens):
                start = global_offset
                end = start + len(piece)
                segments.append(
                    _Segment(
                        page_number=page.page_number,
                        section_name=current_section,
                        text=piece,
                        char_start=start,
                        char_end=end,
                    )
                )
                global_offset = end + 2

    if not segments:
        return []

    chunks: list[TextChunk] = []
    buffer: list[_Segment] = []
    buffer_tokens = 0

    def _flush(buf: list[_Segment]) -> None:
        if not buf:
            return
        content = "\n\n".join(s.text for s in buf).strip()
        if not content:
            return
        toks = estimate_tokens(content)
        chunks.append(
            TextChunk(
                chunk_index=len(chunks),
                section_name=buf[0].section_name,
                page_start=min(s.page_number for s in buf),
                page_end=max(s.page_number for s in buf),
                char_start=buf[0].char_start,
                char_end=buf[-1].char_end,
                content=content,
                token_count=toks,
            )
        )

    for seg in segments:
        seg_tokens = estimate_tokens(seg.text)
        section_changed = buffer and seg.section_name != buffer[0].section_name
        exceeds_target = buffer and (buffer_tokens + seg_tokens > target_tokens)

        if section_changed or exceeds_target:
            _flush(buffer)
            if not section_changed and overlap_tokens > 0:
                overlap_buf: list[_Segment] = []
                overlap_acc = 0
                for prev in reversed(buffer):
                    ptoks = estimate_tokens(prev.text)
                    if overlap_acc + ptoks > overlap_tokens:
                        break
                    overlap_buf.insert(0, prev)
                    overlap_acc += ptoks
                buffer = overlap_buf
                buffer_tokens = overlap_acc
            else:
                buffer = []
                buffer_tokens = 0

        buffer.append(seg)
        buffer_tokens += seg_tokens

    if buffer:
        tail_content = "\n\n".join(s.text for s in buffer).strip()
        if (
            chunks
            and estimate_tokens(tail_content) < min_tokens
            and chunks[-1].section_name == buffer[0].section_name
        ):
            last = chunks.pop()
            merged = f"{last.content}\n\n{tail_content}".strip()
            chunks.append(
                TextChunk(
                    chunk_index=last.chunk_index,
                    section_name=last.section_name,
                    page_start=last.page_start,
                    page_end=max(last.page_end, max(s.page_number for s in buffer)),
                    char_start=last.char_start,
                    char_end=buffer[-1].char_end,
                    content=merged,
                    token_count=estimate_tokens(merged),
                )
            )
        else:
            _flush(buffer)

    return chunks
