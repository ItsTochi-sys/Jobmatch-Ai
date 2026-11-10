"""Downloads are named Firstname_Lastname_Jobrole_Resume/Coverletter.pdf."""

import os
from pathlib import Path

from streamlit.testing.v1 import AppTest

from documents.filenames import document_filename


ROOT = Path(__file__).resolve().parents[1]


def check_names():
    cases = [
        (("JASWANTH GOGINENI", "Cinematic Artist, Screenshot Specialist", "resume"),
         "Jaswanth_Gogineni_Cinematic_Artist_Screenshot_Specialist_Resume.pdf"),
        (("JASWANTH GOGINENI", "Cinematic Artist, Screenshot Specialist", "cover_letter"),
         "Jaswanth_Gogineni_Cinematic_Artist_Screenshot_Specialist_Coverletter.pdf"),
        # Middle names are left out; small words stay lowercase.
        (("Jaswanth Babu Gogineni", "Bookkeeper and Payroll Administrator (Part Time)", "resume"),
         "Jaswanth_Gogineni_Bookkeeper_and_Payroll_Administrator_Part_Time_Resume.pdf"),
        # Accents and symbols never reach the file name.
        (("José Álvarez", "IT Systems & Database Administrator", "resume"),
         "Jose_Alvarez_IT_Systems_Database_Administrator_Resume.pdf"),
        (("Ann Lee", "UE5 Lighting Artist / VFX", "cover_letter"),
         "Ann_Lee_UE5_Lighting_Artist_VFX_Coverletter.pdf"),
        # Missing parts are left out.
        (("", "", "resume"), "Resume.pdf"),
        (("Ann Lee", "", "resume"), "Ann_Lee_Resume.pdf"),
    ]
    for args, expected in cases:
        assert document_filename(*args) == expected, (args, document_filename(*args))

    long_name = document_filename("Ann Lee", "Senior " * 30 + "Artist", "resume")
    assert len(long_name) < 100, long_name


def check_app_download_buttons():
    import streamlit

    os.environ["JOBMATCH_LOCAL_ONLY"] = "1"
    recorded = []
    original = streamlit.download_button

    def recording_download_button(*args, **kwargs):
        recorded.append(kwargs.get("file_name"))
        return original(*args, **kwargs)

    streamlit.download_button = recording_download_button
    try:
        app = AppTest.from_file(str(ROOT / "app.py"), default_timeout=60)
        app.session_state["resume_profile"] = {"contact": {"name": "JASWANTH GOGINENI"}}
        app.session_state["job_profile"] = {"job_title": "Cinematic Artist, Screenshot Specialist"}
        app.session_state["match_result"] = {"summary": {}, "matched": [], "partial": [],
                                             "missing": [], "unknown": []}
        app.session_state["generated_resume_pdf"] = b"%PDF-1.4 test"
        app.session_state["generated_cover_letter_pdf"] = b"%PDF-1.4 test"
        app.run()
    finally:
        streamlit.download_button = original

    assert not app.exception, app.exception
    assert len(app.get("download_button")) == 2
    assert sorted(recorded) == [
        "Jaswanth_Gogineni_Cinematic_Artist_Screenshot_Specialist_Coverletter.pdf",
        "Jaswanth_Gogineni_Cinematic_Artist_Screenshot_Specialist_Resume.pdf",
    ], recorded


def main():
    check_names()
    check_app_download_buttons()
    print("ALL DOWNLOAD FILE NAME TESTS PASSED")


if __name__ == "__main__":
    main()
