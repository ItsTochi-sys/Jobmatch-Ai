"""Which Improve answers may appear on the tailored resume.

The "Additional Qualifications" section prints the candidate's own words.
It must never print the app's internal notes ("Skill: Katana",
"Listed in resume skills/projects: unreal", 'Related: "..."'), the job's
requirement text, or lines the resume already contains. Those were
pasted into the Improve form from the Evidence check box and ended up on
a downloaded resume (2026-11-09).
"""

import re
from typing import Iterable, List

# Labels the app itself puts in front of evidence (matcher evidence and
# the semantic evidence ranking). A candidate's own sentence never
# starts with them.
_APP_LABEL = re.compile(
    # Leading bullets/dashes ("■ Skill: Katana", "- Related: ...") too.
    r"^[\W_]*(?:"
    r"skill|summary|experience|project(?: name| description)?|education"
    r"(?: program| details?)?|certification|language|additional"
    r"|listed in resume skills/projects|related|resume evidence|evidence"
    r"|possible semantic evidence(?: \([^)]*\))?|candidate-provided evidence"
    r"|education field matches|requirement"
    r")\s*:",
    re.IGNORECASE,
)

MIN_WORDS = 4


def _plain(text: str) -> str:
    return " ".join(re.findall(r"[a-z0-9]+", str(text or "").lower()))


def is_app_text(line: str) -> bool:
    """True for the app's own evidence notes."""
    return bool(_APP_LABEL.match(str(line or "")))


def clean_answer_lines(
    lines: Iterable[str],
    requirement_texts: Iterable[str] = (),
    resume_text: str = "",
) -> List[str]:
    """Keep only lines that are the candidate's own, new words."""

    requirements = {_plain(text) for text in requirement_texts if _plain(text)}
    resume = _plain(resume_text)

    kept: List[str] = []
    seen = set()

    for line in lines:
        text = " ".join(str(line or "").split())
        # Pasted bullets ("- ", "• ", "■ ") are not part of the sentence.
        text = re.sub(r"^[^\w\"'(]+", "", text)
        plain = _plain(text)

        if not plain or len(plain.split()) < MIN_WORDS:
            continue
        if is_app_text(text):
            continue
        # The job's own requirement, copied back.
        if plain in requirements or any(
            plain in requirement or requirement in plain
            for requirement in requirements
            if len(requirement.split()) >= MIN_WORDS
        ):
            continue
        # Already on the resume: nothing new to add.
        if resume and plain in resume:
            continue
        if plain in seen:
            continue

        seen.add(plain)
        kept.append(text)

    return kept
