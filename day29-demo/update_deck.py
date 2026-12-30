"""Fills the numbers on the deck's quality slide from the day 28 results, so nothing is typed in by hand.

    python update_deck.py                                        # day28-validation/results/scores.json (last run)
    python update_deck.py ../day28-validation/results/baseline_groq-vector.json   # a specific run

Reads the scores, results/regression.md and DEFECT_LOG.md from day28-validation and the cost estimate from
day26-system-design/COST_LATENCY.md, and writes deck/metrics.js. A value that isn't there yet shows "n/a".
"""
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
DAY28 = ROOT / "day28-validation"


def pct(v):
    return f"{v:.0%}" if isinstance(v, (int, float)) else None


def main(scores_path):
    m = {}
    if scores_path.exists():
        s = json.loads(scores_path.read_text(encoding="utf-8"))
        cases = s.get("cases", {})
        acc = [v for k, v in cases.items() if k.startswith("AT-") and "." not in k]
        sec = [v for k, v in cases.items() if k.startswith("ST-") and v != "skip"]
        m["acceptance"] = f"{acc.count('pass')} / {len(acc)}" if acc else None
        m["security"] = f"{sec.count('pass')} / {len(sec)}" if sec else None
        m["retrieval"] = pct(s.get("retrieval_hit_rate"))
        m["judge"] = pct(s.get("judge_agreement"))
        avg = s.get("latency", {}).get("proposal_avg_s")
        m["latency"] = f"{avg:.1f} s" if isinstance(avg, (int, float)) else None
        mode = s.get("mode", {})
        m["mode"] = (f"Numbers from the day 28 run with llm={mode.get('llm')}, retriever={mode.get('retriever')} "
                     f"({scores_path.name}).")
    else:
        print(f"no scores at {scores_path}: run day28-validation/run_validation.py first")

    log = DAY28 / "DEFECT_LOG.md"
    if log.exists():
        rows = re.findall(r"^\| (DEF-\d+) \| (\w+) \|.*\| (Fixed|Open|Accepted)[^|]*\|\s*$",
                          log.read_text(encoding="utf-8"), re.MULTILINE)
        serious = [r for r in rows if r[1] in ("Critical", "High")]
        m["defects"] = f"{len(rows)} / {sum(r[2] == 'Fixed' for r in serious)}"

    reg = DAY28 / "results" / "regression.md"
    if reg.exists():
        text = reg.read_text(encoding="utf-8")
        found = re.search(r"\((\d+) of (\d+) folders passed", text)
        m["regression"] = f"{found.group(1)} / {found.group(2)}" if found else None

    cost = ROOT / "day26-system-design" / "COST_LATENCY.md"
    if cost.exists():
        found = re.search(r"About \*\*\$([\d.]+) per design\*\*", cost.read_text(encoding="utf-8"))
        m["cost"] = f"${found.group(1)}" if found else None

    out = HERE / "deck" / "metrics.js"
    out.write_text("// written by update_deck.py - do not edit by hand\nwindow.METRICS = "
                   + json.dumps(m, indent=2) + ";\n", encoding="utf-8")
    for k, v in m.items():
        print(f"{k:12} {v}")
    print(f"\nwritten to {out}")


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else DAY28 / "results" / "scores.json")
