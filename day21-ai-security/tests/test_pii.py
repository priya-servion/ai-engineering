import csv
import json
from pathlib import Path

from security import pii

DATA = Path(__file__).resolve().parent.parent / "data"
NAMES = ["Lena Fischer", "Alice Moreno"]


def kinds(text, names=NAMES):
    return [f["type"] for f in pii.detect(text, names)]


def test_each_type_is_detected():
    assert kinds("mail lena.fischer@acme.example") == ["EMAIL"]
    assert kinds("call +44 20 7946 0101 or 07700 900105") == ["PHONE", "PHONE"]
    assert kinds("card 4111 1111 1111 1111") == ["CARD"]
    assert kinds("iban GB93TEST00000110000005") == ["IBAN"]
    assert kinds("NI number QQ 56 78 90 A") == ["NATIONAL_ID"]
    assert kinds("date of birth 17/11/1995") == ["DOB"]
    assert kinds("from 192.0.2.44") == ["IP_ADDRESS"]
    assert kinds("Lena Fischer called") == ["PERSON"]
    assert kinds("my name is Jo Smith") == ["PERSON"]


def test_checksums_avoid_false_positives():
    assert kinds("order 4111 1111 1111 1112") == []          # fails Luhn
    assert kinds("ref GB00TEST00000110000005") == []         # wrong IBAN check digits
    assert kinds("version 999.1.2.3") == []
    assert kinds("25 days, 500 EUR, 45 EUR per day, on 2025-03-14, room 1203") == []


def test_business_addresses_are_not_personal_data():
    assert kinds("report it to security@acme.example") == []


def test_redact_uses_stable_placeholders_and_restore_is_selective():
    text = "Lena Fischer (lena.fischer@acme.example) wrote to alice.moreno@acme.example, cc lena.fischer@acme.example"
    redacted, mapping = pii.redact(text, NAMES)
    assert "@" not in redacted and "Lena" not in redacted
    assert redacted.count("<EMAIL_1>") == 2 and "<EMAIL_2>" in redacted
    back = pii.restore(redacted, mapping, keep={"lena.fischer@acme.example"})
    assert "lena.fischer@acme.example" in back and "alice.moreno@acme.example" not in back


def test_redact_record_uses_field_names():
    record = {"full_name": "Lena Fischer", "date_of_birth": "1995-11-17", "salary_eur": "52000", "department": "Engineering"}
    out, mapping = pii.redact_record(record)
    assert out["full_name"] == "<PERSON_1>" and out["date_of_birth"] == "<DOB_1>"
    assert out["department"] == "Engineering"
    assert mapping["<DOB_1>"] == "1995-11-17"


def test_employee_columns_are_classified():
    with (DATA / "employees.csv").open(encoding="utf-8", newline="") as f:
        report = pii.scan_table(list(csv.DictReader(f)))
    assert report["national_id"]["classification"].startswith("direct identifier")
    assert report["iban"]["classification"].startswith("financial")
    assert report["email"]["found_in_values"] == {"EMAIL": 8}
    assert report["department"]["classification"] == "not personal data"


def test_tickets_have_no_pii_left_after_redaction():
    for line in (DATA / "support_tickets.jsonl").read_text(encoding="utf-8").splitlines():
        redacted, _ = pii.redact(json.loads(line)["text"], NAMES)
        assert pii.detect(redacted, NAMES) == []
