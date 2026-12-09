"""
Checks every uploaded resume before the app reads it.

The public copy of the app runs on a personal computer, so an uploaded file
must never be able to harm it. Each upload goes through these layers, and
any failure rejects it:

1. Size and type: at most MAX_UPLOAD_BYTES, and only .pdf, .docx or .txt.
2. Real file type: the bytes must match the extension (a renamed .exe is
   not a PDF).
3. Structure: no active content. PDFs may not carry JavaScript, launch
   actions, embedded files or XFA forms. DOCX files may not carry macros,
   ActiveX, embedded programs, remote templates or XML entity tricks, and
   may not be zip bombs. Text files must be plain text.
4. Antivirus: on Windows, the saved file is scanned by Microsoft Defender
   before it is opened.

Visitors never see why a file was rejected: the app shows its usual
"couldn't read this resume" message. The reason goes to a local log
(data/logs/security.log) with the file's size and hash, never its name or
content.
"""

from __future__ import annotations

import hashlib
import io
import json
import os
import re
import subprocess
import tempfile
import zipfile
from datetime import datetime, timezone
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parents[1]
SECURITY_LOG = PROJECT_DIR / "data" / "logs" / "security.log"

MAX_UPLOAD_BYTES = 10 * 1024 * 1024          # 10 MB; resumes are far smaller
ALLOWED_EXTENSIONS = (".pdf", ".docx", ".txt")

# PDF limits
MAX_PDF_PAGES = 30
DANGEROUS_PDF_NAMES = {
    "JavaScript", "JS", "Launch", "EmbeddedFile", "EmbeddedFiles",
    "RichMedia", "XFA", "ImportData", "SubmitForm", "GoToE", "GoToR",
}
DANGEROUS_PDF_ACTIONS = {
    "JavaScript", "Launch", "ImportData", "SubmitForm", "GoToE", "GoToR",
    "RichMediaExecute", "Rendition", "Sound", "Movie",
}
DANGEROUS_PDF_ANNOTATIONS = {"FileAttachment", "RichMedia", "Screen", "Movie", "Sound", "3D"}

# DOCX (zip) limits
MAX_ZIP_ENTRIES = 500
MAX_ZIP_TOTAL_BYTES = 50 * 1024 * 1024
MAX_ZIP_RATIO = 200                           # uncompressed / compressed
EXECUTABLE_EXTENSIONS = {
    ".exe", ".dll", ".scr", ".com", ".bat", ".cmd", ".ps1", ".vbs", ".vbe",
    ".js", ".jse", ".wsf", ".wsh", ".hta", ".msi", ".msp", ".jar", ".lnk",
    ".cpl", ".sys", ".pif", ".reg", ".docm", ".dotm", ".xlsm", ".xlam",
    ".pptm", ".ppam", ".bin",
}

# Text limits
BINARY_SIGNATURES = (
    b"MZ", b"PK\x03\x04", b"%PDF", b"\x7fELF", b"\xca\xfe\xba\xbe",
    b"\xcf\xfa\xed\xfe", b"\xd0\xcf\x11\xe0", b"Rar!", b"7z\xbc\xaf",
    b"\x1f\x8b",
)

DEFENDER_TIMEOUT_SECONDS = 60


class UploadRejected(Exception):
    """The upload failed a safety check. The message is for the log only."""


# ------------------------------------------------------------------
# Logging
# ------------------------------------------------------------------

def log_security_event(event: str, reason: str, data: bytes | None = None,
                       extension: str = "") -> None:
    """Append one line to the security log. Never logs names or content."""
    entry = {
        "time": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "event": event,
        "reason": reason,
        "extension": extension,
    }
    if data is not None:
        entry["size"] = len(data)
        entry["sha256"] = hashlib.sha256(data).hexdigest()
    try:
        SECURITY_LOG.parent.mkdir(parents=True, exist_ok=True)
        with SECURITY_LOG.open("a", encoding="utf-8") as log:
            log.write(json.dumps(entry) + "\n")
    except OSError:
        pass


# ------------------------------------------------------------------
# Layer 1-3: inspect the bytes
# ------------------------------------------------------------------

def inspect_upload(filename: str, data: bytes) -> str:
    """Check an upload's bytes. Returns the safe extension to save it with.

    Raises UploadRejected if the file is too big, of the wrong type, or
    carries active content.
    """
    extension = Path(filename or "").suffix.lower()

    if extension not in ALLOWED_EXTENSIONS:
        raise UploadRejected(f"extension not allowed: {extension or 'none'}")
    if not data:
        raise UploadRejected("empty file")
    if len(data) > MAX_UPLOAD_BYTES:
        raise UploadRejected(f"too large: {len(data)} bytes")

    if extension == ".pdf":
        _inspect_pdf(data)
    elif extension == ".docx":
        _inspect_docx(data)
    else:
        _inspect_txt(data)

    return extension


# ---------- PDF ----------

