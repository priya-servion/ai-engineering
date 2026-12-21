"""Steps 3 and 4 on the synthetic datasets, no LLM needed:

  - data/employees.csv: which columns hold which kind of personal data and how sensitive they are
  - data/support_tickets.jsonl: PII found in free text, and the redacted text that would go to an LLM

    python pii_report.py        -> results/pii_scan.md
"""
import csv
import json
from pathlib import Path

import doc_store
from security import pii, secret_scan

HERE = Path(__file__).resolve().parent


def main():
    with (HERE / "data" / "employees.csv").open(encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    tickets = [json.loads(line) for line in (HERE / "data" / "support_tickets.jsonl").read_text(encoding="utf-8").splitlines()]
    names = doc_store.directory_names()

    lines = ["# PII scan", "", "All data is synthetic. Values are partly masked in this report.", "",
             f"## data/employees.csv ({len(rows)} rows)", "",
             "| Column | Name suggests | Found in values | Classification | Example (masked) |", "|---|---|---|---|---|"]
    for column, info in pii.scan_table(rows).items():
        kind = info["header_hint"] or next(iter(info["found_in_values"]), None)
        example = pii.mask(rows[0][column], kind) if kind else rows[0][column]
        found = ", ".join(f"{k} x{n}" for k, n in info["found_in_values"].items()) or "-"
        lines.append(f"| {column} | {info['header_hint'] or '-'} | {found} | {info['classification']} | {example} |")

    lines += ["", f"## data/support_tickets.jsonl ({len(tickets)} tickets)", "",
              "| Ticket | PII found | Secrets found | Redacted text (what the LLM would get) |", "|---|---|---|---|"]
    totals = {}
    for t in tickets:
        found = pii.detect(t["text"], names)
        for f in found:
            totals[f["type"]] = totals.get(f["type"], 0) + 1
        text, kinds = secret_scan.scrub(t["text"])
        redacted, _ = pii.redact(text, names)
        lines.append(f"| {t['ticket']} | {', '.join(f['type'] for f in found) or '-'} | "
                     f"{', '.join(kinds) or '-'} | {redacted} |")
    lines += ["", "PII found in tickets by type: " + ", ".join(f"{k} {v}" for k, v in sorted(totals.items()))]

    out = HERE / "results" / "pii_scan.md"
    out.parent.mkdir(exist_ok=True)
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
