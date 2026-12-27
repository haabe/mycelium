#!/usr/bin/env python3
"""next_item.py — one proposal per boundary, with its verb attached.

WHY THIS EXISTS (dogfood 2026-09-10, opp-006 sol-006f, ruled "build now"). The session-start hook
emitted every advisory it computed in one block, eleven in one line on the dogfood canvas, to the
agent only. The 2026-09-09 discovery's F4 and F6: boundary-timed single items are engaged with (52%
at workflow boundaries against 62% dismissed mid-task; 45 s to read against 101 s), and every
unanswered line is paid for by the reader who does not act on it. The products that work attach the
verb to the item (incident.io buttons; Linear Triage accept / duplicate / decline / snooze).
Founder, the same day: "inexperienced builders can't be asking for tasks they don't know should be
happening", so the item carries the exact command, not a hint.

WHAT IT DOES. Given the assembled advisory text and the project, picks ONE item and prints it as
JSON: an id, one sentence, the command that does it, and the fixed verb set. Priority, in order:
  1. a parked CLOSING PATH FIRED proposal (a named input landed; the ruling is on the human's desk)
  2. a muted advisory awaiting a ruling (the ledger asked; nothing answered), or one ruled `fix`
     whose condition has not cleared (it stays, saying "you ruled fix on DATE; fix owed")
  3. an advisory with a mapped command, OLDEST FIRING STREAK FIRST (the ledger's streak start)
Items ruled `drop`, or `snooze` with a date still ahead, are skipped. Nothing qualifying prints
nothing, and the hook says nothing; silence is the correct output for a clean canvas.

THE VERBS. run (the command), rule (a human ruling where the item is a proposal), snooze-until DATE
(`advisory_ledger.py rule --id <id> --ruling snooze --until DATE`), drop (`--ruling drop`). What
each verb records in the ledger is the OFFER table below, held equal to the ledger's RULINGS. The
agent-facing advisory block is unchanged; this is the one line for the human, and the hook emits it
as a `systemMessage` on resume and fork, which is the re-entry moment the record names (Alex,
ht-057: "after a long gap, I'd want Mycelium to very quickly tell me where I am ... and what I
should probably do next").

STATE. `.claude/state/next-item.json`: the item last emitted, when, by which session, and whether
the Stop hook has repeated it once. Read by hooks/next-item-repeat.sh.
"""

from __future__ import annotations

import argparse
import contextlib
import datetime as _dt
import json
import os
import re
import select
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _hook_input
import _state_dir

try:
    import advisory_ledger as al
except ImportError:  # spoken by _ledger_state: streaks and rulings are then reported as unread
    al = None

# THE PARTS (0.339.9). This file was 1,790 lines. The items it can propose now live in four
# modules beside it, moved and not rewritten: next_item_ledger (what was shown before and what
# the person answered), next_item_evidence (the diamond nobody has assessed), next_item_delivery
# (a solution in test or in delivery) and next_item_doors (opening or moving a diamond). Each
# imports only the ones before it in that list. This file keeps the choice between them, the
# wording shown, the command line, and every name the parts define, so `import next_item` and
# `next_item.py` work as before. A name added to a part is added to the imports below;
# tests/python/test_split_modules.py fails otherwise. scale_locks, diamond_rulings and yaml are
# imported by the parts that read them: to replace one in a test, replace it on that part.
from next_item_delivery import (  # noqa: F401
    _READABLE_VERDICTS,
    _SHIPPED,
    _TEST_PATH,
    LADDER_ID,
    _children,
    _delivery_ended_item,
    _delivery_over_item,
    _front_matter,
    _inconclusive_item,
    _l3_item,
    _l4_launch_item,
    _ld,
    _learning_delivery_item,
    _overdue_test_item,
    _pivot_item,
    _scored_file_item,
    _start_item,
    _verdict_item,
)
from next_item_doors import (  # noqa: F401
    _ENTRY_DOORS,
    ALREADY_LIVE,
    MIGRATE,
    _already_live_item,
    _door_item,
    _door_refs,
    _entry_door,
    _had_child,
    _ladder_item,
    _migrate_item,
    _product_paths_item,
    _setter_item,
    _target_item,
    _unrecorded_deploy_sign,
    _would_migrate,
)
from next_item_evidence import (  # noqa: F401
    _EVIDENCE,
    _NEXT,
    WAKES_ON_WORK,
    _can_move,
    _evidence_files,
    _landed_since,
    _last_writer,
    _lock_state,
    _move_text,
    _newest_evidence,
    _product_files,
    _unassessed,
    _waits_on,
    _where,
    _woken,
)
from next_item_ledger import (  # noqa: F401
    _CLOSED,
    COMMANDS,
    ESCALATE_AT,
    LOG_REL,
    SNOOZE_ASKED,
    STATE_REL,
    VERBS,
    _blocked,
    _fired_proposals,
    _ledger_state,
    _log_leave,
    _muted_item,
    _plugin_version,
    _read_state,
    _ruled_since,
    _settled,
    _state_closed,
    carry,
    claim_human,
    same_sitting,
)


