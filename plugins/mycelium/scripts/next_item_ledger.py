"""What was shown before and what the person answered: the saved item, the ladder of repeat
showings, snoozes and mutes, and the proposals a closing path fired.

Part of next_item.py, which imports every name here; callers go through next_item.
Split out in 0.339.9, text unchanged.
"""
from __future__ import annotations

import contextlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
try:
    import _yaml_load  # the C parser when PyYAML has one (0.339.4)
    import yaml
except ImportError:  # spoken by _fired_proposals: fired proposals are then reported as unread
    yaml = None
try:
    import advisory_ledger as al
except ImportError:  # spoken by _ledger_state: streaks and rulings are then reported as unread
    al = None


#: advisory id -> (one-sentence item, command). Ids are advisory_ledger.py signature ids.
COMMANDS: dict[str, tuple[str, str]] = {
    "bvssh-overdue": ("The BVSSH health check is overdue.", "/mycelium:bvssh-check"),
    "bvssh-never-assessed": ("BVSSH health has never been assessed.", "/mycelium:bvssh-check"),
    "bvssh-orphan-assessments": (
        "BVSSH assessments sit in the log and not on the canvas.",
        "/mycelium:bvssh-check",
    ),
    "delivery-metrics-stale": ("Delivery metrics are stale.", "/mycelium:metrics-pull"),
    "ai-tool-metrics-stale": ("AI-tool metrics are stale.", "/mycelium:metrics-pull"),
    "metrics-never-measured": (
        "Delivery metrics have never been measured.",
        "/mycelium:dora-check",
    ),
    "open-human-tasks": ("Open human tasks are waiting on a read.", "/mycelium:log-evidence"),
    "reply-owed": ("Someone wrote and has not been answered.", "/mycelium:log-evidence"),
    "read-due": (
        "A pre-registered read fell due and is not recorded on its task.",
        "/mycelium:log-evidence",
    ),
    "corrections-to-cluster": (
        "Corrections have not been read against the cluster catalogue.",
        "/mycelium:corrections-audit",
    ),
    "decided-leaves-no-four-risks": (
        "Decided leaves carry no four-risks block.",
        "/mycelium:ost-builder",
    ),
    "shipped-leaves-no-ice": ("Shipped leaves carry no ICE score.", "/mycelium:ice-score"),
    "idle-opportunities": ("Open opportunities have no reader.", "/mycelium:canvas-health"),
    "runnable-never-run": (
        "A designed test can run from disk and never has.",
        "/mycelium:assumption-test",
    ),
    "diamonds-no-dod": ("A diamond has no outcome Definition of Done.", "/mycelium:define-done"),
    "reviews-overdue": (
        "A scheduled review is past its cadence.",
        "/mycelium:feedback-review",
    ),
    "outcome-check-due": ("A shipped diamond is due its outcome check.", "/mycelium:metrics-pull"),
    "outcome-signal-no-measure": (
        "A shipped diamond has a signal but no measure.",
        "/mycelium:define-done",
    ),
    "evidence-never-landed": (
        "Completed tasks have findings that never reached the canvas.",
        "/mycelium:log-evidence",
    ),
    "evidence-landing-regressed": (
        "Evidence landing regressed against the baseline.",
        "/mycelium:canvas-health",
    ),
    "stale-prose": (
        "A record carries prose that may have outlived the field beside it.",
        "/mycelium:canvas-health",
    ),
    "unchecked-handle": (
        "A public handle is cited as evidence with no note that anyone checked it.",
        "/mycelium:canvas-health",
    ),
    "source-class-fidelity": (
        "An evidence source is labelled external_human against its own text.",
        "/mycelium:canvas-health",
    ),
    "published-source-dead": (
        "A published record names a source file that is gone.",
        "/mycelium:canvas-health",
    ),
    "cycle-record-owed": ("Releases shipped with no cycle record.", "/mycelium:retrospective"),
    "cycle-never-recorded": ("No cycle has ever been recorded.", "/mycelium:retrospective"),
    "external-evidence-thin": ("External evidence is thin.", "/mycelium:handoff"),
    "external-evidence-all-desk": ("Every evidence source is desk-derived.", "/mycelium:handoff"),
    "brownfield-entry": ("This project has code and no discovery state.", "/mycelium:adopt"),
}
VERBS = ("run", "rule", "snooze-until", "drop")
STATE_REL = Path(".claude") / "state" / "next-item.json"
LOG_REL = Path(".claude") / "state" / "next-item-log.jsonl"
SNOOZE_ASKED = "asked"  # the open-ended snooze: until the human rules again

