"""Regressions for the bugs found in the 2026-11-09 project review.

1. Parsed tab showed extraction quality "Unknown" and hid the warnings.
2. The matcher invented "QuickBooks Online — 3+ years" from keywords.
3. Generators used different Ollama settings from the job analyzer
   (model reloads, no timeout, no output cap, smaller context).
4. Cover-letter generation had no retry.
5. "$" in resume/job text rendered as math.
6. A failed Analyze left the previous resume/job on screen.
"""

import json
import os
from pathlib import Path
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

import ai.qwen as qwen
import cover_letter.generator as cover_generator
import jobs.analyzer as analyzer
from jobs.matcher import build_canonical_requirements
from tests.test_cover_letter_validator import (
    build_test_candidate_profile,
    build_valid_cover_letter,
    load_json,
)


ROOT = Path(__file__).resolve().parents[1]


# ------------------------------------------------------------------
# 2. No invented QuickBooks requirement
# ------------------------------------------------------------------

def check_no_invented_quickbooks():
    job = {
        "job_title": "Office Assistant",
        "required_skills": ["QuickBooks Online"],
        "keywords": ["QuickBooks Online", "Excel"],
    }
    texts = [
        item["requirement"]
        for item in build_canonical_requirements(job)
    ]
    assert not any("3+ years" in text for text in texts), texts

    # A duration the job really states is still kept.
    job["required_experience"] = ["3+ years QuickBooks Online experience"]
    texts = [
        item["requirement"]
        for item in build_canonical_requirements(job)
    ]
    assert any("QuickBooks Online" in text and "3+" in text for text in texts), texts


# ------------------------------------------------------------------
# 3. One set of model settings
# ------------------------------------------------------------------

class _FakeResponse(dict):
    pass


def check_shared_model_settings():
    seen = []

    def fake_chat(**kwargs):
        seen.append(kwargs["options"])
        return _FakeResponse(message={"content": "{}"})

    with patch.object(qwen.client, "chat", side_effect=fake_chat):
        qwen.ask_qwen("hello")
        analyzer.ask_qwen("hello", force_json=True)

    assert analyzer.client is qwen.client
    assert len(seen) == 2
    for options in seen:
        assert options["num_ctx"] == qwen.NUM_CTX == 8192, options
        assert options["num_predict"] == qwen.NUM_PREDICT, options

    assert qwen.REQUEST_TIMEOUT_S > 0
    assert "127.0.0.1" in qwen.OLLAMA_HOST


# ------------------------------------------------------------------
# 4. Cover letter: one corrected retry
# ------------------------------------------------------------------

def check_cover_letter_retry():
    resume_profile = load_json("resume_profile.json")
    job_profile = load_json("job_profile.json")
    match_result = load_json("rematch_result.json")
    candidate_profile = build_test_candidate_profile()
    good = json.dumps(build_valid_cover_letter().model_dump())

    prompts = []

    def fake_ask(prompt, **kwargs):
        prompts.append(prompt)
        return "not json at all" if len(prompts) == 1 else good

    with patch.object(cover_generator, "ask_qwen", side_effect=fake_ask):
        letter = cover_generator.generate_cover_letter(
            resume_profile=resume_profile,
            job_profile=job_profile,
            candidate_profile=candidate_profile,
            match_result=match_result,
        )

    assert len(prompts) == 2, len(prompts)
    assert "CORRECTION REQUIRED" in prompts[1]
    assert letter.paragraphs

    # Two bad answers still fail with a clear error.
    with patch.object(cover_generator, "ask_qwen", return_value="nope"):
        try:
            cover_generator.generate_cover_letter(
                resume_profile=resume_profile,
                job_profile=job_profile,
                candidate_profile=candidate_profile,
                match_result=match_result,
            )
        except ValueError as error:
            assert "claim validation" in str(error)
        else:
            raise AssertionError("Expected a validation failure.")


# ------------------------------------------------------------------
# 1, 5, 6. App display
# ------------------------------------------------------------------

def _app_with_state():
    os.environ["JOBMATCH_LOCAL_ONLY"] = "1"
    app = AppTest.from_file(str(ROOT / "app.py"), default_timeout=60)
    app.session_state["resume_profile"] = {
        "contact": {"name": "Test Person"},
        "summary": "Managed budgets from $5,000 to $20,000.",
        "skills": ["Excel"],
        "experience": [],
        "education": [],
    }
    app.session_state["resume_quality"] = {
        "status": "likely_incomplete",
        "warnings": [
            "No professional experience entries were extracted.",
            "No education entries were extracted.",
            "Very little resume text was extracted.",
        ],
    }
    app.session_state["job_profile"] = {
        "job_title": "Analyst",
        "summary": "Salary $60,000 - $70,000 per year.",
    }
    return app


