"""
Feedback module: validation, local save, email building and sending.
Uses a fake SMTP class, so no real email is sent.
"""
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from feedback.service import (
    build_email,
    email_settings,
    make_entry,
    submit_feedback,
    validate_feedback,
)

CONFIG = {
    "gmail_address": "owner@example.com",
    "gmail_app_password": "abcd efgh ijkl mnop",
}


class FakeSMTP:
    sent = []
    fail_login = False

    def __init__(self, host, port, timeout=None):
        self.host, self.port = host, port

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def login(self, user, password):
        if FakeSMTP.fail_login:
            raise RuntimeError("bad credentials")
        self.user, self.password = user, password

    def send_message(self, msg):
        FakeSMTP.sent.append((self.host, self.port, self.user, self.password, msg))


def run():
    print("=" * 60)
    print("FEEDBACK TEST")
    print("=" * 60)
    failures = []

    def expect(label, condition):
        print(f" - {label}: {'ok' if condition else 'FAIL'}")
        if not condition:
            failures.append(label)

    # Validation
    expect("valid message accepted",
           validate_feedback("Feedback", "", "", "The match score is great.") == [])
    expect("short message rejected",
           any("at least" in e for e in validate_feedback("Feedback", "", "", "hi")))
    expect("bad email rejected",
           any("valid email" in e for e in validate_feedback("Feedback", "", "not-an-email", "Long enough message")))
    expect("unknown type rejected",
           any("type" in e for e in validate_feedback("Spam", "", "", "Long enough message")))
    expect("header-injection email rejected",
           any("valid email" in e for e in
               validate_feedback("Feedback", "", "a@b.com\nBcc: x@y.com", "Long enough message")))

    # Email content
    entry = make_entry("Change request", "Sam\nLee", "sam@example.com",
                       "Please add a dark mode.\nThanks!")
    msg = build_email(entry, "owner@example.com", "owner@example.com")
    expect("name flattened to one line", entry["name"] == "Sam Lee")
    expect("subject has type and preview",
           msg["Subject"] == "[JobMatch AI] Change request: Please add a dark mode. Thanks!")
    expect("reply-to is the visitor", msg["Reply-To"] == "sam@example.com")
    expect("body contains message", "Please add a dark mode." in msg.get_content())

    # Settings
    expect("no config -> email off", email_settings(None) is None)
    expect("missing password -> email off", email_settings({"gmail_address": "a@b.com"}) is None)
    expect("app password spaces removed",
           email_settings(CONFIG)["password"] == "abcdefghijklmnop")
    expect("send_to defaults to sender",
           email_settings(CONFIG)["recipient"] == "owner@example.com")

    with tempfile.TemporaryDirectory() as folder:
        log = Path(folder) / "feedback" / "feedback.jsonl"

        # Full submit, email works
        FakeSMTP.sent.clear(); FakeSMTP.fail_login = False
        result = submit_feedback("Bug report", "", "", "The PDF button does nothing.",
                                 CONFIG, log_path=log, smtp_factory=FakeSMTP)
        expect("submit ok + saved + emailed",
               result["ok"] and result["saved"] and result["emailed"])
        expect("sent via Gmail SSL",
               FakeSMTP.sent and FakeSMTP.sent[0][:2] == ("smtp.gmail.com", 465))
        saved = [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()]
        expect("saved to local log", len(saved) == 1 and saved[0]["kind"] == "Bug report")

        # Email fails -> still saved, still ok for the visitor
        FakeSMTP.fail_login = True
        result = submit_feedback("Feedback", "", "", "Second message here.",
                                 CONFIG, log_path=log, smtp_factory=FakeSMTP)
        expect("email failure keeps local copy",
               result["ok"] and result["saved"] and not result["emailed"]
               and "bad credentials" in result["email_error"])

        # No email config -> saved only
        result = submit_feedback("Feedback", "", "", "Third message here.",
                                 None, log_path=log, smtp_factory=FakeSMTP)
        expect("no config saves locally",
               result["ok"] and result["saved"] and not result["emailed"])

        # Invalid -> nothing saved or sent
        before = len(log.read_text(encoding="utf-8").splitlines())
        FakeSMTP.sent.clear(); FakeSMTP.fail_login = False
        result = submit_feedback("Feedback", "", "", "short", CONFIG,
                                 log_path=log, smtp_factory=FakeSMTP)
        after = len(log.read_text(encoding="utf-8").splitlines())
        expect("invalid input not saved or sent",
               not result["ok"] and before == after and not FakeSMTP.sent)

    if failures:
        print("FAILURES:")
        for failure in failures:
            print(" -", failure)
        sys.exit(1)
    print("ALL FEEDBACK TESTS PASSED")


if __name__ == "__main__":
    run()
