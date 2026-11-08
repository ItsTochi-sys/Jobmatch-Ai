from resume.generator import _validate_summary
from cover_letter.generator import _is_generic_professional_sentence


def main():
    source = (
        "Organized and detail-oriented professional with a strong "
        "foundation in business accountancy. Skilled in enforcing "
        "operational safety guidelines and collaborating across teams "
        "to streamline daily workflows. Responsibilities include "
        "contribute to positive guest experiences."
    )

    generated_summary = (
        "Organized and detail-oriented professional with a strong "
        "foundation in business accountancy. Skilled in enforced "
        "operational safety guidelines and contributed to positive "
        "guest experiences."
    )

    errors = _validate_summary(
        generated_summary,
        source,
        "",
    )

    assert not errors, (
        "Supported summary wording was rejected: "
        + "; ".join(errors)
    )

    exact_generic_sentence = (
        "I am confident that my background and enthusiasm will "
        "contribute positively to the guest experience and the overall "
        "success of the restaurant."
    )

    assert _is_generic_professional_sentence(
        exact_generic_sentence
    ), "Expected generic professional sentence to be accepted."

    unrelated_claim = (
        "I managed a team of ten employees."
    )

    assert not _is_generic_professional_sentence(
        unrelated_claim
    ), "Unrelated factual claim must not be allowlisted."

    print("PASS: summary accepts supported word variants.")
    print("PASS: exact generic cover-letter sentence is accepted.")
    print("PASS: unrelated factual claims are not allowlisted.")
    print("GENERATION VALIDATOR FIX TESTS PASSED.")


if __name__ == "__main__":
    main()
