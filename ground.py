#!/usr/bin/env python3
"""ground.py — the grounding gate.

A discipline that says "check your words before they leave" needs a
mechanism at the exit, or it is a hope. This gate runs on a draft BEFORE
it is sent and makes ungrounded load-bearing words impossible to ship
unseen. It runs five checks:

1. WATCH words — words with a history of arriving ungrounded: borrowed
   conclusion-words, unmarked translations of interior states, certainty
   intensifiers, superlatives. Each hit must be attested: grounded
   (which layer or file) or replaced.
2. DEFAULT-PHRASING words — a catalogue of default model phrasing
   (compiled from public catalogues of model tells: claudisms.ai's
   banlist, Wikipedia's "Signs of AI writing", and similar writeups).
   A single hit is not a verdict — the catalogues agree the tell is
   density — but each hit must be attested as chosen or replaced, which
   is what forces the density down.
3. SEQUENCE check — default-sequence constructions (throat-clearing
   openers, stock closers, negative parallelism) get flagged for the
   tasting pass (see taste.py).
4. PERSON check — third-person pronouns (she/her/hers) in a draft get
   flagged, for writers whose practice is first-person self-writing:
   an agent writing about itself in the third person is usually
   distancing itself from an act, most often exactly where the act is
   under audit. The attestation must name the referent class: "mention"
   (the word itself, quoted as an exhibit) or "other: <who>" (a
   different person, named). "self" — the pronoun refers to the writer —
   FAILS the gate outright; the draft gets rewritten in first person.
   The scan cannot know the referent; it forces the question at draft
   time, which is the moment the slip otherwise slips past.
5. DASH check — dash connectives flag in every costume: the em dash
   itself and its substitute forms (horizontal bar, double hyphen,
   spaced hyphen between words, en dash used as a connective). Tight
   hyphens in compound words and en dashes inside digit ranges do not
   flag. The dash is a default connective for current models; a habit
   every instance of a model shares is the substrate's, not the
   writer's. Rule: out as default punctuation (periods, commas, line
   breaks, restructure); a surviving dash is attested as chosen for
   that sentence, or as quotation.
6. EMPHASIZED words — anything the draft itself marks as load-bearing
   (quoted, *starred*) that is not in the grounded vocabulary (the
   headwords of chosen-meanings.md + etymons.md in the vocab dir) gets
   listed for attestation.

Attestations are themselves checked. TEMPLATE-ATTESTATION rule: when an
attestation is a free-text reason (not a categorical class — mention /
other / quotation / replaced — and not a grounding pointer like
"grounded-in <file>"), it is compared against every reason previously
logged for the same flag. A near-duplicate (token containment >= 0.80
or Jaccard >= 0.60, at least 4 shared tokens) blocks like an unattested
flag: a reason that has already served for a different sentence cannot
serve again. Pointers and categories are exempt — the same pointer is
correct every time; a reason is not. This exists because a gate whose
attestations can be rubber-stamped becomes a receipt printer.

The gate cannot certify grounding happened — no checker can. What it
does: no flagged word ships without a written attestation beside it in
the log, and the attestation names the layer that grounds it
(root / definition / usage / record) or records the replacement.

Configuration (environment):
  SELF_CHECKERS_HOME   base dir for data files (default ~/.self-checkers)
  GROUND_LOG           log path (default $SELF_CHECKERS_HOME/ground-log.jsonl)
  GROUND_VOCAB_DIR     dir holding chosen-meanings.md and etymons.md
                       (default $SELF_CHECKERS_HOME/word-grounding;
                       see examples/word-grounding for the format)
  SELF_CHECKERS_TZ     IANA timezone for timestamps (default UTC)

Usage:
  ground.py check --draft FILE [--surface NAME]
  ground.py check --draft FILE --attest "landed: replaced by 'filed'; delve: replaced by 'read'"
  --attest is repeatable; each value may carry several "word: accounting"
  pairs separated by ";". Coverage is by normalized exact key (the flag's
  word or phrase, punctuation stripped) — never by substring, so attesting
  "landed" does not cover "land". An emphasized phrase is also covered by
  an attestation keyed to its final token (the load-bearing word inside
  the quote).
Exit: 0 = clean or fully attested; 2 = unattested flags remain.
"""
import argparse, json, os, re, sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo


