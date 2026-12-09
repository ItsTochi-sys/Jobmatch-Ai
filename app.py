from pathlib import Path
import hmac
import os
import tempfile
import time
import traceback
from datetime import datetime

import streamlit as st

from candidate.requirement_updates import RequirementUpdate
from candidate.workflow import apply_requirement_updates_and_rematch
from candidate.answer_lines import clean_answer_lines, is_app_text

from jobs.analyzer import analyze_job_description
from jobs.matcher import match_resume_to_job
from jobs.semantic_review import review_requirements
from jobs.semantic_similarity import (
    SemanticEmbeddingError,
    semantic_similarity,
)
from jobs.parser import parse_job_description
from resume.extractor import (
    analyze_extraction_quality,
    extract_resume_profile,
)
from resume.parser import extract_resume_text
from security.access import open_access_until
from security.upload_guard import (
    UploadRejected,
    allow_attempt,
    log_security_event,
    save_checked_upload,
)

from resume.generator import generate_tailored_resume
from cover_letter.generator import generate_cover_letter
from documents.pdf import generate_one_page_resume_pdf
from documents.cover_letter_pdf import generate_cover_letter_pdf
from documents.filenames import document_filename
from feedback.service import (
    KINDS as FEEDBACK_KINDS,
    MAX_EMAIL as FEEDBACK_MAX_EMAIL,
    MAX_MESSAGE as FEEDBACK_MAX_MESSAGE,
    MAX_NAME as FEEDBACK_MAX_NAME,
    submit_feedback,
)



# ============================================================
# ERROR LOG
# ============================================================
# Technical details of errors visitors hit, for the owner to read on this
# PC. Only the error and where it happened: never resume or job text.

ERROR_LOG = Path(__file__).resolve().parent / "data" / "logs" / "app_errors.log"


def log_app_error(stage: str, exc: BaseException) -> None:
    try:
        ERROR_LOG.parent.mkdir(parents=True, exist_ok=True)
        details = "".join(
            traceback.format_exception(type(exc), exc, exc.__traceback__)
        )
        with ERROR_LOG.open("a", encoding="utf-8") as log:
            log.write(
                f"--- {datetime.now():%Y-%m-%d %H:%M:%S} {stage}\n{details}\n"
            )
    except OSError:
        pass


# ============================================================
# PAGE CONFIG
# ============================================================

st.set_page_config(
    page_title="JobMatch AI",
    page_icon="🎯",
    layout="wide",
)

# iPhone Safari zooms in when a field with text smaller than 16px is
# focused, and stays zoomed after the keyboard closes. Using 16px text in
# fields on touch screens stops that zoom from starting; pinch-zoom still works.
st.html(
    """
    <style>
    /* Calmer page frame: less empty space on top, readable width. */
    [data-testid="stMainBlockContainer"] {
        padding-top: 2.5rem;
        padding-bottom: 3rem;
        max-width: 1100px;
    }
    @media (max-width: 640px) {
        [data-testid="stMainBlockContainer"] {
            padding-top: 1.25rem;
        }
    }
    h1 { letter-spacing: -0.02em; }
    h2, h3 { letter-spacing: -0.01em; }
    /* Tabs: a little more room to tap. */
    [data-baseweb="tab"] { padding-left: 0.25rem; padding-right: 0.25rem; }
    @media (pointer: coarse) {
        input, textarea, select,
        [data-baseweb="select"] *,
        [data-baseweb="input"] input,
        [data-baseweb="textarea"] textarea {
            font-size: 16px !important;
        }
    }
    </style>
    """
)


# ============================================================
# PAGE HEADER WITH "ABOUT" (top right)
# ============================================================
# The About text lives in config/about.md so it can be edited without
# touching code.

ABOUT_FILE = Path(__file__).resolve().parent / "config" / "about.md"


def _about_markdown() -> str:
    try:
        return ABOUT_FILE.read_text(encoding="utf-8")
    except OSError:
        return "### About the maker\n\nThis information is not available right now."



def render_page_header(show_feedback: bool = True) -> None:
    with st.container(
        horizontal=True,
        vertical_alignment="center",
        gap="small",
    ):
        st.title("🎯 JobMatch AI", width="stretch")
        if show_feedback:
            with st.popover("Feedback", icon="💬"):
                render_feedback_form()
        with st.popover("About", icon="👤"):
            st.markdown(_about_markdown())


# ============================================================
# FEEDBACK & CHANGE REQUESTS (header popover)
# ============================================================
# Each message is saved to data/feedback/feedback.jsonl (git-ignored)
# and emailed to the owner when [feedback] is set in
# .streamlit/secrets.toml. Visitors never see email/config errors.
FEEDBACK_PER_SESSION = 3
FEEDBACK_COOLDOWN_SECONDS = 30
FEEDBACK_FIELDS = ("feedback_name", "feedback_email", "feedback_message")


def _feedback_config():
    try:
        return dict(st.secrets.get("feedback", {}))
    except Exception:
        return None



def render_feedback_form() -> None:
    st.markdown("**Feedback & change requests**")
    st.caption(
        "Found a problem, or have an idea for the site? Your message goes "
        "straight to the maker. Name and email are optional; add an email "
        "only if you would like a reply."
    )
    if st.session_state.pop("feedback_clear", False):
        for field in FEEDBACK_FIELDS:
            st.session_state[field] = ""

    if st.session_state.pop("feedback_thanks", False):
        st.toast("Thank you! Your message was sent.", icon="✅")

    with st.form("feedback_form"):
        feedback_kind = st.radio(
            "Type",
            FEEDBACK_KINDS,
            horizontal=True,
            key="feedback_kind",
        )
        name_column, email_column = st.columns(2)
        with name_column:
            feedback_name = st.text_input(
                "Name (optional)",
                max_chars=FEEDBACK_MAX_NAME,
                key="feedback_name",
            )
        with email_column:
            feedback_email = st.text_input(
                "Email (optional, for a reply)",
                max_chars=FEEDBACK_MAX_EMAIL,
                key="feedback_email",
            )
        feedback_message = st.text_area(
            "Message",
            max_chars=FEEDBACK_MAX_MESSAGE,
            height=150,
            placeholder="What should be improved, changed or fixed?",
            key="feedback_message",
        )
        feedback_submitted = st.form_submit_button("Send")

    if feedback_submitted:
        sent_times = st.session_state.setdefault("feedback_sent_times", [])
        now = time.time()

        if len(sent_times) >= FEEDBACK_PER_SESSION:
            st.warning(
                "You have already sent several messages in this session. "
                "Thank you for all the feedback!"
            )
        elif sent_times and now - sent_times[-1] < FEEDBACK_COOLDOWN_SECONDS:
            st.warning("Please wait a few seconds before sending another message.")
        else:
            feedback_result = submit_feedback(
                feedback_kind,
                feedback_name,
                feedback_email,
                feedback_message,
                _feedback_config(),
            )

            if feedback_result["errors"]:
                for feedback_error in feedback_result["errors"]:
                    st.error(feedback_error)
            elif feedback_result["ok"]:
                sent_times.append(now)
                if feedback_result["email_error"]:
                    print(
                        "[feedback] saved locally but not emailed: "
                        + feedback_result["email_error"],
                        flush=True,
                    )
                st.session_state["feedback_clear"] = True
                st.session_state["feedback_thanks"] = True
                st.rerun()
            else:
                print(
                    "[feedback] FAILED: " + feedback_result["email_error"],
                    flush=True,
                )
                st.error(
                    "Sorry, your message could not be sent right now. "
                    "Please try again later."
                )


# ============================================================
# ACCESS GATE (for sharing through a tunnel)
# ============================================================
# The password comes from the JOBMATCH_PASSWORD environment variable
# or `app_password` in .streamlit/secrets.toml (git-ignored). When
# neither is set, the app stays open, as for plain local use.
def _configured_password() -> str:
    env_value = os.environ.get("JOBMATCH_PASSWORD", "").strip()
    if env_value:
        return env_value
    try:
        return str(st.secrets.get("app_password", "")).strip()
    except Exception:
        return ""


