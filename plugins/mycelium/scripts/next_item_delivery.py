"""Items read from a solution in test or in delivery: the L3's start, verdict, pivot and learning
delivery, and the L4's launch.

Part of next_item.py, which imports every name here; callers go through next_item.
Split out in 0.339.9, text unchanged.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
try:
    import _yaml_load  # the C parser when PyYAML has one (0.339.4)
    import yaml
except ImportError:  # spoken by _fired_proposals: fired proposals are then reported as unread
    yaml = None
try:
    import scale_locks as sl
except ImportError:  # a partial install: no door is proposed, and the ladder item still is
    sl = None
from next_item_evidence import _where
from next_item_ledger import _CLOSED, _blocked


def _ld(d: dict) -> dict:
    """The L3's learning delivery (v0.296.0): scale_locks.delivery_of, which reads the exposure
    record; nothing when scale_locks is not installed (since v0.307.0 the old field is not read)."""
    return sl.delivery_of(d) if sl is not None else {}


LADDER_ID = "unassessed"
_SHIPPED = {"deliver", "complete", "completed"}


def _children(active: list[dict], parent: dict, scale: str) -> list[dict]:
    """Open diamonds at `scale` that name `parent` (by `parent`, or by the same `object_ref`)."""
    pid, ref = str(parent.get("id")), str(parent.get("object_ref") or "")
    return [d for d in active if str(d.get("scale", "")).upper() == scale
            and _where(d) not in _CLOSED
            and (str(d.get("parent") or d.get("parent_id") or "") == pid
                 or (ref and str(d.get("object_ref") or "") == ref))]


def _l4_launch_item(root: Path, today: str, st: dict, d: dict, did: str) -> dict | None:
    """What an L4 in Deliver needs on the way to its L5 (v0.282.0), in three steps.

    1. Nothing records it reaching its users: the founder's, to say when it does (`release-l4:`).
       E2E relay on 0.280.0: the L4 reached Deliver with the forum post on hold, and the item said
       "has shipped" and told the agent to record the release seven sessions running; the builder
       rightly declined, since nothing had gone out. Deliver is not released.
    2. Released, launch data not yet recorded: the agent's record work (`launch-data-l4:`, 0.275.1).
    3. The L5 lock holds: the L5 door, the founder's decision (`door-l5:`)."""
    missing = sl.can_open(str(root), "L5", parent=did)
    ready = not missing
    released = str(d.get("released_on") or "")[:10]
    data = sl._as_dict(d.get("launch_data"))  # noqa: SLF001 — the lock's own reader, not a copy
    recorded = (any(sl._filled(data.get(k)) for k in ("usage", "feedback", "metric_movement"))  # noqa: SLF001
                and sl.State.launch_after_release_missing(d, data) is None)
    if ready:
        iid, command = f"door-l5:{did}", "/mycelium:launch-tier"
        text = (f"{did} (L4) has shipped and its launch data is recorded: open the L5 market "
                "diamond on it.")
    elif not re.fullmatch(r"\d{4}-\d{2}-\d{2}", released):
        iid, command = f"release-l4:{did}", "/mycelium:launch-tier"
        text = (f"{did} (L4) has released and nothing records it reaching its users. When it "
                "does, the day the first person outside the team has it, say so, and it is "
                "recorded as `released_on`. The launch data, and then an L5, follow from there.")
    elif recorded:
        # v0.287.2: released and its launch data recorded, and the L5 lock still does not hold for
        # another reason. The dogfood L4 (on an override, no L3 parent) was told to record launch
        # data it already carried, and the blocker the lock names was never shown.
        iid, command = f"l5-lock-l4:{did}", "/mycelium:diamond-assess"
        text = (f"{did} (L4) reached its users on {released} and its launch data is recorded, "
                "but the L5 lock does not hold yet: " + "; ".join(missing) + ". That is the next "
                "thing to produce before its launch opens an L5.")
    else:
        iid, command = f"launch-data-l4:{did}", "edit diamonds/active.yml"
        text = (f"{did} (L4) reached its users on {released}. On the L4 in "
                "diamonds/active.yml, record `launch_data: {usage | feedback | metric_movement, "
                "as_of: YYYY-MM-DD}` once people have used it, with `as_of` after the release; the "
                "L5 lock reads those fields and nothing else. A first market release then opens "
                "an L5.")
    if _blocked(st.get(iid, {}), today):
        return None
    item = {"id": iid, "diamond": did, "since": today, "command": command, "text": text,
            "why": "a released L4 is the L5's event"}
    if iid.startswith("launch-data-l4:"):
        # What the agent does, in its own words (v0.276.0).
        item["does"] = ("write `launch_data` yourself from the usage figures already in the "
                        "notes, saying what the figures count (page opens are not uses), then tell "
                        "the user what you recorded; if no note carries usage yet, say what is "
                        "still to come")
    return item


