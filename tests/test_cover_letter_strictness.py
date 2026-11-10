"""Stricter cover-letter claim checking (2026-11-09).

Before this change a sentence passed when two of its words appeared
anywhere in the resume, and any sentence naming the company or role was
not checked at all. Real letters claimed "lifting 15 pounds and rack
assembly", "Windows 10/11" and "enterprise system stability" for a
candidate whose resume says none of that.
"""

from unittest.mock import patch
import json

import cover_letter.generator as generator
from cover_letter.generator import (
    GeneratedCoverLetter,
    REPAIR_CLOSING,
    _fix_mojibake,
    _use_job_metadata,
    _validate_paragraph,
)


RESUME = {
    "contact": {"name": "Test Person", "location": "Burnaby, BC"},
    "summary": (
        "AI and automation-focused professional with hands-on development "
        "of a Python-based AI application and high-volume cash handling."
    ),
    "skills": ["Python", "Docker", "Microsoft Office 365", "Workflow automation"],
    "experience": [
        {
            "company": "Cineplex Entertainment",
            "role": "Cashier",
            "responsibilities": [
                "Handled high-volume cash transactions with accuracy",
                "Completed daily cash reconciliations",
            ],
        }
    ],
    "education": [
        {"institution": "University of Madras", "program": "Bachelors in Accountancy"}
    ],
}

JOB = {
    "job_title": "Bookkeeper and Payroll Administrator",
    "company": "kostklip®",
    "location": "Vancouver, BC",
    "summary": "Maintain enterprise systems, network cabling and server racks.",
    "required_skills": ["Windows 10/11", "Network cabling", "Payroll"],
}


def facts():
    return generator._build_source_fact_strings(RESUME, None, None)


def rejected(sentence):
    return bool(_validate_paragraph(sentence, facts(), JOB))


def check_invented_claims_rejected():
    for sentence in (
        # Seen in real generated letters:
        "I am also physically capable of lifting up to 15 pounds and "
        "performing tasks such as rack assembly and network cabling.",
        "My ability to support end users in a Windows 10/11 environment "
        "makes me a strong candidate.",
        "I am eager to contribute to the stability and security of your "
        "enterprise systems.",
        # Naming the role used to exempt a sentence from all checks:
        "My ten years of Kubernetes experience make me ideal for this role.",
        # One supported finance term used to excuse the others:
        "I completed daily cash reconciliations and managed payroll.",
        # Numbers must come from the resume:
        "I have 7 years of Python experience.",
        # From a real Kostklip letter; the old check accepted all three:
        "I have also supported end-user operations in a Microsoft Office "
        "365 environment, which has equipped me with the necessary skills "
        "to manage and maintain enterprise systems.",
        "I have developed a Python-based AI application and utilized tools "
        "such as Docker for application containerization.",
        "My experience in workflow automation further supports my ability "
        "to optimize business processes and enhance operational efficiency.",
    ):
        assert rejected(sentence), sentence


def check_supported_sentences_pass():
    for sentence in (
        # Word forms: "developed" is supported by "development".
        "I developed a Python-based AI application.",
        # Possessive and soft skills are ordinary wording.
        "I handled high-volume cash transactions with accuracy and "
        "attention to detail, supporting my team's daily work.",
        # The job title contains "Payroll": naming it is not a claim.
        "I am writing to express my interest in the Bookkeeper and "
        "Payroll Administrator position at kostklip®.",
        # A sentence about the company may use the job's own words.
        "Your team maintains enterprise systems across Vancouver.",
        "Thank you for considering my application.",
        "I look forward to hearing from you.",
    ):
        assert not rejected(sentence), (
            sentence,
            _validate_paragraph(sentence, facts(), JOB),
        )


def check_word_forms_from_creative_resume():
    """From the Cinematic Artist resume + EA job (2026-11-09)."""
    resume = {
        "contact": {"name": "JASWANTH GOGINENI"},
        "summary": (
            "Passionate sports video game enthusiast and frequent EA "
            "playtest participant. Formally trained in Visual Effects."
        ),
        "skills": ["Autodesk Maya", "Lighting"],
    }
    job = {"job_title": "Cinematic Artist", "company": "Electronic Arts"}
    source = generator._build_source_fact_strings(resume, None, None)
    for sentence in (
        "I frequently participate in EA playtests.",
        "My formal training in Visual Effects supports my lighting work.",
        "I bring compelling cinematic artistry to lighting in Autodesk Maya.",
    ):
        assert not _validate_paragraph(sentence, source, job), (
            sentence,
            _validate_paragraph(sentence, source, job),
        )