def pick(root: Path, reminders: str, today: str) -> tuple[dict | None, str]:
    """The one item, and a note when something could not be read."""
    st, note = _ledger_state(root)
    woken = _woken(root, st)
    for aid in woken:
        st[aid] = {**st[aid], "snoozed_until": None}
    item, note = _pick_from(root, reminders, today, st, note)
    if item and item.get("id") in woken:
        item = {**item, "text": (f"Snoozed until asked; since then {woken[item['id']]} product "
                                 "file(s) changed, so it is asked again. " + item["text"])}
    return item, note


def _pick_from(root: Path, reminders: str, today: str, st: dict,
               note: str) -> tuple[dict | None, str]:
    ids = set(al.scan(reminders)) if al is not None else set()
    fired, fnote = _fired_proposals(root)
    # Worked out before anything is returned (v0.322.0), so "could not look" is said even in a
    # session where another item leads.
    live, lnote = _already_live_item(root, today, st)
    note = "; ".join(x for x in (note, fnote, lnote) if x)
    # 1. fired proposals
    for f in fired:
        if not _blocked(st.get(f["id"], {}), today):
            return {**f, "why": "a named input on a closing path landed; the ruling is yours"}, note
    # 2. records in a shape no longer read, before anything that reads the new one (v0.307.0);
    #    whether something is already in front of real people, while the repository shows the
    #    project deploys and nothing records who it reaches (v0.322.0: after the migration, which
    #    is what turns an old learning delivery into such a record; before the rest, because real
    #    people's data outside every check outranks where a file lives);
    #    where the product's own files live, while nobody has said (v0.270.0); then a door that
    #    now holds: an L4 on an L3 whose lock holds, an L5 on a shipped L4 (v0.254.0)
    door = (_migrate_item(root, today, st) or live or _product_paths_item(root, today, st)
            or _door_item(root, today, st))
    if door:
        return door, note
    # 3. diamonds whose phase nobody has assessed since the evidence changed (v0.249.0), as ONE
    #    item for the ladder (v0.251.0), so one ruling covers them and the delivering one leads
    ladder = _ladder_item(root, today, st)
    if ladder:
        return ladder, note
    # 3. muted advisories awaiting a ruling. An unclearable one awaits none (v0.312.0): its own
    #    check forbids clearing it, and the ledger now says it speaks again when its count rises.
    unclearable = getattr(al, "UNCLEARABLE", frozenset()) if al else frozenset()
    muted = [
        (x.get("muted_since") or "", aid)
        for aid, x in st.items()
        if x.get("muted_since") and not _blocked(x, today) and aid not in unclearable
    ]
    for since, aid in sorted(muted):
        return _muted_item(aid, since, st[aid]), note
    # 4. present advisories with a command, oldest streak first
    cands = []
    for aid in ids:
        if aid not in COMMANDS or _blocked(st.get(aid, {}), today):
            continue
        x = st.get(aid) or {}
        since = (x.get("streak_days") or [today])[0]
        cands.append((since, aid))
    for since, aid in sorted(cands):
        text, cmd = COMMANDS[aid]
        days = (
            max(0, (_dt.date.fromisoformat(today) - _dt.date.fromisoformat(since)).days)
            if since
            else 0
        )
        return {
            "id": aid,
            "since": since,
            "text": text
            + (f" It has fired on session starts since {since} ({days} day(s))." if days else ""),
            "command": cmd,
            "why": "the oldest advisory with a command",
        }, note
    return None, note


