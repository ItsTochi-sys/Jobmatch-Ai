"""Evaluate local embedding similarity against labeled examples."""

import csv
import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATASET_PATH = PROJECT_ROOT / "data" / "semantic_similarity_eval.json"
RESULTS_PATH = PROJECT_ROOT / "data" / "semantic_similarity_eval_results.csv"

sys.path.insert(0, str(PROJECT_ROOT))

from jobs.semantic_similarity import semantic_similarity  # noqa: E402


THRESHOLDS = [round(x / 100, 2) for x in range(35, 91, 5)]
RESULT_FIELDS = ["id", "label", "left", "right", "score"]


def load_dataset():
    with DATASET_PATH.open("r", encoding="utf-8-sig") as handle:
        examples = json.load(handle)

    if not isinstance(examples, list):
        raise ValueError("Dataset root must be a JSON list.")

    required = {"id", "label", "left", "right"}
    seen_ids = set()

    for item in examples:
        if not isinstance(item, dict) or not required.issubset(item):
            raise ValueError(f"Dataset entry is missing required fields: {item}")

        if item["label"] not in {"positive", "negative", "ambiguous"}:
            raise ValueError(f"Invalid label in entry: {item}")

        if item["id"] in seen_ids:
            raise ValueError(f"Duplicate dataset ID: {item['id']}")

        if not isinstance(item["left"], str) or not isinstance(item["right"], str):
            raise ValueError(f"Left/right text must be strings: {item['id']}")

        seen_ids.add(item["id"])

    return examples


def load_cached_scores():
    cached = {}
    if not RESULTS_PATH.exists():
        return cached

    with RESULTS_PATH.open("r", newline="", encoding="utf-8-sig") as handle:
        for row in csv.DictReader(handle):
            try:
                cached[row["id"]] = (
                    row["left"],
                    row["right"],
                    float(row["score"]),
                )
            except (KeyError, TypeError, ValueError):
                continue

    return cached


def save_results(rows):
    RESULTS_PATH.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = RESULTS_PATH.with_suffix(".csv.tmp")

    try:
        with temporary_path.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=RESULT_FIELDS)
            writer.writeheader()
            writer.writerows(rows)

        # Replace the cache only after the complete CSV has been written.
        temporary_path.replace(RESULTS_PATH)
    finally:
        if temporary_path.exists():
            temporary_path.unlink()


def evaluate_threshold(rows, threshold):
    # Ambiguous examples are excluded from binary metrics.
    binary = [
        row for row in rows
        if row["label"] in {"positive", "negative"}
    ]

    tp = sum(
        r["label"] == "positive" and r["score"] >= threshold
        for r in binary
    )
    fp = sum(
        r["label"] == "negative" and r["score"] >= threshold
        for r in binary
    )
    fn = sum(
        r["label"] == "positive" and r["score"] < threshold
        for r in binary
    )
    tn = sum(
        r["label"] == "negative" and r["score"] < threshold
        for r in binary
    )

    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    f1 = (
        2 * precision * recall / (precision + recall)
        if precision + recall
        else 0.0
    )

    return {
        "threshold": threshold,
        "precision": precision,
        "recall": recall,
        "f1": f1,
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "tn": tn,
    }


def print_error_examples(rows, threshold):
    false_positives = [
        r for r in rows
        if r["label"] == "negative" and r["score"] >= threshold
    ]
    false_negatives = [
        r for r in rows
        if r["label"] == "positive" and r["score"] < threshold
    ]

    print(f"\n--- Threshold {threshold:.2f}: error review ---")

    print(f"False positives ({len(false_positives)}):")
    if false_positives:
        for row in sorted(
            false_positives, key=lambda r: r["score"], reverse=True
        ):
            print(
                f"  {row['score']:.4f} {row['id']}: "
                f"{row['left']} <-> {row['right']}"
            )
    else:
        print("  None")

    print(f"False negatives ({len(false_negatives)}):")
    if false_negatives:
        for row in sorted(false_negatives, key=lambda r: r["score"]):
            print(
                f"  {row['score']:.4f} {row['id']}: "
                f"{row['left']} <-> {row['right']}"
            )
    else:
        print("  None")


def main():
    examples = load_dataset()
    cached = load_cached_scores()
    results = []

    print(f"Dataset: {DATASET_PATH}")
    print(f"Examples: {len(examples)}")
    print(f"Results cache: {RESULTS_PATH}")
    print("Generating missing scores using the configured local Ollama model...")

    for index, item in enumerate(examples, start=1):
        old = cached.get(item["id"])

        if old and old[0] == item["left"] and old[1] == item["right"]:
            score = old[2]
        else:
            print(f"[{index}/{len(examples)}] Scoring {item['id']}...")
            score = semantic_similarity(item["left"], item["right"])

        if not 0.0 <= score <= 1.0:
            raise ValueError(
                f"Similarity score outside [0, 1] for {item['id']}: {score}"
            )

        results.append({
            "id": item["id"],
            "label": item["label"],
            "left": item["left"],
            "right": item["right"],
            "score": f"{score:.6f}",
        })

    # Save only after every example has a valid score.
    save_results(results)

    numeric_results = [
        {**row, "score": float(row["score"])}
        for row in results
    ]

    print("\n=== Binary evaluation: positive vs negative only ===")
    print("threshold precision recall    F1    TP   FP   FN   TN")

    metrics = []
    for threshold in THRESHOLDS:
        m = evaluate_threshold(numeric_results, threshold)
        metrics.append(m)
        print(
            f"{m['threshold']:.2f}      {m['precision']:.3f}     "
            f"{m['recall']:.3f}   {m['f1']:.3f}   "
            f"{m['tp']:>2}   {m['fp']:>2}   "
            f"{m['fn']:>2}   {m['tn']:>2}"
        )

    print("\n=== False positives and false negatives by threshold ===")
    for threshold in THRESHOLDS:
        print_error_examples(numeric_results, threshold)

    print("\n=== Individual scores (highest first) ===")
    for row in sorted(
        numeric_results, key=lambda r: r["score"], reverse=True
    ):
        print(
            f"{row['score']:.4f} [{row['label']:9}] {row['id']}: "
            f"{row['left']}  <->  {row['right']}"
        )

    ambiguous = [
        r for r in numeric_results if r["label"] == "ambiguous"
    ]
    print("\n=== Ambiguous examples (review separately) ===")
    for row in sorted(
        ambiguous, key=lambda r: r["score"], reverse=True
    ):
        print(
            f"{row['score']:.4f} {row['id']}: "
            f"{row['left']} <-> {row['right']}"
        )

    print(f"\nSaved {len(results)} scores to: {RESULTS_PATH}")
    print(
        "Thresholds are diagnostic only; do not automatically apply "
        "them to candidate matching."
    )


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"\nERROR: {exc}", file=sys.stderr)
        print(
            "Check that Ollama is running at JOBMATCH_OLLAMA_HOST "
            "(default http://localhost:12000) and the embedding model is installed.",
            file=sys.stderr,
        )
        raise SystemExit(1)