def check_signature_uses_resume_name():
    letter = _letter([
        "I am writing to express my interest in the Bookkeeper and "
        "Payroll Administrator position at kostklip®.",
        "I handled high-volume cash transactions with accuracy. "
        "I completed daily cash reconciliations.",
        "Thank you for considering my application.",
    ])
    renamed = json.loads(letter)
    renamed["candidate_name"] = "Jas G."   # model got the name wrong
    with patch.object(generator, "ask_qwen", return_value=json.dumps(renamed)):
        result = generator.generate_cover_letter(
            resume_profile=RESUME,
            job_profile=JOB,
        )
    assert result.candidate_name == RESUME["contact"]["name"]


def check_company_name_repair():
    # The model wrote the UTF-8 bytes of "®" as two characters.
    assert _fix_mojibake("kostklipÂ®") == "kostklip®"
    # Real accented text is left alone.
    assert _fix_mojibake("Café in Montréal") == "Café in Montréal"

    letter = GeneratedCoverLetter(
        company="kostklipÂ®",
        job_title="Bookkeeper",
        paragraphs=["Joining kostklipÂ® would be great."],
    )
    fixed = _use_job_metadata(letter, JOB)
    assert fixed.company == JOB["company"]
    assert fixed.job_title == JOB["job_title"]
    assert fixed.paragraphs == ["Joining kostklip® would be great."]


def _letter(paragraphs):
    return json.dumps({
        "recipient_name": "Hiring Manager",
        "company": JOB["company"],
        "job_title": JOB["job_title"],
        "salutation": "Dear Hiring Manager",
        "paragraphs": paragraphs,
        "closing": "Sincerely",
        "candidate_name": "Test Person",
    })


def check_repair_flow():
    opening = (
        "I am writing to express my interest in the Bookkeeper and "
        "Payroll Administrator position at kostklip®. I developed a "
        "Python-based AI application."
    )
    middle = (
        "I handled high-volume cash transactions with accuracy. "
        "I completed daily cash reconciliations."
    )
    invented_closing = (
        "I am physically capable of lifting 15 pounds and network cabling. "
        "This experience makes me ideal for rack assembly."
    )
    first = _letter([opening, middle, invented_closing])
    # The retry is worse: it loses the middle paragraph's real facts.
    second = _letter([
        opening,
        "I managed enterprise network infrastructure.",
        invented_closing,
    ])

    answers = iter([first, second])
    with patch.object(generator, "ask_qwen", side_effect=lambda *a, **k: next(answers)):
        letter = generator.generate_cover_letter(
            resume_profile=RESUME,
            job_profile=JOB,
        )

    text = " ".join(letter.paragraphs)
    # Best attempt (the first) was kept and repaired.
    assert "daily cash reconciliations" in text, text
    # Invented sentence and the sentence leaning on it are both gone.
    assert "lifting" not in text and "This experience" not in text, text
    # The lost closing is replaced by the plain courtesy line.
    assert letter.paragraphs[-1] == REPAIR_CLOSING, letter.paragraphs


def check_too_little_left_fails():
    invented = _letter([
        "I managed enterprise network infrastructure.",
        "I have 9 years of Kubernetes experience.",
        "I am physically capable of lifting 15 pounds.",
    ])
    with patch.object(generator, "ask_qwen", return_value=invented):
        try:
            generator.generate_cover_letter(
                resume_profile=RESUME,
                job_profile=JOB,
            )
        except ValueError as error:
            assert "claim validation" in str(error)
        else:
            raise AssertionError("A letter of only invented claims must fail.")


def main():
    check_invented_claims_rejected()
    check_supported_sentences_pass()
    check_word_forms_from_creative_resume()
    check_signature_uses_resume_name()
    check_company_name_repair()
    check_repair_flow()
    check_too_little_left_fails()
    print("ALL COVER LETTER STRICTNESS TESTS PASSED")


if __name__ == "__main__":
    main()
