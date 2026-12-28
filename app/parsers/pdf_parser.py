from pathlib import Path
import pymupdf


def extract_text_from_pdf(file_path: str | Path) -> str:
    """Extract plain text from a PDF file and validate that readable text exists."""
    path = Path(file_path)
    if not path.exists() or not path.is_file():
        raise FileNotFoundError(f"Resume PDF not found: {path}")

    try:
        document = pymupdf.open(path)
    except Exception as exc:
        raise ValueError(f"Failed to open PDF '{path.name}': {exc}") from exc

    try:
        pages_text = [page.get_text() for page in document]
    except Exception as exc:
        raise ValueError(f"Failed to read text from PDF '{path.name}': {exc}") from exc
    finally:
        document.close()

    resume_text = "\n".join(pages_text).strip()
    if not resume_text:
        raise ValueError(f"PDF '{path.name}' contains no extractable text.")

    return resume_text


def extract_text_from_pdf_bytes(
    pdf_bytes: bytes,
    filename: str = "uploaded.pdf",
) -> str:
    """Extract plain text from in-memory PDF bytes without writing to disk."""
    if not pdf_bytes:
        raise ValueError(f"PDF '{filename}' is empty.")

    try:
        document = pymupdf.open(stream=pdf_bytes, filetype="pdf")
    except Exception as exc:
        raise ValueError(f"Failed to open PDF '{filename}': {exc}") from exc

    try:
        pages_text = [page.get_text() for page in document]
    except Exception as exc:
        raise ValueError(f"Failed to read text from PDF '{filename}': {exc}") from exc
    finally:
        document.close()

    resume_text = "\n".join(pages_text).strip()
    if not resume_text:
        raise ValueError(f"PDF '{filename}' contains no extractable text.")

    return resume_text