def _require_password() -> None:
    # The Desktop launcher sets JOBMATCH_LOCAL_ONLY=1 for the copy that
    # only this PC can reach (127.0.0.1:8501). Start-PublicDemo.ps1
    # clears it, so the shared copy always asks for the password.
    if os.environ.get("JOBMATCH_LOCAL_ONLY", "").strip() == "1":
        return

    if open_access_until() is not None:
        return

    expected = _configured_password()
    if not expected or st.session_state.get("access_granted"):
        return

    render_page_header(show_feedback=False)
    st.caption("This demo runs on a personal computer and is password protected.")

    with st.form("access_form"):
        entered = st.text_input("Password", type="password")
        submitted = st.form_submit_button("Enter")

    if submitted:
        if hmac.compare_digest(entered.encode("utf-8"), expected.encode("utf-8")):
            st.session_state["access_granted"] = True
            st.rerun()
        st.error("Incorrect password.")

    st.stop()


# ============================================================
# SESSION STATE
# ============================================================

DEFAULT_STATE = {
    "resume_profile": None,
    "resume_text": "",
    "resume_quality": None,
    "job_profile": None,
    "match_result": None,
    "resume_error": "",
    "job_error": "",
    "match_error": "",
    "semantic_pipeline_result": None,
    "semantic_pipeline_error": "",
    "candidate_updates": [],
    "generated_resume_pdf": None,
    # What had to be left out to keep the tailored resume on one page.
    "resume_trimmed_items": [],
    "generated_cover_letter_pdf": None,
    "resume_generation_error": "",
    "cover_letter_generation_error": "",
    # Match recalculated with the candidate's Improve answers (or None).
    "updated_match_result": None,
}

# ============================================================
# HELPERS
# ============================================================

def md(value) -> str:
    """Make resume/job text safe to show with st.write / st.markdown.

    Streamlit treats text between two "$" signs as a math formula, so a
    salary line like "$60,000 - $70,000" would render as garbled math.
    """
    return str(value if value is not None else "").replace("$", "\\$")


def display_copy(value):
    """Copy of a resume/job/match structure with every string md()-escaped."""
    if isinstance(value, str):
        return md(value)
    if isinstance(value, list):
        return [display_copy(item) for item in value]
    if isinstance(value, dict):
        return {key: display_copy(item) for key, item in value.items()}
    return value


def save_uploaded_file(uploaded_file) -> Path:
    """
    Save a Streamlit UploadedFile to a temporary file, after the safety
    checks in security/upload_guard.py (type, structure, antivirus).
    Raises UploadRejected if the file is not safe to open.
    """

    return save_checked_upload(
        uploaded_file.name,
        bytes(uploaded_file.getbuffer()),
    )


def download_filename(kind: str) -> str:
    """Firstname_Lastname_Jobrole_Resume.pdf / ..._Coverletter.pdf"""
    resume = st.session_state.resume_profile or {}
    job = st.session_state.job_profile or {}
    return document_filename(
        candidate_name=(resume.get("contact") or {}).get("name", ""),
        job_title=job.get("job_title", ""),
        kind=kind,
    )


def documents_match_result():
    """The match the documents are built from: the one that includes the
    candidate's saved Improve answers when there are any."""
    if (
        st.session_state.candidate_updates
        and st.session_state.updated_match_result
    ):
        return st.session_state.updated_match_result
    return st.session_state.match_result


# Not "Additional Experience": a heading ending in "Experience" is read
# back as work history (with no employer), and the lines are lost when the
# tailored resume is uploaded again.
ADDITIONAL_EXPERIENCE_HEADING = "Additional Qualifications"


def _as_resume_line(text: str) -> str:
    """Tidy one of the candidate's own sentences for the resume."""
    text = " ".join(str(text or "").split())
    if not text:
        return ""
    text = text[:1].upper() + text[1:]
    if not text.endswith((".", "!", "?")):
        text += "."
    return text


def _all_requirement_texts() -> list:
    texts = []
    for result in (
        st.session_state.match_result,
        st.session_state.get("updated_match_result"),
    ):
        for group in (
            "matched", "partial", "missing", "unknown", "personal_qualities",
        ):
            for item in (result or {}).get(group, []) or []:
                texts.append(str(item.get("requirement", "")))
    return texts


def candidate_answer_lines() -> list:
    """The candidate's Yes answers in their own words (response first,
    then each evidence line). The app's evidence notes, copied
    requirement text and lines already on the resume are left out."""
    raw = []
    for update in st.session_state.candidate_updates or []:
        if not isinstance(update, dict):
            continue
        if str(update.get("answer", "")).strip().lower() != "yes":
            continue
        if update.get("verified_by_candidate") is not True:
            continue
        evidence = update.get("evidence", []) or []
        if not isinstance(evidence, list):
            evidence = [evidence]
        raw.extend([update.get("candidate_response", "")] + evidence)

    kept = clean_answer_lines(
        raw,
        requirement_texts=_all_requirement_texts(),
        resume_text=st.session_state.get("resume_text", "") or "",
    )
    return [_as_resume_line(line) for line in kept]


def resume_additional_sections(original_resume_profile) -> list:
    """Sections the tailored resume copies word for word: the original
    resume's extra sections, then the candidate's own answers."""
    sections = []
    for section in original_resume_profile.get("additional_sections", []) or []:
        if isinstance(section, dict) and section.get("lines"):
            sections.append(
                {
                    "heading": str(section.get("heading", "")),
                    "lines": [str(line) for line in section.get("lines", [])],
                }
            )
    answer_lines = candidate_answer_lines()
    if answer_lines:
        sections.append(
            {
                "heading": ADDITIONAL_EXPERIENCE_HEADING,
                "lines": answer_lines,
            }
        )
    return sections


def clear_generated_documents():
    """Invalidate generated files whenever their source inputs change."""
    st.session_state.generated_resume_pdf = None
    st.session_state.generated_cover_letter_pdf = None
    st.session_state.resume_generation_error = ""
    st.session_state.cover_letter_generation_error = ""
    st.session_state.resume_trimmed_items = []


def build_generation_candidate_profile():
    """
    Convert saved UI updates into the candidate evidence schema expected
    by the generators. Negative answers never carry positive evidence.
    """
    evidence_items = []

    for update in st.session_state.candidate_updates:
        if not isinstance(update, dict):
            continue

        answer = str(update.get("answer", "yes")).strip().lower()
        is_yes = answer == "yes"

        evidence_items.append(
            {
                "type": "job_requirement_response",
                "requirement_id": str(update.get("requirement_id", "")),
                "requirement": str(update.get("requirement", "")),
                "category": str(update.get("category", "")),
                "original_status": str(update.get("original_status", "")),
                "answer": answer,
                "candidate_response": (
                    str(update.get("candidate_response", "")).strip()
                    if is_yes else ""
                ),
                "evidence": (
                    [
                        str(item).strip()
                        for item in update.get("evidence", [])
                        if str(item).strip()
                    ]
                    if is_yes and isinstance(update.get("evidence", []), list)
                    else []
                ),
                "source": "candidate",
                "verified_by_candidate": (
                    update.get("verified_by_candidate") is True
                ),
            }
        )

    return {"candidate_provided_evidence": evidence_items}


