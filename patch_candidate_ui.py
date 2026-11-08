from pathlib import Path
from datetime import datetime
import shutil
import subprocess
import sys

root = Path.cwd()
app_path = root / "app.py"
python_exe = root / ".venv" / "Scripts" / "python.exe"

if not app_path.is_file():
    raise SystemExit("ERROR: app.py was not found.")
if not python_exe.is_file():
    raise SystemExit("ERROR: Project virtual-environment Python was not found.")

source = app_path.read_text(encoding="utf-8")

def replace_once(text, old, new, label):
    count = text.count(old)
    if count != 1:
        raise RuntimeError(
            f"Expected exactly one {label} anchor; found {count}. "
            "No application changes have been made."
        )
    return text.replace(old, new, 1)

updated = source

updated = replace_once(
    updated,
    "from pathlib import Path\nimport tempfile\n\nimport streamlit as st\n",
    "from pathlib import Path\nimport tempfile\n\nimport streamlit as st\n\n"
    "from candidate.requirement_updates import RequirementUpdate\n"
    "from candidate.workflow import apply_requirement_updates_and_rematch\n",
    "import section",
)

updated = replace_once(
    updated,
    '    "match_error": "",\n}',
    '    "match_error": "",\n'
    '    "candidate_updates": [],\n'
    '}',
    "session-state defaults",
)

updated = replace_once(
    updated,
    '    clear_match_result()\n\n'
    '    st.session_state.resume_error = ""',
    '    clear_match_result()\n'
    '    st.session_state.candidate_updates = []\n\n'
    '    st.session_state.resume_error = ""',
    "new-analysis reset",
)

anchor = '''    display_match_items(
        "Unknown Requirements",
        result.get(
            "unknown",
            [],
        ),
    )'''