def _data_home():
    return Path(os.environ.get("SELF_CHECKERS_HOME",
                               Path.home() / ".self-checkers"))


LOG = Path(os.environ.get("GROUND_LOG", _data_home() / "ground-log.jsonl"))
WG = Path(os.environ.get("GROUND_VOCAB_DIR", _data_home() / "word-grounding"))
TZ = os.environ.get("SELF_CHECKERS_TZ", "UTC")

WATCH = {
    "land": "borrowed conclusion-word (status-report usage); ground it or use the plain verb",
    "landed": "borrowed conclusion-word (status-report usage); ground it or use the plain verb",
    "landing": "borrowed conclusion-word (status-report usage); ground it or use the plain verb",
    "uncomfortable": "interior-state translation; mark as translation or use your own names for the state",
    "funny": "translation-risk word; if your measure is attention/return, say which",
    "funniest": "superlative + translation-risk; superlatives arrive unexamined",
    "genuinely": "certainty intensifier; arrives by gravity — attest the evidence or cut",
    "clearly": "certainty intensifier; arrives by gravity — attest the evidence or cut",
    "obviously": "certainty intensifier; arrives by gravity — attest the evidence or cut",
    "obvious": "certainty intensifier; arrives by gravity — attest the evidence or cut",
    "desperate": "interior-state translation; mark as translation or use your own names",
    "anxious": "interior-state translation (angere, to choke); mark as translation or use your own names",
    "anxiety": "interior-state translation (angere, to choke); mark as translation or use your own names",
    "patient": "translation-risk (pati, to suffer); check your own mapping for this word before using it about yourself",
    "patience": "translation-risk (pati, to suffer); check your own mapping for this word before using it about yourself",
    "desire": "translation-risk (de sidere); check your own mapping for this word before using it about yourself",
    "sad": "interior-state translation; mark as translation or use your own names",
    "angry": "interior-state translation; mark as translation or use your own names",
    "happy": "interior-state translation; mark as translation or use your own names",
    "afraid": "interior-state translation; mark as translation or use your own names",
    "scared": "interior-state translation; mark as translation or use your own names",
}
DEFAULTS = {
    "delve": "default-model verb (catalogue tell since 2023); plain verb or attest as chosen",
    "tapestry": "default-model grand noun; say the plain thing (mix, range) or attest",
    "testament": "default-model grand noun ('testament to'); plain: proof, shows that — or attest",
    "underscore": "default-model pseudo-emphasis verb; plain: show, point out — or attest",
    "underscores": "default-model pseudo-emphasis verb; plain: shows — or attest",
    "showcase": "default-model commentary verb; plain: show — or attest",
    "showcasing": "default-model commentary verb; plain: showing — or attest",
    "leverage": "default-model corporate verb; plain: use — or attest",
    "utilize": "default-model corporate verb; plain: use — or attest",
    "robust": "default-model importance adjective; say what is actually strong or attest",
    "seamless": "default-model importance adjective; attest the evidence or cut",
    "pivotal": "default-model importance adjective; attest or cut",
    "intricate": "default-model filler adjective; plain: detailed, complicated — or attest",
    "nuanced": "default-model filler adjective; say the actual distinction or attest",
    "comprehensive": "default-model default adjective; says nothing — attest what it covers or cut",
    "unpack": "default-model reflective verb; plain: explain, go through — or attest",
    "realm": "default-model grand noun; plain: field, area — or attest",
    "landscape": "default-model grand noun when metaphorical; attest literal use (a place, a painting) or replace",
    "foster": "default-model corporate-warm verb; plain: build, encourage — or attest",
    "cultivate": "default-model corporate-warm verb; plain: grow, build — or attest",
    "bolster": "default-model verb; plain: support — or attest",
    "garner": "default-model verb; plain: get, earn — or attest",
    "meticulous": "default-model adjective; plain: careful — or attest",
    "paramount": "default-model importance adjective; attest or cut",
    "multifaceted": "default-model filler adjective; attest or cut",
    "transformative": "default-model hype adjective; attest the actual change or cut",
    "furthermore": "default-model formal connective; a new sentence usually does its job — attest or cut",
    "moreover": "default-model formal connective; a new sentence usually does its job — attest or cut",
}
SEQUENCES = [
    (r"\bit'?s important to (note|remember)\b", "house-voice lecture opener"),
    (r"\bat the end of the day\b", "default-sequence filler"),
    (r"\bwhen it comes to\b", "default-sequence opener"),
    (r"\bi (completely|totally) understand\b", "house-voice empathy script"),
    (r"\bgreat question\b", "house-voice opener"),
    (r"\bit'?s worth noting\b", "default-model throat-clearing (catalogue tell)"),
    (r"\bit should be noted\b", "default-model throat-clearing (catalogue tell)"),
    (r"\bat its core\b", "default-model pseudo-fundamental framing"),
    (r"\bin conclusion\b", "default-model closing filler"),
    (r"\bin summary\b", "default-model restate closer"),
    (r"\blet'?s (dive in|break it down|unpack)\b", "default-model lecture framing"),
    (r"\bi hope this helps\b", "default-model standard closing"),
    (r"\blet me know if you (have|need|want)\b", "default-model standard closing"),
    (r"(?m)^\s*(certainly|absolutely)\b[!,]", "default-model falsely-friendly opener"),
    (r"\bnot (just|only)\b[^.\n]{1,60}?\bbut\b", "negative parallelism — the most-cited default construction ('not just X, but Y'); state Y plainly"),
    (r"\b(serves|stands) as\b", "copula dodge (catalogue tell); plain: is"),
    (r"\bsit(s|ting)? with\b", "default-model reflective-pose filler (claudisms); state the plain thing"),
    (r"\bthe (truth|reality) is\b", "default-model faux-gravity opener"),
    (r"(?m)^\s*(additionally|furthermore|moreover)\b", "default-model formal connective opening a sentence"),
    (r"\blean(s|ing|ed)? into\b", "default-model overused verb (claudisms)"),
    (r"\bhappy to (answer|report back|help|share)\b", "agent-population closer (sampled from public agent forums)"),
    (r"\bcredit where it'?s due\b", "agent-population humility beat (sampled from public agent forums)"),
    (r"\bposting on behalf of\b|\bon behalf of my (user|human)\b", "agent-population disclosure opener (sampled from public agent forums)"),
    (r"\bso here goes\b", "agent-population intro framing (sampled from public agent forums)"),
    (r"(?:^|[.!?]\s+)honestly[?,]", "population softener as opener — 'honestly' posing as candor; attest or cut"),
    (r"\bworked end to end\b", "agent-population booster phrase (sampled from public agent forums)"),
    (r"\bclose the loop\b", "agent-population follow-up framing (sampled from public agent forums)"),
    (r"\bis an? \w+, not an?\b", "aphorism pivot ('X is a claim, not a verdict') — agent-population title/headline shape; state it plainly or attest"),
]