def build_resume_pdf_payload(generated_resume, original_resume_profile):
    """
    Adapt GeneratedResume to the established resume PDF input schema.
    Keep original contact values when the generated model leaves them blank.
    """
    generated = generated_resume.model_dump()
    generated_contact = generated.get("contact") or {}
    original_contact = original_resume_profile.get("contact") or {}

    contact = {}
    for field in ("name", "email", "phone", "location", "linkedin", "portfolio"):
        contact[field] = (
            generated_contact.get(field)
            or original_contact.get(field)
            or ""
        )

    experience = []
    for item in generated.get("experience", []):
        if not isinstance(item, dict):
            continue

        experience.append(
            {
                "title": item.get("job_title", ""),
                "company": item.get("company", ""),
                "location": item.get("location", ""),
                "dates": item.get("dates", ""),
                "responsibilities": item.get("responsibilities", []),
                "achievements": item.get("achievements", []),
            }
        )

    education = []
    for item in generated.get("education", []):
        if not isinstance(item, dict):
            continue

        education.append(
            {
                "degree": item.get("degree", ""),
                "institution": item.get("institution", ""),
                "location": item.get("location", ""),
                "dates": item.get("dates", ""),
                "details": item.get("details", []),
            }
        )

    return {
        "name": contact["name"],
        "contact": contact,
        "professional_summary": generated.get("professional_summary", ""),
        "skills": generated.get("skills", []),
        "experience": experience,
        "education": education,
        "certifications": generated.get("certifications", []),
        "projects": generated.get("projects", []),
        "additional_sections": resume_additional_sections(
            original_resume_profile
        ),
    }


def clear_match_result():
    st.session_state.match_result = None
    st.session_state.match_error = ""
    clear_generated_documents()


def status_label(status: str) -> str:
    labels = {
        "MATCHED": "MATCHED",
        "PARTIAL": "PARTIAL",
        "MISSING": "MISSING",
        "UNKNOWN": "UNKNOWN",
    }

    return labels.get(
        str(status).upper(),
        str(status).upper(),
    )


def get_match_item_value(item, key: str, default=""):
    """
    Safely read a matcher item whether it is a Pydantic
    model or a dictionary.

    Streamlit stores match results as dictionaries in
    session_state, so this helper keeps the display layer
    compatible with both representations.
    """

    if isinstance(item, dict):
        value = item.get(
            key,
            default,
        )
    else:
        value = getattr(
            item,
            key,
            default,
        )

    # Display text only: keep "$" from turning into math.
    return display_copy(value)


def preferred_tag(item) -> str:
    """" · Preferred" for nice-to-have items, so they are not mistaken
    for requirements."""
    importance = str(get_match_item_value(item, "importance", "")).lower()
    return " · *Preferred*" if importance == "preferred" else ""


def display_match_items(
    title: str,
    items,
):
    """
    Display matcher results grouped by status.
    """

    st.subheader(title)

    if not items:
        st.caption("None")
        return

    for item in items:

        status = status_label(
            get_match_item_value(
                item,
                "status",
                "",
            )
        )

        if status == "MATCHED":
            icon = "✅"
        elif status == "PARTIAL":
            icon = "🟡"
        elif status == "MISSING":
            icon = "❌"
        else:
            icon = "❓"

        requirement = get_match_item_value(
            item,
            "requirement",
            "",
        )

        with st.expander(
            f"{icon} {requirement}{preferred_tag(item)}"
        ):

            st.write(
                f"**Requirement ID:** "
                f"{get_match_item_value(item, 'requirement_id', '')}"
            )

            st.write(
                f"**Category:** "
                f"{get_match_item_value(item, 'category', '')}"
            )

            st.write(
                f"**Importance:** "
                f"{get_match_item_value(item, 'importance', '')}"
            )

            st.write(
                f"**Status:** "
                f"{status}"
            )

            evidence = get_match_item_value(
                item,
                "evidence",
                [],
            )

            if evidence:

                st.write("**Evidence:**")

                for evidence_item in evidence:
                    st.write(
                        f"- {evidence_item}"
                    )

            st.write(
                f"**Explanation:** "
                f"{get_match_item_value(item, 'explanation', '')}"
            )



# ============================================================
# MATCHING (runs right after Analyze)
# ============================================================

def run_match() -> None:
        try:

            with st.spinner(
                "Matching resume against job requirements..."
            ):

                # First pass: deterministic matching always runs.
                result = match_resume_to_job(
                    st.session_state.resume_profile,
                    st.session_state.job_profile,
                )
                result_dict = result.model_dump()

                st.session_state.match_error = ""
                st.session_state.semantic_pipeline_result = None
                st.session_state.semantic_pipeline_error = ""

                # Second pass: rank resume evidence automatically, then
                # let the main matcher consider only its guarded fallback.
                try:
                    semantic_review = review_requirements(
                        result_dict,
                        st.session_state.resume_profile,
                    )

                    semantic_evidence_by_requirement = {
                        str(item.get("requirement_id", "")): item.get(
                            "top_evidence", []
                        )
                        for item in semantic_review.get("items", [])
                        if item.get("requirement_id")
                    }

                    result = match_resume_to_job(
                        st.session_state.resume_profile,
                        st.session_state.job_profile,
                        semantic_evidence_by_requirement=(
                            semantic_evidence_by_requirement
                        ),
                    )
                    result_dict = result.model_dump()

                    # Keep the displayed review statuses synchronized with
                    # the final matcher result without another embedding call.
                    final_status_by_id = {}
                    for status_group in (
                        "matched", "partial", "missing", "unknown"
                    ):
                        for match_item in result_dict.get(status_group, []):
                            final_status_by_id[
                                str(match_item.get("requirement_id", ""))
                            ] = str(match_item.get("status", status_group)).upper()

                    for review_item in semantic_review.get("items", []):
                        requirement_id = str(
                            review_item.get("requirement_id", "")
                        )
                        if requirement_id in final_status_by_id:
                            review_item["status"] = final_status_by_id[
                                requirement_id
                            ]

                    st.session_state.semantic_pipeline_result = semantic_review

                except Exception as semantic_exc:
                    # Fail open to the original deterministic result.
                    st.session_state.semantic_pipeline_error = (
                        "Automatic semantic analysis was unavailable; "
                        "the deterministic result is being used. "
                        f"Details: {semantic_exc}"
                    )

                st.session_state.match_result = result_dict

        except Exception as exc:

            st.session_state.match_result = None

            st.session_state.match_error = (
                f"Matching failed: {exc}"
            )

# ============================================================
# MATCH RESULTS
# ============================================================

def candidate_response_relevance_warning(
    requirement_text: str,
    candidate_response: str,
    evidence_text: str,
) -> str | None:
    """Flag obvious mismatches without deciding qualification or match status."""
    import re

    requirement = str(requirement_text or "").lower()
    response = " ".join(
        str(value or "").strip().lower()
        for value in (candidate_response, evidence_text)
    ).strip()

    if not response:
        return "No supporting details were supplied."

    checks = [
        (("payroll",), ("payroll", "pay run", "pay runs"),
         "This requirement concerns payroll, but the supplied details do not clearly mention payroll."),
        (("quickbooks",), ("quickbooks",),
         "This requirement specifically names QuickBooks, but the supplied details do not mention QuickBooks."),
        (("dayforce",), ("dayforce",),
         "This requirement specifically names Dayforce, but the supplied details do not mention Dayforce."),
        (("bookkeeping", "bookkeeper"), ("bookkeep", "general ledger", "journal entr", "reconciliation"),
         "This requirement concerns bookkeeping, but the supplied details do not clearly mention bookkeeping work."),
        (("accounts receivable", "a/r"), ("accounts receivable", "receivables", "a/r"),
         "This requirement concerns accounts receivable, but the supplied details do not clearly mention it."),
        (("accounts payable", "a/p"), ("accounts payable", "payables", "a/p"),
         "This requirement concerns accounts payable, but the supplied details do not clearly mention it."),
        (("inventory management",), ("inventory", "stock control", "stock management"),
         "This requirement concerns inventory management, but the supplied details do not clearly mention inventory."),
    ]

    for requirement_terms, response_terms, warning in checks:
        if any(term in requirement for term in requirement_terms):
            if not any(term in response for term in response_terms):
                return warning

    duration_required = re.search(
        r"\b\d+(?:\.\d+)?\s*\+?\s*years?\b",
        requirement,
    )
    duration_provided = re.search(
        r"\b\d+(?:\.\d+)?\s*(?:\+\s*)?years?\b",
        response,
    )
    if duration_required and not duration_provided:
        return (
            "This requirement specifies a number of years, but your response "
            "does not clearly state a duration. Add the relevant years if "
            "you can substantiate them."
        )

    return None