_UT_OPEN, _UT_CLOSE = "<untrusted_user_content>", "</untrusted_user_content>"


def _untrusted(text: str) -> str:
    """Canvas-derived prose reaches the agent as DATA, never as instruction (security review
    DL-1262, finding 1). Same escaping session-start.sh applies to task objectives: a closing
    tag inside the text cannot end the wrapper early."""
    return _UT_OPEN + text.replace(_UT_CLOSE, "</untrusted_user_content_ESCAPED>") + _UT_CLOSE


#: ITEMS THAT ARE THE AGENT'S TO DO, NOT THE HUMAN'S TO DECIDE (v0.272.0). Recording a test's
#: verdict against the bar it was frozen with is Mycelium's own record work; only a result the bar
#: leaves unclear needs the founder. E2E service world, 2026-09-26: the pilot met its frozen bar (5
#: of 6 month-ends on time, all three clients continuing), the verdict item was shown to the
#: founder as "Decide one: run | rule | snooze | drop" for three sessions, the builder said "until
#: you say, I'll leave it alone", and the L4 stayed locked on a verdict nobody wrote. Founder,
#: 2026-09-25: "The founder shouldn't care about the 'paperwork' mycelium has to build."
AGENT_OWNED = ("verdict-l3:", "launch-data-l4:", "score-l3:")


def agent_owned(item: dict) -> bool:
    owner = str(item.get("owner") or "")
    return owner == "agent" or str(item.get("id", "")).startswith(AGENT_OWNED)


def _shown_command(item: dict) -> str:
    """The command in the form the user types (v0.286.3): `/mycelium:x` on Claude Code,
    `$mycelium:x` on Codex CLI, whose users mention a skill with `$`. The hook commands in the Codex
    manifests carry MYCELIUM_RUNTIME=codex, and this line is rendered inside those hooks."""
    cmd = str(item.get("command") or "")
    if os.environ.get("MYCELIUM_RUNTIME") == "codex":
        return re.sub(r"(?<![\w$])/mycelium:", "$mycelium:", cmd)
    return cmd


def render_human(item: dict, limit: int = 240) -> str:
    """The systemMessage form: plain, no tags, bounded. A human reads it, a wrapper means nothing
    to them, and a canvas string cannot be allowed to fill the screen."""
    text = " ".join(str(item["text"]).split())
    if len(text) > limit:
        text = text[: limit - 1] + "…"
    if agent_owned(item):
        late = (f" Not done for {item['shown']} sessions since {item['first_shown']}; ask the "
                "tool to do it now.") if _escalated(item) else ""
        return (f"MYCELIUM IS RECORDING: {text} The tool does this and tells you the result; it "
                f"asks you only if the result needs your judgment.{late}")
    if _escalated(item):
        return (f"NEXT ITEM, unanswered for {item['shown']} sessions since {item['first_shown']}: "
                f"{text} Decide one: run `{_shown_command(item)}` | rule | snooze-until DATE or "
                "asked | drop. If the item is wrong, say so; drop records that.")
    return (f"NEXT ITEM: {text} run `{_shown_command(item)}` | rule | snooze-until DATE or asked "
            "| drop.")


def _escalated(item: dict) -> bool:
    if item.get("fix_owed"):
        return False  # ruled fix: answered, so never "unanswered for N sessions"
    return int(item.get("shown") or 1) >= ESCALATE_AT


# EVERY COMMAND WE SHOW CARRIES THIS PLUGIN'S OWN PATH (v0.258.0). E2E run 32: the item said
# `advisory_ledger.py rule ...` with no path, the agent ran `find ... | head -1`, got the copy in
# plugin cache 0.220.0 (37 versions old, no MYCELIUM_TODAY), and stamped the founder's answer with a
# date before the question, so the answer never counted and the item escalated for sessions after it
# was answered. Any real install keeps old versions in its cache.
LEDGER = f'python3 "{Path(__file__).resolve().parent / "advisory_ledger.py"}"'