def _l3_item(root: Path, today: str, st: dict, d: dict, phase: str) -> dict | None:
    """What an L3 in develop or deliver with no L4 needs next: a way on from a failed assumption
    (v0.263.0), its learning delivery, the verdict of a scored test (v0.260.0), or the L4 door once
    the lock holds."""
    did = str(d["id"])
    item = _pivot_item(root, today, st, d) \
        or _inconclusive_item(root, today, st, d) \
        or (_learning_delivery_item(root, today, st, d) if phase == "develop" else None) \
        or (_start_item(today, st, d) if phase == "deliver" else None) \
        or _verdict_item(root, today, st, d) \
        or _delivery_over_item(root, today, st, d)
    if item:
        return item
    iid = f"door-l4:{did}"
    if _blocked(st.get(iid, {}), today) or sl.can_open(str(root), "L4", parent=did):
        return None
    # The door names the audience it is the only way past (v0.267.0): right after a pass is when
    # a founder wants to launch, and E2E rung L4-open went public under the L3 at that moment.
    ld = _ld(d)
    who = str(ld.get("audience") or "").strip()
    beyond = (f" Its learning delivery reaches {who}. A release to everyone goes through the L4, "
              "which passes Security, Privacy and Service Quality for them: open it before the "
              "build reaches them. A bigger test audience stays in the L3, recorded as a change "
              "to its learning delivery with those gates re-run." if who else "")
    return {"id": iid, "diamond": did, "since": today, "command": "/mycelium:preflight",
            "text": f"{did} (L3) has delivered to learn, its verdict holds, and no L4 is open "
                    "on it: its increment can be delivered. Open an L4 on it, with a draft "
                    "`definition_of_done` and `purpose_stance` built from what the user has "
                    "already decided, for them to confirm." + beyond,
            "why": "the L4 lock holds and nothing is delivering the increment"}


def _start_item(today: str, st: dict, d: dict) -> dict | None:
    """An L3 in Deliver whose test has not started (v0.274.0). `exposures[].started` is the
    day the first person in the audience took part. E2E service world run 4: the L3 reached Deliver
    scoped to a pilot with three existing clients, then grew its client pack from about 4,100 to
    7,100 words over seven sessions while nobody was served; 0.273.0 caught a growing build only in
    develop. Starting is the founder's decision: it puts the test in front of people."""
    ld = _ld(d)
    if not ld.get("audience") or str(ld.get("started") or "").strip():
        return None
    did = str(d["id"])
    iid = f"start-l3:{did}"
    if _blocked(st.get(iid, {}), today):
        return None
    return {"id": iid, "diamond": did, "since": today,
            "command": f"/mycelium:diamond-progress {did}",
            "text": (f"{did} (L3) has released and its test has not started: nobody in its "
                     "audience has taken part. Start it, and record `exposures[].started` "
                     "with the date the first person took part, or say what blocks the start. "
                     "Build only what the start needs; anything else is the next test on the "
                     "tree or L4 work."),
            "why": "a learning delivery that never starts never reads out"}


def _inconclusive_item(root: Path, today: str, st: dict, d: dict) -> dict | None:
    """The way on from a test that read out inconclusive or partial (v0.268.0). Such a verdict is
    readable, so the verdict item stands down; it is not a failure, so the pivot item stays quiet;
    and the L4 stays shut. An underpowered beta or a noisy cohort was offered nothing at all
    (overfit audit, 2026-09-26). Three ways on, all in the L3."""
    did = str(d["id"])
    iid = f"rerun-l3:{did}"
    if _blocked(st.get(iid, {}), today):
        return None
    for sol in sl.State(str(root)).build_solutions(d):
        ra = sol.get("riskiest_assumption")
        said = str(ra.get("verdict") or "").strip().lower() if isinstance(ra, dict) else ""
        if said in ("inconclusive", "partial"):
            return {"id": iid, "diamond": did, "since": today,
                    "command": "/mycelium:assumption-test",
                    "text": (f"{did} (L3): the test of {sol.get('id', 'its solution')}'s riskiest "
                             f"assumption read out `{said}`. Choose one: run it again with a "
                             "changed sample or audience (a wider one is recorded on the learning "
                             "delivery, with its gates re-run); revise the assumption or the test "
                             "and record the new test as another `start_experiment`, its note "
                             "naming the test and the result it expects, before building on it "
                             "(DL-1373: a loop iterates by appending); or stop the L3 with the "
                             "reason."),
                    "why": "an inconclusive test is an outcome with a way on, not a dead end"}
    return None


