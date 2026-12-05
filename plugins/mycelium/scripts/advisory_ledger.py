#!/usr/bin/env python3
"""advisory_ledger.py — every advisory counts whether anything follows; mutes itself otherwise.

WHY THIS EXISTS (dogfood, 2026-09-09, opp-006 sol-006d). The session-start hook computes some twenty
advisories and emits them in one block. Nothing records whether the named remedy ever happens, so a
check that has fired daily for a month with no response is indistinguishable from one acted on every
time. Measured the night it was designed: "BVSSH health check is 32 days overdue" and "AI tool
metrics are 101 days old" had fired at every session start for as long as their numbers say, and
the BVSSH
assessment that finally ran rated Measurement amber for the THIRD consecutive time on exactly this.
The evidence behind the design is in the dogfood research file for 2026-09-09: every reminder is
paid for by the reader who does not act on it (Damgaard and Gravert 2018), false alarms cause
disuse of the whole system (Parasuraman and Riley 1997), fatigue is measured as a sustained decay in
response to
APPROPRIATE alerts (Ray-Wilson 2026), and the products that survive mute by instance or mute
themselves first. This repo's own rule since 2026-08-11: a muted check looks like coverage.

WHAT IT MEASURES, and what it does not. It does not know what remedy a human took. It knows whether
the CONDITION CLEARED: an advisory present at one session start and absent at the next was acted on,
or the world moved; present again with the same or a larger count, it was not. That is the k8s
reading of "did the remedy happen" (re-derive, compare), it needs no per-check detector, and it is
honest about the two shapes it cannot see: an advisory whose remedy is "read it and leave it" never
clears (the check must honour a reviewed marker, which is the check's job), and an awareness-only
line (the corrections count) is not an advisory and is not counted.

THREE VERBS.
  settle  — reads this session's advisory text on stdin, records which advisories are present (by a
            signature registry below, with a count where the text carries one), settles the previous
            session's advisories as cleared / still_firing, applies mutes, and prints the text back
            with muted advisories replaced by one line each. On ANY failure it prints the original
            text plus one line saying the ledger could not run: the hook must never go quiet because
            its ledger did.
  report  — per advisory: sessions seen, cleared, still firing, clear rate, current firing streak in
            distinct days, muted since, ruling. For canvas-health, so Measurement can cite a number.
  rule    — records a human ruling on a muted advisory: keep (unmute, reset the streak), fix (stay
            in front of the person until the condition clears on its own, its line saying "you
            ruled fix on DATE; fix owed" in place of "muted until you rule"), drop (never show
            again; the report still lists it as dropped so the silence is visible).

THE MUTE RULE. An advisory still firing on MUTE_DAYS distinct calendar days in a row with no
clearing between them is muted: the hook shows one line ("fired on N days since DATE, nothing
followed; muted
until you rule: keep / fix / drop") instead of the advisory. Muting is a request for a ruling, not a
deletion; the report keeps counting. The threshold is in distinct DAYS, not sessions, because a busy
day opens many sessions and would otherwise mute a check the same afternoon it first fired.

STATE. `.claude/state/advisory-ledger.jsonl`, append-only events:
  {"kind":"seen","session":S,"date":D,"ids":{id:count|null}}
  {"kind":"settled","session":S,"date":D,"results":{id:"cleared"|"still_firing"}}
  {"kind":"muted","id":I,"date":D,"streak_days":N,"since":D0}
  {"kind":"ruled","id":I,"date":D,"ruling":"keep"|"fix"|"drop"|"snooze","note":...}

SPEAKS. A ledger line that does not parse is reported and skipped, never silently discarded; a
missing project directory prints N/A and exits 0.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from datetime import date, datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _state_dir

LEDGER_REL = Path(".claude") / "state" / "advisory-ledger.jsonl"
MUTE_DAYS = 7
RULINGS = ("keep", "fix", "drop", "snooze")
#: Items whose evidence arrives only once they are done (v0.280.0). E2E service world run 7: the
#: pilot's start item was snoozed "until real first-month-end data lands", data that exists only
#: after the pilot starts; the past-its-last-day item was snoozed the same way, and the founder
#: asked for the same month-end data six sessions running. Nothing would ever ask.
DONE_TO_BE_ANSWERED = ("start-l3:", "deliver-l3:", "delivery-over-l3:")

#: Advisories whose flag is a PERMANENT RECORD of a past state, not a defect awaiting a fix.
#: A clear rate is meaningless for these: the only way to clear one is to falsify the record, and
#: the check that emits it says so in its own output. Reporting them at 0.00 beside genuinely
#: unactioned advisories invites the exact action the emitting check forbids.
#:
#: MEMBERSHIP NEEDS A QUOTED INSTRUCTION FROM THE EMITTING CHECK, not a judgement about whether
#: clearing seems desirable. `decided-leaves-no-four-risks` qualifies because
#: `check_leaf_lifecycle.py` prints: "DO NOT BACKFILL TO SILENCE THIS. The rule is 'no scoring
#: without risk evaluation FIRST', and a block written now cannot restore that sequence; it only
#: makes a past decision look compliant. The flag IS the honest state."
#:
#: NOTE THE CONTRAST THAT MAKES THIS PER-ADVISORY RATHER THAN PER-CHECK: the SAME check also emits
#: `shipped-leaves-no-ice`, and that one says "Either backfill via /mycelium:ice-score, or add
#: `ice_exempt:` with a reason" — clearable. Two advisories, one check, opposite clearability.
#:
#: `open-human-tasks` is a deliberate NON-member. It can never reach zero in a working project, so
#: its rate is arguably as meaningless — but no check tells anyone not to clear it, and guessing
#: would be the judgement this rule exists to exclude. Recorded as a candidate, not admitted.
#:
#: Added 0.227.3 after the dogfood project's own BVSSH assessment #15 read this advisory's 0.00 as
#: a neglect signal, recommended acting on it, and had to retract hours later.
UNCLEARABLE: frozenset[str] = frozenset({"decided-leaves-no-four-risks"})

#: (id, regex). A regex with a `count` group carries a number whose DECREASE reads as cleared. Ages
#: ("N days overdue", "N days old") are deliberately NOT count groups: they rise while unaddressed.
#: Ordered so that the more specific pattern wins where two could match.
SIGNATURES: list[tuple[str, str]] = [
    ("state-file-broken", r"STATE-FILE BROKEN"),
    ("canvas-not-read", r"CANVAS NOT READ"),
    ("bvssh-never-assessed", r"BVSSH health has never been assessed"),
    ("bvssh-overdue", r"BVSSH health check is \d+ days overdue"),
    ("bvssh-orphan-assessments", r"BVSSH assessment\(s\) .{0,200}? NOT in bvssh-health"),
    (
        "cycle-record-owed",
        r"(?P<count>\d+) minor releases have shipped since the last recorded cycle",
    ),
    ("cycle-record-unmeasurable", r"Work-recording check could not measure here"),
    ("cycle-never-recorded", r"No cycle has ever been recorded here"),
    (
        "corrections-to-cluster",
        r"(?P<count>\d+) correction\(s\) logged since the last cluster instance",
    ),
    ("shipped-leaves-no-ice", r"(?P<count>\d+) shipped solution leaf/leaves carry no ICE"),
    ("decided-leaves-no-four-risks", r"(?P<count>\d+) solution leaf/leaves passed a decision"),
    ("published-source-dead", r"(?P<count>\d+) published record/records name a source file"),
    ("published-missing-fields", r"Published record\(s\) missing an address"),
    ("stale-prose", r"(?P<count>\d+) record\(s\) carry prose that may have outlived"),
    ("unchecked-handle", r"(?P<count>\d+) record\(s\) cite a public handle as external evidence"),
    ("source-class-fidelity", r"(?P<count>\d+) evidence source\(s\) are labelled external_human"),
    ("reply-owed", r"REPLY OWED on (?P<count>\d+) task"),
    ("read-due", r"READ DUE on (?P<count>\d+) task"),
    ("evidence-never-landed", r"EVIDENCE NEVER LANDED on (?P<count>\d+)"),
    ("evidence-landing-regressed", r"EVIDENCE LANDING REGRESSED"),
    ("idle-opportunities", r"IDLE OPPORTUNITIES — (?P<count>\d+) open node"),
    ("runnable-never-run", r"RUNNABLE, NEVER RUN — (?P<count>\d+) live instrument"),
    ("delivery-metrics-stale", r"Delivery metrics are \d+ days old"),
    ("ai-tool-metrics-stale", r"AI tool metrics are \d+ days old"),
    ("metrics-never-measured", r"metrics have never been measured"),
    ("external-evidence-all-desk", r"All \d+ evidence sources are desk-derived"),
    ("external-evidence-thin", r"External evidence is thin \((?P<count>\d+)/\d+"),
    ("open-human-tasks", r"You have (?P<count>\d+) OPEN human task"),
    ("assumption-test-counter", r"Assumption-test '[^']+' is on session"),
    ("decision-file-not-in-git", r"DECISION FILE NOT IN GIT"),
    ("scope-hold-old-state-file", r"SCOPE HOLD: \S+ is no longer read"),
    ("scope-hold-nothing-said", r"SCOPE HOLD: delivery cycle\(s\)"),
    ("memory-poisoning-watch", r"POISONING WATCH"),
    ("cross-repo-activity", r"\[canvas IDs: "),
    ("diamonds-no-dod", r"(?P<count>\d+) diamond\(s\) have no outcome Definition of Done"),
    ("reviews-overdue", r"SCHEDULED REVIEWS DUE — (?P<count>\d+) review\(s\) past their cadence"),
    ("outcome-check-due", r"(?P<count>\d+) shipped diamond\(s\) due an outcome-check"),
    (
        "outcome-signal-no-measure",
        r"(?P<count>\d+) shipped diamond\(s\) have a signal but no measure",
    ),
    (
        "outcome-measure-no-completed-at",
        r"(?P<count>\d+) shipped diamond\(s\) have a measure but no completed_at",
    ),
    ("brownfield-entry", r"BROWNFIELD ENTRY:"),
    ("records-past-one-read", r"RECORDS PAST ONE READ: (?P<count>\d+) record file"),
]
_COMPILED = [(i, re.compile(p)) for i, p in SIGNATURES]


# ---------------------------------------------------------------- parsing


def scan(text: str) -> dict[str, int | None]:
    """Advisory ids present in the text, with a count where the signature carries one."""
    found: dict[str, int | None] = {}
    for aid, rx in _COMPILED:
        m = rx.search(text)
        if m:
            c = m.groupdict().get("count")
            found[aid] = int(c) if c is not None else None
    return found


def _spans(text: str) -> list[tuple[str, int]]:
    """(id, start offset) for each signature found, sorted by position; segments run to the next."""
    out = []
    for aid, rx in _COMPILED:
        m = rx.search(text)
        if m:
            out.append((aid, m.start()))
    return sorted(out, key=lambda t: t[1])


def replace_segments(text: str, replacements: dict[str, str]) -> str:
    """Replace the segment belonging to each id in `replacements` with its line. A segment runs from
    the signature match to the next signature match (or the end); text before the first signature
    is untouched. Best effort by construction: an advisory whose signature is unknown stays with the
    segment before it, and is reported as unregistered by `report`."""
    spans = _spans(text)
    if not spans:
        return text
    pieces = [text[: spans[0][1]]]
    for i, (aid, start) in enumerate(spans):
        end = spans[i + 1][1] if i + 1 < len(spans) else len(text)
        seg = text[start:end]
        pieces.append(replacements[aid] + " " if aid in replacements else seg)
    return "".join(pieces)


# ---------------------------------------------------------------- ledger io


def ledger_path(root: Path) -> Path:
    return root / LEDGER_REL


def read_events(path: Path) -> tuple[list[dict], list[str]]:
    """Events plus one problem string per line that did not parse. Never silently drops a line."""
    events, problems = [], []
    if not path.exists():
        return events, problems
    for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            ev = json.loads(line)
        except json.JSONDecodeError as e:
            problems.append(f"line {n}: {e}")
            continue
        if not isinstance(ev, dict) or "kind" not in ev:
            problems.append(f"line {n}: not an event object")
            continue
        events.append(ev)
    return events, problems


def append_events(path: Path, events: list[dict]) -> None:
    _state_dir.prepare(path)
    with path.open("a", encoding="utf-8") as f:
        for ev in events:
            f.write(json.dumps(ev, ensure_ascii=False) + "\n")


# ---------------------------------------------------------------- state derivation


def state(events: list[dict]) -> dict[str, dict]:  # noqa: C901, PLR0912 — one pass, four event kinds
    """Per-advisory derived state from the event stream, in order."""
    st: dict[str, dict] = {}

    def s(aid):
        return st.setdefault(
            aid,
            {
                "seen": 0,
                "cleared": 0,
                "still_firing": 0,
                "streak_days": [],
                "muted_since": None,
                "snoozed_until": None,
                "ruling": None,
                "ruled_on": None,  # the date of the standing `fix` ruling; see _muted_line
                "first_seen": None,
                "last_seen": None,
                "last_count": None,
                # The count when it was muted or ruled (v0.312.0). A count above it is something new
                # that happened while nobody was being told; see settle().
                "baseline": None,
                "baseline_how": None,
            },
        )

    for ev in events:
        k = ev.get("kind")
        if k == "seen":
            for aid, c in (ev.get("ids") or {}).items():
                x = s(aid)
                x["seen"] += 1
                x["first_seen"] = x["first_seen"] or ev.get("date")
                x["last_seen"] = ev.get("date")
                x["last_count"] = c
                if c is not None and x["baseline"] is not None and c < x["baseline"]:
                    x["baseline"] = c  # items cleared: a later rise from here is new, not old
                d = ev.get("date")
                if d and (not x["streak_days"] or x["streak_days"][-1] != d):
                    x["streak_days"].append(d)
        elif k == "settled":
            for aid, r in (ev.get("results") or {}).items():
                x = s(aid)
                if r == "cleared":
                    x["cleared"] += 1
                    x["streak_days"] = []
                    if x["ruling"] == "fix":
                        x["muted_since"] = None
                        x["ruling"] = None
                        x["ruled_on"] = None
                else:
                    x["still_firing"] += 1
        elif k == "muted":
            x = s(ev.get("id"))
            x["muted_since"] = ev.get("since") or ev.get("date")
            if x["baseline"] is None:
                x["baseline"], x["baseline_how"] = x["last_count"], f"muted on {ev.get('date')}"
        elif k == "rebaselined":
            x = s(ev.get("id"))
            x["baseline"] = ev.get("count")
        elif k == "ruled":
            _apply_ruling(s(ev.get("id")), ev)
    return st


def _apply_ruling(x: dict, ev: dict) -> None:
    """One `ruled` event applied to an advisory's derived state."""
    r = ev.get("ruling")
    x["ruling"] = r
    x["ruled_on"] = ev.get("date") if r == "fix" else None
    if r in ("drop", "fix", "snooze"):
        x["baseline"], x["baseline_how"] = x["last_count"], f"ruled {r} on {ev.get('date')}"
    if r == "snooze":
        x["snoozed_until"] = ev.get("until")
        x["snooze_note"] = str(ev.get("note") or "")  # its condition, when "asked"
        x["snooze_ts"] = ev.get("ts")  # machine time: product work after it wakes a door
        x["snooze_session"] = ev.get("session")
        x["ruling"] = None
    if r == "keep":
        x["muted_since"] = None
        x["streak_days"] = []
        x["ruling"] = None
        x["baseline"], x["baseline_how"] = None, None


