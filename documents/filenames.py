"""Download file names: Firstname_Lastname_Jobrole_Resume.pdf.

Example: "JASWANTH GOGINENI" applying for "Cinematic Artist, Screenshot
Specialist" -> Jaswanth_Gogineni_Cinematic_Artist_Screenshot_Specialist_Resume.pdf
"""

import re
import unicodedata

MAX_ROLE_LENGTH = 60

_SMALL_WORDS = {"and", "or", "of", "the", "for", "in", "at", "to", "a", "an", "with"}

# Kinds of document -> the last word of the file name.
DOCUMENT_SUFFIXES = {
    "resume": "Resume",
    "cover_letter": "Coverletter",
}


def _words(text: str) -> list:
    """Letters and digits only, split into words (accents removed)."""
    ascii_text = (
        unicodedata.normalize("NFKD", str(text or ""))
        .encode("ascii", "ignore")
        .decode("ascii")
    )
    return re.findall(r"[A-Za-z0-9]+", ascii_text)


def _capitalize(word: str) -> str:
    # "JASWANTH" -> "Jaswanth", "gogineni" -> "Gogineni"; keep mixed case
    # such as "McDonald" or "UE5" as written.
    if word.isupper() or word.islower():
        return word[:1].upper() + word[1:].lower() if word.isalpha() else word
    return word


def _name_part(full_name: str) -> str:
    words = _words(full_name)
    if not words:
        return ""
    if len(words) > 2:
        words = [words[0], words[-1]]  # first and last name only
    return "_".join(_capitalize(word) for word in words)


def _role_part(job_title: str) -> str:
    words = [_capitalize(word) if word.isupper() and len(word) > 3 else word
             for word in _words(job_title)]
    role = ""
    for word in words:
        candidate = f"{role}_{word}" if role else word
        if len(candidate) > MAX_ROLE_LENGTH:
            break
        role = candidate
    # Title-case ordinary lowercase words ("artist" -> "Artist"), but keep
    # small joining words lowercase ("Bookkeeper_and_Payroll").
    result = []
    for index, word in enumerate(word for word in role.split("_") if word):
        if index and word.lower() in _SMALL_WORDS:
            result.append(word.lower())
        elif word.islower():
            result.append(word[:1].upper() + word[1:])
        else:
            result.append(word)
    return "_".join(result)


def document_filename(
    candidate_name: str,
    job_title: str,
    kind: str,
) -> str:
    """Build the download name; missing parts are simply left out."""
    suffix = DOCUMENT_SUFFIXES[kind]
    parts = [
        part
        for part in (_name_part(candidate_name), _role_part(job_title), suffix)
        if part
    ]
    return "_".join(parts) + ".pdf"
