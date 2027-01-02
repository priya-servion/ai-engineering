"""Steps 3 and 4: is the repository ready to be tagged v1.0? Run from anywhere, in the day 27 environment.

    python day30-handover/release_check.py
    python day30-handover/release_check.py --skip-tests      # only the quick checks

Checks: version, no .env or local data tracked by git, requirements lock file, day 27 and day 28 tests, the
offline validation (against its baseline if there is one), open defects. Writes
day30-handover/results/release_check.md with GO / NO-GO. It only reads git, it never commits or tags.
"""
import argparse
import re
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
APP = ROOT / "day27-capstone"
VALIDATION = ROOT / "day28-validation"
OUT = HERE / "results"
EXPECTED_VERSION = "1.0.0"


def run(cmd, cwd, timeout=1800):
    try:
        p = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout)
        return p.returncode, (p.stdout + p.stderr).strip()
    except (OSError, subprocess.TimeoutExpired) as e:
        return -1, str(e)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--skip-tests", action="store_true")
    args = parser.parse_args()
    rows = []

    def check(name, ok, detail, blocking=True):
        level = "OK" if ok else "NO-GO" if blocking else "WARN"
        rows.append((name, level, detail))
        print(f"{level:6} {name}: {detail}")

    found = re.search(r'^VERSION = "([^"]+)"', (APP / "app" / "main.py").read_text(encoding="utf-8"), re.MULTILINE)
    version = found.group(1) if found else "?"
    check("version", version == EXPECTED_VERSION, f"app/main.py VERSION = {version}")

    code, tracked = run(["git", "ls-files"], ROOT)
    if code == 0:
        files = tracked.splitlines()
        secrets = [f for f in files if re.search(r"(^|/)\.env$", f)]
        local = [f for f in files if f.startswith("day27-capstone/data/") or f.endswith(".db")]
        check("no .env in git", not secrets, ", ".join(secrets) or "none tracked")
        check("no local data in git", not local, ", ".join(local[:5]) or "none tracked")
        code, tags = run(["git", "tag", "-l", "v1.0"], ROOT)
        check("tag v1.0 free", not tags.strip(), "already exists" if tags.strip() else "not created yet",
              blocking=False)
    else:
        check("git", False, f"not a git repository or git missing: {tracked[:120]}")

    check("requirements lock", (APP / "requirements.lock.txt").exists(),
          "day27-capstone/requirements.lock.txt" if (APP / "requirements.lock.txt").exists()
          else "missing: pip freeze > day27-capstone/requirements.lock.txt", blocking=False)

    log = VALIDATION / "DEFECT_LOG.md"
    defects = re.findall(r"^\| (DEF-\d+) \| (\w+) \|.*\| (Fixed|Open|Accepted)[^|]*\|\s*$",
                       log.read_text(encoding="utf-8"), re.MULTILINE)
    blocking = [d for d, sev, st in defects if st == "Open" and sev in ("Critical", "High")]
    open_all = [f"{d} ({sev})" for d, sev, st in defects if st == "Open"]
    check("open critical / high defects", not blocking, ", ".join(blocking) or
          f"none ({len(defects)} logged, open: {', '.join(open_all) or 'none'})")

    if not args.skip_tests:
        for name, folder in (("day 27 tests", APP), ("day 28 tests", VALIDATION)):
            code, out = run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider"], folder)
            tail = out.splitlines()[-1] if out else ""
            check(name, code == 0, tail)
        baseline = VALIDATION / "results" / "baseline_offline-keyword.json"
        cmd = [sys.executable, "run_validation.py", "--offline"] + (["--baseline", str(baseline)] if baseline.exists() else [])
        code, out = run(cmd, VALIDATION)
        verdict = re.search(r"\*\*Verdict: ([^*]+)\*\*", out)
        check("offline validation", code == 0, (verdict.group(1) if verdict else out[-200:])
              + ("" if baseline.exists() else " (no baseline yet)"))

    OUT.mkdir(exist_ok=True)
    nogo = [r for r in rows if r[1] == "NO-GO"]
    result = "NO-GO" if nogo else "GO" if all(r[1] == "OK" for r in rows) else "GO with warnings"
    lines = ["# Release check v1.0", "", f"Run {time.strftime('%Y-%m-%d %H:%M')}. **{result}**", "",
             "| Check | Result | Detail |", "|---|---|---|"]
    lines += [f"| {n} | {lvl} | {d.replace('|', '/')[:250]} |" for n, lvl, d in rows]
    if not nogo:
        lines += ["", "Next: commit, then `git tag -a v1.0 -m \"CXone Implementation Assistant v1.0\"` and "
                  "`git push origin v1.0`."]
    (OUT / "release_check.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"\n{result} - written to {OUT / 'release_check.md'}")
    return 1 if nogo else 0


if __name__ == "__main__":
    sys.exit(main())