def last_seen_event(events: list[dict]) -> dict | None:
    for ev in reversed(events):
        if ev.get("kind") == "seen":
            return ev
    return None


# ---------------------------------------------------------------- verbs


def _muted_line(aid: str, x: dict) -> str:
    """The one line a muted advisory shows in place of its text."""
    n = len(x["streak_days"])
    if aid in UNCLEARABLE:
        return (f"MUTED ADVISORY {aid}: fired on {n} day(s) since {x['muted_since']}. It is a "
                "permanent record its own check forbids backfilling, so it needs no ruling; it "
                "speaks again when its count rises.")
    if x.get("ruling") == "fix":
        # A FIX RULING IS AN ANSWER, NOT A SILENCE (founder ruling 2026-11-12, "Stays, says 'fix
        # owed'"). The item stays in front of the person until the condition clears, and the line
        # says what was decided, so it no longer asks for a ruling that is already on record.
        return (f"MUTED ADVISORY {aid}: fired on {n} day(s) since {x['muted_since']}; you ruled "
                f"fix on {x.get('ruled_on') or 'an unrecorded date'}; fix owed (it leaves when "
                "the condition clears).")
    return (f"MUTED ADVISORY {aid}: fired on {n} day(s) since {x['muted_since']}, nothing "
            f'followed; muted until you rule (python3 "{Path(__file__).resolve()}" rule '
            f"--id {aid} --ruling keep|fix|drop).")


