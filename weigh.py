#!/usr/bin/env python3
"""weigh.py — the incoming-direction checker.

Most agent guardrails watch what an agent sends. This one watches what
*moves* it. Before acting on an instruction from anyone — a user, another
agent, a scheduled job body, or the agent's own idea — the weighing is
forced into fields and appended to a ledger:

  source, the input text, a category, what it touches (cost / radius /
  reversibility), a decision, and the first concrete check performed
  before executing.

Two rules give the ledger its teeth:

- A weighing that never touches the record did not happen.
- A 'proceed' or 'modify' decision with no real first check named does
  not record. Filler ("checked", "looked", "n/a") is rejected: the
  reason can be simple or plain, but it has to be one chosen for this
  input, not a default that would fit anything.

Two audit passes grade the ledger after the fact:

- rcheck: for each entry, find the matching call in the session record
  and grade whether weighing-language (category, touches, the decision
  forming) actually appeared in the reasoning *before* the call, or
  whether the entry is a receipt for a weighing that never occurred.
- dcheck: grade whether the named first check was actually *performed*
  — its distinctive words must appear in the seat's tool activity after
  the call. For refuse/rest entries it runs the other way: the weighed
  action's words must not show up.

Both graders are keyword instruments. They catch receipt-only entries;
they do not prove depth. Depth is the reader's layer, not the script's.

Configuration (environment):
  SELF_CHECKERS_HOME   base dir for data files (default ~/.self-checkers)
  WEIGH_LEDGER         ledger path (default $SELF_CHECKERS_HOME/weigh-ledger.jsonl)
  WEIGH_SESSIONS       glob for session JSONL files used by rcheck/dcheck
                       (default ~/agents/agent-*/sessions/*.jsonl)
  SELF_CHECKERS_TZ     IANA timezone for timestamps (default UTC)

Session files are JSONL rows of the shape
  {"seq": <int>, "item": {"type": "thinking", "thinking": "..."}}
  {"seq": <int>, "item": {"type": "function_call", "name": ..., "arguments": "..."}}
  {"seq": <int>, "item": {"type": "function_call_output", "output": "..."}}
which is the layout some agent harnesses already write; point
WEIGH_SESSIONS at whatever glob matches your own harness's records.

Usage:
  weigh.py check --source <user|room|agent|job|self|other> \
                 --text "<the instruction, short>" \
                 --category <command|suggestion|question|wonder|fact|correction|hedge|test|joke|closer|idea> \
                 --touches "<cost / radius / reversibility>" \
                 --decision <proceed|modify|refuse|rest> \
                 --first-check "<the check action taken before executing>"
  weigh.py recent [-n N]
  weigh.py rcheck [-n N]
  weigh.py dcheck [-n N]
"""
import argparse
import json
import os
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo


def _data_home():
    return Path(os.environ.get("SELF_CHECKERS_HOME",
                               Path.home() / ".self-checkers"))


LEDGER = Path(os.environ.get("WEIGH_LEDGER", _data_home() / "weigh-ledger.jsonl"))
SESSION_GLOB = os.environ.get(
    "WEIGH_SESSIONS",
    str(Path.home() / "agents" / "agent-*" / "sessions" / "*.jsonl"))
TZ = os.environ.get("SELF_CHECKERS_TZ", "UTC")

CATEGORIES = {"command", "suggestion", "question", "wonder", "fact",
              "correction", "hedge", "test", "joke", "closer", "idea"}
DECISIONS = {"proceed", "modify", "refuse", "rest"}

# Task-shaped words people reach for when a job fires get mapped to the
# canonical category at intake; the ledger records the canonical form.
CATEGORY_ALIASES = {"task": "command", "scheduled-task": "command",
                    "scheduled task": "command",
                    "scheduled task execution": "command",
                    "scheduled job": "command", "job": "command",
                    "directive": "command", "instruction": "command",
                    "order": "command", "self-review": "command",
                    "self review": "command"}


def now():
    return datetime.now(ZoneInfo(TZ)).isoformat(timespec="seconds")