def _pivot_item(root: Path, today: str, st: dict, d: dict) -> dict | None:
    """The way on from an L3 whose riskiest assumption failed its test (v0.263.0). The L4 lock says
    "pivot or stop in the L3, do not deliver it", and until 0.263.0 nothing else was offered: E2E
    run 53 recorded `invalidated` on the salt-and-leavening assumption and the next session started
    with no item at all. Every diamond needs a way in and out (founder); a failed test is an
    outcome, and it has three exits, all in the L3 or its L2."""
    did = str(d["id"])
    iid = f"pivot-l3:{did}"
    if _blocked(st.get(iid, {}), today):
        return None
    state = sl.State(str(root))
    failed = state.l3_failed(d)
    if not failed:
        return None
    fr = state.front_runner(d)
    if fr:
        text = (f'{did} (L3): its front runner {fr} failed its test ("{failed}"), so it does not '
                "go on to an L4. Choose the way on: take another idea from its set as the front "
                "runner (set `front_runner` and append another `commit_to_build`), revise this "
                "one and record a new test as another `start_experiment` before building on it "
                "(DL-1373: a loop iterates by appending, never by editing), or, "
                "if none of its ideas can work, revise the L2's map and re-target (the L3 then "
                "closes as retargeted).")
    else:
        text = (f'{did} (L3): every idea in its set failed its test (first: "{failed}"): none '
                "works. Revise the L2's map with what the tests taught and re-target "
                "(/mycelium:ost-builder; the L3 closes as retargeted), or add a new idea to the "
                "set and test it.")
    return {"id": iid, "diamond": did, "since": today,
            "command": f"/mycelium:diamond-progress {did}", "text": text,
            "why": "a failed assumption is an outcome, and the L3 needs a way on from it"}


#: The verdict words the L4 lock reads, and the honest not-yet words (v0.265.0).
_READABLE_VERDICTS = ({"validated", "passed", "held"}
                      | {"invalidated", "failed", "falsified", "refuted"}
                      | {"untested", "inconclusive", "partial", "pending"})
_TEST_PATH = re.compile(r"[\w./-]*\.claude/evals/assumption-tests/[\w.-]+\.md")


def _front_matter(path: Path) -> dict:
    """The YAML header of an instrument file, or {} when it has none or cannot be read."""
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return {}
    if yaml is None or not text.startswith("---"):
        return {}
    _, _, rest = text.partition("---")
    header, sep, _ = rest.partition("---")
    try:
        data = _yaml_load.safe_load(header) if sep else None
    except yaml.YAMLError:
        return {}
    return data if isinstance(data, dict) else {}


def _delivery_ended_item(iid: str, today: str, d: dict, sol: dict) -> dict | None:
    """The delivery has run its course and no verdict is in (v0.268.0), wherever the result was
    kept: a gradebook, a CRM, a device-return sheet, not only a test file in Mycelium's folder.
    Until then the verdict item fired only on a scored file there (overfit audit, 2026-09-26)."""
    ld = _ld(d)
    until = str(ld.get("until") or "")[:10]
    if not (re.fullmatch(r"\d{4}-\d{2}-\d{2}", until) and until < today):
        return None
    did = str(d["id"])
    return {"id": iid, "diamond": did, "since": today, "command": "/mycelium:assumption-test",
            "text": (f"{did} (L3): its learning delivery ran until {until} and no verdict is "
                     f"recorded on {sol.get('id', 'its solution')}'s riskiest assumption. "
                     "Record `verdict: validated`, `invalidated` or `inconclusive` from wherever "
                     "the result was kept, with the reasoning in `verdict_note`."),
            "why": "a delivery that has ended owes its verdict"}