candidate_ui = '''

    # --------------------------------------------------------
    # CANDIDATE REQUIREMENT RESPONSES
    # --------------------------------------------------------

    st.divider()
    st.header("Candidate Requirement Responses")

    st.write(
        "Add information that may not appear in your original "
        "resume. These statements are candidate-provided and "
        "are not independently verified. The original match "
        "results above remain unchanged."
    )

    editable_items = (
        result.get("missing", [])
        + result.get("partial", [])
    )

    if not editable_items:
        st.info(
            "There are no missing or partial requirements "
            "available for candidate responses."
        )
    else:
        item_by_label = {}
        for item in editable_items:
            requirement_id = str(item.get("requirement_id", "")).strip()
            requirement_text = str(item.get("requirement", "")).strip()
            label = (
                f"{requirement_id} — {requirement_text}"
                if requirement_id
                else requirement_text
            )
            if label in item_by_label:
                label = f"{label} (item {len(item_by_label) + 1})"
            item_by_label[label] = item

        with st.form("candidate_requirement_response_form"):
            selected_label = st.selectbox(
                "Select a missing or partial requirement",
                options=list(item_by_label.keys()),
            )

            candidate_response = st.text_area(
                "Your response",
                placeholder=(
                    "Describe relevant experience, responsibilities, "
                    "projects, training, or other context."
                ),
                help=(
                    "Only include information you can honestly support."
                ),
            )

            evidence_text = st.text_area(
                "Supporting evidence (one item per line)",
                placeholder=(
                    "Example: Project where you used this skill\\n"
                    "Example: Relevant course or certification"
                ),
            )

            submitted = st.form_submit_button(
                "Save Response and Recalculate Match",
                type="primary",
                use_container_width=True,
            )

        if submitted:
            selected_item = item_by_label[selected_label]
            response = candidate_response.strip()
            evidence = [
                line.strip()
                for line in evidence_text.splitlines()
                if line.strip()
            ]

            if not response and not evidence:
                st.error(
                    "Enter a response or at least one evidence item "
                    "before saving."
                )
            else:
                update = RequirementUpdate(
                    requirement_id=str(
                        selected_item.get("requirement_id", "")
                    ).strip(),
                    requirement=str(
                        selected_item.get("requirement", "")
                    ).strip(),
                    category=str(
                        selected_item.get("category", "")
                    ).strip(),
                    original_status=str(
                        selected_item.get("status", "")
                    ).upper(),
                    candidate_response=response,
                    evidence=evidence,
                    source="candidate",
                    verified_by_candidate=True,
                )

                saved_updates = list(
                    st.session_state.candidate_updates
                )
                update_data = update.model_dump()

                # Replace a previous response for the same
                # requirement while preserving other responses.
                saved_updates = [
                    saved
                    for saved in saved_updates
                    if saved.get("requirement_id")
                    != update.requirement_id
                ]
                saved_updates.append(update_data)
                st.session_state.candidate_updates = saved_updates

                st.success(
                    f"Saved candidate-provided information for "
                    f"{update.requirement_id}."
                )

        saved_updates = st.session_state.candidate_updates

        if saved_updates:
            st.subheader("Saved Candidate-Provided Information")
            st.caption(
                "These statements were supplied or affirmed by the "
                "candidate; they have not been independently verified."
            )

            for saved in saved_updates:
                with st.expander(
                    f"{saved.get('requirement_id', '')} — "
                    f"{saved.get('requirement', '')}"
                ):
                    st.write(
                        "**Candidate response:** "
                        + (saved.get("candidate_response") or "Not provided")
                    )
                    evidence_items = saved.get("evidence", [])
                    if evidence_items:
                        st.write("**Candidate-provided evidence:**")
                        for evidence_item in evidence_items:
                            st.write(f"- {evidence_item}")

            try:
                candidate_updates = [
                    RequirementUpdate(**saved)
                    for saved in saved_updates
                ]

                rematch = apply_requirement_updates_and_rematch(
                    resume_profile=st.session_state.resume_profile,
                    job_profile=st.session_state.job_profile,
                    requirement_updates=candidate_updates,
                )

                score_change = rematch["score_change"]
                updated_summary = rematch["after"].get("summary", {})

                st.subheader("Original vs Updated Match")

                score_col1, score_col2, score_col3, score_col4 = (
                    st.columns(4)
                )

                with score_col1:
                    st.metric(
                        "Original Overall",
                        f"{score_change['overall_before']:.2f}%",
                    )

                with score_col2:
                    st.metric(
                        "Updated Overall",
                        f"{score_change['overall_after']:.2f}%",
                        delta=(
                            f"{score_change['overall_change']:+.2f} "
                            "percentage points"
                        ),
                    )

                with score_col3:
                    st.metric(
                        "Original Required",
                        f"{score_change['required_before']:.2f}%",
                    )

                with score_col4:
                    st.metric(
                        "Updated Required",
                        f"{score_change['required_after']:.2f}%",
                        delta=(
                            f"{score_change['required_change']:+.2f} "
                            "percentage points"
                        ),
                    )

                st.caption(
                    "Updated status counts: "
                    f"{updated_summary.get('matched_count', 0)} matched, "
                    f"{updated_summary.get('partial_count', 0)} partial, "
                    f"{updated_summary.get('missing_count', 0)} missing, "
                    f"{updated_summary.get('unknown_count', 0)} unknown."
                )

                changes = rematch["requirement_changes"]
                st.subheader("Requirement Status Changes")

                if changes:
                    for change in changes:
                        st.write(
                            f"**{change['requirement_id']} — "
                            f"{change['requirement']}**"
                        )
                        st.write(
                            f"{status_label(change['before_status'])} "
                            f"→ {status_label(change['after_status'])}"
                        )
                        if change.get("after_explanation"):
                            st.caption(change["after_explanation"])
                else:
                    st.info(
                        "No requirement statuses changed. Candidate "
                        "information is saved, but it does not always "
                        "change the deterministic match result."
                    )

            except Exception as exc:
                st.error(
                    "Could not recalculate the candidate-updated match: "
                    f"{exc}"
                )
'''

updated = replace_once(
    updated,
    anchor,
    anchor + candidate_ui,
    "requirement-results insertion point",
)

backup = root / (
    "app.py.backup-" + datetime.now().strftime("%Y%m%d-%H%M%S")
)
shutil.copy2(app_path, backup)

try:
    compile(updated, str(app_path), "exec")
    app_path.write_text(updated, encoding="utf-8")

    check = subprocess.run(
        [str(python_exe), "-m", "py_compile", str(app_path)],
        cwd=str(root),
        capture_output=True,
        text=True,
    )
    if check.returncode != 0:
        raise RuntimeError(
            "Python compilation failed:\n"
            + check.stdout + "\n" + check.stderr
        )

except Exception:
    shutil.copy2(backup, app_path)
    print("Patch failed. Original app.py restored from backup.")
    print(f"Backup: {backup}")
    raise

print("Patch applied successfully.")
print(f"Backup: {backup}")
print("Python syntax validation: PASS")
print("Original extracted resume profile is not modified by the UI.")