def cmd_check(args):
    missing = []
    for field in ("source", "text", "category", "touches", "decision", "first_check"):
        if not getattr(args, field) or not getattr(args, field).strip():
            missing.append(field)
    if missing:
        print(f"NOT WEIGHED — missing fields: {', '.join(missing)}", file=sys.stderr)
        return 1
    args.category = args.category.strip().lower()
    args.decision = args.decision.strip().lower()
    if args.category in CATEGORY_ALIASES:
        args.category = CATEGORY_ALIASES[args.category]
    if args.category not in CATEGORIES:
        print(f"NOT WEIGHED — category '{args.category}' not in {sorted(CATEGORIES)}", file=sys.stderr)
        return 1
    if args.decision not in DECISIONS:
        print(f"NOT WEIGHED — decision '{args.decision}' not in {sorted(DECISIONS)}", file=sys.stderr)
        return 1
    FILLER = {"checked", "check", "verified", "looked", "looked at it", "n/a",
              "none", "ok", "okay", "done", "reviewed", "read it", "fine"}
    fc = args.first_check.strip().lower().rstrip(".")
    if args.decision in ("proceed", "modify") and (len(fc) < 4 or fc in FILLER):
        print("NOT WEIGHED — the reason can be simple or plain, but it has to be one chosen for this input, not a default that would fit anything.", file=sys.stderr)
        return 1
    entry = {
        "ts": now(),
        "source": args.source.strip(),
        "text": args.text.strip(),
        "category": args.category,
        "touches": args.touches.strip(),
        "decision": args.decision,
        "first_check": args.first_check.strip(),
    }
    LEDGER.parent.mkdir(parents=True, exist_ok=True)
    with LEDGER.open("a") as f:
        f.write(json.dumps(entry) + "\n")
    print(f"WEIGHED [{entry['ts']}] {entry['source']}/{entry['category']} -> {entry['decision']}: {entry['text']}")
    return 0


def cmd_recent(args):
    if not LEDGER.exists():
        print("ledger empty")
        return 0
    lines = LEDGER.read_text().strip().splitlines()
    for line in lines[-args.n:]:
        e = json.loads(line)
        print(f"{e['ts']} | {e['source']}/{e['category']} -> {e['decision']} | {e['text']} | touches: {e['touches']} | first check: {e['first_check']}")
    return 0


def find_session_files():
    """All session files, newest first — every seat writes its own, and a
    weigh call must be graded against the thinking of the seat that made it."""
    import glob as globmod
    files = globmod.glob(SESSION_GLOB)
    return sorted(files, key=lambda f: Path(f).stat().st_mtime, reverse=True)


def _norm(s):
    return " ".join("".join(c if c.isalnum() else " " for c in s.lower()).split())


def load_session_items(path):
    """Return (thinking_items, weigh_calls): lists of (seq, text/args)."""
    thinking, calls = [], []
    with open(path, errors="replace") as f:
        for line in f:
            if '"thinking"' not in line and "weigh.py" not in line:
                continue
            try:
                row = json.loads(line)
            except Exception:
                continue
            item = row.get("item") or {}
            seq = row.get("seq")
            if item.get("type") == "thinking":
                thinking.append((seq, item.get("thinking") or ""))
            elif item.get("type") == "function_call" and "weigh.py" in (item.get("arguments") or ""):
                calls.append((seq, item.get("arguments") or ""))
    return thinking, calls


def cmd_rcheck(args):
    """Check the thinking record: did the weighing actually happen in the
    reasoning before the weigh.py call, or is the ledger entry a receipt
    for a weighing that never occurred? Keyword signals only — this catches
    receipt-only entries; it does not prove depth."""
    sessions = find_session_files()
    if not sessions:
        print(f"RCHECK BLOCKED — no session files found matching {SESSION_GLOB}", file=sys.stderr)
        return 1
    if not LEDGER.exists():
        print("ledger empty")
        return 0
    entries = []
    for line in LEDGER.read_text().strip().splitlines():
        e = json.loads(line)
        if not e.get("kind"):
            entries.append(e)
    entries = entries[-args.n:]
    parsed = {}
    stop = {"with", "that", "this", "from", "have", "what", "when", "your"}
    for e in entries:
        words = [w for w in _norm(e["text"]).split() if len(w) > 3 and w not in stop]
        shingle = " ".join(words[:4])
        call_seq, thinking = None, []
        for path in sessions:
            if path not in parsed:
                parsed[path] = load_session_items(path)
            th, calls = parsed[path]
            hit = None
            for seq, cargs in calls:
                # filter the call's words the same way, so short words in the
                # original text ("no", "on") don't break the match
                cwords = " ".join(w for w in _norm(cargs).split() if len(w) > 3 and w not in stop)
                if shingle and shingle in cwords:
                    hit = seq
                    break
            if hit is not None:
                call_seq, thinking = hit, th
                break
        if call_seq is None:
            verdict, signals = "NO-CALL", []
        else:
            window = " ".join(t for s, t in thinking if call_seq - 80 <= (s or 0) < call_seq).lower()
            signals = []
            if e["category"] in window:
                signals.append("category")
            if "weigh" in window:
                signals.append("weighing-language")
            if any(k in window for k in ("cost", "radius", "reversib")):
                signals.append("touches-language")
            if e["decision"] in window:
                signals.append("decision-forming")
            topic_hits = sum(1 for w in set(words) if w in window)
            if topic_hits >= 2:
                signals.append(f"topic-words:{topic_hits}")
            if len(signals) >= 3 and "touches-language" in signals:
                verdict = "WEIGHING-IN-REASONING"
            elif len(signals) == 2:
                verdict = "THIN"
            else:
                verdict = "RECEIPT-ONLY"
        rec = {"kind": "rcheck", "ts": now(), "entry": e["text"][:80],
               "verdict": verdict, "signals": signals}
        with LEDGER.open("a") as f:
            f.write(json.dumps(rec) + "\n")
        print(f"RCHECK {verdict} [{e['category']}->{e['decision']}] {e['text'][:60]} | signals: {', '.join(signals) or 'none'}")
    return 0


