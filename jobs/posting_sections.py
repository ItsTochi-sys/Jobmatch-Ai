"""Split a job posting into labelled sections before anything is extracted.

A posting mixes qualifications with duties, pay, company blurbs,
equal-opportunity statements and application notes. Requirements must
come only from the qualification parts: "If you are an employee of
Intact ... apply on Internal Career Site" is not a requirement just
because it sounds like one.

Sections are recognised from the posting's own headings ("What you bring
to the table:", "Requirements", "Nice to have", "This role will give you
a chance to:", "Benefits:" ...). Lines before any heading are "intro".
"""

import re
from typing import Dict, List, Tuple

QUALIFICATIONS = "qualifications"
PREFERRED = "preferred"
RESPONSIBILITIES = "responsibilities"
BENEFITS = "benefits"
COMPANY = "company"
EQUAL_OPPORTUNITY = "equal opportunity"
APPLICATION = "application"
INTRO = "intro"

# Where requirements may come from.
REQUIREMENT_SECTIONS = (QUALIFICATIONS, PREFERRED)

# (section, heading pattern). Checked in order; a heading matches when the
# line starts with the pattern. Preferred is checked before qualifications
# so "Preferred qualifications" is preferred.
_HEADINGS: Tuple[Tuple[str, str], ...] = (
    (PREFERRED, r"(?:nice to haves?|preferred(?: qualifications| skills| experience)?"
                r"|assets?|bonus(?: points)?|good to have|desired(?: skills| qualifications)?"
                r"|it would be (?:great|nice)|pluses)"),
    (EQUAL_OPPORTUNITY, r"(?:we are an equal opportunity|equal (?:opportunity|employment)"
                        r"|diversity|inclusion|accessibility|accommodations?)"),
    (APPLICATION, r"(?:how to apply|to apply|apply now|application questions?|application process"
                  r"|screening questions?|job details|full job description|job type|work location"
                  r"|location|schedule|shifts?|start date|work model|work remotely|ability to commute"
                  r"|application deadline|expected start date|#\w+)"),
    (BENEFITS, r"(?:benefits?|perks|what we offer|what you(?:'|’)?ll get|we offer|pay|salary"
               r"|compensation|why (?:join|work)|total rewards|rewards)"),
    (COMPANY, r"(?:who we are|about us|about the company|about [a-z0-9&®]+$|our story|our values"
              r"|our mission|company overview|overview|our culture|life at)"),
    (RESPONSIBILITIES, r"(?:responsibilities|key responsibilities|what you(?:'|’)?ll (?:do|own)"
                       r"|what you will (?:do|own)|duties|this role will give you|your role"
                       r"|the role|about the role|role overview|day[- ]to[- ]day|in this role"
                       r"|key accountabilities|accountabilities|your impact|what the job involves)"),
    (QUALIFICATIONS, r"(?:what you(?:'|’)?ll bring|what you bring|you bring|bring to the table"
                     r"|requirements|required qualifications|minimum qualifications|basic qualifications"
                     r"|qualifications|who you are|about you|what we(?:'|’)?re looking for"
                     r"|what we are looking for|you have|you(?:'|’)?ll have|must haves?|must have"
                     r"|skills|knowledge|education|experience|attributes|competencies"
                     r"|the ideal candidate|ideal candidate|the person|you are|you should have"
                     r"|what it takes|requirements and qualifications|job requirements)"),
)

_COMPILED = [
    (section, re.compile(r"^\W*" + pattern + r"\b", re.IGNORECASE))
    for section, pattern in _HEADINGS
]

MAX_HEADING_WORDS = 8


