import json

from jobs.matcher import build_canonical_requirements


with open(
    "data/job_profile.json",
    "r",
    encoding="utf-8",
) as f:
    job = json.load(f)


requirements = build_canonical_requirements(job)

print("=" * 70)
print("CANONICAL JOB REQUIREMENTS")
print("=" * 70)
print()

for index, requirement in enumerate(requirements, start=1):
    print(
        f"{index}. "
        f"[{requirement['importance']}] "
        f"[{requirement['category']}] "
        f"{requirement['requirement']}"
    )

print()
print(f"Total requirements: {len(requirements)}")