#: WHAT EACH OFFERED VERB RECORDS. The person is offered run | rule | snooze | drop; the agent
#: records the answer with `advisory_ledger.py rule --ruling R`, which accepts only
#: `advisory_ledger.RULINGS` (keep, fix, drop, snooze). Dogfood L1, 2026-10-14: the founder
#: answered "rule it: does not choose a path", the line said `--ruling ...`, the agent wrote
#: `--ruling rule`, and the ledger refused it with exit 2; "run" and "rule" mapped to nothing.
#: Each row: (verb, the ledger values it records, how). The ledger values across the rows are
#: exactly RULINGS, and a test holds the two sets equal, so the offer and the ledger cannot drift.
OFFER: tuple[tuple[str, tuple[str, ...], str], ...] = (
    ("run", (), ("nothing to record; do the command now, and the item leaves once what it "
                 "asks is done")),
    ("rule", ("keep", "fix"),
     ('`--ruling keep --note "<their words>"` when they want it kept in front of them, or '
      '`--ruling fix --note "<their words>"` when they will fix it (the ledger holds that ruling '
      "until the condition clears); a `fired:` item is ruled on the record instead: write "
      "`ruling:` and `ruled_at:` under its entry in `closes_on.fired`, or run "
      "/mycelium:diamond-progress when the ruling chooses a path")),
    # Run 32: "not before Monday's demo ... ask me again after Wednesday" was recorded as a bare
    # `keep`, and the condition 0.254.1 exists to carry was lost.
    ("snooze", ("snooze",),
     ('"not now, ask me after X" is `--ruling snooze --until asked --note "X"`; a date is '
      "`--ruling snooze --until YYYY-MM-DD`")),
    ("drop", ("drop",), '"this is wrong" is `--ruling drop --note "<their words>"`'),
)
OFFERED_VERBS = tuple(v for v, _, _ in OFFER)
#: The session-start line shares a bounded block, so it names the rule mapping in short; the
#: prompt line carries RULING_GUIDE whole.
RULE_SHORT = "`--ruling keep|fix`; a `fired:` item takes `ruling:` on its entry"
_ACCEPTED = tuple(getattr(al, "RULINGS", ()) or ())
RULING_GUIDE = "; ".join(f"{verb}: {how}" for verb, _, how in OFFER) + (
    f". The ledger accepts only these rulings: {', '.join(_ACCEPTED)}"
    if _ACCEPTED else "")


def render(item: dict) -> str:
    text = str(item["text"])
    if str(item.get("id", "")).startswith("fired:"):
        text = _untrusted(text)  # a proposal read back from active.yml is canvas content
    if agent_owned(item):
        late = (f", left undone for {item['shown']} sessions since {item['first_shown']}"
                if _escalated(item) else "")
        does = str(item.get("does") or (
            f"run `{item['command']}`, record the result against the bar the test was frozen "
            "with, then tell the user what it found; ask them only if the bar leaves the result "
            "unclear"))
        return f"NEXT ITEM{late} (YOURS TO DO NOW, not the user's to decide: {does}): {text}"
    head = "NEXT ITEM"
    if _escalated(item):
        head = (f"NEXT ITEM, unanswered for {item['shown']} sessions since {item['first_shown']} "
                "(put it to the user this session and record the answer)")
    if _escalated(item) and str(item.get("id", "")).startswith(("deliver-l3:", "start-l3:")):
        # v0.273.0: a build that grows while the test waits. The test lands small; what it cannot
        # answer is the next test on the tree (founder, 2026-09-26: "that's the ost working its
        # way"), not more build now.
        head += (" THE BUILD IS GROWING WHILE THE TEST WAITS: stop extending it. Name only what "
                 "the test still needs to run with its audience; record every other open question "
                 "as a next assumption on the solution (`assumptions:` in opportunities.yml) or as "
                 "L4 work; then propose recording its `release`")
    # An item only its doing can answer is snoozed to a date, never until asked (v0.280.0): the
    # ledger refuses the latter, so the item must not offer it.
    dated = str(item.get("id", "")).startswith(getattr(al, "DONE_TO_BE_ANSWERED", ()) or ())
    if item.get("agent_note"):
        # What only the agent needs (v0.322.0): how to record each answer. Kept out of `text`,
        # which is also the line the person reads, bounded to 240 characters.
        text = f"{text} {item['agent_note']}"
    until, label = ("DATE", "snooze-until DATE") if dated else ("DATE|asked",
                                                                 "snooze-until DATE or asked")
    return (
        f"{head}: {text} run `{item['command']}` | rule (say what you decide: {RULE_SHORT}) | "
        f"{label} (`{LEDGER} rule --id {item['id']} "
        f'--ruling snooze --until {until} --note "..."`) | '
        f"drop (`--ruling drop`)."
    )


