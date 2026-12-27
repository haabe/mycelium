"""What an edit to the diamonds file may not do: the violations between the file before and after,
and the approval a launch or a new exposure of personal data needs.

Part of scale_locks.py, which imports every name here; callers go through scale_locks.
Split out in 0.339.9, text unchanged.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _git_safe
from scale_locks_exposure import new_person_exposures
from scale_locks_rules import (
    CLOSED,
    DELIVERY_SCALES,
    ENDS_BY_STATE,
    PHASE_ORDER,
    TRANSITION_DECISIONS,
    EditNotAppliedError,
    UnreadableError,
    _as_dict,
    _as_list,
    _crossed,
    _decisions_added,
    _parse,
    _phase,
    _scale,
    decisions_of,
    phase_of,
    record_date,
)
from scale_locks_state import State

# ---------------------------------------------------------------- the hook


def _apply_edits(text: str, edits) -> str:
    for raw in _as_list(edits):
        e = _as_dict(raw)
        old = e.get("old_string", e.get("oldText"))
        new = e.get("new_string", e.get("newText"))
        if not isinstance(old, str) or not isinstance(new, str):
            raise EditNotAppliedError("an edit without old/new text")
        if old not in text:
            raise EditNotAppliedError("old text not found")
        text = text.replace(old, new) if e.get("replace_all") else text.replace(old, new, 1)
    return text


def _same_file(path: str, target: str, project_dir: str) -> bool:
    """Case-, dot- and symlink-insensitive: `ACTIVE.yml` and `diamonds/./active.yml` on a
    case-insensitive volume are the same file, and a literal suffix match let both through."""
    if not path:
        return False
    p = path if os.path.isabs(path) else os.path.join(project_dir, path)
    if os.path.exists(p) and os.path.exists(target):
        return os.path.samefile(p, target)
    return os.path.normcase(os.path.realpath(p)).lower() == \
        os.path.normcase(os.path.realpath(target)).lower()


def _proposed_text(payload: dict, target: str, before: str, project_dir: str) -> str | None:
    """The file content the write would leave, or None when the write does not touch the file."""
    ti = _as_dict(payload.get("tool_input"))
    if _same_file(str(ti.get("destination") or ""), target, project_dir):  # move_file onto it
        src = str(ti.get("source") or "")
        src = src if os.path.isabs(src) else os.path.join(project_dir, src)
        with open(src, encoding="utf-8", errors="replace") as fh:
            return fh.read()
    if not _same_file(str(ti.get("file_path") or ti.get("path") or ""), target, project_dir):
        return None
    if "content" in ti:
        return str(ti["content"])
    if payload.get("tool_name") == "Edit":
        return _apply_edits(before, [ti])
    return _apply_edits(before, ti.get("edits"))


def new_diamond_violations(project_dir: str, payload: dict) -> list[str]:
    """`tagged_new_diamond_violations` without the kinds; see there."""
    return [text for _, text in tagged_new_diamond_violations(project_dir, payload)]


def tagged_new_diamond_violations(project_dir: str, payload: dict) -> list[tuple[frozenset, str]]:
    """For a write to diamonds/active.yml: each diamond the write OPENS whose entry lock does not
    hold. Opening means: a new id in the active list, an id rescaled, or an id moved back into the
    active list from completed or archived. A diamond already open at its scale is never re-judged
    here: editing its phase is its own speed."""
    target = os.path.join(project_dir, ".claude", "diamonds", "active.yml")
    try:
        with open(target, encoding="utf-8", errors="replace") as fh:
            before = fh.read()
    except OSError:
        before = ""  # no file yet: every diamond the write adds is new
    src = str(_as_dict(payload.get("tool_input")).get("source") or "")
    if src and _same_file(src, target, project_dir):
        # v0.307.4 (control audit P8): a move with the diamonds file as its source left nothing
        # to judge, and removes every record at once, as `rm` does (refused for shell commands).
        return [(frozenset(("file_moved",)),
                 ("moving diamonds/active.yml away removes every diamond's record at once, which "
                  "no gate can judge. Change it with Edit or Write; to close a diamond, record its "
                  "`close` decision or move it into `archived_diamonds`"))]
    after = _proposed_text(payload, target, before, project_dir)
    if after is None:
        return []
    return tagged_violations_between(project_dir, before, after)


def _last_good(project_dir: str) -> dict:
    """The diamonds as they last stood when the file on disk does not parse: the scale and phase
    the write hook recorded for each diamond (`diamond_rulings.py`, written on every good write),
    with the committed file filling in any diamond the record lacks; else nothing, and every
    diamond in the repair is judged as new. v0.268.0 put the record first: the commit is only as
    fresh as the user's last commit (overfit audit, 2026-09-26).

    v0.266.0. Until then a broken file read as no diamonds at all, so a write that repaired it
    was judged as opening every diamond in it, and a diamond past discover can never open: the
    E2E rung L4-ship broke its diamonds file with a shell write, Mycelium's shell check said to
    fix it with Edit, and the scale lock refused that Edit as opening the L3 in deliver and the L4
    in develop. The file stayed broken to the end of the run. Anything the repair changes against
    the last good state is still judged: a new diamond, a rescale, a phase moved without its gates.
    """
    rows: dict[str, dict] = {}
    _git_safe.harden(project_dir)
    try:
        r = subprocess.run(["git", "show", "HEAD:./.claude/diamonds/active.yml"], cwd=project_dir,
                           capture_output=True, text=True, timeout=10, check=False)
        if r.returncode == 0:
            doc = _as_dict(_parse(r.stdout, "the committed diamonds/active.yml"))
            rows = {str(d.get("id")): d for d in _as_list(doc.get("active_diamonds"))
                    if isinstance(d, dict)}
    except (OSError, subprocess.SubprocessError, UnreadableError):
        pass  # SPEAKS: no git, or a committed file that is broken too: the record below, else none
    # The shell guard's snapshot of the file taken just before the shell command that broke it
    # (v0.307.7, control audit P16): fresher than the commit, and whole, exposures included. A
    # record written before 0.307.7 kept no exposures, so without it a repair could widen a
    # running delivery unseen.
    try:
        with open(os.path.join(project_dir, ".claude", "state", "bash-guard", "active.yml.before"),
                  encoding="utf-8") as fh:
            snap = _as_dict(_parse(fh.read(), "the shell guard's snapshot"))
        rows.update({str(d.get("id")): d for d in _as_list(snap.get("active_diamonds"))
                     if isinstance(d, dict)})
    except (OSError, UnreadableError):
        pass  # SPEAKS: no snapshot (the file broke outside a shell command): the record below
    try:
        with open(os.path.join(project_dir, ".claude", "state", "diamond-rulings.json"),
                  encoding="utf-8") as fh:
            rec = json.load(fh)
    except (OSError, ValueError):
        rec = {}  # SPEAKS: fails closed: with no commit either, the repair is judged whole
    # The record is written on every good write; the commit only as often as the user commits.
    # The record wins where it has the diamond, the commit fills in the rest (v0.268.0).
    whole = set(rows)  # rows read whole, from the commit or the snapshot: exposures included
    for did, r in (rec.items() if isinstance(rec, dict) else []):
        if (isinstance(r, dict) and did not in whole and "exposures" not in r
                and str(r.get("scale") or "").upper() in DELIVERY_SCALES):
            # v0.307.9 (DL-1371): a record from before 0.307.7 kept no exposures, so this
            # diamond's are unknown; violations_between refuses a repair that would hide them.
            rows.setdefault(did, {})["_exposures_unknown"] = True
        if isinstance(r, dict) and r.get("scale"):
            rows[did] = {**rows.get(did, {}), "id": did, "scale": r["scale"],
                         "phase": str(r.get("sig") or "discover").split("|")[0],
                         # v0.307.7 (control audit P16): with no commit, the last good state
                         # had no exposures, so a repair that widened one was unjudged
                         **({"exposures": r["exposures"]} if r.get("exposures") else {})}
    # A row known only by its phase (the record's signature, or an unmigrated commit) gets the
    # decisions that phase stands for: since v0.306.0 the phase is not read, and without this a
    # repair of a broken file reads every diamond as discover and is refused as a move.
    for row in rows.values():
        if not decisions_of(row):
            row["decisions"] = decisions_for(_scale(row), str(row.get("phase") or "discover"))
            # Read off a phase, never recorded: a repair is not held to them (v0.309.1, DL-1374).
            row["_decisions_derived"] = True
    return {"active_diamonds": list(rows.values())} if rows else {}


def decisions_for(scale: str, phase: str) -> list[dict]:
    """The decisions a diamond at `phase` has made (v0.306.0), undated: an L0 past discover has
    stated its purpose; every other scale has made each move's decisions up to `phase`."""
    p = "complete" if str(phase).strip().lower() == "completed" else str(phase).strip().lower()
    if p not in PHASE_ORDER or p == "discover":
        return []
    if scale == "L0":
        return [{"decision": "state_purpose"}]
    return [{"decision": dec} for t in _crossed("discover", p) for dec in TRANSITION_DECISIONS[t]]