def check_app_display():
    app = _app_with_state().run()
    assert not app.exception, app.exception

    texts = [element.value for element in app.markdown]
    texts += [element.value for element in app.warning]
    joined = "\n".join(str(text) for text in texts)

    assert "Likely incomplete" in joined, joined
    assert "Unknown" not in joined, joined
    assert "No professional experience entries were extracted." in joined

    assert "\\$60,000 - \\$70,000" in joined, joined
    assert "\\$5,000 to \\$20,000" in joined, joined


def check_failed_analyze_clears_old_results():
    app = _app_with_state().run()
    # Press Analyze with no resume uploaded and no job text: both fail.
    analyze = next(
        button for button in app.button if button.label == "Analyze match"
    )
    analyze.click().run()
    assert not app.exception, app.exception
    assert app.session_state["resume_profile"] is None
    assert app.session_state["job_profile"] is None
    assert app.session_state["resume_quality"] is None
    errors = " ".join(element.value for element in app.error)
    assert "Please upload a resume." in errors, errors


def check_cover_letter_generic_closings():
    generic = cover_generator._is_generic_professional_sentence
    # These were never accepted: the final "." stopped every match.
    assert generic("Thank you for considering my application.")
    assert generic("Thank you for your time and consideration.")
    assert generic("I look forward to hearing from you!")
    # A sentence that makes a claim is still checked.
    assert not generic("I am eager to bring my technical skills and dedication.")


def check_cover_letter_sentence_repair():
    resume_profile = load_json("resume_profile.json")
    job_profile = load_json("job_profile.json")
    match_result = load_json("rematch_result.json")
    candidate_profile = build_test_candidate_profile()
    letter = build_valid_cover_letter()
    invented = "I hold a pilot licence and speak fluent Japanese."
    bad = letter.model_copy(
        update={
            "paragraphs": [
                letter.paragraphs[0] + " " + invented,
                *letter.paragraphs[1:],
            ]
        }
    )

    with patch.object(
        cover_generator,
        "ask_qwen",
        return_value=json.dumps(bad.model_dump()),
    ):
        result = cover_generator.generate_cover_letter(
            resume_profile=resume_profile,
            job_profile=job_profile,
            candidate_profile=candidate_profile,
            match_result=match_result,
        )

    text = " ".join(result.paragraphs)
    assert "pilot" not in text and "Japanese" not in text, text
    assert result.paragraphs == letter.paragraphs, result.paragraphs


def check_resume_summary_repair():
    import resume.generator as resume_generator

    resume_profile = {
        "contact": {"name": "Test Person"},
        "summary": (
            "Automation professional who developed a Python application. "
            "Handles high-volume operations."
        ),
        "skills": ["Python"],
        "experience": [],
        "education": [],
        "certifications": [],
        "projects": [],
    }

    def answer(summary):
        return json.dumps({
            "contact": {"name": "Test Person"},
            "professional_summary": summary,
            "skills": [], "experience": [], "education": [],
            "certifications": [], "projects": [],
        })

    # One bad sentence among three supported ones: only it is dropped.
    mixed = (
        "Automation professional who developed a Python application. "
        "Known for improving efficiency everywhere. "
        "Handles high-volume operations."
    )
    with patch.object(resume_generator, "ask_qwen", return_value=answer(mixed)):
        result = resume_generator.generate_tailored_resume(
            resume_profile=resume_profile, job_profile={},
        )
    assert "efficiency" not in result.professional_summary
    assert "developed a Python application" in result.professional_summary

    # Too little left: fall back to the resume's own summary.
    bad = "Results-driven automation guru. Improves efficiency."
    with patch.object(resume_generator, "ask_qwen", return_value=answer(bad)):
        result = resume_generator.generate_tailored_resume(
            resume_profile=resume_profile, job_profile={},
        )
    assert result.professional_summary == resume_profile["summary"]


def main():
    check_no_invented_quickbooks()
    check_shared_model_settings()
    check_cover_letter_retry()
    check_cover_letter_generic_closings()
    check_cover_letter_sentence_repair()
    check_resume_summary_repair()
    check_app_display()
    check_failed_analyze_clears_old_results()
    print("ALL REVIEW BUG-FIX TESTS PASSED")


if __name__ == "__main__":
    main()
