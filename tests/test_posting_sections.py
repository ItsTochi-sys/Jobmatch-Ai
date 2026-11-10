"""Job postings are read by section; requirements come only from the
qualification parts (2026-11-09).

The Intact posting produced "REQ-007 — If you are an employee of Intact or
belairdirect, please apply for this role on Internal Career Site." and
equal-opportunity statements as requirements.
"""

import json
from pathlib import Path
from unittest.mock import patch

import jobs.analyzer as analyzer
from jobs.matcher import _is_non_qualification_text, build_canonical_requirements
from jobs.posting_sections import (
    APPLICATION,
    BENEFITS,
    EQUAL_OPPORTUNITY,
    PREFERRED,
    QUALIFICATIONS,
    RESPONSIBILITIES,
    split_posting,
    trace_requirement,
)


ROOT = Path(__file__).resolve().parents[1]

POSTING = """Claims Adjuster I, Property
Salary range (but not limited to):
59,300 - 72,500
About the role
As a Claims Adjuster you will be the first point of contact for customers.
Start Date: January 21, 2027
Schedule: Must be flexible to work 35 hours per week, Monday to Friday.
This role will give you a chance to:
Open new claims and help respond to inquiries from customers via a phone queue.
What you bring to the table:
1 year of customer service or administrative experience
Strong computer and data entry skills
Strong time management skills.
Nice to have:
Experience with Guidewire ClaimCenter
#LI-Hybrid
We are an equal opportunity employer
We encourage applications from individuals who are members of equity-deserving groups.
If you are an employee of Intact or belairdirect, please apply for this role on Internal Career Site.
"""


def check_sections():
    labelled = dict()
    for section, line in split_posting(POSTING):
        labelled.setdefault(line, section)
    assert labelled["What you bring to the table:"] == QUALIFICATIONS
    assert labelled["Strong computer and data entry skills"] == QUALIFICATIONS
    assert labelled["Experience with Guidewire ClaimCenter"] == PREFERRED
    assert labelled["Open new claims and help respond to inquiries from customers via a phone queue."] == RESPONSIBILITIES
    assert labelled["59,300 - 72,500"] == BENEFITS
    assert labelled["Start Date: January 21, 2027"] == APPLICATION
    assert labelled["We are an equal opportunity employer"] == EQUAL_OPPORTUNITY
    assert labelled[
        "If you are an employee of Intact or belairdirect, please apply for this role on Internal Career Site."
    ] == EQUAL_OPPORTUNITY

    # A glued heading from copy-paste is still recognised.
    glued = dict(split_posting("What You'll OwnBookkeeping & Accounting\nPost vendor invoices"))
    assert RESPONSIBILITIES in glued, glued


def check_real_postings_have_sections():
    for path in ("data/test_job.txt", "data/kostklip_job.txt"):
        labelled = split_posting((ROOT / path).read_text(encoding="utf-8"))
        qualifications = [line for section, line in labelled if section == QUALIFICATIONS]
        assert len(qualifications) >= 10, (path, len(qualifications))
    garage = dict(
        (line, section)
        for section, line in split_posting((ROOT / "data/test_job.txt").read_text(encoding="utf-8"))
    )
    assert garage["3+ years of bookkeeping experience"] == QUALIFICATIONS
    assert garage["Bookkeeping: 3 years (required)"] == QUALIFICATIONS
    assert garage["What compelled you to apply for this role?"] == APPLICATION


def check_trace():
    labelled = split_posting(POSTING)
    assert trace_requirement("Strong time management skills", labelled)[0] == QUALIFICATIONS
    assert trace_requirement(
        "If you are an employee of Intact, apply on the Internal Career Site", labelled
    )[0] == EQUAL_OPPORTUNITY
    assert trace_requirement("5 years of Kubernetes administration", labelled) is None


def check_analyzer_keeps_only_qualifications():
    model_answer = json.dumps({
        "job_title": "Claims Adjuster I, Property",
        "company": "Intact",
        "required_skills": [
            "Strong computer and data entry skills",
            "Strong time management skills",
            "Must be flexible to work 35 hours per week",        # schedule
            "Kubernetes",                                        # invented
        ],
        "preferred_skills": ["Experience with Guidewire ClaimCenter"],
        "required_experience": ["1 year of customer service or administrative experience"],
        "education_requirements": [],
        "certifications": [],
        "responsibilities": ["Open new claims"],
        "benefits": [],
        "requirements": [
            {"requirement": "If you are an employee of Intact or belairdirect, please apply for this role on Internal Career Site.",
             "category": "other", "importance": "required", "explicitly_required": True},
            {"requirement": "We encourage applications from individuals who are members of equity-deserving groups.",
             "category": "other", "importance": "required", "explicitly_required": True},
            {"requirement": "Experience with Guidewire ClaimCenter",
             "category": "skill", "importance": "required", "explicitly_required": True},
        ],
    })
    prompts = []

    def fake_ask(prompt, **kwargs):
        prompts.append(prompt)
        return model_answer

    with patch.object(analyzer, "ask_qwen", side_effect=fake_ask):
        job = analyzer.analyze_job_description(POSTING).model_dump()

    # The model was shown the sections and told where requirements live.
    assert "[SECTION: QUALIFICATIONS]" in prompts[0]
    assert "ONLY from the QUALIFICATIONS and PREFERRED blocks" in prompts[0]

    assert job["required_skills"] == [
        "Strong computer and data entry skills",
        "Strong time management skills",
    ], job["required_skills"]
    assert "Experience with Guidewire ClaimCenter" in job["preferred_skills"]
    texts = [r["requirement"] for r in job["requirements"]]
    assert not any("Internal Career Site" in t or "equity-deserving" in t for t in texts), texts
    guidewire = [r for r in job["requirements"] if "Guidewire" in r["requirement"]]
    assert guidewire and guidewire[0]["importance"] == "preferred", guidewire

    canonical = [r["requirement"] for r in build_canonical_requirements(job)]
    assert not any("Internal Career Site" in t for t in canonical), canonical


def check_unstructured_safety_net():
    assert _is_non_qualification_text(
        "If you are an employee of Intact or belairdirect, please apply for this role on Internal Career Site."
    )
    assert _is_non_qualification_text("Current staff should apply through the internal jobs board.")


def check_asset_wording_and_certifications():
    job = {
        "education_requirements": ["Degree or Diploma in IT or equivalent would be an advantage"],
        "certifications": ["Active industry certifications are assets"],
        "required_skills": ["High degree of professionalism, courtesy, and responsiveness"],
    }
    by_text = {r["requirement"]: r for r in build_canonical_requirements(job)}
    assert by_text["Degree or Diploma in IT or equivalent would be an advantage"]["importance"] == "preferred"
    assert by_text["Active industry certifications are assets"]["importance"] == "preferred"
    assert by_text["High degree of professionalism, courtesy, and responsiveness"]["category"] == "personal quality"


def main():
    check_sections()
    check_real_postings_have_sections()
    check_trace()
    check_analyzer_keeps_only_qualifications()
    check_unstructured_safety_net()
    check_asset_wording_and_certifications()
    print("ALL POSTING SECTION TESTS PASSED")


if __name__ == "__main__":
    main()