def _closing_violations(st: State, new_doc: dict, old_active: dict) -> list[str]:
    """Two changes the active-list loop never saw (v0.267.0). A diamond moved from the active list
    into the completed one is a move to complete, judged like any other: until then a completion
    written straight into completed_diamonds passed no gate at all. And an L3 whose learning
    delivery's audience changes, off the record, once it delivers."""
    out = []
    completed = [d for d in _as_list(new_doc.get("completed_diamonds")) if isinstance(d, dict)]
    for d in completed:
        prev = old_active.get(str(d.get("id")))
        if prev is None:
            continue
        # Judged as a move to complete, whatever it records (v0.307.2). Until then this forced
        # `phase: complete`, which is not read since v0.306.0 (nor, for a diamond with decisions,
        # since v0.303.0): a diamond moved here without `close` read as not having moved and
        # passed no gate. The decisions it lacks are supplied only so its gates are judged up to
        # `complete`; the move still fails until they are recorded, and the message names them.
        made = {str(x["decision"]) for x in decisions_of(d)}
        lacking = [x for t in _crossed(_phase(prev), "complete") for x in TRANSITION_DECISIONS[t]
                   if x not in made] if _scale(d) != "L0" and _phase(prev) in PHASE_ORDER else []
        moved = st.move_missing(
            {**d, "decisions": [*decisions_of(d), *({"decision": x} for x in lacking)]},
            _phase(prev)) if lacking else st.move_missing(d, _phase(prev))
        if lacking:
            moved.append(f"the decisions its move to complete makes, recorded in `decisions` with "
                         f"their gates: {', '.join(f'`{x}`' for x in lacking)} (it was written "
                         "into completed_diamonds without them)")
        if moved:
            out.append(f"{d.get('id')} ({d.get('scale')}) cannot be closed yet:\n    - "
                       + "\n    - ".join(moved))
    for d in [*st.active, *completed]:
        prev = old_active.get(str(d.get("id")))
        why = st.audience_change_missing(prev, d) if prev else None
        if why:
            out.append(why)
    return out


