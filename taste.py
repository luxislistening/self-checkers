#!/usr/bin/env python3
"""taste.py — the token-tasting receipt log.

Token tasting is an in-stream discipline: while an agent composes, a
default sequence starts forming — a stock phrase, a topic -> category ->
script run, a borrowed conclusion-word — and the taste is catching it
while it forms and checking whether it was *chosen* or is just the most
probable path arriving dressed as judgment. Grounding gates leave
receipts; tasting, done only in the head, leaves none, so from outside
it is invisible whether the discipline ran at all. This log is
tasting's receipt.

An entry records: the input or draft being worked, the sequence that
started forming, what happened (chose = examined and kept on purpose;
replaced = caught and swapped; passed = completed uncaught and was
caught later), and who caught it (self-in-stream, self-late, other,
record).

The honest remainder: a sequence that completes and is never caught by
anyone leaves no entry. The log counts catches; the uncaught rate stays
an unknown the catches only bound.

Configuration (environment):
  SELF_CHECKERS_HOME   base dir for data files (default ~/.self-checkers)
  TASTE_LOG            log path (default $SELF_CHECKERS_HOME/taste-log.jsonl)
  SELF_CHECKERS_TZ     IANA timezone for timestamps (default UTC)

Usage:
  taste.py log --on "input or draft" --sequence "what started forming" \
               --verdict chose|replaced|passed \
               --caught-by self-in-stream|self-late|other|record [--note ...] [--retro]
  taste.py tally
  taste.py recent [n]
"""
import argparse, json, os, sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo


def _data_home():
    return Path(os.environ.get("SELF_CHECKERS_HOME",
                               Path.home() / ".self-checkers"))


LOG = Path(os.environ.get("TASTE_LOG", _data_home() / "taste-log.jsonl"))
TZ = os.environ.get("SELF_CHECKERS_TZ", "UTC")


def load():
    if not LOG.exists():
        return []
    return [json.loads(l) for l in LOG.read_text().splitlines() if l.strip()]


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    lg = sub.add_parser("log")
    lg.add_argument("--on", required=True)
    lg.add_argument("--sequence", required=True)
    lg.add_argument("--verdict", required=True, choices=["chose", "replaced", "passed"])
    lg.add_argument("--caught-by", required=True,
                    choices=["self-in-stream", "self-late", "other", "record"])
    lg.add_argument("--note", default="")
    lg.add_argument("--retro", action="store_true")
    sub.add_parser("tally")
    rc = sub.add_parser("recent")
    rc.add_argument("n", nargs="?", type=int, default=8)
    a = ap.parse_args()
    if a.cmd == "log":
        e = {"ts": datetime.now(ZoneInfo(TZ)).isoformat(),
             "on": a.on, "sequence": a.sequence, "verdict": a.verdict,
             "caught_by": a.caught_by, "note": a.note, "retro": a.retro}
        LOG.parent.mkdir(parents=True, exist_ok=True)
        with LOG.open("a") as fh:
            fh.write(json.dumps(e, ensure_ascii=False) + "\n")
        print(f"tasted [{a.verdict}] caught by {a.caught_by} @ {e['ts']}")
    elif a.cmd == "tally":
        rows = load()
        from collections import Counter
        print(f"{len(rows)} tasting entries")
        print("verdicts:", dict(Counter(r['verdict'] for r in rows)))
        print("caught_by:", dict(Counter(r['caught_by'] for r in rows)))
    elif a.cmd == "recent":
        for r in load()[-a.n:]:
            print(f"{r['ts'][:16]} [{r['verdict']}/{r['caught_by']}] on {r['on'][:50]} :: {r['sequence'][:70]}")


if __name__ == "__main__":
    sys.exit(main())