# THE LADDER (v0.250.0). E2E run 19: the agent had the same next item in its context for 16
# sessions and never acted, and the human line said the same words every session. Nothing
# counted, so nothing escalated. What the evidence says, and what each rung takes from it:
#   - identical repetition decays after the SECOND showing (Anderson et al., CHI 2015; each repeat
#     of one clinical alert cut acceptance odds ~30%, Ancker 2017), so a repeat carries new facts,
#     how long and how often it has gone unanswered, never the same words;
#   - an escalation ladder stops on acknowledgement (PagerDuty escalation policies), so ANY ruling
#     on the id resets the count, and an item re-escalates only if it goes unanswered again;
#   - an explicit choice beats a glance and a hard stop harms (Bravo-Lillo, SOUPS 2014; Carroll,
#     QJE 2009; Strom 2010), so past the threshold the item asks for a decision and blocks nothing;
#   - boundaries, not mid-task (Iqbal & Bailey, CHI 2008; dogfood 2026-09-09 F4), so the agent's
#     copy arrives once, at the first prompt of a session, beside the request;
#   - an LLM agent does not habituate across sessions (fresh context each time); it ranks a line at
#     the top of a long context below the request (Liu et al., TACL 2024). So the agent's rung is
#     placement and an instruction to put the item to the human. That part is a HYPOTHESIS: no
#     study covers it, and the E2E harness is where it is measured.
# ESCALATE_AT = 3: the first showing after the second, where the decay is measured. A judgement,
# not a finding; next-item-log.jsonl records shown-count per item so it can be tuned on response.
ESCALATE_AT = 3


def _plugin_version() -> str:
    """This release's version, from the manifest beside this script ("" if unreadable)."""
    try:
        man = Path(__file__).resolve().parents[1] / ".claude-plugin" / "plugin.json"
        return str(json.loads(man.read_text(encoding="utf-8")).get("version") or "")
    except (OSError, ValueError):
        return ""


def _settled(root: Path, st: dict) -> bool:
    """True when the stored item must not be offered again (v0.288.1). Every reader of the stored
    state goes through this, so the live picker's rules and the stored item's cannot drift.

    The dogfood repo's state was written on 2026-09-24 by 0.254.1 and never rewritten (session start
    writes it; a compact or a plugin update does not). Its item, fired:ht-046, was ruled in
    active.yml, which 0.287.1 taught the picker to honour; the readers checked only the ledger, so
    the prompt hook offered it twice on 2026-09-30 to messages that were not answers."""
    item_id = str(st.get("id") or "")
    if not item_id:
        return True
    current = _plugin_version()
    if current and st.get("plugin_version") != current:
        return True  # written by another release: its ids and rules may not exist in this one
    if _ruled_since(root, item_id, str(st.get("emitted_at") or "")):
        return True
    if item_id.startswith("fired:"):
        live, note = _fired_proposals(root)
        if not note and item_id not in {p["id"] for p in live}:
            return True  # ruled on the record, or gone from it
    return False


def _ruled_since(root: Path, item_id: str, since: str) -> bool:
    """True if the ledger holds a ruling on this id on or after `since` (an acknowledgement)."""
    try:
        lines = (root / ".claude" / "state" / "advisory-ledger.jsonl").read_text().splitlines()
    except OSError:
        return False  # no ledger: nothing was ruled, which is what the count then shows
    for line in lines:
        try:
            ev = json.loads(line)
        except ValueError:
            continue
        if (isinstance(ev, dict) and ev.get("kind") == "ruled" and ev.get("id") == item_id
                and str(ev.get("date", "")) >= since):
            return True
    return False