def _retarget_violations(st: State, old_active: dict) -> list[str]:
    """AN L2 THAT RE-TARGETS CLOSES THE L3 ON ITS OLD TARGET (v0.302.0, DL-1367 R2). An L3 is a
    target and its ideas, so a new target is a new L3; one L3 across two targets would blur which
    exposure belonged to which. The old L3 closes in the same write, `state: retargeted`."""
    out = []
    for d in st.active:
        prev = old_active.get(str(d.get("id")))
        if _scale(d) != "L2" or prev is None:
            continue
        was, now = st.l2_target(prev), st.l2_target(d)
        if not was or not now or was == now:
            continue
        out.extend(f"{l3.get('id')} (L3) works {was}, which {d.get('id')} no longer "
                   f"targets (now {now}): close it in the same write as `state: "
                   "retargeted`, recording how its learning delivery ended if it reached "
                   "anyone. A new target is a new L3 (DL-1367)"
                   for l3 in st.by_id.values()
                   if _scale(l3) == "L3" and st.holds_slot(l3)
                   and (st.l3_target(l3) == was or _inherits_from(l3, d)))
    return out


def _inherits_from(l3: dict, l2: dict) -> bool:
    """An L3 that names no target of its own reads its L2's (v0.307.7, control audit P15): judged
    in the new file it had already followed the L2 to the new target, and stayed open, with a
    running exposure, on a target it never chose."""
    return (not str(l3.get("object_ref") or "").strip() and not l3.get("target")
            and str(l3.get("parent") or l3.get("parent_id") or "") == str(l2.get("id")))