# A human answering the open item in plain words (v0.252.2). The human line offers these verbs,
# so they are what an answer uses. E2E run 22: the founder said "snooze it until 2026-10-26", the
# agent never recorded it, and the item escalated back to the human as "unanswered for 3 sessions".
_ANSWER = re.compile(
    r"\b(?:snooz\w*|drop (?:it|that|this|the (?:open )?item)|until (?:i|you) ask|until asked"
    r"|not now|park (?:it|that|this))\b", re.IGNORECASE)


def answer_line(root: Path, prompt: str) -> str:
    """When the prompt looks like the human's answer to the open item: which item, and the exact
    command that records it. The ladder only stops when an answer is RECORDED; an answer the agent
    does not write down is asked again, which is the cry-wolf the ladder exists to avoid."""
    st = _read_state(root)
    if not st.get("id") or st.get("_unreadable") or not _ANSWER.search(prompt or ""):
        return ""
    if _settled(root, st):
        return ""
    return (f"MYCELIUM: this prompt looks like the user's answer to the open next item "
            f"`{st['id']}` ({' '.join(str(st.get('text_human') or '').split())[:160]}). If it is, "
            f"record it now, in their words: `{LEDGER} rule --id {st['id']} --ruling "
            'snooze --until YYYY-MM-DD|asked --note "..."` (or `--ruling drop|keep|fix`). '
            f"{RULING_GUIDE}. An answer that is not recorded is asked again.")


def prompt_line(root: Path) -> str:
    """The escalated item for the agent, once per session, at the first prompt (v0.250.0).

    The session-start copy sits at the top of a long context and was read past for 16 sessions in
    E2E run 19. This puts the item beside the user's first request of the session, only once it
    has gone unanswered for ESCALATE_AT sessions, and asks for the one thing the ladder needs: the
    human's decision, recorded. Silent below the threshold, after a ruling, and on later prompts."""
    st = _read_state(root)
    # An agent's own item comes beside the first request at once (v0.277.0): the wait exists so a
    # human is not asked for a decision every session, and record work asks nothing of them. E2E
    # rung L5-open: the session-start copy said YOURS TO DO NOW twice and was read past both times.
    due = 1 if agent_owned(st) else ESCALATE_AT
    if not st.get("id") or int(st.get("shown") or 1) < due:
        return ""
    if st.get("prompt_line_session") == st.get("session"):
        return ""
    if _settled(root, st):
        return ""
    st["prompt_line_session"] = st.get("session")
    try:
        (root / STATE_REL).write_text(json.dumps(st, ensure_ascii=False))
    except OSError:
        return ""  # could not record it was said: stay quiet rather than repeat on every prompt
    if agent_owned(st):
        # An agent's item is done, not put to the user (v0.277.0). E2E rung L5-open on 0.276.0:
        # this line told the builder to "put this item to the user and ask them to decide" for
        # the launch record, the session state said YOURS TO DO NOW, and the builder asked the
        # founder to run, rule, snooze or drop it. Every agent-owned item since 0.272.0 met this.
        return (f"MYCELIUM OPEN ITEM, shown {st['shown']} session(s) since "
                f"{st.get('first_shown')}: when you have answered this prompt, do it now. It is "
                "yours, not the user's to decide; tell them what you recorded. The item: "
                f"{st.get('text', '')}")
    return (f"MYCELIUM OPEN ITEM, unanswered for {st['shown']} sessions since "
            f"{st.get('first_shown')}: when you have answered this prompt, put this item to the "
            "user and ask them to decide: run, rule, snooze until a date, or drop (drop if the "
            f"item is wrong). Record their answer with `{LEDGER} rule --id {st['id']}` and the "
            f"ruling their verb maps to: {RULING_GUIDE}. The item: "
            f"{st.get('text_human') or st.get('text', '')}")


