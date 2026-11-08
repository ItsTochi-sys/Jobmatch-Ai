from pathlib import Path

from pypdf import PdfReader
from docx import Document


SUPPORTED_TYPES = {
    ".pdf",
    ".docx",
    ".txt",
}


def extract_pdf(path: Path) -> str:
    reader = PdfReader(str(path))

    pages = []

    for page in reader.pages:
        text = page.extract_text() or ""
        pages.append(text)

    return "\n".join(pages).strip()


def extract_docx(path: Path) -> str:
    document = Document(str(path))

    paragraphs = []

    for paragraph in document.paragraphs:
        if paragraph.text.strip():
            paragraphs.append(paragraph.text.strip())

    for table in document.tables:
        for row in table.rows:
            cells = []

            for cell in row.cells:
                if cell.text.strip():
                    cells.append(cell.text.strip())

            if cells:
                paragraphs.append(" | ".join(cells))

    return "\n".join(paragraphs).strip()


def extract_txt(path: Path) -> str:
    return path.read_text(
        encoding="utf-8",
        errors="replace"
    ).strip()


def extract_resume_text(file_path: str) -> str:
    path = Path(file_path)

    if not path.exists():
        raise FileNotFoundError(
            f"Resume file not found: {path}"
        )

    extension = path.suffix.lower()

    if extension not in SUPPORTED_TYPES:
        raise ValueError(
            f"Unsupported resume type: {extension}. "
            f"Supported types: {sorted(SUPPORTED_TYPES)}"
        )

    if extension == ".pdf":
        return extract_pdf(path)

    if extension == ".docx":
        return extract_docx(path)

    if extension == ".txt":
        return extract_txt(path)

    raise ValueError("Unsupported resume format.")