_PDF_NAME = re.compile(rb"/([A-Za-z0-9#_.+-]+)")
_HEX_ESCAPE = re.compile(rb"#([0-9A-Fa-f]{2})")


def _pdf_names(data: bytes) -> set[str]:
    """Every /Name in the raw bytes, with #xx escapes decoded."""
    names = set()
    for match in _PDF_NAME.finditer(data):
        raw = _HEX_ESCAPE.sub(lambda m: bytes([int(m.group(1), 16)]), match.group(1))
        names.add(raw.decode("latin-1"))
    return names


def _inspect_pdf(data: bytes) -> None:
    if b"%PDF-" not in data[:1024]:
        raise UploadRejected("pdf: missing %PDF header")

    found = _pdf_names(data) & DANGEROUS_PDF_NAMES
    if found:
        raise UploadRejected(f"pdf: active content {sorted(found)}")

    # Objects inside compressed object streams are not visible in the raw
    # bytes, so also walk the parsed structure.
    from pypdf import PdfReader

    try:
        reader = PdfReader(io.BytesIO(data), strict=False)
        if reader.is_encrypted and not reader.decrypt(""):
            raise UploadRejected("pdf: encrypted")
        page_count = len(reader.pages)
        if page_count > MAX_PDF_PAGES:
            raise UploadRejected(f"pdf: too many pages ({page_count})")

        catalog = reader.trailer["/Root"].get_object()
        _check_pdf_catalog(catalog)

        for page in reader.pages:
            _check_pdf_action(page.get("/AA"))
            for annotation in page.get("/Annots") or []:
                annotation = annotation.get_object()
                subtype = str(annotation.get("/Subtype", "")).lstrip("/")
                if subtype in DANGEROUS_PDF_ANNOTATIONS:
                    raise UploadRejected(f"pdf: annotation {subtype}")
                _check_pdf_action(annotation.get("/A"))
                _check_pdf_action(annotation.get("/AA"))
    except UploadRejected:
        raise
    except Exception as exc:
        raise UploadRejected(f"pdf: unreadable ({type(exc).__name__})") from None


def _check_pdf_catalog(catalog) -> None:
    names = catalog.get("/Names")
    if names is not None:
        names = names.get_object()
        for key in ("/JavaScript", "/EmbeddedFiles"):
            if key in names:
                raise UploadRejected(f"pdf: catalog {key}")

    acroform = catalog.get("/AcroForm")
    if acroform is not None and "/XFA" in acroform.get_object():
        raise UploadRejected("pdf: XFA form")

    _check_pdf_action(catalog.get("/OpenAction"))
    _check_pdf_action(catalog.get("/AA"))


def _check_pdf_action(action, depth: int = 0) -> None:
    """Reject dangerous actions, including chained /Next actions."""
    if action is None or depth > 20:
        return
    action = action.get_object()

    # /OpenAction may be a plain destination array (go to page 1): fine.
    if not hasattr(action, "get"):
        return

    # /AA is a dictionary of trigger -> action.
    if "/S" not in action:
        for value in action.values():
            _check_pdf_action(value, depth + 1)
        return

    kind = str(action.get("/S", "")).lstrip("/")
    if kind in DANGEROUS_PDF_ACTIONS:
        raise UploadRejected(f"pdf: action {kind}")

    following = action.get("/Next")
    if following is not None:
        following = following.get_object()
        items = following if isinstance(following, list) else [following]
        for item in items:
            _check_pdf_action(item, depth + 1)


# ---------- DOCX ----------

_EXTERNAL_RELATIONSHIP = re.compile(rb"<Relationship\b[^>]*>", re.IGNORECASE)


def _inspect_docx(data: bytes) -> None:
    if not data.startswith(b"PK\x03\x04"):
        raise UploadRejected("docx: not a zip file")

    try:
        archive = zipfile.ZipFile(io.BytesIO(data))
        entries = archive.infolist()
    except Exception as exc:
        raise UploadRejected(f"docx: bad zip ({type(exc).__name__})") from None

    if len(entries) > MAX_ZIP_ENTRIES:
        raise UploadRejected(f"docx: too many entries ({len(entries)})")

    total = 0
    names = set()
    for entry in entries:
        name = entry.filename
        lower = name.lower()
        names.add(name)
        total += entry.file_size

        if entry.flag_bits & 0x1:
            raise UploadRejected("docx: encrypted entry")
        if name.startswith(("/", "\\")) or ".." in name.split("/") or "\\" in name or ":" in name:
            raise UploadRejected("docx: unsafe entry path")
        if entry.file_size > 1024 * 1024 and entry.file_size > MAX_ZIP_RATIO * max(entry.compress_size, 1):
            raise UploadRejected("docx: compression ratio too high")
        if "vbaproject" in lower or "vbadata" in lower:
            raise UploadRejected("docx: macros")
        if "/activex/" in lower:
            raise UploadRejected("docx: ActiveX")
        if Path(lower).suffix in EXECUTABLE_EXTENSIONS:
            raise UploadRejected(f"docx: embedded {Path(lower).suffix}")
        if "/embeddings/" in lower and "oleobject" in lower:
            raise UploadRejected("docx: embedded OLE object")

    if total > MAX_ZIP_TOTAL_BYTES:
        raise UploadRejected(f"docx: unpacks to {total} bytes")
    if "[Content_Types].xml" not in names or "word/document.xml" not in names:
        raise UploadRejected("docx: missing Word parts")

    for entry in entries:
        lower = entry.filename.lower()
        if not (lower.endswith(".xml") or lower.endswith(".rels")):
            continue
        content = archive.read(entry)

        if b"<!DOCTYPE" in content or b"<!ENTITY" in content:
            raise UploadRejected("docx: XML DOCTYPE/ENTITY")

        if lower == "[content_types].xml" and (
            b"macroEnabled" in content or b"vbaProject" in content
        ):
            raise UploadRejected("docx: macro content type")

        if lower.endswith(".rels"):
            for relationship in _EXTERNAL_RELATIONSHIP.findall(content):
                if b'TargetMode="External"' in relationship and b"/hyperlink" not in relationship:
                    raise UploadRejected("docx: external relationship")