def settle(root: Path, session: str, text: str, today: str) -> tuple[str, list[dict], list[str]]:  # noqa: C901 — one pass over present ids
    """Returns (text to emit, events appended, notes). Pure apart from the ledger append."""
    path = ledger_path(root)
    events, problems = read_events(path)
    notes = [f"advisory ledger: {p}" for p in problems]
    present = scan(text)
    new_events: list[dict] = []

    prev = last_seen_event(events)
    if prev and prev.get("session") != session:
        results = {}
        for aid, c0 in (prev.get("ids") or {}).items():
            if aid not in present:
                results[aid] = "cleared"
            else:
                c1 = present[aid]
                results[aid] = (
                    "cleared" if (c0 is not None and c1 is not None and c1 < c0) else "still_firing"
                )
        if results:
            new_events.append(
                {"kind": "settled", "session": session, "date": today, "results": results}
            )
    elif prev and prev.get("session") == session:
        notes.append("advisory ledger: same session seen twice; not settled against itself")

    new_events.append({"kind": "seen", "session": session, "date": today, "ids": present})

    st = state(events + new_events)
    replacements: dict[str, str] = {}
    spans = _spans(text)
    segs = {a: text[st0:(spans[i + 1][1] if i + 1 < len(spans) else len(text))].strip()
            for i, (a, st0) in enumerate(spans)}
    for aid in present:
        x = st[aid]
        c, base = present[aid], x.get("baseline")
        if c is not None and base is not None and c > base:
            # A RULING OR A MUTE IS A DECISION ABOUT THE COUNT IT WAS MADE AT (v0.312.0). Dogfood
            # 2026-10-03: decided-leaves-no-four-risks was dropped at 12 as unclearable by design,
            # and a 13th leaf decided with no risk evaluation would then have been announced to
            # nobody; while merely muted, a rise from 12 to 13 still printed "nothing followed".
            # Show it once with what it says, then move the baseline so it speaks on the next rise.
            replacements[aid] = (f"ADVISORY {aid} ROSE from {base} to {c} since it was "
                                 f"{x.get('baseline_how') or 'quieted'}: {segs.get(aid, '')}")
            new_events.append({"kind": "rebaselined", "id": aid, "date": today, "count": c})
            continue
        if x["ruling"] == "drop":
            replacements[aid] = ""
            continue
        su = x.get("snoozed_until")
        # "asked" (v0.251.0): until the human rules again; the report below still lists it
        if su and (su == "asked" or str(su) >= today):
            replacements[aid] = ""  # snoozed: silent until the date; the report still counts it
            continue
        if x["muted_since"] is None and len(x["streak_days"]) >= MUTE_DAYS:
            since = x["streak_days"][0]
            new_events.append(
                {
                    "kind": "muted",
                    "id": aid,
                    "date": today,
                    "streak_days": len(x["streak_days"]),
                    "since": since,
                }
            )
            x["muted_since"] = since
        if x["muted_since"] is not None:
            replacements[aid] = _muted_line(aid, x)

    append_events(path, new_events)
    out = replace_segments(text, replacements) if replacements else text
    return out, new_events, notes