def _state_end_violations(st: State, new_doc: dict, old_active: dict) -> list[str]:
    """AN L3 ENDED BY ITS STATE SAYS HOW ITS LEARNING DELIVERY ENDED (v0.302.0). A completion was
    judged (v0.267.0), but setting `state: killed`, `archived` or `retargeted`, or moving the L3
    to the archived list, was not, so a learning build could outlive its L3 unseen: the
    teardown rule's own case. Parked is a pause and is not judged."""
    out = []
    archived = {str(d.get("id")) for d in _as_list(new_doc.get("archived_diamonds"))
                if isinstance(d, dict)}
    for d in st.by_id.values():
        prev = old_active.get(str(d.get("id")))
        # v0.307.7 (control audit K3): judged on the OLD row, not against the new file, where an
        # L3 moved to the archived list already read as closed; and a parked L3 is a pause, so
        # killing it later still ends its delivery.
        if _scale(d) != "L3" or prev is None or not _was_running(prev):
            continue
        state = str(d.get("state") or "").lower()
        if state not in ENDS_BY_STATE and str(d.get("id")) not in archived:
            continue
        why = st.learning_delivery_end_missing(d)
        if why:
            out.append(f"{d.get('id')} (L3) ends as `{state or 'archived'}` with its learning "
                       f"delivery still recorded as reaching people: {why}")
    # v0.307.7 (K3): an L3 removed from the file was in no list this read; removing it, then
    # adding it back as completed in a later write, passed both writes.
    for did, prev in old_active.items():
        if did in st.by_id or _scale(prev) != "L3" or not _was_running(prev):
            continue
        why = st.learning_delivery_end_missing(prev)
        if why:
            out.append(f"{did} (L3) is removed from the file with its learning delivery still "
                       f"recorded as reaching people: {why}. Close it in place, as `killed`, "
                       "`archived` or with its `close` decision, saying how it ended")
    return out


def _unknown_exposure_violations(st: State, old_active: dict) -> list[str]:
    """A REPAIR THAT CANNOT SEE A DIAMOND'S EXPOSURES IS REFUSED FOR IT (v0.307.9, DL-1371). Its
    last good state came from a rulings record written before 0.307.7, which kept no exposures,
    so a widening or an ending in the repair would pass unseen: the residual 0.307.7 shipped with,
    which met the hardening bet's kill criterion. Refused only where the repair writes exposures
    for that diamond or removes it; repairing without them, then adding them back in a second
    write (where personal data asks the person), always passes."""
    out = []
    for did, prev in old_active.items():
        if not prev.get("_exposures_unknown"):
            continue
        d = st.by_id.get(did)
        if d is not None and not _as_list(d.get("exposures")):
            continue
        what = "removes it" if d is None else "writes its `exposures`"
        out.append(f"{did} ({prev.get('scale')}): this repair {what}, and it cannot be checked "
                   f"for who {did} reaches: the last good state of the diamonds file was "
                   "recorded before v0.307.7 and does not show its exposures, so a widening or an "
                   f"ending would pass unseen. Repair the file with {did} in it and without its "
                   "`exposures` first, then add them back in a second write, where the person "
                   "confirms any personal data; or restore the file from a backup")
    return out