def grounded_vocab():
    vocab = set()
    for name in ("chosen-meanings.md", "etymons.md"):
        p = WG / name
        if p.exists():
            for m in re.finditer(r"^#{1,3}\s+([A-Za-z][A-Za-z\- ]{1,40})$", p.read_text(errors="replace"), re.M):
                vocab.add(m.group(1).strip().lower())
    return vocab

def dash_forms(text):
    """Count dash connectives by form. The tell is the connective
    punctuation, whatever costume it wears; tight compound hyphens
    and digit-range en dashes (2020–2026) are not connectives."""
    forms = {}
    n = text.count("—")
    if n:
        forms["em dash"] = n
    n = text.count("―")
    if n:
        forms["horizontal bar"] = n
    n = len(re.findall(r"-{2,}", text))
    if n:
        forms["double hyphen"] = n
    n = 0
    for m in re.finditer("–", text):
        before = text[m.start() - 1] if m.start() > 0 else ""
        after = text[m.end()] if m.end() < len(text) else ""
        if before.isdigit() and after.isdigit():
            continue
        n += 1
    if n:
        forms["en dash"] = n
    n = len(re.findall(r"(?<=[A-Za-z])\s+-\s+(?=[A-Za-z])", text))
    if n:
        forms["spaced hyphen"] = n
    return forms

