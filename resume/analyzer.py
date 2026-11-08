import json
import re

from ai.qwen import ask_qwen


def _extract_json(text: str) -> dict:
    text = text.strip()

    if text.startswith("```"):
        text = re.sub(
            r"^```(?:json)?\s*",
            "",
            text,
            flags=re.IGNORECASE
        )
        text = re.sub(
            r"\s*```$",
            "",
            text
        )

    start = text.find("{")
    end = text.rfind("}")

    if start == -1 or end == -1:
        raise ValueError("Qwen did not return valid JSON.")

    return json.loads(text[start:end + 1])


def analyze_resume(resume_profile: dict) -> dict:

    prompt = f"""
You are an expert ATS resume reviewer and recruiter.

Analyze the following candidate resume.

Do NOT invent information.

Evaluate:

1. Overall resume quality
2. ATS compatibility
3. Skills presentation
4. Experience presentation
5. Project presentation
6. Education presentation
7. Clarity
8. Quantifiable achievements
9. Keyword quality
10. Potential weaknesses

Use scores from 0 to 100.

For every weakness, provide a practical recommendation.

Return ONLY valid JSON using this structure:

{{
  "overall_score": 0,
  "ats_score": 0,
  "skills_score": 0,
  "experience_score": 0,
  "projects_score": 0,
  "education_score": 0,
  "clarity_score": 0,
  "strengths": [],
  "weaknesses": [],
  "missing_information": [],
  "ats_recommendations": [],
  "resume_recommendations": [],
  "keywords_detected": []
}}

CANDIDATE RESUME PROFILE:

{json.dumps(resume_profile, indent=2)}
"""

    response = ask_qwen(prompt)

    return _extract_json(response)