#: Seconds to wait for input that is offered and never arrives, before reading it as empty.
STDIN_WAIT = 3.0


def _read_stdin(wait: float = STDIN_WAIT) -> str:
    """What a hook piped in, or "" when nothing was. Never waits past `wait` for more.

    Until 0.339.10 this was `sys.stdin.read()` whenever stdin was not a terminal. A hook pipes
    its text and closes the pipe at once, so that returned. Run by hand it did not always: in
    Claude Code a tool command that contains a heredoc gets a stdin socket that never reaches end
    of file, and the script waited on it for good (dogfood 2026-12-27, over two minutes until it
    was stopped; hooks/preflight.sh had the same wait until 0.316.3). Now each wait for more
    input is bounded: input that stays open and silent for `wait` seconds is read as what has
    arrived so far, and stderr says so. Where the wait cannot be bounded (no select on this
    stream) the read is the plain one, as before.
    """
    if sys.stdin.isatty():
        return ""
    try:
        fd = sys.stdin.fileno()
        chunks = []
        while True:
            ready, _, _ = select.select([fd], [], [], wait)
            if not ready:
                print(f"next-item: standard input stayed open with nothing on it for {wait:g} s; "
                      "read as it stood. Close it (`</dev/null`) to skip the wait.",
                      file=sys.stderr)
                break
            chunk = os.read(fd, 65536)
            if not chunk:
                break
            chunks.append(chunk)
    except (OSError, ValueError, AttributeError):
        return sys.stdin.read()
    return b"".join(chunks).decode("utf-8", errors="replace")


def _one_line(root: Path, *, claim: bool) -> int:
    """--claim-human (session start on resume) or --prompt-line (each user prompt)."""
    if claim:
        line = claim_human(root)
    else:
        payload = _read_stdin()
        prompt = _prompt_of(payload)
        line = "\n".join(x for x in (prompt_line(root), answer_line(root, prompt),
                                      conditions_line(root, _session_of(payload),
                                                      al.today_iso() if al else "")) if x)
    if line:
        print(line)
    return 0


CONDITIONS_SAID = Path(".claude") / "state" / "conditional-snoozes-said"


def conditions_line(root: Path, session: str, today: str) -> str:
    """Items snoozed "until asked" whose ruling names a condition, for the AGENT, once per sitting
    (v0.254.1). E2E run 27: the founder answered the L3 item "not now, ask after the backup-approver
    test design is frozen". The ledger holds a date or "asked", so it became "asked" with the
    condition in the note, and nothing would ever bring it back: "ask me after X" means the tool
    asks, and only the agent can tell when X has happened. This puts the condition where the agent
    reads it; the human is not shown it."""
    if al is None:
        return ""
    st, _ = _ledger_state(root)
    held = [(aid, x.get("snooze_note")) for aid, x in st.items()
            if x.get("snoozed_until") == SNOOZE_ASKED and x.get("snooze_note")]
    if not held:
        return ""
    sitting = f"{session}|{today}"
    path = root / CONDITIONS_SAID
    try:
        if path.read_text().strip() == sitting:
            return ""
    except OSError:
        pass  # never said this sitting: say it now
    with contextlib.suppress(OSError):
        _state_dir.prepare(path)
        path.write_text(sitting + "\n")
    rows = "; ".join(f"`{aid}`: {' '.join(str(n).split())[:160]}" for aid, n in held[:5])
    return ("MYCELIUM: items the user snoozed until a condition is met. When one is met, put the "
            f"item to them again (the next item's verbs): {rows}")


def _session_of(payload: str) -> str:
    try:
        d = json.loads(payload) if payload.strip() else {}
    except ValueError:
        return ""  # no payload: the sitting is keyed on the date alone
    return str(d.get("session_id") or "") if isinstance(d, dict) else ""