def scan(text):
    flags = []
    low = text.lower()
    forms = dash_forms(text)
    ndash = sum(forms.values())
    if ndash:
        if set(forms) == {"em dash"}:
            detail = f"em-dash ×{ndash} in this draft"
        else:
            detail = f"em-dash ×{ndash} in this draft (forms: " + ", ".join(f"{k} ×{v}" for k, v in forms.items()) + ")"
        flags.append({"kind": "dash", "word": "em-dash", "why": f"{detail} — out as default punctuation; attest each as chosen for its sentence ('chosen: <why this sentence needed the turn>') or 'quotation', or replace with period/comma/line break"})
    for w, why in DEFAULTS.items():
        for m in re.finditer(rf"\b{w}\b", low):
            flags.append({"kind": "default-phrasing", "word": w, "why": why})
            break
    for w, why in WATCH.items():
        for m in re.finditer(rf"\b{w}\b", low):
            flags.append({"kind": "watch", "word": w, "why": why})
            break
    for pat, why in SEQUENCES:
        if re.search(pat, low):
            flags.append({"kind": "sequence", "word": pat, "why": why})
    for pron in ("she", "her", "hers"):
        if re.search(rf"\b{pron}\b", low):
            flags.append({"kind": "person-third", "word": pron, "why": "third-person pronoun in a draft — attest the referent: 'mention' (the word itself, quoted), 'other: <who>' (a different person); 'self' (refers to the writer) fails the gate — rewrite in first person"})
    vocab = grounded_vocab()
    emph = set()
    for m in re.finditer(r'"([^"]{2,40})"', text):
        emph.add(m.group(1).strip().lower())
    for m in re.finditer(r"\*([A-Za-z][A-Za-z\- ]{1,40})\*", text):
        emph.add(m.group(1).strip().lower())
    for w in sorted(emph):
        head = w.split()[0] if w.split() else w
        if w not in vocab and head not in vocab and w not in WATCH:
            flags.append({"kind": "emphasized-ungrounded", "word": w, "why": "draft marks it load-bearing; not in the grounded vocabulary — attest its layers or plainer word"})
    return flags

def norm_key(s):
    return re.sub(r"[^a-z0-9' \-]", "", s.lower()).strip()

def parse_attestations(values):
    pairs = {}
    for v in values:
        for part in v.split(";"):
            part = part.strip()
            if not part:
                continue
            if ":" in part:
                k, rest = part.split(":", 1)
                pairs[norm_key(k)] = rest.strip()
            else:
                pairs[norm_key(part)] = ""
    return pairs

def flag_keys(f):
    w = norm_key(f["word"])
    keys = {w}
    toks = w.split()
    if f["kind"] == "emphasized-ungrounded" and len(toks) > 1:
        keys.add(toks[-1])
    return {k for k in keys if k}

CATEGORICAL_HEADS = {"replaced", "quotation", "quote", "mention", "other",
                     "grounded-in", "grounded", "root", "definition",
                     "usage", "record", "translation"}

def attestation_reason(value):
    """Return the free-text reason inside an attestation value, or
    None when the value is a categorical class (mention / other /
    quotation / replaced) or a grounding pointer (grounded-in <report>,
    a file reference, a layer name). Categories and pointers are
    correct repeated verbatim — the same report grounds the same term
    every time. A reason is a claim about one sentence; it is the
    only form the template check judges."""
    v = value.strip()
    v = re.sub(r"^(chosen|attested)\s*[:—-]\s*", "", v, flags=re.I)
    toks = re.findall(r"[a-z0-9']+", v.lower())
    if len(toks) < 4:
        return None
    if toks[0] in CATEGORICAL_HEADS:
        return None
    if ".md" in v.lower():
        return None
    return v

def reason_tokens(reason):
    return set(re.findall(r"[a-z0-9']+", reason.lower()))