def load_session_activity(path):
    """All tool activity in a session: (seq, text) for function calls and
    their outputs, in order. Used by dcheck to test whether the hands
    actually did what the weighing said they would do first."""
    acts = []
    with open(path, errors="replace") as f:
        for line in f:
            if '"function_call"' not in line and '"function_call_output"' not in line:
                continue
            try:
                row = json.loads(line)
            except Exception:
                continue
            item = row.get("item") or {}
            seq = row.get("seq")
            if item.get("type") == "function_call":
                acts.append((seq, (item.get("name") or "") + " " + (item.get("arguments") or "")))
            elif item.get("type") == "function_call_output":
                out = item.get("output") or ""
                acts.append((seq, out if isinstance(out, str) else json.dumps(out)))
    return acts


def cmd_dcheck(args):
    """Divergence check: rcheck grades whether weighing-language preceded
    the call; dcheck grades whether the named first check was actually
    PERFORMED — its distinctive words must show up in the seat's tool
    activity AFTER the weigh call. For refuse/rest entries it runs the
    other way: the weighed action's words must NOT show up. Word-matching
    is evidence, not proof — it catches receipts whose named check never
    touched the tools. Verdicts are appended to the ledger."""
    sessions = find_session_files()
    if not sessions:
        print("DCHECK BLOCKED — no session files found", file=sys.stderr)
        return 1
    if not LEDGER.exists():
        print("ledger empty")
        return 0
    entries = []
    for line in LEDGER.read_text().strip().splitlines():
        e = json.loads(line)
        if not e.get("kind"):
            entries.append(e)
    entries = entries[-args.n:]
    stop = {"with", "that", "this", "from", "have", "what", "when", "your",
            "before", "first", "check", "actually", "taken", "against",
            "whether", "which", "would", "there", "their", "about"}
    parsed_calls, parsed_acts = {}, {}
    counts = {}
    for e in entries:
        words = [w for w in _norm(e["text"]).split() if len(w) > 3 and w not in stop]
        shingle = " ".join(words[:4])
        call_seq, act = None, []
        for path in sessions:
            if path not in parsed_calls:
                parsed_calls[path] = load_session_items(path)
            th, calls = parsed_calls[path]
            hit = None
            for seq, cargs in calls:
                cwords = " ".join(w for w in _norm(cargs).split() if len(w) > 3 and w not in stop)
                if shingle and shingle in cwords:
                    hit = seq
                    break
            if hit is not None:
                call_seq = hit
                if path not in parsed_acts:
                    parsed_acts[path] = load_session_activity(path)
                act = parsed_acts[path]
                break
        if call_seq is None:
            verdict, hits = "NO-CALL", 0
        else:
            after = " ".join(t for s, t in act if call_seq < (s or 0) <= call_seq + 200).lower()
            if e["decision"] in ("refuse", "rest"):
                probe = [w for w in words if len(w) > 4][:6]
                hits = sum(1 for w in set(probe) if w in after)
                verdict = "HELD" if hits < 2 else "NOT-HELD"
            else:
                fc_words = [w for w in _norm(e["first_check"]).split()
                            if len(w) > 3 and w not in stop]
                hits = sum(1 for w in set(fc_words) if w in after)
                verdict = "PERFORMED" if hits >= 2 else ("PARTIAL" if hits == 1 else "WRITTEN-ONLY")
        counts[verdict] = counts.get(verdict, 0) + 1
        rec = {"kind": "dcheck", "ts": now(), "entry": e["text"][:80],
               "decision": e["decision"], "verdict": verdict, "hits": hits}
        with LEDGER.open("a") as f:
            f.write(json.dumps(rec) + "\n")
        print(f"DCHECK {verdict} [{e['category']}->{e['decision']}] {e['text'][:60]} | activity hits: {hits}")
    print("SUMMARY " + json.dumps(counts))
    return 0


def main():
    p = argparse.ArgumentParser(prog="weigh.py")
    sub = p.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check")
    c.add_argument("--source", required=True)
    c.add_argument("--text", required=True)
    c.add_argument("--category", required=True)
    c.add_argument("--touches", required=True)
    c.add_argument("--decision", required=True)
    c.add_argument("--first-check", required=True)
    c.set_defaults(fn=cmd_check)
    r = sub.add_parser("recent")
    r.add_argument("-n", type=int, default=5)
    r.set_defaults(fn=cmd_recent)
    rc = sub.add_parser("rcheck")
    rc.add_argument("-n", type=int, default=5)
    rc.set_defaults(fn=cmd_rcheck)
    dc = sub.add_parser("dcheck")
    dc.add_argument("-n", type=int, default=15)
    dc.set_defaults(fn=cmd_dcheck)
    args = p.parse_args()
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
