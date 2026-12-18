import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
import fitz
from app.core.config import Settings, get_settings


class PermanentPDFError(Exception):
    """Non-retryable PDF validation/extraction failure with safe user-facing message."""

    def __init__(self, code: str, message: str) -> None:
        self.code = code
        self.message = message
        super().__init__(message)


@dataclass(frozen=True)
class PageContent:
    page_number: int
    text: str
    char_count: int


@dataclass(frozen=True)
class ExtractionResult:
    page_count: int
    pdf_metadata: dict
    inferred_title: str | None
    inferred_abstract: str | None
    pages: list[PageContent]


def _normalize_text(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n").replace("\x00", "")
    # Rejoin hyphenated line breaks common in academic PDFs
    text = re.sub(r"([A-Za-z])-\n([a-z])", r"\1\2", text)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _order_page_blocks(blocks: list[tuple], page_width: float) -> list[str]:
    """Order PyMuPDF text blocks with two-column awareness."""
    text_blocks = [
        b for b in blocks if len(b) >= 7 and b[6] == 0 and str(b[4]).strip()
    ]
    if not text_blocks:
        return []

    if page_width <= 0:
        text_blocks.sort(key=lambda b: (round(b[1], 1), round(b[0], 1)))
        return [_normalize_text(b[4]) for b in text_blocks if _normalize_text(b[4])]

    mid = page_width / 2.0
    spanning = [
        b for b in text_blocks if b[0] < mid * 0.75 and b[2] > mid * 1.25
    ]
    non_spanning = [b for b in text_blocks if b not in spanning]
    left_col = [b for b in non_spanning if ((b[0] + b[2]) / 2.0) < mid]
    right_col = [b for b in non_spanning if ((b[0] + b[2]) / 2.0) >= mid]

    is_two_column = len(left_col) >= 2 and len(right_col) >= 2
    if not is_two_column:
        text_blocks.sort(key=lambda b: (round(b[1], 1), round(b[0], 1)))
        return [_normalize_text(b[4]) for b in text_blocks if _normalize_text(b[4])]

    # Partition spanning blocks into top headers (above columns) and bottom footers
    col_top = min(min(b[1] for b in left_col), min(b[1] for b in right_col))
    top_spanning = sorted([b for b in spanning if b[1] < col_top], key=lambda b: b[1])
    bottom_spanning = sorted(
        [b for b in spanning if b[1] >= col_top], key=lambda b: b[1]
    )
    left_col.sort(key=lambda b: b[1])
    right_col.sort(key=lambda b: b[1])

    ordered = top_spanning + left_col + right_col + bottom_spanning
    return [_normalize_text(b[4]) for b in ordered if _normalize_text(b[4])]


def _strip_repeated_headers_footers(pages_texts: list[str]) -> list[str]:
    """Remove repeated first/last lines across >= 60% of pages on multi-page PDFs."""
    if len(pages_texts) < 3:
        return pages_texts

    first_lines: list[str] = []
    last_lines: list[str] = []
    split_pages: list[list[str]] = []

    for txt in pages_texts:
        lines = [ln.strip() for ln in txt.splitlines() if ln.strip()]
        split_pages.append(lines)
        if lines:
            if len(lines[0]) <= 120:
                first_lines.append(lines[0])
            if len(lines[-1]) <= 120:
                last_lines.append(lines[-1])

    threshold = max(2, int(len(pages_texts) * 0.6))
    repeated_first = {
        line for line, count in Counter(first_lines).items() if count >= threshold
    }
    repeated_last = {
        line for line, count in Counter(last_lines).items() if count >= threshold
    }

    cleaned_pages: list[str] = []
    for lines in split_pages:
        if lines and lines[0] in repeated_first:
            lines = lines[1:]
        if lines and lines[-1] in repeated_last:
            lines = lines[:-1]
        cleaned_pages.append("\n".join(lines).strip())
    return cleaned_pages


def _infer_title_and_abstract(
    pages: list[PageContent],
) -> tuple[str | None, str | None]:
    """Heuristically infer title and abstract from early pages without inventing data."""
    if not pages:
        return None, None

    first_page_lines = [
        ln.strip() for ln in pages[0].text.splitlines() if ln.strip()
    ]
    inferred_title: str | None = None
    for line in first_page_lines[:6]:
        lower = line.lower()
        if (
            len(line) >= 8
            and len(line) <= 250
            and not lower.startswith(("arxiv:", "doi:", "http", "abstract"))
            and not line.isdigit()
        ):
            inferred_title = line
            break

    early_text = "\n\n".join(p.text for p in pages[:2])
    abstract_match = re.search(
        r"(?im)^(?:abstract)\s*[:.\-]?\s*\n+(.+?)(?=\n\s*(?:1\.?\s+introduction|introduction|keywords|index terms)\b|\Z)",
        early_text,
        flags=re.DOTALL,
    )
    inferred_abstract: str | None = None
    if abstract_match:
        candidate = _normalize_text(abstract_match.group(1))
        if len(candidate) >= 40:
            inferred_abstract = candidate[:3000]

    return inferred_title, inferred_abstract


def extract_pdf(
    pdf_path: Path, settings: Settings | None = None
) -> ExtractionResult:
    """Extract page-level text and metadata from a PDF file using PyMuPDF."""
    cfg = settings or get_settings()

    try:
        doc = fitz.open(str(pdf_path))
    except Exception as exc:
        raise PermanentPDFError(
            "PDF_CORRUPT",
            "The uploaded file could not be opened as a valid PDF.",
        ) from exc

    try:
        if doc.is_encrypted:
            raise PermanentPDFError(
                "PDF_ENCRYPTED",
                "Encrypted or password-protected PDFs are not supported.",
            )

        page_count = doc.page_count
        if page_count <= 0:
            raise PermanentPDFError(
                "PDF_CORRUPT",
                "The uploaded PDF contains no pages.",
            )
        if page_count > cfg.max_pdf_pages:
            raise PermanentPDFError(
                "PDF_TOO_MANY_PAGES",
                f"PDF exceeds the maximum supported limit of {cfg.max_pdf_pages} pages.",
            )

        raw_meta = doc.metadata or {}
        pdf_metadata = {
            "title": (raw_meta.get("title") or "").strip() or None,
            "author": (raw_meta.get("author") or "").strip() or None,
            "subject": (raw_meta.get("subject") or "").strip() or None,
            "keywords": (raw_meta.get("keywords") or "").strip() or None,
            "creator": (raw_meta.get("creator") or "").strip() or None,
            "producer": (raw_meta.get("producer") or "").strip() or None,
        }

        raw_page_texts: list[str] = []
        for page in doc:
            blocks = page.get_text("blocks", sort=False)
            ordered = _order_page_blocks(blocks, page.rect.width)
            raw_page_texts.append("\n\n".join(ordered))

        cleaned_texts = _strip_repeated_headers_footers(raw_page_texts)
        pages = [
            PageContent(
                page_number=idx + 1,
                text=txt,
                char_count=len(txt),
            )
            for idx, txt in enumerate(cleaned_texts)
        ]

        total_chars = sum(p.char_count for p in pages)
        avg_chars = total_chars / page_count
        if total_chars < cfg.min_total_chars or (
            page_count >= 2 and avg_chars < cfg.min_chars_per_page
        ):
            raise PermanentPDFError(
                "PDF_SCANNED_NO_TEXT",
                "The PDF appears to be scanned or image-only with insufficient extractable text.",
            )

        inferred_title, inferred_abstract = _infer_title_and_abstract(pages)
        return ExtractionResult(
            page_count=page_count,
            pdf_metadata=pdf_metadata,
            inferred_title=inferred_title,
            inferred_abstract=inferred_abstract,
            pages=pages,
        )
    finally:
        doc.close()
