"""
Upload safety checks (security/upload_guard.py) and the open-access window
(security/access.py). Every file here is built in memory; nothing harmful
is written to disk.
"""
import io
import sys
import tempfile
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from docx import Document
from pypdf import PdfWriter
from pypdf.generic import DictionaryObject, NameObject, TextStringObject

import logging
import warnings

import security.upload_guard as guard
from security.access import open_access_until
from security.upload_guard import UploadRejected, allow_attempt, inspect_upload

# Keep the test's rejections out of the real security log.
warnings.filterwarnings("ignore", category=DeprecationWarning)
logging.getLogger("pypdf").setLevel(logging.ERROR)
guard.SECURITY_LOG = Path(tempfile.gettempdir()) / "jobmatch_test_security.log"


def rejected(name, data):
    try:
        inspect_upload(name, data)
    except UploadRejected as exc:
        return str(exc)
    return None


# ---------- builders ----------

def pdf_bytes(modify=None):
    writer = PdfWriter()
    writer.add_blank_page(width=612, height=792)
    if modify:
        modify(writer)
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


def docx_bytes():
    document = Document()
    document.add_paragraph("Jane Example")
    document.add_paragraph("Compositor with five years in Nuke.")
    out = io.BytesIO()
    document.save(out)
    return out.getvalue()


def docx_with(extra=None, replace=None):
    """A real .docx, with extra entries added or entries' content replaced."""
    source = zipfile.ZipFile(io.BytesIO(docx_bytes()))
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as target:
        for item in source.infolist():
            content = source.read(item)
            if replace and item.filename in replace:
                content = replace[item.filename](content)
            target.writestr(item, content)
        for name, content in (extra or {}).items():
            target.writestr(name, content)
    return out.getvalue()


# ---------- tests ----------

def test_clean_files_pass():
    assert rejected("resume.pdf", pdf_bytes()) is None
    assert rejected("resume.docx", docx_bytes()) is None
    assert rejected("resume.txt", "Jane Example\nCompositor – Nuke, Houdini\n".encode()) is None


def test_size_and_type():
    assert "extension" in rejected("resume.exe", b"MZ....")
    assert "extension" in rejected("resume", b"hello")
    assert "empty" in rejected("resume.txt", b"")
    assert "too large" in rejected("resume.txt", b"a" * (guard.MAX_UPLOAD_BYTES + 1))


def test_disguised_files():
    program = b"MZ\x90\x00" + b"\x00" * 200
    assert "header" in rejected("resume.pdf", program)
    assert "zip" in rejected("resume.docx", program)
    assert rejected("resume.txt", program) is not None
    assert rejected("resume.txt", b"PK\x03\x04rest") is not None
    assert "plain text" in rejected("resume.txt", bytes(range(1, 32)) * 50)
    # A PDF renamed to .docx is not a Word file.
    assert rejected("resume.docx", pdf_bytes()) is not None


def test_pdf_active_content():
    js = pdf_bytes(lambda w: w.add_js("app.alert('hi');"))
    assert "pdf" in rejected("resume.pdf", js)

    attached = pdf_bytes(lambda w: w.add_attachment("payload.exe", b"MZ"))
    assert "pdf" in rejected("resume.pdf", attached)

    def launch(writer):
        writer._root_object[NameObject("/OpenAction")] = DictionaryObject({
            NameObject("/S"): NameObject("/Launch"),
            NameObject("/F"): TextStringObject("calc.exe"),
        })
    assert "Launch" in rejected("resume.pdf", pdf_bytes(launch))

    # Hex-escaped names (/J#61vaScript) are decoded before checking.
    clean = pdf_bytes()
    sneaky = clean.replace(b"%%EOF", b"% /J#61vaScript\n%%EOF")
    assert "JavaScript" in rejected("resume.pdf", sneaky)

    # A plain "open at page 1" action is fine.
    def goto(writer):
        writer._root_object[NameObject("/OpenAction")] = writer._root_object["/Pages"]
    assert rejected("resume.pdf", pdf_bytes(goto)) is None


def test_pdf_page_limit_and_junk():
    def many(writer):
        for _ in range(guard.MAX_PDF_PAGES):
            writer.add_blank_page(width=612, height=792)
    assert "pages" in rejected("resume.pdf", pdf_bytes(many))
    assert "unreadable" in rejected("resume.pdf", b"%PDF-1.7\n garbage")