def same_sitting(prev: dict, item_id: str, session: str, today: str) -> bool:
    """One sitting = one session on one day (v0.250.1). A driver that resumes the session for
    every message (an Agent SDK app; the E2E harness) fires SessionStart:resume per message, and
    E2E run 20 showed the human the item twice per message. A resume on a LATER day is a new
    sitting: that is the re-entry moment the human line on resume exists for, and it counts toward
    escalation, since a long-lived session would otherwise never escalate (the ledger counts days
    for the same reason)."""
    return (prev.get("id") == item_id and prev.get("session") == session
            and prev.get("emitted_at") == today)


def carry(root: Path, prev: dict, item: dict, session: str, today: str) -> tuple[int, str]:
    """(sittings shown, first shown) for this item, counted since it was last answered.

    Answered = a ledger ruling on the id, OR (v0.250.2) the item's own action done since it was
    first shown: for a diamond-assessment item, the diamond assessed after `first_shown_at`. E2E
    run 21: an L3 moved discover -> develop in session 1, new evidence brought the same item back,
    and it was escalated as "unanswered for 3 sessions" in session 3. A false escalation is the
    cry-wolf the ladder exists to avoid (Breznitz 1984; Google SRE: every page actionable)."""
    item_id = item["id"]
    if prev.get("id") != item_id:
        return 1, today
    first = str(prev.get("first_shown") or prev.get("emitted_at") or today)
    if _ruled_since(root, item_id, first):
        return 1, today  # acknowledged: the ladder starts again
    done = str(item.get("assessed_at") or "")
    if done and done > str(prev.get("first_shown_at") or ""):
        return 1, today  # its action was taken after it was first shown: answered
    shown = int(prev.get("shown") or 1)
    return (shown if same_sitting(prev, item_id, session, today) else shown + 1), first


def claim_human(root: Path) -> str:
    """The human line, if the human has not been shown this item in this sitting; marks it shown.
    Used by session-start on resume and fork, so the Stop repeat does not say it a second time."""
    st = _read_state(root)
    if (not st.get("id") or st.get("_unreadable") or st.get("repeated_at_stop")
            or _settled(root, st)):
        return ""
    st["repeated_at_stop"] = True
    # An unwritable state still returns the line; at worst the Stop repeat says it once more.
    with contextlib.suppress(OSError):
        (root / STATE_REL).write_text(json.dumps(st, ensure_ascii=False))
    return str(st.get("text_human") or st.get("text") or "")


def _log_leave(root: Path, prev: dict, today: str) -> None:
    """When the item changes, record how the old one left and after how many showings, so the
    response rate per item can be read (Ray-Wilson et al., JAMIA 2026: fatigue is a sustained fall
    in response, and it can only be seen if response is recorded)."""
    if not prev.get("id"):
        return
    first = str(prev.get("first_shown") or prev.get("emitted_at") or today)
    row = {"id": prev["id"], "first_shown": first, "shown": int(prev.get("shown") or 1),
           "left": today, "outcome": "ruled" if _ruled_since(root, prev["id"], first) else "left"}
    try:
        with (root / LOG_REL).open("a", encoding="utf-8") as f:
            f.write(json.dumps(row) + "\n")
    except OSError:
        return  # the item itself is unaffected; only the response record misses one row


def _ledger_state(root: Path):
    """The advisory ledger's derived state, or {} when the ledger module is unavailable."""
    if al is None:
        return {}, "advisory ledger module unavailable; streaks and rulings unread"
    events, problems = al.read_events(al.ledger_path(root))
    return al.state(events), ("; ".join(problems) if problems else "")


def _blocked(x: dict, today: str) -> bool:
    if not x:
        return False
    if x.get("ruling") == "drop":
        return True
    su = x.get("snoozed_until")
    # "asked" (v0.251.0): snoozed until the human rules again. The ledger report still lists it.
    return bool(su) and (su == SNOOZE_ASKED or str(su) >= today)