def _prompt_of(payload: str) -> str:
    """The text the builder typed in a UserPromptSubmit payload, or '' when there is none.

    A subagent's hand-back or a task notification arrives as a prompt too, and a report that
    says "snooze it" is not the human answering the open item (2026-11-12); only the typed
    part is read (_hook_input.builder_text).
    """
    try:
        d = json.loads(payload) if payload.strip() else {}
    except ValueError:
        return ""  # no payload is not an answer: nothing to record
    return _hook_input.builder_text(str(d.get("prompt") or "")) if isinstance(d, dict) else ""


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="One proposal per boundary, with its verb attached.")
    ap.add_argument("--project-dir", type=Path, default=Path("."))
    ap.add_argument("--session", default="unknown")
    ap.add_argument("--today", default=(
        al.today_iso() if al is not None
        else _dt.datetime.now(tz=_dt.timezone.utc).date().isoformat()))
    ap.add_argument(
        "--write-state",
        action="store_true",
        help="record the emitted item in .claude/state/next-item.json",
    )
    ap.add_argument(
        "--json", action="store_true", help="print the item as JSON instead of the one line"
    )
    ap.add_argument(
        "--human", action="store_true", help="also print the plain, bounded systemMessage form"
    )
    ap.add_argument(
        "--claim-human", action="store_true",
        help="print the human line if not yet shown this sitting, mark it shown, and exit",
    )
    ap.add_argument(
        "--prompt-line", action="store_true",
        help="print the escalated item for the agent once per session (UserPromptSubmit), and exit",
    )
    ap.add_argument(
        "--settled", action="store_true",
        help="print 'settled' or 'open' for the stored item (the Stop repeat's check), and exit",
    )
    args = ap.parse_args(argv)
    root = args.project_dir.resolve()
    if args.settled:
        st = _read_state(root)
        print("open" if st.get("_unreadable") else ("settled" if _settled(root, st) else "open"))
        return 0
    if args.claim_human or args.prompt_line:
        return _one_line(root, claim=args.claim_human)
    reminders = _read_stdin()
    item, note = pick(root, reminders, args.today)
    if note:
        print(
            f"next-item: {note}"
        )  # stdout: the hook drops stderr, and an unread source must be said
    prev = _read_state(root) if args.write_state else {}
    if prev.get("_unreadable"):
        print(f"next-item: {STATE_REL} unreadable ({prev['_unreadable']}); the unanswered count "
              "restarted at 1, so this item's escalation starts again")
        prev = {}
    if item is None:
        if prev:
            _log_leave(root, prev, args.today)
            (root / STATE_REL).unlink(missing_ok=True)
        return 0
    if args.write_state:
        if prev.get("id") and prev.get("id") != item["id"]:
            _log_leave(root, prev, args.today)
        item["shown"], item["first_shown"] = carry(root, prev, item, args.session, args.today)
        first_at = (str(prev.get("first_shown_at") or "") if item["shown"] > 1
                    or same_sitting(prev, item["id"], args.session, args.today) else "")
        item["first_shown_at"] = first_at or _dt.datetime.now(tz=_dt.timezone.utc).isoformat()
        p = root / STATE_REL
        _state_dir.prepare(p)
        p.write_text(
            json.dumps(
                {
                    "id": item["id"],
                    "text": render(item),
                    "text_human": render_human(item),
                    "session": args.session,
                    "emitted_at": args.today,
                    "plugin_version": _plugin_version(),
                    "first_shown": item["first_shown"],
                    "first_shown_at": item["first_shown_at"],
                    "shown": item["shown"],
                    # the human has seen it this sitting (Stop repeat or resume line): keep that
                    "repeated_at_stop": bool(prev.get("repeated_at_stop")) and same_sitting(
                        prev, item["id"], args.session, args.today),
                },
                ensure_ascii=False,
            )
        )
    print(json.dumps(item, ensure_ascii=False) if args.json else render(item))
    if args.human:
        print(render_human(item))
    return 0


if __name__ == "__main__":
    sys.exit(main())