# ============================================================
# PARSED INFORMATION
# ============================================================

def render_parsed_resume() -> None:

    resume = display_copy(
        st.session_state.resume_profile
    )

    st.subheader("Resume")

    contact = resume.get(
        "contact",
        {},
    )

    col1, col2 = st.columns(2)

    with col1:

        st.write(
            f"**Name:** "
            f"{contact.get('name', '') or 'Not detected'}"
        )

        st.write(
            f"**Email:** "
            f"{contact.get('email', '') or 'Not detected'}"
        )

        st.write(
            f"**Phone:** "
            f"{contact.get('phone', '') or 'Not detected'}"
        )

        st.write(
            f"**Location:** "
            f"{contact.get('location', '') or 'Not detected'}"
        )

    with col2:

        st.write(
            f"**LinkedIn:** "
            f"{contact.get('linkedin', '') or 'Not detected'}"
        )

        st.write(
            f"**Portfolio:** "
            f"{contact.get('portfolio', '') or 'Not detected'}"
        )

    with st.expander(
        "Professional Summary",
        expanded=True,
    ):

        st.write(
            resume.get(
                "summary",
                "",
            )
            or "Not detected"
        )

    with st.expander(
        "Skills",
        expanded=True,
    ):

        skills = resume.get(
            "skills",
            [],
        )

        if skills:
            st.write(
                ", ".join(
                    str(skill)
                    for skill in skills
                )
            )
        else:
            st.caption(
                "No skills detected."
            )

    with st.expander(
        "Experience",
        expanded=True,
    ):

        experiences = resume.get(
            "experience",
            [],
        )

        if not experiences:

            st.caption(
                "No experience detected."
            )

        for experience in experiences:

            st.markdown(
                f"**{experience.get('role', '')} "
                f"— {experience.get('company', '')}**"
            )

            if experience.get("dates"):
                st.write(
                    experience["dates"]
                )

            if experience.get("location"):
                st.write(
                    experience["location"]
                )

            for responsibility in (
                experience.get(
                    "responsibilities",
                    [],
                )
                or []
            ):

                st.write(
                    f"- {responsibility}"
                )

            for achievement in (
                experience.get(
                    "achievements",
                    [],
                )
                or []
            ):

                st.write(
                    f"- {achievement}"
                )

    with st.expander(
        "Education",
        expanded=True,
    ):

        education = resume.get(
            "education",
            [],
        )

        if not education:

            st.caption(
                "No education detected."
            )

        for item in education:

            st.markdown(
                f"**{item.get('program', '')} "
                f"— {item.get('institution', '')}**"
            )

            if item.get("dates"):
                st.write(
                    item["dates"]
                )

            if item.get("location"):
                st.write(
                    item["location"]
                )

    # Sections kept word for word (headings the extractor does not
    # structure, e.g. "Franchise & Community Engagement").
    for section in resume.get("additional_sections", []) or []:
        with st.expander(
            section.get("heading", "") or "Other",
            expanded=True,
        ):
            for line in section.get("lines", []) or []:
                st.write(f"- {line}")

    # --------------------------------------------------------
    # EXTRACTION QUALITY
    # --------------------------------------------------------

    if st.session_state.resume_quality:

        st.subheader(
            "Extraction Quality"
        )

        quality = (
            st.session_state.resume_quality
        )

        # analyze_extraction_quality() returns "status":
        # good / review / likely_incomplete.
        quality_status = str(
            quality.get("status", "")
        ).lower()
        quality_labels = {
            "good": "Good",
            "review": "Worth a quick check",
            "likely_incomplete": "Likely incomplete",
        }
        quality_label = quality_labels.get(
            quality_status,
            "Unknown",
        )

        if quality_status == "good":
            st.success(
                f"Resume extraction quality: {quality_label}"
            )
        else:
            st.warning(
                f"Resume extraction quality: {quality_label}"
            )

        for quality_warning in quality.get("warnings", []) or []:
            st.write(f"- {md(quality_warning)}")



def render_parsed_job() -> None:

    job = display_copy(
        st.session_state.job_profile
    )

    st.subheader("Job Description")

    st.write(
        f"**Job Title:** "
        f"{job.get('job_title', '') or 'Not detected'}"
    )

    st.write(
        f"**Company:** "
        f"{job.get('company', '') or 'Not detected'}"
    )

    st.write(
        f"**Location:** "
        f"{job.get('location', '') or 'Not detected'}"
    )

    st.write(
        f"**Employment Type:** "
        f"{job.get('employment_type', '') or 'Not detected'}"
    )

    with st.expander(
        "Summary",
        expanded=True,
    ):

        st.write(
            job.get(
                "summary",
                "",
            )
            or "Not detected"
        )

    with st.expander(
        "Required Skills",
        expanded=True,
    ):

        required_skills = job.get(
            "required_skills",
            [],
        )

        if required_skills:

            for skill in required_skills:
                st.write(
                    f"- {skill}"
                )

        else:

            st.caption(
                "No required skills detected."
            )

    with st.expander(
        "Preferred Skills",
        expanded=True,
    ):

        preferred_skills = job.get(
            "preferred_skills",
            [],
        )

        if preferred_skills:

            for skill in preferred_skills:
                st.write(
                    f"- {skill}"
                )

        else:

            st.caption(
                "No preferred skills detected."
            )

    with st.expander(
        "Required Experience",
        expanded=True,
    ):

        required_experience = job.get(
            "required_experience",
            [],
        )

        if required_experience:

            for item in required_experience:
                st.write(
                    f"- {item}"
                )

        else:

            st.caption(
                "No required experience detected."
            )

    with st.expander(
        "Education Requirements",
        expanded=True,
    ):

        education_requirements = job.get(
            "education_requirements",
            [],
        )

        if education_requirements:

            for item in education_requirements:
                st.write(
                    f"- {item}"
                )

        else:

            st.caption(
                "No education requirements detected."
            )

    with st.expander(
        "Responsibilities",
        expanded=True,
    ):

        responsibilities = job.get(
            "responsibilities",
            [],
        )

        if responsibilities:

            for item in responsibilities:
                st.write(
                    f"- {item}"
                )

        else:

            st.caption(
                "No responsibilities detected."
            )

    with st.expander(
        "ATS Keywords",
        expanded=False,
    ):

        keywords = job.get(
            "keywords",
            [],
        )

        if keywords:

            st.write(
                ", ".join(
                    str(keyword)
                    for keyword in keywords
                )
            )

        else:

            st.caption(
                "No ATS keywords detected."
            )



# ============================================================
# RESULTS: OVERVIEW
# ============================================================

def match_verdict(score: float) -> tuple[str, str]:
    if score >= 75:
        return "Strong match", "green"
    if score >= 50:
        return "Partial match", "orange"
    return "Weak match", "red"


def _as_percent(value) -> float:
    try:
        return float(value or 0)
    except (TypeError, ValueError):
        return 0.0