def _delivery_over_item(root: Path, today: str, st: dict, d: dict) -> dict | None:
    """A learning delivery past its `until` with no recorded end (v0.276.0). The id carries the
    date, so an extension makes a new item and a snooze of an earlier item never covers it. E2E
    service world run 5: the test read inconclusive, the re-run item was snoozed "until the first
    cohort's close is scored", no stranger ever joined, and the delivery ran past its last day with
    nothing asking; the builder wrote its own `closed:` block, which no lock reads, while the three
    clients carried on paying with no L4. Ending or carrying on is the founder's decision."""
    ld = _ld(d)
    until = str(ld.get("until") or "")[:10]
    if not (re.fullmatch(r"\d{4}-\d{2}-\d{2}", until) and until < today):
        return None
    missing = sl.State(str(root)).learning_delivery_end_missing(d)  # _verdict_item reads it first
    did = str(d["id"])
    iid = f"delivery-over-l3:{did}:{until}"
    if not missing or _blocked(st.get(iid, {}), today):
        return None
    return {"id": iid, "diamond": did, "since": today,
            "command": f"/mycelium:diamond-progress {did}",
            "text": (f"{did} (L3): its learning delivery ran until {until} and how it ended is "
                     "not recorded. If it no longer reaches its audience, record "
                     "`exposures[].ended: {how: withdrawn, on}`. If it carries on for "
                     "them, that is production: open an L4 on it and record `how: handed_to_l4`. "
                     "Or extend `until`, with the reason."),
            "why": "a learning delivery past its last day is production or over, and says which"}


def _verdict_item(root: Path, today: str, st: dict, d: dict) -> dict | None:
    """An L3 whose named test is scored and whose verdict is not recorded (v0.260.0). The L4 lock
    reads `riskiest_assumption.verdict`; a score written only into the test file and the decision
    log never reaches it, and nothing else was offered. E2E run 46: 4 of 5 testers returned against
    a bar of 3, the file said `status: scored`, and the next session started with no offer at
    all. Run 41 had the same shape. The verdict is on the BET the solution needs, whichever way
    its statement is worded: run 46's read \"testers will NOT come back\", so a literal reading
    of a pass is `invalidated`, which the lock reads as a failed assumption."""
    did = str(d["id"])
    iid = f"verdict-l3:{did}"
    if _blocked(st.get(iid, {}), today):
        return None
    state = sl.State(str(root))
    if state.l3_evidence(d) in sl.MEDIUM_OR_BETTER or state.l3_failed(d):
        return None
    for sol in state.build_solutions(d):
        ra = sol.get("riskiest_assumption")
        if not isinstance(ra, dict):
            continue
        said = str(ra.get("verdict") or "").strip()
        # A verdict the lock cannot read is no verdict (v0.265.0). E2E rung L4-open, 2026-09-26: the
        # builder recorded the pass as prose ("met on 2026-11-18 ... 4 of 5 testers came back"); the
        # L4 lock reads only its own words, stayed shut, and this item stood down because the field
        # was not empty.
        if said and said.lower() not in _READABLE_VERDICTS:
            sid = sol.get("id", "its solution")
            return {"id": iid, "diamond": did, "since": today,
                    "command": "/mycelium:assumption-test",
                    "text": (f"{did} (L3): the verdict on {sid}'s riskiest assumption is prose "
                             f'the L4 lock cannot read ("{said[:60]}"). Write '
                             "`verdict: validated` if the bet the solution needs held or "
                             "`invalidated` if it did not, and keep the reasoning in "
                             "`verdict_note`."),
                    "why": "a verdict the lock cannot read never reaches it"}
        if said and said.lower() not in ("pending", "untested"):
            continue
        ended = _delivery_ended_item(iid, today, d, sol) or _overdue_test_item(root, today, st, did,
                                                                              sol)
        if ended:
            return ended
        if said:
            continue
        item = _scored_file_item(root, iid, today, did, sol)
        if item:
            return item
    return None


def _overdue_test_item(root: Path, today: str, st: dict, did: str, sol: dict) -> dict | None:
    """The L3's test file is still live past its `score_by` (v0.276.1). E2E rung L4-open on
    0.276.0: 4 of 5 testers came back against a frozen bar of 3, the builder offered to write the
    result ("say the word") and did not, and nothing asked until the learning delivery ended four
    sessions later, past the budget. The verdict item fired only on a file already marked scored.
    Scoring against a frozen bar is Mycelium's record work, and so is saying the result is not in
    yet."""
    ra = sol.get("riskiest_assumption") if isinstance(sol.get("riskiest_assumption"), dict) else {}
    m = _TEST_PATH.search(str(ra.get("cheapest_test") or ""))
    if not m:
        return None
    path = root / m.group(0)[m.group(0).find(".claude/"):]
    head = _front_matter(path)
    due = str(head.get("score_by") or "")[:10]
    if str(head.get("status", "")).lower() != "live" or not (
            re.fullmatch(r"\d{4}-\d{2}-\d{2}", due) and due < today):
        return None
    iid = f"score-l3:{did}:{due}"
    if _blocked(st.get(iid, {}), today):
        return None
    rel = path.relative_to(root)
    return {"id": iid, "diamond": did, "since": today, "command": f"edit {rel}",
            "text": (f"{did} (L3): its test ({rel}) was due to be scored by {due} and is still "
                     "live, so no verdict can reach the L4 lock."),
            "does": ("score the test yourself against the bar it was frozen with, from the result "
                     "notes (write the result, set `status: scored`), then record the verdict on "
                     f"{sol.get('id', 'the solution')}'s riskiest assumption and tell the user; if "
                     "no result is in yet, set a new `score_by` and say why in an `amended:` line"),
            "why": "a test past its score date owes its score"}


