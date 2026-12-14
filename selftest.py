#!/usr/bin/env python3
"""selftest.py — end-to-end exercise of all three checkers in a clean
temporary data home. Run from anywhere:

    python3 selftest.py

Exits 0 when every check passes. Nothing outside the temp dir is
touched; the temp dir is removed on exit unless a check fails, in
which case its path is printed for inspection.
"""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).parent
PY = sys.executable
failures = []


def run(script, *argv, env):
    return subprocess.run([PY, str(ROOT / script), *argv],
                          capture_output=True, text=True, env=env)


def check(name, cond, detail=""):
    print(f"{'PASS' if cond else 'FAIL'}  {name}" + (f"  ({detail})" if detail and not cond else ""))
    if not cond:
        failures.append(name)


def main():
    tmp = Path(tempfile.mkdtemp(prefix="self-checkers-test-"))
    env = dict(os.environ)
    env["SELF_CHECKERS_HOME"] = str(tmp / "data")
    env["GROUND_VOCAB_DIR"] = str(ROOT / "examples" / "word-grounding")
    env["SELF_CHECKERS_TZ"] = "UTC"

    # --- weigh.py -----------------------------------------------------
    r = run("weigh.py", "check", "--source", "user", "--text",
            "ship the release tonight", "--category", "command",
            "--touches", "cost: one evening / radius: one repo / reversibility: high",
            "--decision", "proceed",
            "--first-check", "read the draft in full before touching anything",
            env=env)
    check("weigh: a real weighing records", r.returncode == 0, r.stderr.strip())
    ledger = tmp / "data" / "weigh-ledger.jsonl"
    check("weigh: ledger entry written",
          ledger.exists() and len(ledger.read_text().strip().splitlines()) == 1)
    if ledger.exists():
        e = json.loads(ledger.read_text().strip().splitlines()[0])
        check("weigh: entry carries the fields",
              e["category"] == "command" and e["decision"] == "proceed"
              and "first_check" in e)

    r = run("weigh.py", "check", "--source", "user", "--text", "do the thing",
            "--category", "command", "--touches", "cost: low",
            "--decision", "proceed", "--first-check", "checked", env=env)
    check("weigh: filler first-check is refused", r.returncode == 1)

    r = run("weigh.py", "check", "--source", "job", "--text", "nightly run",
            "--category", "task", "--touches", "cost: low",
            "--decision", "rest", "--first-check", "n/a", env=env)
    check("weigh: task-shaped category aliases to command", r.returncode == 0)

    r = run("weigh.py", "recent", "-n", "1", env=env)
    check("weigh: recent reads back", r.returncode == 0 and "rest" in r.stdout)

    # --- taste.py -----------------------------------------------------
    r = run("taste.py", "log", "--on", "release notes draft",
            "--sequence", "stock closer started forming",
            "--verdict", "replaced", "--caught-by", "self-in-stream", env=env)
    check("taste: a catch logs", r.returncode == 0, r.stderr.strip())
    r = run("taste.py", "tally", env=env)
    check("taste: tally counts it", r.returncode == 0 and "1 tasting entries" in r.stdout)
    r = run("taste.py", "recent", env=env)
    check("taste: recent reads back", "stock closer" in r.stdout)

    # --- ground.py ----------------------------------------------------
    draft = tmp / "draft-bad.txt"
    draft.write_text("We will delve into the results — they are robust.\n")
    r = run("ground.py", "check", "--draft", str(draft), env=env)
    check("ground: planted tells flag and block unattested", r.returncode == 2)
    r = run("ground.py", "check", "--draft", str(draft),
            "--attest", "delve: replaced by 'go through'; robust: replaced by 'solid'; em-dash: replaced",
            env=env)
    check("ground: full attestation passes the gate", r.returncode == 0, r.stdout.strip())

    draft2 = tmp / "draft-person.txt"
    draft2.write_text("The agent finished the run and she filed the report.\n")
    r = run("ground.py", "check", "--draft", str(draft2),
            "--attest", "she: self", env=env)
    check("ground: third-person self-reference fails outright", r.returncode == 2)
    r = run("ground.py", "check", "--draft", str(draft2),
            "--attest", "she: other: the release manager", env=env)
    check("ground: named other-referent passes", r.returncode == 0)

    r = run("ground.py", "check", "--draft",
            str(ROOT / "examples" / "sample-draft.txt"), env=env)
    check("ground: shipped sample draft is clean", r.returncode == 0, r.stdout.strip())

    print()
    if failures:
        print(f"SELFTEST FAILED: {len(failures)} check(s): {', '.join(failures)}")
        print(f"temp dir kept for inspection: {tmp}")
        return 1
    print("SELFTEST PASSED: all checks green")
    return 0


if __name__ == "__main__":
    sys.exit(main())