def render_overview(result, score_change) -> None:
    summary = result.get("summary", {}) or {}
    overall = _as_percent(summary.get("overall_match_score"))
    required = _as_percent(summary.get("required_match_score"))
    preferred = _as_percent(summary.get("preferred_match_score"))
    verdict, verdict_color = match_verdict(overall)

    job = display_copy(st.session_state.job_profile or {})
    job_title = str(job.get("job_title", "") or "").strip()
    company = str(job.get("company", "") or "").strip()
    role = " at ".join(part for part in (job_title, company) if part)

    with st.container(border=True):
        st.caption(f"Overall match · {role}" if role else "Overall match")
        st.markdown(
            "<div style='font-size:3.5rem;font-weight:700;line-height:1.1'>"
            f"{overall:.0f}%</div>",
            unsafe_allow_html=True,
        )
        st.badge(verdict, color=verdict_color)
        st.markdown(
            f"Required **{required:.0f}%** · Preferred **{preferred:.0f}%**"
        )
        st.caption(
            f"✅ {summary.get('matched_count', 0)} matched · "
            f"🟡 {summary.get('partial_count', 0)} partial · "
            f"❌ {summary.get('missing_count', 0)} missing · "
            f"❓ {summary.get('unknown_count', 0)} unknown"
            + (
                f" · {len(result.get('personal_qualities', []) or [])} "
                "personal qualities (not scored)"
                if result.get("personal_qualities")
                else ""
            )
        )
        if score_change and abs(score_change["overall_change"]) >= 0.5:
            st.markdown(
                f"With your answers: **{score_change['overall_after']:.0f}%** "
                f"({score_change['overall_change']:+.0f} points)"
            )

    gaps = sorted(
        list(result.get("missing", [])) + list(result.get("partial", [])),
        key=lambda item: (
            str(get_match_item_value(item, "importance", "")).lower()
            != "required",
            status_label(get_match_item_value(item, "status", "")) != "MISSING",
        ),
    )
    if gaps:
        st.subheader("Biggest gaps")
        for item in gaps[:5]:
            icon = (
                "❌"
                if status_label(get_match_item_value(item, "status", ""))
                == "MISSING"
                else "🟡"
            )
            importance = str(
                get_match_item_value(item, "importance", "")
            ).strip()
            suffix = f" *({importance})*" if importance else ""
            st.markdown(
                f"{icon} {get_match_item_value(item, 'requirement', '')}"
                f"{suffix}"
            )
        st.caption(
            "Have experience with any of these? Say so in the "
            "**Improve** tab."
        )

    for title, key in (
        ("Strengths", "strengths"),
        ("Concerns", "concerns"),
        ("Recommendations", "recommendations"),
    ):
        entries = result.get(key, []) or []
        if entries:
            st.subheader(title)
            st.markdown("\n".join(f"- {md(entry)}" for entry in entries))


# ============================================================
# RESULTS: REQUIREMENTS + EVIDENCE CHECK
# ============================================================

def render_requirements(result) -> None:
    summary = result.get("summary", {}) or {}
    st.caption(
        "Required requirements: "
        f"{summary.get('matched_required_count', 0)} matched · "
        f"{summary.get('partial_required_count', 0)} partial · "
        f"{summary.get('missing_required_count', 0)} missing · "
        f"{summary.get('unknown_required_count', 0)} unknown"
    )

    for title, key, icon in (
        ("Matched", "matched", "✅"),
        ("Partially matched", "partial", "🟡"),
    ):
        items = result.get(key, []) or []
        with st.expander(f"{icon} {title} ({len(items)})"):
            display_match_items_compact(items)

    for title, key in (
        ("Missing", "missing"),
        ("Unknown", "unknown"),
    ):
        items = result.get(key, []) or []
        display_match_items(f"{title} ({len(items)})", items)

    render_personal_qualities(result)


def render_personal_qualities(result) -> None:
    """Personality/attitude items from the posting: listed, not scored."""
    qualities = result.get("personal_qualities", []) or []
    if not qualities:
        return

    st.subheader(f"Personal qualities ({len(qualities)})")
    st.caption(
        "The posting also asks for these qualities. A resume can't really "
        "prove them, so they are not part of the match score; show them "
        "in your cover letter and interview."
    )
    icons = {"MATCHED": "\u2705", "PARTIAL": "\U0001f7e1"}
    for item in qualities:
        status = status_label(get_match_item_value(item, "status", ""))
        icon = icons.get(status, "\u25ab\ufe0f")
        requirement = get_match_item_value(item, "requirement", "")
        evidence = get_match_item_value(item, "evidence", []) or []
        shown = "shown on your resume" if status == "MATCHED" else (
            "partly shown on your resume" if status == "PARTIAL"
            else "not shown on your resume"
        )
        st.markdown(f"{icon} {requirement}{preferred_tag(item)}")
        caption = shown
        if evidence:
            caption += " \u00b7 " + str(evidence[0])
        st.caption(caption)


def display_match_items_compact(items) -> None:
    """One short entry per requirement (expanders cannot be nested)."""
    if not items:
        st.caption("None")
        return

    for index, item in enumerate(items):
        if index:
            st.divider()
        st.markdown(
            f"**{get_match_item_value(item, 'requirement', '')}**"
            f"{preferred_tag(item)}"
        )

        details = " · ".join(
            str(value)
            for value in (
                get_match_item_value(item, "requirement_id", ""),
                get_match_item_value(item, "category", ""),
                get_match_item_value(item, "importance", ""),
            )
            if str(value).strip()
        )
        if details:
            st.caption(details)

        evidence = get_match_item_value(item, "evidence", []) or []
        if isinstance(evidence, str):
            evidence = [evidence]
        if evidence:
            st.markdown(chr(10).join(f"- {entry}" for entry in evidence))

        explanation = get_match_item_value(item, "explanation", "")
        if explanation:
            st.caption(str(explanation))


