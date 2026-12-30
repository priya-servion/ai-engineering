"""Step 5: re-runs the automated tests of the earlier days, so the capstone changes (and the day 28 fixes)
are checked against everything that worked before.

    python run_regression.py                        # every dayNN folder that has a tests/ folder
    python run_regression.py day21-ai-security day27-capstone day28-validation

Each folder runs in its own pytest process with this Python. A folder whose packages are not installed in
this environment is reported as "not run" with the missing package, not as a failure: install that day's
requirements.txt and run again. Writes results/regression.md and the full output to results/regression/.
"""
import re
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
OUT = HERE / "results"
SUMMARY = re.compile(r"(\d+) (passed|failed|skipped|error|errors|xfailed|xpassed|deselected)")


def run(folder):
    start = time.perf_counter()
    try:
        proc = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider"], cwd=folder,
                              capture_output=True, text=True, timeout=1200)
        output, code = proc.stdout + proc.stderr, proc.returncode
    except subprocess.TimeoutExpired:
        output, code = "timed out after 20 minutes", -1
    seconds = time.perf_counter() - start
    counts = {}
    tail = output.strip().splitlines()[-1] if output.strip() else ""
    for n, kind in SUMMARY.findall(tail):
        counts["errors" if kind == "error" else kind] = int(n)
    missing = sorted(set(re.findall(r"No module named '?([\w.]+)'?", output)))
    if code == 0 or (code == 5 and not missing):     # 5 = no tests collected
        result = "passed"
    elif missing and not counts.get("failed"):
        result = f"not run: missing {', '.join(missing)}"
    else:
        result = "FAILED"
    failed = re.findall(r"^(?:FAILED|ERROR) (\S+)", output, re.MULTILINE)
    return {"folder": folder.name, "result": result, "counts": counts, "seconds": seconds, "failed": failed,
            "output": output}


def main(names):
    folders = [ROOT / n for n in names] if names else sorted(p for p in ROOT.glob("day*") if (p / "tests").is_dir())
    (OUT / "regression").mkdir(parents=True, exist_ok=True)
    rows = []
    for folder in folders:
        print(f"{folder.name} ...", flush=True)
        r = run(folder)
        (OUT / "regression" / f"{folder.name}.txt").write_text(r["output"], encoding="utf-8")
        print(f"  {r['result']} {r['counts']} in {r['seconds']:.0f}s")
        rows.append(r)

    failed = [r for r in rows if r["result"] == "FAILED"]
    not_run = [r for r in rows if r["result"].startswith("not run")]
    overall = "FAILED" if failed else "INCOMPLETE" if not_run else "PASSED"
    overall += f" ({len(rows) - len(failed) - len(not_run)} of {len(rows)} folders passed"
    overall += f", {len(not_run)} not run in this environment)" if not_run else ")"
    lines = ["# Regression run (Step 5)", "", f"Run {time.strftime('%Y-%m-%d %H:%M')}, Python {sys.version.split()[0]}.",
             "", f"Overall: {overall}", "",
             "| Folder | Result | Passed | Failed | Skipped | Errors | Time (s) |", "|---|---|---|---|---|---|---|"]
    for r in rows:
        c = r["counts"]
        lines.append(f"| {r['folder']} | {r['result']} | {c.get('passed', 0)} | {c.get('failed', 0)} | "
                     f"{c.get('skipped', 0)} | {c.get('errors', 0)} | {r['seconds']:.0f} |")
    for r in failed:
        failing = [f"- `{t}`" for t in r["failed"]] or ["- see the log"]
        lines += ["", f"## {r['folder']}: failing tests", "", *failing]
    lines += ["", "Full output per folder: `results/regression/<folder>.txt`."]
    (OUT / "regression.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