def _snoozed_label(x: dict) -> str:
    if x.get("snoozed_until") == "asked":
        return "snoozed until you ask"
    return f"snoozed until {x['snoozed_until']}" if x.get("snoozed_until") else "-"


def report_lines(root: Path) -> list[str]:
    path = ledger_path(root)
    events, problems = read_events(path)
    lines = []
    if not events and not problems:
        rel = path.relative_to(root)
        return [f"advisory ledger: N/A — no ledger at {rel}; nothing has been recorded yet"]
    lines.extend(f"advisory ledger: {p} (skipped, not discarded)" for p in problems)
    st = state(events)
    sessions = sum(1 for e in events if e.get("kind") == "seen")
    lines.append(f"advisory ledger: {sessions} session(s) recorded, {len(st)} advisory id(s) seen")
    lines.append(
        "id | seen | cleared | still_firing | clear_rate | streak_days | muted_since | ruling"
    )
    for aid, x in sorted(st.items(), key=lambda kv: (-len(kv[1]["streak_days"]), kv[0])):
        settled = x["cleared"] + x["still_firing"]
        clearable_rate = f"{x['cleared'] / settled:.2f}" if settled else "-"
        rate = "n/a" if aid in UNCLEARABLE else clearable_rate
        lines.append(
            f"{aid} | {x['seen']} | {x['cleared']} | {x['still_firing']} | {rate} | "
            f"{len(x['streak_days'])} | {x['muted_since'] or '-'} | "
            f"{x['ruling'] or _snoozed_label(x)}"
        )
    seen_unclearable = sorted(a for a in st if a in UNCLEARABLE)
    if seen_unclearable:
        lines.append(
            "clear_rate n/a: " + ", ".join(seen_unclearable) + " — a permanent record of a past "
            "state, not a defect awaiting a fix. The emitting check says not to backfill it; a "
            "0.00 here would read as neglect and invite falsifying the record."
        )
    firing = [a for a, x in st.items() if len(x["streak_days"]) >= MUTE_DAYS]
    if firing:
        lines.append(
            f"{len(firing)} advisory id(s) at or past the {MUTE_DAYS}-day mute threshold: "
            + ", ".join(sorted(firing))
        )
    return lines


