import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from jobs.matcher import build_canonical_requirements, _classify_requirement, _profile_to_dict

SHORT = "Excellent time management skills"
LONG = ("Optimizes departmental effectiveness and contributes to organizational success "
        "by applying excellent time management skills to prioritize and complete "
        "assignments and schedule activities")
SODEXO = "Assisted with event prep and maintaining organized inventory records under tight timelines"
EVENTS = "Completed a 4-month temporary administrative assignment managing event schedules, client communications, and daily operational logs."


def profile(summary="", bullets=None, skills=None):
    return _profile_to_dict({
        "contact": {"name": "T"}, "summary": summary, "skills": skills or [],
        "experience": [{"company": "X", "role": "Admin", "responsibilities": bullets or []}],
        "education": [], "projects": [], "certifications": [],
    })


def req_for(text, via):
    job = {"title": "t", "required_experience": [], "preferred_skills": [],
           "education_requirements": [], "keywords": [], "requirements": [],
           "required_skills": []}
    if via == "skills":
        job["required_skills"] = [text]
    else:
        job["requirements"] = [{"requirement": text, "category": "skill",
                                "importance": "required", "explicitly_required": True}]
    return build_canonical_requirements(job)[0]


def run():
    failures = []
    reqs = []
    for via in ("skills", "raw"):
        for name, text in (("short", SHORT), ("long", LONG)):
            r = req_for(text, via)
            reqs.append((f"{name}/{via}", r))
            if r["key"] != "time_management":
                failures.append(f"key for {name}/{via} is {r['key']}")

    cases = [
        ("scheduling + timelines", profile(bullets=["Managed event schedules under tight timelines"], skills=["Event Scheduling"]), "MATCHED"),
        ("lone 'organized'", profile(summary="Organized and detail-oriented professional"), "MISSING"),
        ("Sodexo bullet only (1 signal)", profile(bullets=[SODEXO]), "MISSING"),
        ("real-style resume", profile(bullets=[SODEXO, EVENTS], skills=["Event Scheduling"]), "MATCHED"),
        ("unrelated", profile(summary="Friendly cashier"), "MISSING"),
    ]
    for label, req in reqs:
        for name, p, expected in cases:
            got = _classify_requirement(req, p, req["requirement"])[0]
            if got != expected:
                failures.append(f"{label} / {name}: expected {expected}, got {got}")

    org = req_for("Strong organizational skills", "raw")
    if org["key"] != "organization":
        failures.append(f"organizational skills key is {org['key']}")

    if failures:
        print("FAILURES:")
        for f in failures:
            print(" -", f)
        sys.exit(1)
    print("ALL TIME MANAGEMENT TESTS PASSED")


if __name__ == "__main__":
    run()
