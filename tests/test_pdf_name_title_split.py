"""
pypdf's default extraction can glue a resume's name and job title together
when they sit on the same line ("JANE DOESENIOR DATA ANALYST"). Seen on a
browser-generated PDF; layout mode showed a 49-space gap between the two.
_split_glued_segments must split those, and must not split words inside
justified body text, where layout mode also shows gaps (11-19 spaces).
"""
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas

from resume.parser import _split_glued_segments, extract_pdf

GAP = " " * 49  # as measured on the real resume header


def check(failures, label, got, expected):
    status = "ok" if got == expected else "FAIL"
    print(f" - {label}: {status}")
    if got != expected:
        failures.append(f"{label}: expected {expected!r}, got {got!r}")


def run():
    print("=" * 60)
    print("PDF NAME / TITLE SPLIT TEST")
    print("=" * 60)

    failures = []

    # 1. Name and title glued on one line -> split onto two lines.
    text = "JANE DOESENIOR DATA ANALYST\nVancouver, BC jane.doe@example.com"
    layout = "JANE DOE" + GAP + "SENIOR DATA ANALYST\nVancouver, BC   jane.doe@example.com"
    check(
        failures,
        "glued name/title is split",
        _split_glued_segments(text, layout),
        "JANE DOE\nSENIOR DATA ANALYST\nVancouver, BC jane.doe@example.com",
    )

    # 2. Already separated in the default text -> unchanged.
    text = "JANE DOE SENIOR DATA ANALYST"
    check(
        failures,
        "already-separated header unchanged",
        _split_glued_segments(text, "JANE DOE" + GAP + "SENIOR DATA ANALYST"),
        text,
    )

    # 3. Justified text: gaps inside words in layout mode -> never split.
    body = "Workflow, Scene Optimization and high-pressure work"
    layout = (
        "Workflow, Sce" + " " * 19 + "ne Optimization and high"
        + " " * 12 + "-pressure work"
    )
    check(failures, "justified words not split", _split_glued_segments(body, layout), body)

    # 4. Narrow gap before a capital letter -> not a separate piece.
    small = "Demo ReelPersonal Work"
    check(
        failures,
        "narrow gap not split",
        _split_glued_segments(small, "Demo Reel" + " " * 11 + "Personal Work"),
        small,
    )

    # 5. A normal PDF still extracts exactly as before.
    with tempfile.TemporaryDirectory() as folder:
        pdf_path = Path(folder) / "plain.pdf"
        pdf = canvas.Canvas(str(pdf_path), pagesize=letter)
        pdf.setFont("Helvetica", 11)
        pdf.drawString(40, 700, "PROFESSIONAL SUMMARY")
        pdf.drawString(40, 680, "Analyst with five years of reporting experience.")
        pdf.save()
        check(
            failures,
            "plain PDF unchanged",
            extract_pdf(pdf_path).splitlines(),
            ["PROFESSIONAL SUMMARY", "Analyst with five years of reporting experience."],
        )

    if failures:
        print("FAILURES:")
        for failure in failures:
            print(" -", failure)
        sys.exit(1)

    print("ALL PDF NAME / TITLE SPLIT TESTS PASSED")


if __name__ == "__main__":
    run()
