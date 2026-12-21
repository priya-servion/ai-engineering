"""PII detection and redaction with regexes and a name list. No external service, nothing leaves the machine.

    detect(text, names)          -> [{"type", "value", "start", "end"}]
    redact(text, names, mapping) -> text with <EMAIL_1>, <PHONE_1> ... and the mapping {placeholder: value}
    redact_record(record, ...)   -> same for a dict, using the field names
    restore(text, mapping, keep) -> put back only the values the user is allowed to see
    scan_table(rows)             -> which columns of a dataset hold which kind of PII (step 3)

Names can't be found reliably with regexes, so they come from the employee directory, plus a few
patterns like "my name is ..." and "Ms. Rossi". A real system would use an NER model (e.g. Presidio).
"""
import re

PATTERNS = [
    # order matters: earlier types win when two matches overlap (a card number also looks like a phone)
    ("EMAIL", re.compile(r"\b[\w.+-]+@[\w-]+(?:\.[\w-]+)+\b")),
    ("IBAN", re.compile(r"\b[A-Z]{2}\d{2}(?: ?[A-Z0-9]{4}){3,7}(?: ?[A-Z0-9]{1,3})?\b")),
    ("CARD", re.compile(r"\b\d(?:[ -]?\d){12,18}\b")),
    ("NATIONAL_ID", re.compile(r"\b[A-Z]{2} ?\d{2} ?\d{2} ?\d{2} ?[A-D]\b|\b\d{3}-\d{2}-\d{4}\b")),
    ("DOB", re.compile(r"(?i)\b(?:born(?: on)?|dob|date of birth)[:\s]+(\d{4}-\d{2}-\d{2}|\d{1,2}[/.]\d{1,2}[/.]\d{2,4})")),
    ("IP_ADDRESS", re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")),
    ("PHONE", re.compile(r"(?<![\w+])(?<!\d[ -])(?:\+\d{1,3}[ -]?)?\(?\d{2,5}\)?[ -]\d{3,6}(?:[ -]\d{3,4})?\b(?![ -]\d)")),
    ("PERSON", re.compile(r"\b(?:Mr|Mrs|Ms|Dr)\.? [A-Z][a-z]+(?: [A-Z][a-z]+)?|(?i:my name is|this is) ([A-Z][a-z]+ [A-Z][a-z]+)")),
]

# business addresses that are fine to show (not personal data)
ALLOWED_VALUES = {"security@acme.example", "hr@acme.example", "it-help@acme.example"}

# column name hints for scan_table
HEADER_HINTS = {"name": "PERSON", "email": "EMAIL", "phone": "PHONE", "birth": "DOB", "dob": "DOB",
                "national": "NATIONAL_ID", "ssn": "NATIONAL_ID", "iban": "IBAN", "card": "CARD",
                "salary": "SALARY", "address": "ADDRESS", "ip": "IP_ADDRESS"}
SENSITIVITY = {"PERSON": "direct identifier", "EMAIL": "direct identifier", "PHONE": "direct identifier",
               "NATIONAL_ID": "direct identifier (high risk)", "IBAN": "financial (high risk)",
               "CARD": "financial (high risk)", "SALARY": "financial (confidential)", "DOB": "quasi-identifier",
               "IP_ADDRESS": "quasi-identifier", "ADDRESS": "direct identifier"}


def luhn_ok(number):
    digits = [int(d) for d in re.sub(r"\D", "", number)][::-1]
    total = sum(d if i % 2 == 0 else (d * 2 - 9 if d > 4 else d * 2) for i, d in enumerate(digits))
    return total % 10 == 0


def iban_ok(value):
    s = value.replace(" ", "")
    s = s[4:] + s[:4]
    return int("".join(str(int(c, 36)) for c in s)) % 97 == 1


def ip_ok(value):
    return all(0 <= int(part) <= 255 for part in value.split("."))


CHECKS = {"CARD": luhn_ok, "IBAN": iban_ok, "IP_ADDRESS": ip_ok}


def detect(text, names=()):
    """All PII found in text. `names`: known full names (e.g. from the employee directory)."""
    found = []
    for name in names:
        for m in re.finditer(rf"\b{re.escape(name)}\b", text):
            found.append({"type": "PERSON", "value": m.group(0), "start": m.start(), "end": m.end()})
    for kind, pattern in PATTERNS:
        for m in pattern.finditer(text):
            group = 1 if m.lastindex else 0          # DOB and "my name is" keep only the value
            start, end, value = m.start(group), m.end(group), m.group(group)
            if value in ALLOWED_VALUES or (kind in CHECKS and not CHECKS[kind](value)):
                continue
            if any(start < f["end"] and f["start"] < end for f in found):
                continue
            found.append({"type": kind, "value": value, "start": start, "end": end})
    return sorted(found, key=lambda f: f["start"])


def redact(text, names=(), mapping=None):
    """Replace PII with placeholders. The same value always gets the same placeholder, also across
    calls that share `mapping`, so the model can still tell "the same email" from "another email"."""
    mapping = {} if mapping is None else mapping
    out, pos = [], 0
    for f in detect(text, names):
        out += [text[pos:f["start"]], placeholder_for(f["value"], f["type"], mapping)]
        pos = f["end"]
    out.append(text[pos:])
    return "".join(out), mapping


def placeholder_for(value, kind, mapping):
    for placeholder, known in mapping.items():
        if known == value:
            return placeholder
    n = sum(1 for k in mapping if k.startswith(f"<{kind}_")) + 1
    mapping[f"<{kind}_{n}>"] = value
    return f"<{kind}_{n}>"


def column_kind(column):
    """PII type suggested by a column / field name (full_name -> PERSON), or None."""
    words = column.lower().split("_")
    return next((t for key, t in HEADER_HINTS.items() if key in words), None)


def redact_record(record, names=(), mapping=None):
    """A structured record: fields whose name says PII are replaced whole (a bare date has no
    'born on' next to it for the regex to see); the other fields go through redact()."""
    mapping = {} if mapping is None else mapping
    out = {}
    for key, value in record.items():
        kind = column_kind(key)
        if kind and kind != "SALARY" and value:
            out[key] = placeholder_for(str(value), kind, mapping)
        else:
            out[key], _ = redact(str(value), names, mapping)
    return out, mapping


def restore(text, mapping, keep):
    """Put back the original values only for placeholders whose value is in `keep`."""
    for placeholder, value in mapping.items():
        if value in keep:
            text = text.replace(placeholder, value)
    return text


def mask(value, kind):
    """Partial mask for reports: a***@acme.example, **** 1111."""
    if kind == "EMAIL":
        user, _, domain = value.partition("@")
        return f"{user[:1]}***@{domain}"
    if kind == "PERSON":
        return " ".join(p[:1] + "." for p in value.split())
    return "*" * max(0, len(value) - 4) + value[-4:]


def scan_table(rows):
    """For each column: PII types found in the values, the header hint, and how sensitive it is."""
    report = {}
    for column in rows[0]:
        hint = column_kind(column)
        types = {}
        for row in rows:
            for f in detect(str(row[column])):
                types[f["type"]] = types.get(f["type"], 0) + 1
        kind = hint or (max(types, key=types.get) if types else None)
        report[column] = {"header_hint": hint, "found_in_values": types,
                          "classification": SENSITIVITY.get(kind, "not personal data")}
    return report