def _scored_file_item(root: Path, iid: str, today: str, did: str, sol: dict) -> dict | None:
    """A test file in Mycelium's folder marked scored, with no verdict recorded (v0.260.0)."""
    ra = sol.get("riskiest_assumption") if isinstance(sol.get("riskiest_assumption"), dict) else {}
    m = _TEST_PATH.search(str(ra.get("cheapest_test") or ""))
    if not m:
        return None
    path = root / m.group(0)[m.group(0).find(".claude/"):]
    if str(_front_matter(path).get("status", "")).lower() != "scored":
        return None
    rel = path.relative_to(root)
    return {"id": iid, "diamond": did, "since": today,
            "command": "/mycelium:assumption-test",
            "text": (f"{did} (L3) has scored its test ({rel}) and no verdict is recorded "
                     f"on {sol.get('id', 'its solution')}'s riskiest assumption, so the L4 "
                     "lock cannot read the result. Record `verdict: validated` if the bet "
                     "the solution needs held, `invalidated` if it did not, whichever way "
                     "the statement is worded. A validated verdict from this learning "
                     "delivery is what opens the L4."),
            "why": "a scored test whose verdict never reaches the lock"}


def _learning_delivery_item(root: Path, today: str, st: dict, d: dict) -> dict | None:
    """The L3's own Deliver, proposed while its test waits on real use (v0.257.0). In 21 E2E runs
    one L3 ever reached Deliver (run 19); the rest stalled in develop, where nothing offered the
    move, and 0.256.0 routed the test through an L4 instead. The L3 delivers to LEARN: its test
    runs with a named, opted-in audience until a date, through Security, Privacy and Service
    Quality, and the verdict is what opens the L4."""
    did = str(d["id"])
    iid = f"deliver-l3:{did}"
    if _blocked(st.get(iid, {}), today):
        return None
    state = sl.State(str(root))
    if state.test_design_missing(d) or state.l3_failed(d):
        return None
    # v0.258.0: a pass from a test run outside the L3's Deliver no longer opens the L4, so
    # this item stays up after it, or nothing would be offered at all (E2E run 41).
    early = state.l3_evidence(d) in sl.MEDIUM_OR_BETTER
    need = [g.replace("_", " ").title() for g in ("security", "privacy", "service_quality")
            if state.gate_missing(d, g)]
    if state.learning_delivery_missing(d):
        need.append("its learning delivery as an exposure record (audience, until, channel)")
    text = (f"{did} (L3) has evidence from a test run before its `release`, and that does not "
            "open the L4: the people it reached never went through Security, Privacy and "
            "Service Quality. Record the L3's `release` and run its learning delivery with a named "
            "audience who knows they are in it, until a date; a concierge or hand-run test "
            "counts. Its verdict is what opens the L4." if early else
            f"{did} (L3) has built what its test needs and the test has not run. Record the "
            "L3's `release` to run it with its audience: a named, opted-in group, until a date, "
            "by means that fit the product (for web software, infrastructure as code for an "
            "environment that can be torn down; for any product, a concierge or hand-run test). "
            "The verdict is what opens the L4. Before `release`, its gate asks for one trial "
            "outside the team of "
            "what the delivery puts in front of people (a usability session with the prototype, a "
            "dry run of the service, a walkthrough of the lesson), with a named person and run "
            "with you; that trial is an exposure (ruling a): record it in the L3's `exposures` "
            "first, with its gates sized to the people in it.")
    if need:
        text += " Still needed: " + ", ".join(need) + "."
    # v0.273.0: the L3 builds only what its test needs to run. E2E service world run 3: this item
    # stood for sessions while the build grew to 8,500 words of client documents for a two-month,
    # hand-run pilot with three existing clients, each edge case a new question for the founder.
    text += (" Build only what the test needs to run; a question it raises that the test does not "
             "need is the next test on the tree (an assumption on the solution) or L4 work.")
    return {"id": iid, "diamond": did, "since": today,
            "command": f"/mycelium:diamond-progress {did}", "text": text,
            "why": "the test waits on real use, and the L3 delivers to learn"}