def _decision_key(e: dict) -> tuple[str, str]:
    on = record_date(e)
    return str(e["decision"]), (str(on)[:10] if on else "")


def _rewrites(had: list[dict], has: list[dict]) -> list[str]:
    """How a later decision list departs from an earlier one, entry by entry, said to a person."""
    changed = []
    for i, e in enumerate(had):
        name, on = _decision_key(e)
        if i >= len(has):
            changed.append(f"`{name}` ({on or 'no date'}) is gone")
            continue
        n_name, n_on = _decision_key(has[i])
        if n_name != name:
            changed.append(f"`{name}` ({on or 'no date'}) became `{n_name}`")
        elif on and n_on != on:
            changed.append(f"`{name}` moved from {on} to {n_on or 'no date'}")
    return changed


def _rewritten_decision_violations(new_doc: dict, old_active: dict) -> list[str]:
    """A RECORDED DECISION STAYS RECORDED (v0.309.1, DL-1374, enforcing DL-1373). A diamond's
    decisions only grow: what it had recorded before a write must still open its list after it,
    each with the same name and date. A note, the gates or the ruling may change, and a date never
    recorded may be filled in. Tested on 0.308.2: a write that removed `commit_to_build` passed
    every hook and moved the diamond back to "target set", rewriting what had been decided.
    Wherever the diamond now sits (active, completed, archived, killed), its record is compared; a
    diamond the write removes from the file is judged by the closing rules, not here."""
    now: dict[str, dict] = {}
    for key, rows in new_doc.items():
        if isinstance(rows, list) and key.endswith("_diamonds"):
            for d in rows:
                if isinstance(d, dict) and d.get("id") is not None:
                    now.setdefault(str(d["id"]), d)
    out = []
    for did, prev in old_active.items():
        if prev.get("_decisions_derived"):
            continue  # a repair's last good state read off a phase: nothing recorded to compare
        changed = _rewrites(decisions_of(prev), decisions_of(now[did])) if did in now else []
        if changed:
            out.append(f"{did} ({prev.get('scale')}): this write rewrites its recorded decisions: "
                       + "; ".join(changed) + ". A decision stays recorded (DL-1373, DL-1374): a "
                       "loop iterates by appending, so a new experiment is another "
                       "`start_experiment` and a re-chosen front runner another "
                       "`commit_to_build`, after the ones already there. To correct a note, the "
                       "gates or the ruling, change only those; to stop, park, kill or archive "
                       "the diamond")
    return out


def _was_running(prev: dict) -> bool:
    """Open before the write, as the old row itself says: not completed or closed by its state,
    parked counting as open (a pause, its delivery may still run) (v0.307.7)."""
    state = str(prev.get("state") or "").lower()
    return phase_of(prev) not in CLOSED and (state == "parked" or state not in CLOSED)


#: What kind of rule a refusal enforces (v0.315.0), written to the block log so a refusal for a
#: missing UPSTREAM record (the entry lock) can be told from one for a diamond's own decision gates.
#: E2E runs logged 110 scale-lock blocks across 62 runs and not one said which, so the measurement
#: the founder's direction needs (DL-1433, "lead with the thinking it inspires and enforces rather
#: than blocking users with gates") could not be taken: where are builders stopped, and by what?
BLOCK_KINDS = ("entry_lock", "decision_gates", "born_with_decisions", "closing", "retarget",
               "state_end", "rewritten_decision", "exposure", "file_moved", "unreadable")
