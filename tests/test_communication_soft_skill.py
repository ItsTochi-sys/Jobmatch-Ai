from jobs.matcher import _generic_requirement_match


def test_communication_evidence_matches():
    candidate_text = (
        "Communicated with clients by phone and email to confirm "
        "group bookings, send reminders, and resolve scheduling "
        "issues. Explained procedures clearly and coordinated "
        "with team members."
    )

    matched, evidence = _generic_requirement_match(
        "Strong communication skills",
        candidate_text,
        "skills",
    )

    assert matched, "Relevant communication evidence should match."
    assert evidence, "A match should include an evidence explanation."


def test_no_candidate_evidence_does_not_match():
    matched, _ = _generic_requirement_match(
        "Strong communication skills",
        "",
        "skills",
    )

    assert not matched, "An empty candidate response must not match."


def test_unrelated_evidence_does_not_prove_communication():
    candidate_text = (
        "Configured NetSuite ERP workflows and completed "
        "technical system administration."
    )

    matched, _ = _generic_requirement_match(
        "Strong communication skills",
        candidate_text,
        "skills",
    )

    assert not matched, (
        "Unrelated technical evidence must not prove communication skills."
    )


def test_communication_evidence_does_not_prove_technical_skills():
    candidate_text = (
        "Communicated with clients by phone and email and "
        "explained procedures clearly."
    )

    matched, _ = _generic_requirement_match(
        "NetSuite administration",
        candidate_text,
        "software",
    )

    assert not matched, (
        "Communication evidence must not satisfy a software requirement."
    )


if __name__ == "__main__":
    test_communication_evidence_matches()
    test_no_candidate_evidence_does_not_match()
    test_unrelated_evidence_does_not_prove_communication()
    test_communication_evidence_does_not_prove_technical_skills()
    print("ALL COMMUNICATION SOFT-SKILL TESTS PASSED")