def test_docx_dangerous_parts():
    assert "macros" in rejected("r.docx", docx_with({"word/vbaProject.bin": b"x"}))
    assert "ActiveX" in rejected("r.docx", docx_with({"word/activeX/activeX1.xml": b"<x/>"}))
    assert "embedded" in rejected("r.docx", docx_with({"word/media/tool.exe": b"MZ"}))
    assert "OLE" in rejected("r.docx", docx_with({"word/embeddings/oleObject1.xlsx": b"x"}))
    assert "unsafe entry path" in rejected("r.docx", docx_with({"../evil.txt": b"x"}))

    entity = docx_with(replace={
        "word/document.xml": lambda c: b'<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "aaaa">]>' + c.split(b"?>", 1)[1],
    })
    assert "DOCTYPE" in rejected("r.docx", entity)

    remote = docx_with(replace={
        "word/_rels/document.xml.rels": lambda c: c.replace(
            b"</Relationships>",
            b'<Relationship Id="rId99" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/attachedTemplate" '
            b'Target="http://example.com/t.dotm" TargetMode="External"/></Relationships>'),
    })
    assert "external" in rejected("r.docx", remote)

    # External hyperlinks are normal in resumes (LinkedIn, portfolio).
    link = docx_with(replace={
        "word/_rels/document.xml.rels": lambda c: c.replace(
            b"</Relationships>",
            b'<Relationship Id="rId98" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink" '
            b'Target="https://example.com" TargetMode="External"/></Relationships>'),
    })
    assert rejected("r.docx", link) is None

    missing = io.BytesIO()
    with zipfile.ZipFile(missing, "w") as z:
        z.writestr("hello.txt", "hi")
    assert "missing Word parts" in rejected("r.docx", missing.getvalue())


def test_docx_zip_bomb():
    bomb = docx_with({"word/media/big.xml": b"\x00" * (8 * 1024 * 1024)})
    assert "ratio" in rejected("r.docx", bomb)


def test_antivirus_on_clean_file():
    if sys.platform != "win32":
        print("  (antivirus scan skipped: not Windows)")
        return
    path = guard.save_checked_upload("resume.docx", docx_bytes())
    try:
        assert path.exists() and path.suffix == ".docx"
    finally:
        path.unlink()


def test_rejection_is_logged_without_content():
    guard.SECURITY_LOG.unlink(missing_ok=True)
    try:
        guard.save_checked_upload("Jane_Example_Resume.pdf", b"MZ secret content")
    except UploadRejected:
        pass
    else:
        raise AssertionError("expected rejection")
    log = guard.SECURITY_LOG.read_text(encoding="utf-8")
    assert "upload rejected" in log and "sha256" in log
    assert "Jane" not in log and "secret" not in log
    guard.SECURITY_LOG.unlink(missing_ok=True)


def test_rate_limit():
    history = []
    assert all(allow_attempt(history, 1000 + i) for i in range(10))
    assert not allow_attempt(history, 1011)
    assert allow_attempt(history, 1000 + 601)  # oldest attempts aged out


def test_open_access_window():
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "open_access_until.txt"
        now = datetime(2026, 12, 9, 12, 0, tzinfo=timezone.utc)

        assert open_access_until(now, path) is None              # no file

        path.write_text("2026-12-10T12:00:00Z", encoding="ascii")
        assert open_access_until(now, path) is not None          # open
        assert open_access_until(now + timedelta(hours=25), path) is None  # expired

        path.write_text("﻿2026-12-10T12:00:00Z", encoding="utf-8")
        assert open_access_until(now, path) is not None          # BOM is fine

        path.write_text("tomorrow", encoding="ascii")
        assert open_access_until(now, path) is None              # junk -> closed


TESTS = [
    test_clean_files_pass,
    test_size_and_type,
    test_disguised_files,
    test_pdf_active_content,
    test_pdf_page_limit_and_junk,
    test_docx_dangerous_parts,
    test_docx_zip_bomb,
    test_antivirus_on_clean_file,
    test_rejection_is_logged_without_content,
    test_rate_limit,
    test_open_access_window,
]


if __name__ == "__main__":
    for test in TESTS:
        test()
        print(f"PASS {test.__name__}")
    print("ALL UPLOAD GUARD TESTS PASSED")
