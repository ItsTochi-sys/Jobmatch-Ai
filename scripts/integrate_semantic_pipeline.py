from pathlib import Path
from datetime import datetime
import py_compile
import re
import shutil
import sys

APP = Path("app.py")
if not APP.is_file():
    sys.exit("ERROR: app.py was not found. Run this from the project root.")

source = APP.read_text(encoding="utf-8")

# Refuse to patch a file that has already been integrated.
if "from jobs.semantic_review import review_requirements" in source:
    sys.exit("STOP: Semantic review import already exists. No files changed.")

# Validate every required insertion point before modifying anything.
import_old = (
    "from jobs.semantic_similarity import "
    "SemanticEmbeddingError, semantic_similarity"
)

state_old = '''    "match_error": "",
    "candidate_updates": [],'''

pipeline_old = '''                st.session_state.match_result = (
                    result.model_dump()
                )

                st.session_state.match_error = ""'''

requirements_old = '''    display_match_items(
        "Unknown Requirements",
        result.get(
            "unknown",
            [],
        ),
    )'''

panel_marker = "# SEMANTIC SIMILARITY REVIEW PANEL"

checks = {
    "semantic similarity import": source.count(import_old) == 1,
    "session state defaults": source.count(state_old) == 1,
    "matching pipeline": source.count(pipeline_old) == 1,
    "unknown requirements display": source.count(requirements_old) == 1,
    "old standalone panel": source.count(panel_marker) == 1,
}

failed = [name for name, valid in checks.items() if not valid]
if failed:
    print("ERROR: Source validation failed. No files changed.")
    for name in failed:
        print(f" - {name}: missing or duplicated")
    sys.exit(1)

# The old panel must be at the end of the file.
panel_start = source.index(panel_marker)
if source[panel_start:].count("\n") < 5:
    sys.exit("ERROR: Old panel boundary looks unexpected. No files changed.")

# Replace the import.
source = source.replace(
    import_old,
    "from jobs.semantic_review import review_requirements",
    1,
)

# Add independent semantic-review session state.
source = source.replace(
    state_old,
    '''    "match_error": "",
    "semantic_pipeline_result": None,
    "semantic_pipeline_error": "",
    "candidate_updates": [],''',
    1,
)

# Keep deterministic matching independent of Ollama availability.
source = source.replace(
    pipeline_old,
    '''                st.session_state.match_result = (
                    result.model_dump()
                )

                st.session_state.match_error = ""

                # Advisory semantic review: never changes matcher output.
                st.session_state.semantic_pipeline_result = None
                st.session_state.semantic_pipeline_error = ""

                try:
                    st.session_state.semantic_pipeline_result = (
                        review_requirements(
                            st.session_state.match_result,
                            st.session_state.resume_profile,
                        )
                    )
                except Exception as semantic_exc:
                    st.session_state.semantic_pipeline_error = (
                        "Automatic semantic review is unavailable: "
                        f"{semantic_exc}"
                    )''',
    1,
)

# Add the automatic evidence review after deterministic requirement lists.
source = source.replace(
    requirements_old,
    requirements_old + '''

    # --------------------------------------------------------
    # AUTOMATIC SEMANTIC EVIDENCE REVIEW
    # --------------------------------------------------------

    st.divider()
    st.subheader("Automatic Semantic Evidence Review")
    st.caption(
        "Local embedding similarity ranks resume text that may be "
        "relevant to each requirement. Similarity is not proof of "
        "qualification and does not change deterministic match results."
    )

    semantic_error = st.session_state.get(
        "semantic_pipeline_error", ""
    )
    semantic_review = st.session_state.get(
        "semantic_pipeline_result"
    )

    if semantic_error:
        st.info(
            semantic_error
            + " Deterministic matching results remain available. "
            "Check that Ollama is running and the embedding model "
            "is installed."
        )
    elif semantic_review is None:
        st.caption(
            "Run Match Resume to Job to generate the evidence review."
        )
    else:
        st.caption(semantic_review.get("message", ""))

        reviewed_items = semantic_review.get("items", [])

        if not reviewed_items:
            st.info("No requirement evidence was available to review.")
        else:
            for review_item in reviewed_items:
                requirement_text = review_item.get(
                    "requirement", "Unnamed requirement"
                )
                status_text = review_item.get("status", "UNKNOWN")
                requirement_id = review_item.get("requirement_id", "")
                title_prefix = (
                    f"{requirement_id} — "
                    if requirement_id
                    else ""
                )

                with st.expander(
                    f"{status_text}: {title_prefix}{requirement_text}",
                    expanded=False,
                ):
                    importance = review_item.get("importance")
                    if importance:
                        st.caption(f"Importance: {importance}")

                    evidence_items = review_item.get("top_evidence", [])
                    if not evidence_items:
                        st.caption("No resume evidence ranked.")

                    for rank, evidence in enumerate(evidence_items, start=1):
                        similarity = evidence.get("similarity", 0.0)
                        st.markdown(
                            f"**Evidence {rank} · Similarity "
                            f"{similarity:.1%}**"
                        )
                        st.write(evidence.get("evidence", ""))

                    st.caption(
                        "Review the original resume and job requirement "
                        "before treating this evidence as relevant. "
                        "The score is not a match percentage."
                    )
''',
    1,
)

# Remove the old manual two-text comparison panel at the end.
panel_start = source.index(panel_marker)
source = source[:panel_start].rstrip() + "\n"

# Ensure the replacement did not leave a stale reference to the old API.
if "semantic_review_text_a" in source or "calculate_semantic_similarity" in source:
    sys.exit("ERROR: Old panel references remain. Original app.py is untouched.")

# Back up the original source immediately before writing.
timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
backup = APP.with_name(f"app.py.backup_semantic_{timestamp}")
shutil.copy2(APP, backup)

try:
    APP.write_text(source, encoding="utf-8")
    py_compile.compile(str(APP), doraise=True)
except Exception:
    shutil.copy2(backup, APP)
    print("ERROR: Patch or syntax validation failed; app.py was restored.")
    print(f"Backup retained at: {backup}")
    raise

print("SUCCESS: Automatic semantic review integrated.")
print(f"Backup: {backup}")
print("Updated: app.py")
print("Syntax validation: passed")