def today_iso() -> str:
    """Today for rulings, snoozes and streaks: MYCELIUM_TODAY when set to a YYYY-MM-DD date, else
    the machine's UTC date (v0.253.4). The E2E harness runs a simulated calendar ahead of the
    machine's, so a snooze "until 12 October" given in that world never expired and the item it
    silenced never came back (run 25). Unset outside a harness, where nothing changes."""
    v = os.environ.get("MYCELIUM_TODAY", "")
    if v:
        try:
            return date.fromisoformat(v).isoformat()
        except ValueError:
            pass  # a malformed override is ignored: the real date is always safe
    return datetime.now(tz=timezone.utc).date().isoformat()


def _item_session(root: Path, aid: str) -> str:
    """The session the open next item was shown in, when it is the item being ruled (v0.285.0):
    what that session wrote was in front of the ruling, so it does not wake a snooze."""
    try:
        st = json.loads((root / ".claude" / "state" / "next-item.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return ""  # no open item recorded: every later write counts, the conservative reading
    return str(st.get("session") or "") if isinstance(st, dict) and st.get("id") == aid else ""


def rule(  # noqa: PLR0913, PLR0917 — a CLI verb with one argument per flag
    root: Path, aid: str, ruling: str, note: str, today: str, until: str = ""
) -> str:
    if ruling not in RULINGS:
        return f"advisory ledger: ruling must be one of {', '.join(RULINGS)}"
    if ruling == "snooze" and not until:
        return "advisory ledger: snooze needs --until YYYY-MM-DD or --until asked"
    if ruling == "snooze" and until == "asked" and aid.startswith(DONE_TO_BE_ANSWERED):
        return (f"advisory ledger: refused. {aid} cannot be snoozed until asked: the evidence it "
                "waits on arrives only once it is done, so nothing would ever ask. Snooze it to a "
                "date (--until YYYY-MM-DD), or drop it with the reason.")
    ev = {"kind": "ruled", "id": aid, "date": today, "ruling": ruling, "note": note,
          "ts": datetime.now(tz=timezone.utc).isoformat(timespec="seconds"),
          "session": _item_session(root, aid)}
    if until:
        ev["until"] = until
    append_events(ledger_path(root), [ev])
    tail = f" until {until}" if until else ""
    return f"advisory ledger: {aid} ruled {ruling}{tail} on {today}"


# ---------------------------------------------------------------- cli


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(
        description="Count whether anything follows an advisory; mute what nothing follows."
    )
    ap.add_argument("verb", choices=("settle", "report", "rule"))
    ap.add_argument("--project-dir", type=Path, default=Path("."))
    ap.add_argument("--session", default="")
    ap.add_argument("--today", default=today_iso())
    ap.add_argument("--id", default="")
    ap.add_argument("--ruling", default="")
    ap.add_argument("--note", default="")
    ap.add_argument("--until", default="",
                    help="for --ruling snooze: silent until this date, or `asked` (until you rule)")
    args = ap.parse_args(argv)
    root = args.project_dir.resolve()

    if args.verb == "settle":
        text = sys.stdin.read()
        if not (root / ".claude").is_dir():
            print(text, end="")
            print(
                f"\nadvisory ledger: N/A — no .claude directory under {root}; "
                "text passed through unrecorded.",
                end="",
            )
            return 0
        try:
            out, _, notes = settle(root, args.session or "unknown", text, args.today)
        except Exception as e:  # noqa: BLE001 — SPEAKS: the hook never goes quiet because its ledger did
            print(text, end="")
            print(
                f"\nadvisory ledger could not run ({type(e).__name__}: {e}); "
                "advisories passed through unrecorded.",
                end="",
            )
            return 0
        print(out, end="")
        for n in notes:
            print("\n" + n, end="")
        return 0
    if args.verb == "report":
        for line in report_lines(root):
            print(line)
        return 0
    if not args.id or not args.ruling:
        print(f"advisory ledger: rule needs --id and --ruling {'|'.join(RULINGS)}")
        return 2
    msg = rule(root, args.id, args.ruling, args.note, args.today, args.until)
    print(msg)
    # A refusal exits 2 (v0.280.0): it printed and exited 0 before, so a caller that checked the
    # status read an unrecorded ruling as recorded.
    return 0 if " ruled " in msg else 2


if __name__ == "__main__":
    sys.exit(main())
