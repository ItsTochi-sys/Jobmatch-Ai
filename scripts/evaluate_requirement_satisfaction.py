"""Diagnostic evaluator for semantic relatedness versus requirement satisfaction."""

import csv
import json
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATASET = ROOT / "data" / "requirement_satisfaction_eval.json"
CACHE = ROOT / "data" / "requirement_satisfaction_eval_results.csv"
THRESHOLD = 0.72

sys.path.insert(0, str(ROOT))
from jobs.semantic_similarity import semantic_similarity  # noqa: E402

FIELDS = [
    "id", "category", "requirement", "evidence",
    "expected_relationship", "expected_satisfaction",
    "score", "high_similarity", "rationale",
]


def load_dataset():
    with DATASET.open("r", encoding="utf-8-sig") as f:
        rows = json.load(f)

    if not isinstance(rows, list) or not rows:
        raise ValueError("Dataset must be a non-empty JSON list.")

    seen = set()
    for row in rows:
        required = {
            "id", "category", "requirement", "evidence",
            "expected_relationship", "expected_satisfaction", "rationale",
        }
        if not isinstance(row, dict) or not required.issubset(row):
            raise ValueError(f"Invalid dataset entry: {row}")

        if row["id"] in seen:
            raise ValueError(f"Duplicate ID: {row['id']}")
        seen.add(row["id"])

        if row["expected_relationship"] not in {
            "related", "unrelated", "ambiguous"
        }:
            raise ValueError(f"Invalid relationship label: {row['id']}")

        if row["expected_satisfaction"] not in {
            "satisfied", "not_satisfied", "unclear"
        }:
            raise ValueError(f"Invalid satisfaction label: {row['id']}")

    return rows


def load_cache():
    cached = {}
    if not CACHE.exists():
        return cached

    with CACHE.open("r", newline="", encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            try:
                cached[row["id"]] = (
                    row["requirement"],
                    row["evidence"],
                    float(row["score"]),
                )
            except (KeyError, TypeError, ValueError):
                continue
    return cached


def save_cache(rows):
    CACHE.parent.mkdir(parents=True, exist_ok=True)
    temp = CACHE.with_suffix(".csv.tmp")
    try:
        with temp.open("w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=FIELDS)
            writer.writeheader()
            writer.writerows(rows)
        temp.replace(CACHE)
    finally:
        if temp.exists():
            temp.unlink()


def main():
    examples = load_dataset()
    cache = load_cache()
    results = []

    print(f"Dataset: {DATASET}")
    print(f"Examples: {len(examples)}")
    print(f"Diagnostic similarity threshold: {THRESHOLD:.2f}")
    print("Scoring uncached or changed examples...")

    for index, item in enumerate(examples, start=1):
        old = cache.get(item["id"])

        if old and old[0] == item["requirement"] and old[1] == item["evidence"]:
            score = old[2]
        else:
            print(f"[{index}/{len(examples)}] {item['id']}")
            score = semantic_similarity(
                item["requirement"], item["evidence"]
            )

        if not 0.0 <= score <= 1.0:
            raise ValueError(f"Invalid similarity score for {item['id']}: {score}")

        results.append({
            **item,
            "score": f"{score:.6f}",
            "high_similarity": str(score >= THRESHOLD).lower(),
        })

    # Write only after all examples have valid scores.
    save_cache(results)

    print("\n=== Cases with high similarity but insufficient/unclear satisfaction ===")
    flagged = [
        row for row in results
        if float(row["score"]) >= THRESHOLD
        and row["expected_satisfaction"] in {"not_satisfied", "unclear"}
    ]
    if not flagged:
        print("None at this threshold.")
    for row in sorted(flagged, key=lambda r: float(r["score"]), reverse=True):
        print(
            f"{row['score']} {row['id']} [{row['category']}] "
            f"expected={row['expected_satisfaction']}\n"
            f"  Requirement: {row['requirement']}\n"
            f"  Evidence:    {row['evidence']}\n"
            f"  Why:         {row['rationale']}"
        )

    print("\n=== Potential paraphrases scoring below threshold ===")
    missed = [
        row for row in results
        if row["expected_relationship"] == "related"
        and row["expected_satisfaction"] == "satisfied"
        and float(row["score"]) < THRESHOLD
    ]
    if not missed:
        print("None at this threshold.")
    for row in sorted(missed, key=lambda r: float(r["score"])):
        print(
            f"{row['score']} {row['id']}: "
            f"{row['requirement']} <-> {row['evidence']}"
        )

    print("\n=== Category summary ===")
    grouped = defaultdict(list)
    for row in results:
        grouped[row["category"]].append(row)

    print("category             count  average  high_similarity")
    for category, rows in sorted(grouped.items()):
        average = sum(float(r["score"]) for r in rows) / len(rows)
        high = sum(float(r["score"]) >= THRESHOLD for r in rows)
        print(f"{category:<20} {len(rows):>5}  {average:.4f}   {high:>5}")

    print("\n=== All results ===")
    for row in sorted(results, key=lambda r: float(r["score"]), reverse=True):
        print(
            f"{row['score']} [{row['expected_satisfaction']:<12}] "
            f"{row['id']} ({row['category']}): "
            f"{row['requirement']} <-> {row['evidence']}"
        )

    print(f"\nSaved scores to: {CACHE}")
    print(
        "IMPORTANT: high_similarity is a similarity diagnostic, not a "
        "requirement-satisfaction decision. Labels are expected judgments; "
        "this script does not infer satisfaction from cosine scores."
    )


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"\nERROR: {exc}", file=sys.stderr)
        print(
            "Check the dataset and confirm Ollama is running with the "
            "configured embedding model.",
            file=sys.stderr,
        )
        raise SystemExit(1)