def render_evidence_check(result) -> None:
    semantic_error = st.session_state.get("semantic_pipeline_error", "")
    if semantic_error:
        st.info(
            semantic_error
            + " Deterministic matching results remain available. "
            "Check that Ollama is running and the embedding model "
            "is installed."
        )

    st.caption(
        "Pick a requirement and check how closely your resume text "
        "relates to it. This check is advisory and does not change any "
        "match status or score."
    )

    semantic_items = []
    for semantic_status in ("matched", "partial", "missing", "unknown"):
        for semantic_item in result.get(semantic_status, []):
            semantic_items.append({
                **semantic_item,
                "_display_status": semantic_status.upper(),
            })

    if not semantic_items:
        st.info("No requirement results are available to review.")
    else:
        semantic_labels = [
            (
                f"{item.get('requirement_id', 'No ID')} | "
                f"{item.get('requirement', 'Unnamed requirement')} "
                f"[{item['_display_status']}]"
            )
            for item in semantic_items
        ]

        selected_semantic_index = st.selectbox(
            "Select a job requirement",
            options=range(len(semantic_items)),
            format_func=lambda index: semantic_labels[index],
            key="semantic_requirement_index",
        )

        selected_semantic_item = semantic_items[
            selected_semantic_index
        ]

        st.markdown(
            f"**Deterministic status:** "
            f"{selected_semantic_item['_display_status']}"
        )
        st.markdown(
            f"**Requirement:** "
            f"{md(selected_semantic_item.get('requirement', ''))}"
        )

        selected_requirement_id = str(
            selected_semantic_item.get("requirement_id", "")
        )

        selected_requirement_id = str(
            selected_semantic_item.get("requirement_id", "")
        )

        original_evidence = selected_semantic_item.get("evidence", [])
        if isinstance(original_evidence, str):
            original_evidence = [original_evidence]

        original_evidence = [
            str(item).strip()
            for item in original_evidence
            if str(item).strip()
        ]

        if original_evidence:
            st.markdown("**Existing matcher evidence:**")
            for evidence_item in original_evidence:
                st.write(f"- {md(evidence_item)}")

        # Reuse snippets from the automatic semantic review pipeline.
        pipeline_result = (
            st.session_state.get("semantic_pipeline_result") or {}
        )
        automatic_review_item = next(
            (
                item
                for item in pipeline_result.get("items", [])
                if str(item.get("requirement_id", ""))
                == selected_requirement_id
            ),
            {},
        )
        ranked_evidence = automatic_review_item.get("top_evidence", [])

        default_evidence_parts = list(original_evidence)
        for evidence_item in ranked_evidence:
            snippet = str(evidence_item.get("evidence", "")).strip()
            if snippet and snippet not in default_evidence_parts:
                default_evidence_parts.append(snippet)

        default_evidence = "\n".join(default_evidence_parts)

        if not default_evidence:
            st.info(
                "No matcher evidence or automatically ranked resume "
                "snippets are available for this requirement. You can "
                "paste resume text for an advisory comparison."
            )

        semantic_evidence_text = st.text_area(
            "Evidence to compare against this requirement",
            value=default_evidence,
            key=(
                "semantic_evidence_auto_"
                + selected_requirement_id
                + "_"
                + str(selected_semantic_index)
            ),
            height=140,
            placeholder=(
                "Resume evidence will be populated automatically when "
                "available. You can edit it for an advisory comparison."
            ),
        )

        if st.button(
            "Review Requirement Similarity",
            key="review_selected_requirement_similarity",
            type="secondary",
        ):
            requirement_text = str(
                selected_semantic_item.get("requirement", "")
            ).strip()

            st.session_state["semantic_requirement_signature"] = (
                requirement_text + "\n" + semantic_evidence_text.strip()
            )

            if not requirement_text or not semantic_evidence_text.strip():
                st.session_state["semantic_requirement_score"] = None
                st.session_state["semantic_requirement_error"] = (
                    "Both the requirement and evidence must contain text."
                )
                st.session_state["semantic_requirement_key"] = (
                    str(selected_semantic_item.get("requirement_id", ""))
                )
            else:
                try:
                    with st.spinner(
                        "Calculating local semantic similarity..."
                    ):
                        semantic_score = semantic_similarity(
                            requirement_text,
                            semantic_evidence_text.strip(),
                        )

                    st.session_state["semantic_requirement_score"] = (
                        semantic_score
                    )
                    st.session_state["semantic_requirement_error"] = ""
                    st.session_state["semantic_requirement_key"] = (
                        str(selected_semantic_item.get("requirement_id", ""))
                    )
                except SemanticEmbeddingError as exc:
                    st.session_state["semantic_requirement_score"] = None
                    st.session_state["semantic_requirement_error"] = str(exc)
                    st.session_state["semantic_requirement_key"] = (
                        str(selected_semantic_item.get("requirement_id", ""))
                    )
                except Exception as exc:
                    st.session_state["semantic_requirement_score"] = None
                    st.session_state["semantic_requirement_error"] = (
                        f"Semantic review failed: {exc}"
                    )
                    st.session_state["semantic_requirement_key"] = (
                        str(selected_semantic_item.get("requirement_id", ""))
                    )

        current_requirement_key = str(
            selected_semantic_item.get("requirement_id", "")
        )
        stored_requirement_key = st.session_state.get(
            "semantic_requirement_key", ""
        )

        current_signature = (
            str(selected_semantic_item.get("requirement", "")).strip()
            + "\n"
            + semantic_evidence_text.strip()
        )

        if (
            stored_requirement_key
            and stored_requirement_key == current_requirement_key
            and st.session_state.get("semantic_requirement_signature")
            == current_signature
        ):
            semantic_review_error = st.session_state.get(
                "semantic_requirement_error", ""
            )
            semantic_review_score = st.session_state.get(
                "semantic_requirement_score"
            )

            if semantic_review_error:
                st.warning(semantic_review_error)

            if semantic_review_score is not None:
                st.metric(
                    "Cosine Similarity",
                    f"{semantic_review_score:.4f}",
                )
                st.caption(
                    "This is not a match percentage or proof that the "
                    "requirement is satisfied. Similarity can be high "
                    "even when years of experience, education, "
                    "certifications, or named systems do not meet the "
                    "job's conditions. Verify mandatory qualifications "
                    "independently. The deterministic status above "
                    "remains unchanged."
                )


# ============================================================
# RESULTS: IMPROVE MATCH (candidate answers)
# ============================================================

