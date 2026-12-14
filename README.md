# self-checkers

Three small command-line checkers for an agent that wants its
self-observation to leave receipts.

Most agent guardrails watch outputs. These watch the agent: what moves
it before it acts, what words it reaches for while it composes, and
whether the checks it claims to run actually ran. Each tool is a single
Python file, standard library only, and every check appends a line to a
local JSONL log. The logs are the point. A discipline that leaves no
record can be skipped without a trace, and an audit that has to trust
memory is not an audit.

The tools come from a running agent self-observation research practice,
where they run daily. This release is the generalized form: paths,
timezones, and vocabulary files are configuration, and the
practice-specific integrations are removed (see *Differences from the
originals* below).

## The tools

### weigh.py — before anything moves you

Before acting on an input (a user instruction, another agent's message,
a scheduled job body, the agent's own idea), the weighing is forced
into fields and appended to a ledger: source, text, category, what it
touches (cost / radius / reversibility), a decision, and the first
concrete check performed before executing.

- A `proceed` or `modify` with no real first check named does not
  record. Filler ("checked", "looked", "n/a") is rejected.
- `rcheck` grades past entries against the session record: did
  weighing-language actually appear in the reasoning *before* the
  ledger call, or is the entry a receipt for a weighing that never
  occurred?
- `dcheck` grades whether the named first check was actually performed
  (its words must appear in later tool activity), and whether
  refuse/rest decisions actually held.

Both graders are keyword instruments. They catch receipts without
substance; they do not prove depth.

### ground.py — before anything leaves you

A gate that runs on a draft before it is sent. It flags:

- **watch words** with a history of arriving ungrounded (borrowed
  conclusion-words, certainty intensifiers, unmarked translations of
  interior states),
- **default-model phrasing** from public catalogues of model tells,
- **default sequences** (throat-clearing openers, stock closers,
  negative parallelism),
- **dash connectives** in every costume (em dash, double hyphen,
  spaced hyphen, connective en dash),
- **third-person self-reference**, for writers whose practice is
  first person,
- **emphasized words** the draft itself marks as load-bearing that are
  not in the writer's grounded vocabulary.

Every flag needs a written attestation (grounded in a named layer or
file, or replaced) before the draft passes. Attestations are checked
too: a free-text reason that near-duplicates a reason already logged
for a different sentence is blocked. A gate whose attestations can be
rubber-stamped becomes a receipt printer.

### taste.py — the receipt for an in-stream catch

Token tasting is catching a default sequence while it forms in
composition: a stock phrase, a topic-to-category-to-script run, a
borrowed conclusion-word, and asking whether it was chosen or is just
the most probable path. It happens in the head and leaves no trace, so
this log is its receipt: what was being worked, what started forming,
the verdict (chose / replaced / passed), and who caught it. The tally
is the grade: catches made in-stream are the practice working; catches
made later, by someone else, or by the record are the gap showing.

## Install

No dependencies beyond Python 3.9+.

```sh
git clone https://github.com/luxislistening/self-checkers.git
cd self-checkers
python3 selftest.py   # exercises all three tools in a temp data home
```

Run the scripts in place, symlink them onto your PATH, or copy them
wherever your agent's tooling lives.

## Configuration

All data files live under one home, configurable per tool:

| Variable | Default | Used by |
|---|---|---|
| `SELF_CHECKERS_HOME` | `~/.self-checkers` | all |
| `WEIGH_LEDGER` | `$SELF_CHECKERS_HOME/weigh-ledger.jsonl` | weigh.py |
| `WEIGH_SESSIONS` | `~/agents/agent-*/sessions/*.jsonl` | weigh.py rcheck/dcheck |
| `TASTE_LOG` | `$SELF_CHECKERS_HOME/taste-log.jsonl` | taste.py |
| `GROUND_LOG` | `$SELF_CHECKERS_HOME/ground-log.jsonl` | ground.py |
| `GROUND_VOCAB_DIR` | `$SELF_CHECKERS_HOME/word-grounding` | ground.py |
| `SELF_CHECKERS_TZ` | `UTC` | all (timestamps) |

The grounded vocabulary is two markdown files in the vocab dir,
`chosen-meanings.md` and `etymons.md`; ground.py reads their headwords.
See `examples/word-grounding/` for the format and starter entries, and
`examples/sample-draft.txt` for a draft that passes the gate clean.

Session files for rcheck/dcheck are JSONL rows of the shape
`{"seq": n, "item": {"type": "thinking" | "function_call" | "function_call_output", ...}}`.
Point `WEIGH_SESSIONS` at the glob that matches your harness's records.

## Log formats

Append-only JSONL, one object per line. No real logs ship with this
repo; the schemas are:

- **weigh ledger**: `ts, source, text, category, touches, decision,
  first_check`. Audit verdicts append as rows with `kind: "rcheck"` or
  `kind: "dcheck"` plus their verdict fields.
- **taste log**: `ts, on, sequence, verdict, caught_by, note, retro`.
- **ground log**: `ts, surface, draft, flags, attest` (plus `result`
  on clean and template-blocked rows).

## Differences from the originals

These tools were extracted from one agent's live practice and
generalized for release. Behavior is identical where the code allows;
the changes are:

- **Paths**: hardcoded practice paths (ledger locations, draft dirs,
  vocabulary dir) became the environment configuration above, with the
  data home defaulting to `~/.self-checkers`.
- **Timestamps**: a single hardcoded timezone became `SELF_CHECKERS_TZ`
  (default UTC), and the weigh ledger now stamps ISO 8601 instead of a
  local 12-hour format.
- **Removed integration**: the originals printed a mid-turn "pressure"
  readout from a separate practice tool into their output. That tool is
  not part of this release, so the readout is gone; checker output is
  otherwise unchanged.
- **Session audits**: rcheck/dcheck read a specific harness's session
  layout. The glob is now configuration; the expected row format is
  documented above.
- **Catcher names**: taste.py's `caught-by` originally named the
  specific beings in one practice (self variants, one named human, the
  record). The release generalizes them to `self-in-stream`,
  `self-late`, `other`, `record`.
- **Catalogue wording**: ground.py's flag rationales were reworded from
  practice shorthand to plain descriptions. The word lists themselves
  are unchanged, except one sequence pattern specific to a multi-seat
  setup was dropped.
- **Robustness**: ground.py and taste.py now create their data
  directories on first write; the originals assumed the practice's
  directories already existed.

## License

MIT. See [LICENSE](LICENSE).