def _muted_item(aid: str, since: str, x: dict) -> dict:
    """A muted advisory as the next item. One ruled `fix` stays in front of the person until its
    condition clears (founder ruling 2026-11-12, "Stays, says 'fix owed'"); its line says what was
    decided instead of asking for a ruling already on record, and it is never escalated as
    unanswered, since the ruling answered it (the ladder stops on acknowledgement)."""
    if x.get("ruling") == "fix":
        ruled = str(x.get("ruled_on") or "an unrecorded date")
        text, cmd = COMMANDS.get(aid, (f"Advisory {aid} still fires.", "/mycelium:canvas-health"))
        return {
            "id": aid,
            "since": since,
            "text": f"{text} You ruled fix on {ruled}; fix owed.",
            "command": cmd,
            "fix_owed": ruled,
            "why": f"you ruled fix on {ruled}; fix owed (the condition has not cleared)",
        }
    text, cmd = COMMANDS.get(
        aid, (f"Advisory {aid} is muted and awaits a ruling.", "/mycelium:canvas-health")
    )
    return {
        "id": aid,
        "since": since,
        "text": f"{text} It has been muted since {since} with no ruling.",
        "command": cmd,
        "why": "muted; the ledger asked for a ruling and none was recorded",
    }


def _fired_proposals(root: Path) -> tuple[list[dict], str]:
    """Parked CLOSING PATH FIRED proposals on any diamond, oldest first; and a note when the
    diamonds file could not be read, so an unread proposal is never mistaken for none."""
    p = root / ".claude" / "diamonds" / "active.yml"
    if not p.exists():
        return [], ""
    if yaml is None:
        return [], "PyYAML unavailable; fired closing-path proposals unread"
    try:
        doc = _yaml_load.safe_load(p.read_text(encoding="utf-8")) or {}
    except (yaml.YAMLError, OSError) as e:
        return [], f"diamonds/active.yml unreadable ({type(e).__name__}); fired proposals unread"
    out = [
        {
            "id": f"fired:{f.get('id')}",
            "diamond": d.get("id"),
            "since": str(f.get("noticed_at") or ""),
            "text": str(f["proposal"]),
            "command": f"/mycelium:diamond-progress {d.get('id')}",
        }
        for key in ("active_diamonds", "diamonds")
        for d in (doc.get(key) or [])
        # A closed diamond has no path to choose (v0.312.2): its proposal says "run
        # /mycelium:diamond-progress" on a diamond already stopped. Dogfood 2026-10-04, the L4
        # archived in place on 2026-09-29, offered a fired verdict as the session's next item.
        if isinstance(d, dict) and not _state_closed(d)
        for f in ((d.get("closes_on") or {}).get("fired") or [])
        # A proposal ruled on the record is settled (v0.287.1). diamond-assess tells the agent to
        # write `ruling:` and `ruled_at:` under a fired entry that does not choose a path, and
        # derive_closing_path keeps those keys; this picker never read them, so the dogfood L1
        # offered ht-046 as its top item for 13 days after it was ruled on 2026-09-16.
        if isinstance(f, dict) and f.get("proposal") and not f.get("ruling")
    ]
    return sorted(out, key=lambda r: r["since"]), ""


_CLOSED = {"complete", "completed", "killed", "parked", "archived", "retargeted"}


def _state_closed(d: dict) -> bool:
    """`state` closes a diamond as surely as `phase` (v0.287.2). The schema's `state` enum carries
    archived, parked and killed, and scale_locks.is_open reads both fields; the picker read phase
    only, so the dogfood L4, archived in place with `state: archived`, kept being offered its
    launch items."""
    return str(d.get("state") or "").lower() in _CLOSED


def _read_state(root: Path) -> dict:
    p = root / STATE_REL
    if not p.exists():
        return {}  # no item emitted yet: the count starts at 1, which is correct
    try:
        st = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        # SPEAKS: main() prints this, so a count that restarts is said, not silent
        return {"_unreadable": f"{type(exc).__name__}"}
    return st if isinstance(st, dict) else {"_unreadable": "not a JSON object"}