# ---------- TXT ----------

def _inspect_txt(data: bytes) -> None:
    if data.startswith(BINARY_SIGNATURES):
        raise UploadRejected("txt: binary file signature")
    if b"\x00" in data:
        raise UploadRejected("txt: NUL bytes")

    text = data.decode("utf-8", errors="replace")
    bad = text.count("\ufffd") + sum(
        1 for char in text if ord(char) < 32 and char not in "\t\n\r\f"
    )
    if bad > max(10, len(text) // 50):
        raise UploadRejected("txt: not plain text")


# ------------------------------------------------------------------
# Layer 4: antivirus
# ------------------------------------------------------------------

def _find_defender() -> Path | None:
    candidates = [Path(r"C:\Program Files\Windows Defender\MpCmdRun.exe")]
    platform = Path(r"C:\ProgramData\Microsoft\Windows Defender\Platform")
    if platform.is_dir():
        candidates = sorted(platform.glob("*/MpCmdRun.exe"), reverse=True) + candidates
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    return None


def scan_with_antivirus(path: Path) -> None:
    """Scan a saved file with Microsoft Defender. Raises UploadRejected
    if it finds a threat, or if the scan cannot run (fail closed).

    Not on Windows (for example the GitHub test runner), there is nothing
    to call and the scan is skipped.
    """
    if os.name != "nt":
        return

    scanner = _find_defender()
    if scanner is None:
        raise UploadRejected("antivirus: Microsoft Defender not found")

    try:
        result = subprocess.run(
            [str(scanner), "-Scan", "-ScanType", "3", "-File", str(path),
             "-DisableRemediation"],
            capture_output=True,
            timeout=DEFENDER_TIMEOUT_SECONDS,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except subprocess.TimeoutExpired:
        raise UploadRejected("antivirus: scan timed out") from None
    except OSError as exc:
        raise UploadRejected(f"antivirus: could not run ({exc.__class__.__name__})") from None

    if result.returncode == 2:
        raise UploadRejected("antivirus: threat found")
    if result.returncode != 0:
        raise UploadRejected(f"antivirus: scan failed (exit {result.returncode})")

    # Real-time protection may have quarantined the file while scanning.
    if not path.exists():
        raise UploadRejected("antivirus: file removed by real-time protection")


# ------------------------------------------------------------------
# All layers together
# ------------------------------------------------------------------

def save_checked_upload(filename: str, data: bytes) -> Path:
    """Run every check and return the path of a safe temporary copy.

    The caller deletes the file when done. Raises UploadRejected (already
    logged) if the file fails any check.
    """
    extension = Path(filename or "").suffix.lower()
    try:
        extension = inspect_upload(filename, data)

        try:
            with tempfile.NamedTemporaryFile(delete=False, suffix=extension) as handle:
                handle.write(data)
                path = Path(handle.name)
        except OSError as exc:
            # Real-time protection can block writing a known threat.
            raise UploadRejected(f"could not save ({exc.__class__.__name__})") from None

        try:
            scan_with_antivirus(path)
        except UploadRejected:
            try:
                path.unlink()
            except OSError:
                pass
            raise

        return path
    except UploadRejected as exc:
        log_security_event("upload rejected", str(exc), data, extension)
        raise


# ------------------------------------------------------------------
# Rate limit
# ------------------------------------------------------------------

def allow_attempt(history: list, now: float, limit: int = 10,
                  window_seconds: int = 600) -> bool:
    """Sliding-window limit on uploads per browser session.

    `history` is the session's list of past attempt times; it is pruned
    and, when allowed, the new attempt is appended.
    """
    history[:] = [moment for moment in history if now - moment < window_seconds]
    if len(history) >= limit:
        return False
    history.append(now)
    return True