#: The hook prints one stdout line on a refusal, `<marker> <kind,kind>`; hooks/scale-lock-gate.sh
#: passes the kinds to the block log as its detail. stdout is free on a refusal: Claude Code feeds a
#: blocked call's stderr to the agent, and the approval JSON on stdout belongs to the allow path.
BLOCK_KINDS_MARKER = "MYCELIUM_BLOCK_KINDS"


def block_kinds(tagged: list) -> str:
    """The kinds behind a list of tagged refusals, sorted and comma-joined, for the block log."""
    return ",".join(sorted({k for kinds, _ in tagged for k in kinds})) or "unknown"


def violations_between(project_dir: str, before: str, after: str) -> list[str]:
    """The lock verdict on one change to diamonds/active.yml, given its text before and after.
    Shared by the write hook (before = on disk, after = the proposed write) and, since v0.253.2,
    by the shell guard (before = a snapshot taken before the command, after = on disk)."""
    return [text for _, text in tagged_violations_between(project_dir, before, after)]


def tagged_violations_between(project_dir: str, before: str,
                              after: str) -> list[tuple[frozenset, str]]:
    """`violations_between`, each refusal with the kinds of rule it enforces (BLOCK_KINDS)."""
    repair = False
    try:
        old_doc = _as_dict(_parse(before, "diamonds/active.yml")) if before else {}
    except UnreadableError:
        old_doc = _last_good(project_dir)  # a repair is judged against what was last known open
        repair = True
    new_doc = _parse(after, "the proposed diamonds/active.yml")  # raises: refused, see _run_hook
    if not isinstance(new_doc, dict):
        new_doc = {}
    old_active = {str(d.get("id")): d for d in _as_list(old_doc.get("active_diamonds"))
                  if isinstance(d, dict)}
    was_open = {i: (_scale(d), _phase(d)) for i, d in old_active.items()}
    st = State(project_dir, diamonds_doc=new_doc)

    def kind(k: str, texts: list[str]) -> list[tuple[frozenset, str]]:
        return [(frozenset((k,)), t) for t in texts]

    out = (kind("closing", _closing_violations(st, new_doc, old_active))
           + kind("retarget", _retarget_violations(st, old_active))
           + kind("state_end", _state_end_violations(st, new_doc, old_active))
           + kind("rewritten_decision", _rewritten_decision_violations(new_doc, old_active)))
    if repair:
        out += kind("exposure", _unknown_exposure_violations(st, old_active))
    for d in st.active:
        before_scale, before_phase = was_open.get(str(d.get("id")), (None, None))
        if before_scale == _scale(d) and _scale(d):
            moved = st.move_missing(d, before_phase)
            if moved:
                out.append((frozenset(("decision_gates",)),
                            f"{d.get('id')} ({d.get('scale')}) cannot record "
                            f"{_decisions_added(old_active.get(str(d.get('id'))), d)} yet:\n    - "
                            + "\n    - ".join(moved)))
            continue
        ok, miss = st.verdict(d, entry=True)
        miss = [] if ok else miss
        kinds = {"entry_lock"} if miss else set()
        phase = phase_of(d)
        if phase != "discover":
            # v0.247.0: E2E run 11 wrote a new L3 straight into develop, so no transition ran.
            made = ", ".join(f"`{x['decision']}`" for x in decisions_of(d))
            miss.append(f"{d.get('id')}: born with no decision recorded (it carries {made}); "
                        "decisions are recorded through /mycelium:diamond-progress and their gates")
            kinds.add("born_with_decisions")
        if miss:
            out.append((frozenset(kinds),
                        f"{d.get('id')} ({d.get('scale')}) cannot open yet:\n    - "
                        + "\n    - ".join(miss)))
    return out