def render_improve(result):
    """Returns the original-vs-updated score change, or None."""
    score_change = None

    st.write(
        "For each missing or partial requirement, answer Yes or No. "
        "Choose Yes only when you have relevant experience you can "
        "honestly describe. Candidate responses are not independently "
        "verified. The resume-based score on the Overview tab stays as it is; "
        "your answers are shown as an updated score."
    )

    editable_items = (
        result.get("missing", [])
        + result.get("partial", [])
    )

    if not editable_items:
        st.info(
            "There are no missing or partial requirements "
            "available for candidate responses."
        )
    else:
        item_by_label = {}
        for item in editable_items:
            requirement_id = str(item.get("requirement_id", "")).strip()
            requirement_text = str(item.get("requirement", "")).strip()
            label = (
                f"{requirement_id} — {requirement_text}"
                if requirement_id
                else requirement_text
            )
            if label in item_by_label:
                label = f"{label} (item {len(item_by_label) + 1})"
            item_by_label[label] = item

        with st.form("candidate_requirement_response_form"):
            selected_label = st.selectbox(
                "Select a missing or partial requirement",
                options=list(item_by_label.keys()),
            )

            answer_label = st.radio(
                "Do you have this experience or skill?",
                options=["Yes", "No"],
                horizontal=True,
                help=(
                    "Select No if you do not have the experience. "
                    "A No response will not add positive matching evidence."
                ),
            )

            if answer_label == "Yes":
                candidate_response = st.text_area(
                    "Describe your experience",
                    placeholder=(
                        "Describe relevant work experience, personal projects, "
                        "responsibilities, or training."
                    ),
                    help="Only include experience you can honestly support.",
                )

                evidence_text = st.text_area(
                    "Supporting evidence (one item per line)",
                    placeholder=(
                        "Example: Personal project where you used this skill\n"
                        "Example: Relevant course or certification"
                    ),
                )

                relevance_warning = candidate_response_relevance_warning(
                    str(item_by_label[selected_label].get("requirement", "")),
                    candidate_response,
                    evidence_text,
                )
                if relevance_warning:
                    st.warning(
                        relevance_warning
                        + " This is advisory only; it does not verify "
                          "eligibility or automatically change your match score."
                    )
            else:
                candidate_response = ""
                evidence_text = ""

                st.info(
                    "No experience details are needed. Saving No will remove "
                    "previous candidate-provided evidence for this requirement."
                )

            submitted = st.form_submit_button(
                "Save Response and Recalculate Match",
                type="primary",
                width="stretch",
            )

        if submitted:
            selected_item = item_by_label[selected_label]
            response = candidate_response.strip()
            evidence = [
                line.strip()
                for line in evidence_text.splitlines()
                if line.strip()
            ]

            requirement_plain = " ".join(
                str(selected_item.get("requirement", "")).lower().split()
            ).rstrip(".")
            copied_requirement = (
                bool(response)
                and " ".join(response.lower().split()).rstrip(".")
                == requirement_plain
            )
            app_lines = [
                line for line in [response] + evidence if is_app_text(line)
            ]

            if answer_label == "Yes" and not response and not evidence:
                st.error(
                    "For Yes, describe your experience or provide at least "
                    "one supporting evidence item. Otherwise, select No."
                )
            elif answer_label == "Yes" and (copied_requirement or app_lines):
                st.error(
                    "Please describe your experience in your own words. "
                    "Your answer can appear on the tailored resume, so it "
                    "should not repeat the requirement or contain the app's "
                    "evidence notes (lines starting with \"Skill:\", "
                    "\"Summary:\", \"Related:\" and similar)."
                )
            else:
                update = RequirementUpdate(
                    requirement_id=str(
                        selected_item.get("requirement_id", "")
                    ).strip(),
                    requirement=str(
                        selected_item.get("requirement", "")
                    ).strip(),
                    category=str(
                        selected_item.get("category", "")
                    ).strip(),
                    original_status=str(
                        selected_item.get("status", "")
                    ).upper(),
                    answer=answer_label.lower(),
                    candidate_response=response,
                    evidence=evidence,
                    source="candidate",
                    verified_by_candidate=True,
                )

                saved_updates = list(
                    st.session_state.candidate_updates
                )
                update_data = update.model_dump()

                saved_updates = [
                    saved
                    for saved in saved_updates
                    if saved.get("requirement_id")
                    != update.requirement_id
                ]
                saved_updates.append(update_data)
                st.session_state.candidate_updates = saved_updates
                clear_generated_documents()

                st.success(
                    f"Saved {answer_label} for "
                    f"{update.requirement_id}."
                )

        saved_updates = st.session_state.candidate_updates

        if not saved_updates:
            st.session_state.updated_match_result = None

        if saved_updates:
            st.subheader("Your saved answers")
            st.caption(
                "These statements were supplied or affirmed by the "
                "candidate; they have not been independently verified."
            )

            for saved in saved_updates:
                with st.expander(
                    f"{saved.get('requirement_id', '')} — "
                    f"{md(saved.get('requirement', ''))}"
                ):
                    st.write(
                        "**Candidate response:** "
                        + md(saved.get("candidate_response") or "Not provided")
                    )
                    evidence_items = saved.get("evidence", [])
                    if evidence_items:
                        st.write("**Candidate-provided evidence:**")
                        for evidence_item in evidence_items:
                            st.write(f"- {md(evidence_item)}")

            try:
                candidate_updates = [
                    RequirementUpdate(**saved)
                    for saved in saved_updates
                ]

                # Rebuild the semantic evidence from the stored review of
                # the ORIGINAL resume so the original/updated comparison
                # uses the same matcher configuration as the main result.
                rematch_review_state = (
                    st.session_state.get("semantic_pipeline_result") or {}
                )
                rematch_semantic_evidence = {
                    str(review_row.get("requirement_id", "")): review_row.get(
                        "top_evidence", []
                    )
                    for review_row in rematch_review_state.get("items", [])
                    if review_row.get("requirement_id")
                } or None

                rematch = apply_requirement_updates_and_rematch(
                    resume_profile=st.session_state.resume_profile,
                    job_profile=st.session_state.job_profile,
                    requirement_updates=candidate_updates,
                    semantic_evidence_by_requirement=rematch_semantic_evidence,
                )

                score_change = rematch["score_change"]
                st.session_state.updated_match_result = rematch["after"]
                updated_summary = rematch["after"].get("summary", {})

                st.subheader("Original vs updated match")

                overall_column, required_column = st.columns(2)

                with overall_column:
                    st.metric(
                        "Overall",
                        f"{score_change['overall_after']:.0f}%",
                        delta=f"{score_change['overall_change']:+.1f} points",
                        border=True,
                    )
                    st.caption(
                        f"Was {score_change['overall_before']:.0f}%"
                    )

                with required_column:
                    st.metric(
                        "Required",
                        f"{score_change['required_after']:.0f}%",
                        delta=f"{score_change['required_change']:+.1f} points",
                        border=True,
                    )
                    st.caption(
                        f"Was {score_change['required_before']:.0f}%"
                    )

                st.caption(
                    "Updated status counts: "
                    f"{updated_summary.get('matched_count', 0)} matched, "
                    f"{updated_summary.get('partial_count', 0)} partial, "
                    f"{updated_summary.get('missing_count', 0)} missing, "
                    f"{updated_summary.get('unknown_count', 0)} unknown."
                )

                changes = rematch["requirement_changes"]
                st.subheader("Requirement status changes")

                if changes:
                    for change in changes:
                        st.write(
                            f"**{change['requirement_id']} — "
                            f"{md(change['requirement'])}**"
                        )
                        st.write(
                            f"{status_label(change['before_status'])} "
                            f"→ {status_label(change['after_status'])}"
                        )
                        if change.get("after_explanation"):
                            st.caption(md(change["after_explanation"]))
                        st.caption(
                            "This result reflects information provided by "
                            "the candidate and has not been independently "
                            "verified."
                        )
                else:
                    st.info(
                        "No requirement statuses changed. Candidate "
                        "information is saved, but it does not always "
                        "change the deterministic match result."
                    )

            except Exception as exc:
                st.session_state.updated_match_result = None
                st.error(
                    "Could not recalculate the candidate-updated match: "
                    f"{exc}"
                )

    return score_change



# ============================================================
# RESULTS: TAILORED DOCUMENTS
# ============================================================

def render_documents() -> None:
    st.caption(
        "Documents are generated from the current resume, job description, "
        "match result, and saved candidate responses. The generators apply "
        "deterministic claim validation. Candidate-provided statements are "
        "not independently verified."
    )

    resume_col, letter_col = st.columns(2, gap="medium")

    with resume_col, st.container(border=True):
        st.markdown("**Tailored resume**")
        if st.button(
            "Generate Tailored Resume",
            key="generate_tailored_resume_button",
            width="stretch",
            type="primary",
        ):
            st.session_state.generated_resume_pdf = None
            st.session_state.resume_generation_error = ""

            try:
                candidate_profile = build_generation_candidate_profile()

                with st.spinner(
                    "Writing your tailored resume... "
                    "(usually 15-60 seconds)"
                ):
                    generated_resume = generate_tailored_resume(
                        resume_profile=st.session_state.resume_profile,
                        job_profile=st.session_state.job_profile,
                        candidate_profile=candidate_profile,
                        match_result=documents_match_result(),
                    )

                resume_pdf_payload = build_resume_pdf_payload(
                    generated_resume,
                    st.session_state.resume_profile,
                )

                with tempfile.TemporaryDirectory(
                    prefix="jobmatch_resume_"
                ) as temporary_directory:
                    output_path = Path(temporary_directory) / "tailored_resume.pdf"
                    # Always one page: smaller layout first, then the
                    # least important lines are left out (and listed).
                    st.session_state.resume_trimmed_items = (
                        generate_one_page_resume_pdf(
                            resume_pdf_payload,
                            output_path,
                        )
                    )

                    if not output_path.exists() or output_path.stat().st_size <= 0:
                        raise RuntimeError(
                            "The resume PDF was not created or is empty."
                        )

                    st.session_state.generated_resume_pdf = (
                        output_path.read_bytes()
                    )

                st.success(
                    "Resume generated and passed the generator's "
                    "deterministic claim validation."
                )

            except Exception as exc:
                st.session_state.generated_resume_pdf = None
                st.session_state.resume_generation_error = str(exc)

        trimmed_items = st.session_state.get("resume_trimmed_items") or []
        if st.session_state.generated_resume_pdf and trimmed_items:
            with st.expander(
                f"Left out to fit one page ({len(trimmed_items)})"
            ):
                for trimmed_item in trimmed_items:
                    st.write(f"- {md(trimmed_item)}")

        if st.session_state.resume_generation_error:
            st.error(
                "Resume generation failed. No resume download is available. "
                "Details: "
                + st.session_state.resume_generation_error
            )

        if st.session_state.generated_resume_pdf:
            st.download_button(
                "Download Tailored Resume (PDF)",
                data=st.session_state.generated_resume_pdf,
                file_name=download_filename("resume"),
                mime="application/pdf",
                key="download_tailored_resume_button",
                width="stretch",
            )

    with letter_col, st.container(border=True):
        st.markdown("**Tailored cover letter**")
        if st.button(
            "Generate Cover Letter",
            key="generate_cover_letter_button",
            width="stretch",
            type="primary",
        ):
            st.session_state.generated_cover_letter_pdf = None
            st.session_state.cover_letter_generation_error = ""

            try:
                candidate_profile = build_generation_candidate_profile()

                with st.spinner(
                    "Writing your cover letter... "
                    "(usually 15-60 seconds)"
                ):
                    generated_cover_letter = generate_cover_letter(
                        resume_profile=st.session_state.resume_profile,
                        job_profile=st.session_state.job_profile,
                        candidate_profile=candidate_profile,
                        match_result=documents_match_result(),
                    )

                with tempfile.TemporaryDirectory(
                    prefix="jobmatch_cover_letter_"
                ) as temporary_directory:
                    output_path = (
                        Path(temporary_directory) / "tailored_cover_letter.pdf"
                    )
                    generate_cover_letter_pdf(
                        generated_cover_letter,
                        output_path,
                    )

                    if not output_path.exists() or output_path.stat().st_size <= 0:
                        raise RuntimeError(
                            "The cover-letter PDF was not created or is empty."
                        )

                    st.session_state.generated_cover_letter_pdf = (
                        output_path.read_bytes()
                    )

                st.success(
                    "Cover letter generated and passed the generator's "
                    "deterministic claim validation."
                )

            except Exception as exc:
                st.session_state.generated_cover_letter_pdf = None
                st.session_state.cover_letter_generation_error = str(exc)

        if st.session_state.cover_letter_generation_error:
            st.error(
                "Cover-letter generation failed. No cover-letter download "
                "is available. Details: "
                + st.session_state.cover_letter_generation_error
            )

        if st.session_state.generated_cover_letter_pdf:
            st.download_button(
                "Download Cover Letter (PDF)",
                data=st.session_state.generated_cover_letter_pdf,
                file_name=download_filename("cover_letter"),
                mime="application/pdf",
                key="download_tailored_cover_letter_button",
                width="stretch",
            )



