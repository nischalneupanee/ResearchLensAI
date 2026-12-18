import io
from pathlib import Path
import fitz
import pytest
from app.core.errors import AppError
from app.core.storage import LocalFileStorage
from app.modules.ingestion.chunker import chunk_pages
from app.modules.ingestion.extractor import PermanentPDFError, extract_pdf
from app.modules.ingestion.validator import sanitize_filename, validate_pdf_upload


def _make_single_column_pdf(path: Path) -> None:
    doc = fitz.open()
    # Page 1: Title, Abstract, Introduction + header/footer
    p1 = doc.new_page()
    p1.insert_text((72, 40), "Journal of Machine Learning Research 2025")
    p1.insert_text((72, 85), "Efficient Grounded Retrieval for Academic Papers")
    p1.insert_text((72, 120), "Abstract")
    p1.insert_text(
        (72, 145),
        "We present a deterministic chunking and page-preserving pipeline for academic PDFs. "
        "Our evaluation demonstrates high recall across multi-page scientific documents.",
    )
    p1.insert_text((72, 210), "1. Introduction")
    p1.insert_text(
        (72, 235),
        "Academic literature reviews require verifiable citations pointing to exact source pages. "
        "Generic document loaders often discard layout structure and page boundaries.",
    )
    p1.insert_text((72, 760), "Page Footer - Confidential Draft")

    # Page 2: Empty page
    doc.new_page()

    # Page 3: Methodology + repeated header/footer
    p3 = doc.new_page()
    p3.insert_text((72, 40), "Journal of Machine Learning Research 2025")
    p3.insert_text((72, 85), "2. Methodology")
    p3.insert_text(
        (72, 115),
        "Each PDF is parsed block-by-block while preserving 1-indexed page numbers and section headings.",
    )
    p3.insert_text((72, 760), "Page Footer - Confidential Draft")

    # Page 4: Conclusion + repeated header/footer
    p4 = doc.new_page()
    p4.insert_text((72, 40), "Journal of Machine Learning Research 2025")
    p4.insert_text((72, 85), "3. Conclusion")
    p4.insert_text(
        (72, 115),
        "Preserving page bounds during chunking enables reliable downstream citation verification.",
    )
    p4.insert_text((72, 760), "Page Footer - Confidential Draft")

    doc.set_metadata({"title": "Efficient Grounded Retrieval", "author": "Ada Lovelace, Alan Turing"})
    doc.save(str(path))
    doc.close()


def _make_two_column_pdf(path: Path) -> None:
    doc = fitz.open()
    page = doc.new_page(width=612, height=792)
    # Spanning title
    page.insert_text((72, 60), "Two-Column Academic Layout Test Paper")
    # Left column blocks
    page.insert_text((50, 120), "LEFT_COL_FIRST paragraph introducing the problem.")
    page.insert_text((50, 200), "LEFT_COL_SECOND paragraph detailing the baseline.")
    # Right column blocks
    page.insert_text((340, 120), "RIGHT_COL_FIRST paragraph presenting results.")
    page.insert_text((340, 200), "RIGHT_COL_SECOND paragraph concluding the study.")
    doc.save(str(path))
    doc.close()


def test_validator_and_storage_security(tmp_path: Path) -> None:
    assert sanitize_filename("../../etc/passwd.pdf") == "passwd.pdf"

    with pytest.raises(AppError) as exc_ext:
        validate_pdf_upload("notes.txt", "text/plain", b"%PDF-1.4")
    assert exc_ext.value.code == "INVALID_FILE_TYPE"

    with pytest.raises(AppError) as exc_sig:
        validate_pdf_upload("paper.pdf", "application/pdf", b"NOTAPDF!")
    assert exc_sig.value.code == "INVALID_PDF_SIGNATURE"

    storage = LocalFileStorage(str(tmp_path))
    with pytest.raises(AppError) as exc_trav:
        storage.get_local_path("../../escape.pdf")
    assert exc_trav.value.code == "INVALID_STORAGE_KEY"

    with pytest.raises(AppError) as exc_big:
        storage.save_stream("u/d/v.pdf", io.BytesIO(b"%PDF-" + b"x" * 200), max_bytes=100)
    assert exc_big.value.code == "FILE_TOO_LARGE"


def test_single_column_extraction_metadata_and_chunking(tmp_path: Path) -> None:
    pdf_path = tmp_path / "single.pdf"
    _make_single_column_pdf(pdf_path)

    res = extract_pdf(pdf_path)
    assert res.page_count == 4
    assert res.pdf_metadata["title"] == "Efficient Grounded Retrieval"
    assert res.pdf_metadata["author"] == "Ada Lovelace, Alan Turing"
    assert res.inferred_title == "Efficient Grounded Retrieval for Academic Papers"
    assert res.inferred_abstract is not None
    assert "deterministic chunking" in res.inferred_abstract
    # Empty page 2 preserved
    assert res.pages[1].page_number == 2
    assert res.pages[1].text == ""
    # Repeated header stripped
    assert "Journal of Machine Learning Research 2025" not in res.pages[0].text

    chunks = chunk_pages(res.pages)
    assert len(chunks) >= 3
    assert [c.chunk_index for c in chunks] == list(range(len(chunks)))
    sections = {c.section_name for c in chunks}
    assert "Abstract" in sections
    assert "Methodology" in sections
    for c in chunks:
        assert 1 <= c.page_start <= c.page_end <= 4
        assert c.token_count > 0


def test_two_column_reading_order(tmp_path: Path) -> None:
    pdf_path = tmp_path / "two_col.pdf"
    _make_two_column_pdf(pdf_path)

    res = extract_pdf(pdf_path)
    text = res.pages[0].text
    assert text.index("LEFT_COL_FIRST") < text.index("LEFT_COL_SECOND")
    assert text.index("LEFT_COL_SECOND") < text.index("RIGHT_COL_FIRST")
    assert text.index("RIGHT_COL_FIRST") < text.index("RIGHT_COL_SECOND")


def test_scanned_and_corrupt_pdf_detection(tmp_path: Path) -> None:
    scanned = tmp_path / "scanned.pdf"
    doc = fitz.open()
    doc.new_page()
    doc.new_page()
    doc.save(str(scanned))
    doc.close()

    with pytest.raises(PermanentPDFError) as exc_scan:
        extract_pdf(scanned)
    assert exc_scan.value.code == "PDF_SCANNED_NO_TEXT"

    corrupt = tmp_path / "corrupt.pdf"
    corrupt.write_bytes(b"%PDF-1.4\ncorrupt-body")
    with pytest.raises(PermanentPDFError) as exc_corrupt:
        extract_pdf(corrupt)
    assert exc_corrupt.value.code == "PDF_CORRUPT"
