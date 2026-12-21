import logging

from security import secret_scan

# fake keys are built at runtime so the repo has no key-shaped strings for secret scanners to flag
FAKE_GROQ = "gsk_" + "Ab3" * 10
FAKE_GITHUB = "ghp_" + "x9" * 18


def test_known_formats_are_found():
    for text, kind in [(f"key {FAKE_GROQ}", "groq_key"), (f"token {FAKE_GITHUB}", "github_token"),
                       ("Authorization: Bearer " + "abc123XYZ" * 3, "bearer_token"),
                       ("postgres://app:" + "hunter2x" + "@db:5432/hr", "url_credentials"),
                       ("db_password = Pr0d-Acme-2025!", "assignment")]:
        assert [f["kind"] for f in secret_scan.find(text)] == [kind], text


def test_scrub_keeps_the_rest_of_the_text():
    text, kinds = secret_scan.scrub("api_key = acme-internal-7f3k2p9q4z and the job runs at 02:00")
    assert "acme-internal" not in text and "runs at 02:00" in text and kinds == ["assignment"]


def test_env_values_are_found_even_in_unknown_formats(monkeypatch):
    monkeypatch.setenv("PAYROLL_API_TOKEN", "zz-custom-format-1234")
    text, kinds = secret_scan.scrub("the token is zz-custom-format-1234")
    assert "zz-custom" not in text and kinds == ["env_value"]


def test_normal_text_is_not_flagged():
    assert secret_scan.find("Passwords must be at least 14 characters. Reset it in the self-service portal.") == []


def test_logging_filter_scrubs(caplog):
    log = logging.getLogger("day21-test")
    log.addFilter(secret_scan.ScrubFilter())
    with caplog.at_level(logging.INFO, logger="day21-test"):
        log.info("calling groq with %s", FAKE_GROQ)
    assert FAKE_GROQ not in caplog.text and "[REDACTED:groq_key]" in caplog.text
