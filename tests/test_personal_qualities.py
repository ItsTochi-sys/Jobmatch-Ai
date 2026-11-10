"""Personal qualities are listed separately and never scored (2026-11-09).

The EA Cinematic Artist posting lists "Motivated self-starter...",
"Excited to explore new workflows...", "Solution-focused mindset..." and
similar items among its skills. A resume cannot prove them, yet they
carried 37% of the required score.
"""

import os
from pathlib import Path

from streamlit.testing.v1 import AppTest

from jobs.matcher import (
    PERSONAL_QUALITY,
    _is_personal_quality,
    _technical_requirement_terms,
    build_canonical_requirements,
    match_resume_to_job,
)


ROOT = Path(__file__).resolve().parents[1]

QUALITIES = [
    "Motivated self-starter with a desire to contribute, collaborate, and continuously improve",
    "Excited to explore new workflows and techniques that enhance quality and efficiency",
    "Solution-focused mindset with the ability to dive into technical details while staying aware of deadlines",
    "Excellent interpersonal skills with the ability to collaborate effectively with peers, leads, and cross-functional partners",
    "Able to interpret feedback constructively and proactively solve issues impacting quality or workflow",
    "Strong technical aptitude and ability to quickly learn new tools, software, and pipelines",
    "Effective both independently and as part of a collaborative team; comfortable receiving and actioning feedback",
    "Attention to detail",
]

REQUIREMENTS = [
    # A concrete ability in the second sentence keeps it a requirement.
    "Demonstrated passion for crafting high-end visual content. Ability to take a shot from previsualisation through final rendering on time and on brief",
    "Proven experience working under deadlines in a fast-paced creative environment",
    "Degree in Photography, Film, Art, Design, or a related discipline",
    "Strong experience with Adobe Creative Suite, especially Photoshop and Lightroom",
    "Strong understanding of cinematic language, visual storytelling, and camera direction",
    "Capable of balancing multiple projects simultaneously while maintaining strong communication with leads and producers",
    "3+ years of collaborative studio experience",
    "Motivated Python developer",            # names a tool
]


def check_detection():
    for text in QUALITIES:
        assert _is_personal_quality(text), text
    for text in REQUIREMENTS:
        assert not _is_personal_quality(text), text


def check_erp_whole_word():
    # "erp" used to be found inside these words, turning soft skills into
    # specialized software requirements.
    for text in ("interpret feedback", "interpersonal skills", "enterprise systems"):
        assert "erp" not in _technical_requirement_terms(text), text
    assert "erp" in _technical_requirement_terms("Experience with an ERP system")


JOB = {
    "job_title": "Cinematic Artist",
    "required_skills": [
        "Strong understanding of cinematic language and camera direction",
        "Motivated self-starter with a desire to contribute and collaborate",
        "Effective both independently and as part of a collaborative team",
    ],
    "preferred_skills": [
        "Degree in Photography, Film, Art, Design, or a related discipline",
    ],
}

RESUME = {
    "contact": {"name": "Test Person"},
    "summary": "Cinematic artist skilled in camera direction and cinematic language.",
    "skills": ["Camera direction"],
}


def check_not_scored():
    requirements = build_canonical_requirements(JOB)
    qualities = [r for r in requirements if r["category"] == PERSONAL_QUALITY]
    assert len(qualities) == 2, [r["requirement"] for r in requirements]
    assert all(r["weight"] == 0 for r in qualities)

    # The posting's own wording, not the old "Independent work" label.
    texts = [r["requirement"] for r in requirements]
    assert "Effective both independently and as part of a collaborative team" in texts, texts
    assert "Independent work" not in texts, texts

    result = match_resume_to_job(RESUME, JOB).model_dump()
    listed = [
        item["requirement"]
        for group in ("matched", "partial", "missing", "unknown")
        for item in result[group]
    ]
    assert not any("self-starter" in text or "independently" in text for text in listed), listed
    assert len(result["personal_qualities"]) == 2

    summary = result["summary"]
    # Only the real requirements count: 1 required + 1 preferred.
    assert summary["matched_count"] + summary["partial_count"] + summary["missing_count"] == 2, summary
    # Matched cinematic-language requirement => required score is 100%,
    # not dragged down by the two unproven qualities.
    assert summary["required_match_score"] == 100.0, summary
    assert not any("self-starter" in text for text in result["concerns"]), result["concerns"]


def check_app_section():
    os.environ["JOBMATCH_LOCAL_ONLY"] = "1"
    result = match_resume_to_job(RESUME, JOB).model_dump()
    app = AppTest.from_file(str(ROOT / "app.py"), default_timeout=60)
    app.session_state["resume_profile"] = RESUME
    app.session_state["job_profile"] = JOB
    app.session_state["match_result"] = result
    app.run()
    assert not app.exception, app.exception

    subheaders = [element.value for element in app.subheader]
    assert "Personal qualities (2)" in subheaders, subheaders
    markdown = "\n".join(str(element.value) for element in app.markdown)
    assert "Motivated self-starter" in markdown, markdown
    # Missing items are expanders; the preferred one is labelled.
    labels = [expander.label for expander in app.expander]
    assert any(
        "Degree in Photography" in label and "*Preferred*" in label
        for label in labels
    ), labels
    captions = "\n".join(str(element.value) for element in app.caption)
    assert "personal qualities (not scored)" in captions, captions


def main():
    check_detection()
    check_erp_whole_word()
    check_not_scored()
    check_app_section()
    print("ALL PERSONAL QUALITY TESTS PASSED")


if __name__ == "__main__":
    main()