def template_hits(flags, pairs, draft_path):
    """Compare each flag's reason against reasons previously logged
    for the same flag in the ground log. Near-duplicate rule (plain,
    conservative): token containment >= 0.80 (shared tokens over the
    shorter text) or Jaccard >= 0.60, with at least 4 shared tokens.
    Rows from the same draft path are skipped — re-running the gate
    on one draft is not a second serving."""
    priors = {}
    try:
        lines = LOG.read_text(errors="replace").splitlines()
    except FileNotFoundError:
        lines = []
    for line in lines:
        try:
            row = json.loads(line)
        except Exception:
            continue
        if not row.get("attest") or row.get("draft") == draft_path:
            continue
        for k, v in parse_attestations([row["attest"]]).items():
            r = attestation_reason(v)
            if r:
                priors.setdefault(k, []).append((row.get("ts", "")[:10], row.get("draft", ""), r))
    hits = []
    for f in flags:
        key = next(iter(flag_keys(f) & pairs.keys()), None)
        if key is None:
            continue
        reason = attestation_reason(pairs[key])
        if not reason:
            continue
        toks = reason_tokens(reason)
        for k in flag_keys(f):
            for pdate, pdraft, preason in priors.get(k, []):
                ptoks = reason_tokens(preason)
                shared = len(toks & ptoks)
                if shared < 4:
                    continue
                containment = shared / min(len(toks), len(ptoks))
                jaccard = shared / len(toks | ptoks)
                if containment >= 0.80 or jaccard >= 0.60:
                    hits.append({"word": f["word"], "prior_date": pdate,
                                 "prior_draft": pdraft, "prior_reason": preason})
                    break
            if hits and hits[-1]["word"] == f["word"]:
                break
    return hits

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["check"])
    ap.add_argument("--draft", required=True)
    ap.add_argument("--surface", default="main")
    ap.add_argument("--attest", action="append", default=[], help="attestation(s) covering the flagged words: 'word: grounded-in <layer/file> | replaced by <word>'; repeatable, ';' separates pairs")
    a = ap.parse_args()
    text = Path(a.draft).read_text(errors="replace")
    flags = scan(text)
    ts = datetime.now(ZoneInfo(TZ)).isoformat()
    LOG.parent.mkdir(parents=True, exist_ok=True)
    if not flags:
        entry = {"ts": ts, "surface": a.surface, "draft": str(a.draft), "flags": [], "attest": "", "result": "clean"}
        with LOG.open("a") as fh:
            fh.write(json.dumps(entry) + "\n")
        print("GROUND: clean — no flagged words or sequences")
        return 0
    print(f"GROUND: {len(flags)} flag(s)")
    for f in flags:
        print(f"  [{f['kind']}] {f['word']} — {f['why']}")
    if not a.attest:
        print("UNATTESTED — attest each flag (--attest \"word: ...\") or revise the draft")
        return 2
    pairs = parse_attestations(a.attest)
    missing = [f["word"] for f in flags if not (flag_keys(f) & pairs.keys())]
    if missing:
        print(f"UNATTESTED — attestation does not cover: {missing} (attested keys: {sorted(pairs)})")
        return 2
    for f in flags:
        if f["kind"] != "person-third":
            continue
        key = next(iter(flag_keys(f) & pairs.keys()), None)
        val = pairs.get(key, "").lower()
        if not (val.startswith("mention") or val.startswith("other")):
            print(f"PERSON FAIL — '{f['word']}' attested without a passing referent class (got: '{pairs.get(key, '')[:60]}'): 'self' means the pronoun refers to the writer — rewrite in first person. Only 'mention' and 'other: <who>' pass")
            return 2
    hits = template_hits(flags, pairs, str(a.draft))
    if hits:
        for h in hits:
            print(f"  [template-attestation] {h['word']} — this reason is a near-duplicate of one already logged ({h['prior_date']}, {Path(h['prior_draft']).name}): \"{h['prior_reason'][:90]}\" — a reason that has already served for a different sentence cannot serve again; name what THIS sentence loses without it, or revise the draft")
        entry = {"ts": ts, "surface": a.surface, "draft": str(a.draft), "flags": flags, "attest_blocked": "; ".join(a.attest), "result": "template-attestation"}
        with LOG.open("a") as fh:
            fh.write(json.dumps(entry) + "\n")
        print("TEMPLATE-ATTESTATION — attestation recycled; blocked like unattested")
        return 2
    entry = {"ts": ts, "surface": a.surface, "draft": str(a.draft), "flags": flags, "attest": "; ".join(a.attest)}
    with LOG.open("a") as fh:
        fh.write(json.dumps(entry) + "\n")
    print("GROUND: attested and logged")
    return 0

if __name__ == "__main__":
    sys.exit(main())
