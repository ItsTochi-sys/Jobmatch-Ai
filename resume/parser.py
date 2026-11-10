from pathlib import Path
import re
import unicodedata

from pypdf import PdfReader
from docx import Document


SUPPORTED_TYPES = {
    ".pdf",
    ".docx",
    ".txt",
}


# A wide run of spaces in pypdf's layout mode marks a visible gap between
# two pieces of text on the same line (e.g. a name on the left and a job
# title on the right: ~49 spaces). Justified body text also shows gaps
# inside words in layout mode ("Sce   ne", 11-19 spaces), so only wide
# gaps followed by a capital letter count as a separate piece.
_LAYOUT_GAP = re.compile(r" {3,}")
_MIN_SEPARATE_GAP = 20


def _split_glued_segments(text: str, layout_text: str) -> str:
    """
    pypdf's default extraction joins text pieces that share a line with no
    separator, so "JASWANTH GOGINENI" + "CINEMATIC ARTIST" becomes
    "JASWANTH GOGINENICINEMATIC ARTIST". Layout mode keeps the visual gap.
    Use it only to find those joins and put a line break there; the rest
    of the default text is left unchanged.
    """
    for layout_line in layout_text.splitlines():
        line = layout_line.strip()
        gaps = list(_LAYOUT_GAP.finditer(line))

        for index, gap in enumerate(gaps):
            start = gaps[index - 1].end() if index else 0
            end = gaps[index + 1].start() if index + 1 < len(gaps) else len(line)
            left = line[start:gap.start()].strip()
            right = line[gap.end():end].strip()

            if (
                not left
                or not right
                or len(gap.group()) < _MIN_SEPARATE_GAP
                or not right[0].isupper()
            ):
                continue

            glued = left + right
            if glued in text:
                text = text.replace(glued, left + "\n" + right, 1)

    return text


def extract_pdf(path: Path) -> str:
    reader = PdfReader(str(path))

    pages = []

    for page in reader.pages:
        text = page.extract_text() or ""

        try:
            layout_text = page.extract_text(extraction_mode="layout") or ""
        except Exception:
            layout_text = ""

        if layout_text:
            text = _split_glued_segments(text, layout_text)

        pages.append(text)

    return "\n".join(pages).strip()


def _docx_table_lines(table) -> list:
    """Every paragraph of every cell, cell by cell; merged cells once."""
    lines = []
    seen_cells = set()
    for row in table.rows:
        for cell in row.cells:
            if id(cell._tc) in seen_cells:   # merged cells repeat
                continue
            seen_cells.add(id(cell._tc))
            for paragraph in cell.paragraphs:
                if paragraph.text.strip():
                    lines.append(paragraph.text.strip())
            for inner in cell.tables:
                lines.extend(_docx_table_lines(inner))
    return lines


def extract_docx(path: Path) -> str:
    """Text in document order: paragraphs and tables as they appear.

    Tables used to be appended after all paragraphs, so a skills table
    under "Skills" ended up after "Disclaimer" at the end of the text.
    Page-header text (often the name and contact details) comes first.
    """
    from docx.table import Table
    from docx.text.paragraph import Paragraph

    document = Document(str(path))

    lines = []

    seen_headers = set()
    for section in document.sections:
        header = section.header
        if header.is_linked_to_previous or id(header._element) in seen_headers:
            continue
        seen_headers.add(id(header._element))
        for paragraph in header.paragraphs:
            if paragraph.text.strip():
                lines.append(paragraph.text.strip())

    for child in document.element.body.iterchildren():
        tag = child.tag.rsplit("}", 1)[-1]
        if tag == "p":
            text = Paragraph(child, document).text.strip()
            if text:
                lines.append(text)
        elif tag == "tbl":
            lines.extend(_docx_table_lines(Table(child, document)))

    return "\n".join(lines).strip()


def extract_txt(path: Path) -> str:
    return path.read_text(
        encoding="utf-8",
        errors="replace"
    ).strip()


# Typographic ligatures (ﬀ ﬁ ﬂ ﬃ ﬄ ﬅ ﬆ) are common in designed PDFs.
# Left as-is, "workﬂows" does not match "workflows" in the matcher or in
# the generators' claim validation.
_LIGATURES = {
    code: unicodedata.normalize("NFKC", chr(code))
    for code in range(0xFB00, 0xFB07)
}


def _replace_ligatures(text: str) -> str:
    return text.translate(_LIGATURES)


def extract_resume_text(file_path: str) -> str:
    return _replace_ligatures(_extract_resume_text(file_path))


def _extract_resume_text(file_path: str) -> str:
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