def _heading_section(line: str):
    """The section a heading line starts, or None for an ordinary line."""
    original = line.strip()
    if not original:
        return None
    # Glued words from copy-paste: "What You'll OwnBookkeeping" -> "Own Bookkeeping".
    text = re.sub(r"([a-z'’])([A-Z])", r"\1 \2", original)
    glued_at = {
        match.start() + 1 + index
        for index, match in enumerate(re.finditer(r"[a-z'’][A-Z]", original))
    }
    words = text.split()
    # Hashtags (#LI-Hybrid) close the previous section.
    if text.startswith("#"):
        return APPLICATION
    if len(words) > MAX_HEADING_WORDS and ":" not in text[:40]:
        return None
    # A full sentence is content, not a heading ("Why Join Us?" is short
    # enough to still be one).
    if text.endswith((".", "!", "?")) and len(words) > 6:
        return None
    for section, pattern in _COMPILED:
        match = pattern.match(text)
        if not match:
            continue
        rest = text[match.end():].strip(" :-–—")
        if not rest:
            return section                      # "Requirements", "Benefits:"
        if text.rstrip().endswith(":") or ":" in text[:match.end() + 2]:
            return section                      # "Pay: $55,000 per year"
        if match.end() in glued_at:
            return section                      # "What You'll OwnBookkeeping"
        if _HEADING_WORDS_ONLY.match(rest):
            return section                      # "Education, Knowledge, Attributes"
        # A multi-word heading phrase may have a short tail: "Why Join
        # Garage Living Vancouver?", "We are an equal opportunity employer".
        phrase_words = len(text[:match.end()].split())
        if (
            phrase_words >= 2
            and len(rest.split()) <= 4
            and not rest.endswith(".")
        ):
            return section
        # Anything else is an item that merely starts like a heading:
        # "Experience with Guidewire ClaimCenter", "Skills in Excel".
    return None


# A heading made only of section words: "Education, Knowledge, Attributes",
# "Skills & Experience", "and Qualifications".
_HEADING_WORDS_ONLY = re.compile(
    r"^(?:[,&/]|\band\b|\s|skills?|knowledge|attributes|abilities|experience"
    r"|education|qualifications?|competencies|requirements?|responsibilities"
    r"|duties|benefits|perks|compensation|overview)+$",
    re.IGNORECASE,
)


def split_posting(job_text: str) -> List[Tuple[str, str]]:
    """[(section, line), ...] for every non-empty line, in order."""
    labelled: List[Tuple[str, str]] = []
    current = INTRO
    for raw_line in str(job_text or "").splitlines():
        line = " ".join(raw_line.split())
        if not line:
            continue
        section = _heading_section(line)
        if section:
            current = section
            labelled.append((section, line))
            continue
        labelled.append((current, line))
    return labelled


def has_requirement_sections(labelled: List[Tuple[str, str]]) -> bool:
    return any(section in REQUIREMENT_SECTIONS for section, _ in labelled)


def section_lines(labelled: List[Tuple[str, str]], sections) -> List[str]:
    return [line for section, line in labelled if section in sections]


def labelled_posting(labelled: List[Tuple[str, str]]) -> str:
    """The whole posting with a marker at every section change, for the
    model to read."""
    out: List[str] = []
    previous = None
    for section, line in labelled:
        if section != previous:
            out.append(f"\n[SECTION: {section.upper()}]")
            previous = section
        out.append(line)
    return "\n".join(out).strip()


# ------------------------------------------------------------------
# Traceability: a requirement must come from a qualifications line.
# ------------------------------------------------------------------

_FILLER = {
    "a", "an", "the", "and", "or", "of", "to", "in", "with", "for", "on", "at",
    "is", "are", "be", "as", "by", "your", "you", "our", "we", "will", "must",
    "strong", "excellent", "good", "ability", "able", "skills", "skill",
    "experience", "required", "requirement", "preferred", "asset", "plus",
}


def _words(text: str) -> set:
    words = set()
    for token in re.findall(r"[a-z0-9+#]+", str(text or "").lower()):
        if token in _FILLER:
            continue
        if len(token) > 3 and token.endswith("s") and not token.endswith("ss"):
            token = token[:-1]
        words.add(token)
    return words


def trace_requirement(
    requirement: str,
    labelled: List[Tuple[str, str]],
    threshold: float = 0.6,
):
    """(section, line) of the posting line this requirement comes from, or
    None. At least `threshold` of the requirement's meaningful words must
    appear in one line (or two adjacent lines) of the posting."""
    wanted = _words(requirement)
    if not wanted:
        return None

    best = None
    best_score = 0.0
    for index, (section, line) in enumerate(labelled):
        window = line
        if index + 1 < len(labelled) and labelled[index + 1][0] == section:
            window += " " + labelled[index + 1][1]
        for text in (line, window):
            score = len(wanted & _words(text)) / len(wanted)
            if score > best_score:
                best, best_score = (section, line), score
    return best if best_score >= threshold else None