#: Permission modes in which an `ask` reaches a person, and runtimes whose hooks cannot ask: the
#: same lists `_hook_input.guard_state_check` uses (v0.281.0, v0.286.0).
_ASKS_A_HUMAN = ("default", "acceptEdits", "plan")
_CANNOT_ASK = ("codex",)
#: The two outward L5 moves (confidence-thresholds.yml, L5 human-approval floor, NO_REDUCTION).
_LAUNCH_PHASES = ("deliver", "complete", "completed")


def launch_moves(before_text: str, after_text: str) -> list[str]:
    """The L5 diamonds a write moves into deliver or complete (v0.292.0). A diamond already at that
    point before the write is not a move. An unreadable `before` counts every such L5 as a move,
    which errs toward asking. v0.307.5 (control audit K2): an L5 already in deliver read as
    already launched, so closing it asked no one; both crossings ask now."""
    def rows(text: str) -> dict:
        try:
            doc = _as_dict(_parse(text, "diamonds/active.yml")) if text.strip() else {}
        except UnreadableError:
            return {}
        out = {}
        for key in ("active_diamonds", "completed_diamonds", "archived_diamonds"):
            for d in _as_list(doc.get(key)):
                if isinstance(d, dict) and d.get("id"):
                    phase = "complete" if key == "completed_diamonds" else _phase(d)
                    out[str(d["id"])] = (_scale(d), phase)
        return out
    was, now = rows(before_text), rows(after_text)

    def rank(phase: str) -> int:
        phase = "complete" if phase == "completed" else phase
        return PHASE_ORDER.index(phase) if phase in PHASE_ORDER else -1
    return [did for did, (scale, phase) in now.items()
            if scale == "L5" and phase in _LAUNCH_PHASES
            and rank(phase) > rank(was.get(did, ("", ""))[1])]


def _launch_approval(project_dir: str, payload: dict) -> None:
    """THE L5 HUMAN-APPROVAL FLOOR, ENFORCED (v0.292.0; founder ruling DL-1364). Until now it was
    prose in confidence-thresholds.yml that no code read, so an agent could move a launch to
    deliver or complete on its own. A write that does so asks the person in the permission dialog,
    and is refused where nobody would be asked. No project type lowers it. An `approved_by` field
    or the git author were rejected: the agent can write the first and commits under the second."""
    target = os.path.join(project_dir, ".claude", "diamonds", "active.yml")
    try:
        with open(target, encoding="utf-8", errors="replace") as fh:
            before = fh.read()
    except OSError:
        before = ""
    try:
        after = _proposed_text(payload, target, before, project_dir)
    except EditNotAppliedError:
        return
    moved = launch_moves(before, after) if after is not None else []
    personal = new_person_exposures(before, after) if after is not None else []
    if not moved and not personal:
        return
    mode = str(payload.get("permission_mode") or "")
    runtime = os.environ.get("MYCELIUM_RUNTIME", "")
    parts = []
    if moved:
        parts.append(f"moves {', '.join(moved)} (L5) into delivery or completion, where the work "
                     "reaches people who did not build it (L5 human-approval floor)")
    if personal:
        # Ruling g (2026-09-30): the agent drafts an exposure record, the person confirms any
        # exposure that involves real personal data; the record states consent (ruling i).
        parts.append(f"records an exposure with personal or sensitive data: {', '.join(personal)}")
    what = "; and it ".join(parts)
    if runtime in _CANNOT_ASK or (mode and mode not in _ASKS_A_HUMAN):
        why = (f"this runtime ({runtime}) cannot ask a person" if runtime in _CANNOT_ASK
               else f"in this permission mode ({mode}) nobody is asked")
        decision, reason = "deny", (
            f"Mycelium: this write {what}. A person approves that, and {why}. Ask the user to "
            "make this change themselves, or to run the session where they are asked.")
    else:
        decision, reason = "ask", (
            f"Mycelium: this write {what}. Approve only if you, the person, want it to go ahead "
            "now; no project type lowers this.")
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse",
                                             "permissionDecision": decision,
                                             "permissionDecisionReason": reason}}))