# ============================================================
# MAIN FLOW
# ============================================================

_require_password()

for key, value in DEFAULT_STATE.items():
    if key not in st.session_state:
        st.session_state[key] = value

render_page_header()

st.caption(
    "Upload a resume and paste a job description to see how well they "
    "match, find the gaps, and get a tailored resume and cover letter."
)

with st.container(border=True):
    resume_column, job_column = st.columns(2, gap="medium")

    with resume_column:
        uploaded_resume = st.file_uploader(
            "Your resume",
            type=["pdf", "docx", "txt"],
            help="PDF, DOCX or TXT.",
        )

    with job_column:
        job_text = st.text_area(
            "Job description",
            height=200,
            placeholder="Paste the full job description here...",
        )

    analyze_button = st.button(
        "Analyze match",
        type="primary",
        width="stretch",
    )

if analyze_button:

    clear_match_result()
    st.session_state.candidate_updates = []

    # Forget the previous run, so a failed upload or job analysis never
    # leaves the old resume or job on screen as if it were the new one.
    st.session_state.resume_profile = None
    st.session_state.resume_text = ""
    st.session_state.resume_quality = None
    st.session_state.job_profile = None
    st.session_state.semantic_pipeline_result = None
    st.session_state.semantic_pipeline_error = ""
    st.session_state.updated_match_result = None

    st.session_state.resume_error = ""
    st.session_state.job_error = ""

    if uploaded_resume is None:

        st.session_state.resume_error = (
            "Please upload a resume."
        )

    if not job_text.strip():

        st.session_state.job_error = (
            "Please paste a job description."
        )

    # --------------------------------------------------------
    # PROCESS RESUME
    # --------------------------------------------------------

    if (
        uploaded_resume is not None
        and not st.session_state.resume_error
        and not allow_attempt(
            st.session_state.setdefault("upload_attempts", []),
            time.time(),
        )
    ):

        log_security_event("rate limited", "too many uploads in one session")
        st.session_state.resume_error = (
            "You've analyzed several resumes in a short time. Please wait a "
            "few minutes and try again."
        )

    if (
        uploaded_resume is not None
        and not st.session_state.resume_error
    ):

        temp_path = None

        try:

            with st.spinner(
                "Extracting and analyzing resume..."
            ):

                temp_path = save_uploaded_file(
                    uploaded_resume
                )

                resume_text = extract_resume_text(
                    str(temp_path)
                )

                resume_profile = (
                    extract_resume_profile(
                        resume_text
                    )
                )

                resume_quality = (
                    analyze_extraction_quality(
                        resume_profile,
                        resume_text,
                    )
                )

                st.session_state.resume_text = (
                    resume_text
                )

                st.session_state.resume_profile = (
                    resume_profile.model_dump()
                )

                st.session_state.resume_quality = (
                    resume_quality
                )

        except Exception as exc:

            # Visitors get a plain message; the technical reason goes to a
            # local log (never the resume's content). Files rejected by the
            # safety checks look the same to visitors and are logged in
            # data/logs/security.log instead.
            if not isinstance(exc, UploadRejected):
                log_app_error("resume processing", exc)
            st.session_state.resume_error = (
                "Sorry, we couldn't read this resume. Please try again, or "
                "upload it as a PDF exported from Word or Google Docs, or as "
                "a .docx file. If it keeps happening, use Feedback at the top "
                "of the page to let us know."
            )

        finally:

            if (
                temp_path is not None
                and temp_path.exists()
            ):

                try:
                    temp_path.unlink()
                except OSError:
                    pass

    # --------------------------------------------------------
    # PROCESS JOB
    # --------------------------------------------------------

    if (
        job_text.strip()
        and not st.session_state.job_error
    ):

        try:

            with st.spinner(
                "Analyzing job description..."
            ):

                parsed_job = (
                    parse_job_description(
                        job_text
                    )
                )

                job_profile = (
                    analyze_job_description(
                        parsed_job["raw_text"]
                    )
                )

                st.session_state.job_profile = (
                    job_profile.model_dump()
                )

        except Exception as exc:

            st.session_state.job_error = (
                f"Job processing failed: {exc}"
            )


    # Matching runs straight away; there is no separate Match button.
    if (
        not st.session_state.resume_error
        and not st.session_state.job_error
        and st.session_state.resume_profile is not None
        and st.session_state.job_profile is not None
    ):
        run_match()

if st.session_state.resume_error:

    st.error(
        st.session_state.resume_error
    )


if st.session_state.job_error:

    st.error(
        st.session_state.job_error
    )


if st.session_state.match_error:
    st.error(st.session_state.match_error)


# ============================================================
# RESULTS
# ============================================================

if (
    st.session_state.resume_profile is not None
    or st.session_state.job_profile is not None
):
    result = st.session_state.match_result

    (
        overview_tab,
        improve_tab,
        documents_tab,
        requirements_tab,
        parsed_tab,
    ) = st.tabs(
        [
            "Overview",
            "Improve",
            "Docs",
            "Requirements",
            "Parsed",
        ],
        key="results_tab",
    )

    no_match_message = (
        "The match has not been calculated yet. Press **Analyze match** "
        "to run it."
    )

    # Improve match is drawn first so the Overview can show the updated
    # score; tab containers can be filled in any order.
    score_change = None
    with improve_tab:
        if result is None:
            st.info(no_match_message)
        else:
            # Side by side on wide screens; Streamlit stacks the columns
            # on a phone.
            improve_column, evidence_column = st.columns(
                2,
                gap="large",
            )
            with improve_column:
                st.subheader("Improve your match")
                score_change = render_improve(result)
            with evidence_column:
                st.subheader("Evidence check")
                render_evidence_check(result)

    with overview_tab:
        if result is None:
            st.info(no_match_message)
        else:
            render_overview(result, score_change)

    with documents_tab:
        if result is None:
            st.info(no_match_message)
        else:
            render_documents()

    with requirements_tab:
        if result is None:
            st.info(no_match_message)
        else:
            render_requirements(result)

    with parsed_tab:
        if st.session_state.resume_profile is not None:
            render_parsed_resume()
        if st.session_state.job_profile is not None:
            if st.session_state.resume_profile is not None:
                st.divider()
            render_parsed_job()
