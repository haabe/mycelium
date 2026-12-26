"""Items that open or move a diamond: the doors to the next scale, the outcome setter and the
target, the phase migration, the ladder item, the product paths and a product already live.

Part of next_item.py, which imports every name here; callers go through next_item.
Split out in 0.339.9, text unchanged.
"""
from __future__ import annotations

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
from next_item_delivery import _SHIPPED, LADDER_ID, _children, _l3_item, _l4_launch_item
from next_item_evidence import _unassessed, _where
from next_item_ledger import _CLOSED, _blocked, _state_closed


def _door_item(root: Path, today: str, st: dict) -> dict | None:
    """The L4 and L5 doors, proposed when they can open (v0.254.0); then the L1 to L3 doors.

    E2E runs 19-26: no run reached L4. Its only entrance was /preflight's offer when an L3 enters
    develop, which under test-first (0.253.0) comes before the test that raises the L3's evidence,
    so the lock could not hold then, and nothing offered the L4 again once it did. The L5's
    entrance, /launch-tier, was prompted by nothing when an L4 shipped. "Every diamond needs a way
    in; a documented route that never fires is none" (founder). Each door is proposed once its lock
    holds (L4) or once its L4 has shipped (L5, which starts with recording the launch data)."""
    p = root / ".claude" / "diamonds" / "active.yml"
    if sl is None or yaml is None or not p.exists():
        return None
    try:
        doc = _yaml_load.safe_load(p.read_text(encoding="utf-8")) or {}
        active = [d for d in doc.get("active_diamonds") or []
                  if isinstance(d, dict) and d.get("id") and not _state_closed(d)]
        past = [d for k in ("completed_diamonds", "archived_diamonds") for d in doc.get(k) or []
                if isinstance(d, dict) and d.get("id")]
        past += [d for d in doc.get("active_diamonds") or []
                 if isinstance(d, dict) and d.get("id") and _state_closed(d)]
    except (yaml.YAMLError, OSError, AttributeError):
        return None  # SPEAKS: _fired_proposals reads the same file and reports it unreadable
    for d in active:
        scale = str(d.get("scale", "")).upper()
        phase = _where(d)
        did = str(d["id"])
        if scale == "L3" and phase in ("develop", "deliver") and not _children(active, d, "L4"):
            item = _l3_item(root, today, st, d, phase)
            if item:
                return item
        if scale == "L4" and phase in _SHIPPED and not _children(active, d, "L5"):
            item = _l4_launch_item(root, today, st, d, did)
            if item is None:
                continue
            return item
    return _entry_door(root, today, st, active, past)


# The way into each scale below L4, deepest first (v0.255.0): the scale, the parent scale, the
# skill whose offer is that scale's entrance, and what the door says.
#: Since v0.301.0 (DL-1367; ruling C) an L2 opens on an outcome its L1 has set and an L3 on the
#: target its L2 has chosen, one per outcome and one per target; until then each opened on a record
#: (the opportunity that served the outcome best, the highest-ranked leaf) and only while nothing at
#: its scale was open.
_ENTRY_DOORS = (
    ("L3", "L2", "/mycelium:ost-builder",
     ("{pid} (L2) targets {ref} and no L3 works it: open an L3 on {ref} (`parent: {pid}`) "
      "with about three ideas for it, compared by testing their assumptions.")),
    ("L2", "L1", "/mycelium:ost-builder",
     ("{pid} (L1) has set the outcome {ref} and no L2 maps it: open an L2 on it "
      "(`object_ref: {ref}`), map its opportunities, and choose a target by comparing them.")),
    ("L1", "L0", "/mycelium:wardley-map",
     ("{pid} (L0) has its purpose stated and no L1 is open: open an L1 Strategy diamond on "
      "the first strategic decision, or record that none is open.")),
)


def _had_child(parent: dict, scale: str, diamonds: list[dict]) -> bool:
    """Whether any diamond at `scale`, open or finished, came from this parent."""
    pid, ref = str(parent.get("id")), str(parent.get("object_ref") or "")
    return any(str(d.get("scale", "")).upper() == scale
               and (str(d.get("parent") or d.get("parent_id") or "") == pid
                    or (ref and str(d.get("object_ref") or "") == ref)) for d in diamonds)


def _door_refs(state, scale: str, parent: dict) -> list[str]:
    """What a door at `scale` would open ON under this parent, and is not yet worked (v0.301.0):
    an L2 on each outcome with no live L2 mapping it; an L3 on the L2's target when no live L3
    works it; an L1 once, when none is open."""
    if scale == "L2":
        mapped = {state.l2_outcome(d) for d in state.live("L2")}
        ids = [str(r["id"]) for r in state.roots() if r.get("id")]
        if not ids:  # one outcome with no id: one L2 maps it
            return [] if state.live("L2") else ["the desired outcome"]
        # v0.304.0: under the L1 that set it. With no `set_by`, only a lone live L1 is
        # unambiguous; with several, _setter_item asks which (0.301.0 paired it with the first L1
        # whose lock held).
        pid, lone = str(parent.get("id")), len(state.live("L1")) == 1
        return [i for i in ids if i not in mapped
                and (state.outcome_setter(i) == pid or (not state.outcome_setter(i) and lone))]
    if scale == "L3":
        target = state.l2_target(parent)
        return [target] if target and state.l3_works(parent) is None else []
    return [] if state.live(scale) else [""]


def _setter_item(state, today: str, st: dict) -> dict | None:
    """AN OUTCOME NO L1 IS NAMED AS SETTING, WITH SEVERAL L1s LIVE (v0.304.0): which L1 set it
    is the founder's to say, and the L2 door waits on it rather than guessing a parent."""
    if len(state.live("L1")) <= 1:
        return None
    mapped = {state.l2_outcome(d) for d in state.live("L2")}
    for r in state.roots():
        oid = str(r.get("id") or "")
        if not oid or oid in mapped or state.outcome_setter(oid):
            continue
        iid = f"outcome-setter:{oid}"
        if _blocked(st.get(iid, {}), today):
            continue
        l1s = ", ".join(str(d.get("id")) for d in state.live("L1"))
        return {"id": iid, "diamond": oid, "since": today, "command": "/mycelium:ost-builder",
                "text": (f"The outcome {oid} has no L2 and does not say which L1 set it, and "
                         f"several are live ({l1s}). Say which, and record it as "
                         f"`desired_outcomes[].set_by`; its L2 then opens under that L1."),
                "why": "an L2 opens under the L1 that set its outcome"}
    return None


def _target_item(state, today: str, st: dict, l2: dict) -> dict | None:
    """An L2 with no target (v0.301.0, DL-1367): the choice is the L2's decision (`set_target`),
    by comparing sibling opportunities, never by a score (Torres p103-108)."""
    pid = str(l2["id"])
    iid = f"target-l2:{pid}"
    if state.l2_target(l2) or _blocked(st.get(iid, {}), today):
        return None
    outcome = state.l2_outcome(l2) or "its outcome"
    ruling = str(l2.get("progression_ruling") or "").strip()
    if ruling:
        # A CHOICE IS WRITTEN WHEN IT IS MADE (v0.313.0). A ruling on an L2 with no target judged a
        # choice that was never written: dogfood 2026-10-04, the founder chose a target, set_target
        # was ruled needs-evidence, the agent withheld `target` as if it were the decision, and
        # this item asked every session for a comparison already made.
        when = str(l2.get("progression_ruled_at") or "?")
        return {"id": iid, "diamond": pid, "since": today, "command": "/mycelium:ost-builder",
                "text": (f"{pid} (L2) has a ruling ({ruling}, {when}) but no target: the choice "
                         "that ruling judged was never written. Write it on the L2 as `target: "
                         "{opportunity, chosen_on, compared, why}`; the target is the choice, "
                         "and `set_target` is recorded separately once its gates pass."),
                "why": "a choice is written when it is made; its decision when its gates pass"}
    return {"id": iid, "diamond": pid, "since": today, "command": "/mycelium:ost-builder",
            "text": (f"{pid} (L2) maps {outcome} and has no target: compare its opportunities "
                     "(importance, how well served today, by judgment) and record the choice "
                     "on the L2 as `target: {opportunity, chosen_on, compared, why}`, even "
                     "before `set_target` passes its gates. It can be re-chosen as the tests "
                     "come in."),
            "why": "an L3 opens on the L2's target, and choosing it is the L2's decision"}


MIGRATE = f'python3 "{Path(__file__).resolve().parent / "migrate_phase.py"}"'


def _migrate_item(root: Path, today: str, st: dict) -> dict | None:
    """Diamonds recorded in a shape no longer read (v0.303.0, DL-1368 S3): the migration to the
    decision log, shown first and written on the user's yes. Offered last until v0.307.0, while
    the old shape was read as a fallback; since then it comes right after fired proposals, because
    every door and the ladder read only the new records and would ask again for a decision the
    old record already holds (an L2's target, an L3's front runner)."""
    iid = "migrate-phase:project"
    if sl is None or _blocked(st.get(iid, {}), today):
        return None
    try:
        state = sl.State(str(root))
    except (sl.UnreadableError, sl.CannotCheckError):
        return None  # SPEAKS: _fired_proposals and the ladder item report an unreadable file
    pending = _would_migrate(state)
    if not pending:
        return None
    return {"id": iid, "diamond": pending[0], "since": today, "owner": "agent",
            "command": f"{MIGRATE} --project-dir .",
            "text": (f"{len(pending)} diamond(s) ({', '.join(pending[:4])}) are recorded in a "
                     "shape Mycelium no longer reads (a phase, a `learning_delivery`, or an L2 or "
                     "L3 on one object). Run the migration's dry run, show what it would change, "
                     "and write it with `--write` on the user's yes."),
            "why": "since v0.306.0-0.307.0 those records are not read"}


def _would_migrate(state) -> list[str]:
    """The open diamonds the migration would change (v0.307.0): a recorded phase, a
    `learning_delivery`, or the old one-object L2/L3 shape, asked of the migration itself so the
    offer and the script cannot disagree about what is left."""
    try:
        import copy  # noqa: PLC0415 - only when the offer is computed

        import migrate_phase as mp  # noqa: PLC0415 - the migration's own reading
    except ImportError:
        return []
    doc = copy.deepcopy({"active_diamonds": [d for d in state.by_id.values() if state.is_open(d)]})
    before = {str(d.get("id")): copy.deepcopy(d) for d in doc["active_diamonds"]}
    mp.migrate(doc, state, "1970-01-01")
    return [i for i, d in ((str(x.get("id")), x) for x in doc["active_diamonds"]) if d != before[i]]


def _entry_door(root: Path, today: str, st: dict, active: list[dict],
                past: list[dict] | tuple = ()) -> dict | None:
    """The L1, L2 and L3 doors (v0.255.0). Each scale's entrance was an offer inside one skill
    (/wardley-map, /ost-builder, /ice-score), so a project that never ran that skill was never
    asked, and no test asserted any of the three fired. Founder, 2026-09-25, on the L4 and L5
    doors that had been documented and never fired: "a major mismatch from what I was promised".
    Proposed once the scale's lock holds and nothing at that scale is open; L1 to L3 are the way
    into strategy, opportunity and solution work, where L4 and L5 are one per increment."""
    def live(scale: str) -> list[dict]:
        return [d for d in active if str(d.get("scale", "")).upper() == scale
                and _where(d) not in _CLOSED]
    state = sl.State(str(root))
    for d in live("L2"):
        item = _target_item(state, today, st, d)
        if item:
            return item
    for scale, parent_scale, command, text in _ENTRY_DOORS:
        if scale == "L1" and live(scale):
            continue
        # A parent that never had a child at this scale comes first (v0.283.0). E2E service run 9:
        # two L2s could open an L3; the first in file order was the one whose opportunity was
        # already served (its L3 complete, its solution in production), the founder ruled that door
        # done, and the untried L2 the new L5 was about was never offered. Stable: file order holds
        # within each group.
        history = list(active) + list(past)
        for p in sorted(live(parent_scale), key=lambda x: _had_child(x, scale, history)):
            pid = str(p["id"])
            iid = f"door-{scale.lower()}:{pid}"
            refs = _door_refs(state, scale, p)
            if (not refs or _blocked(st.get(iid, {}), today)
                    or sl.can_open(str(root), scale, parent=pid)):
                continue
            return {"id": iid, "diamond": pid, "since": today, "command": command,
                    "text": text.format(pid=pid, ref=refs[0]),
                    "why": f"the {scale} lock holds and nothing works {refs[0] or scale} yet"}
    return _setter_item(state, today, st)


def _ladder_item(root: Path, today: str, st: dict) -> dict | None:
    """One item for every diamond that could move (v0.251.0). E2E run 21: one item per diamond
    rotated through L3, L0, L1 and L2 session after session, the human snoozed each in turn and
    asked for "until I ask", and the L3 move that go-live needed was buried with the rest. One item,
    delivering diamonds first, one ruling for the family. Per-diamond rulings from 0.250.x still
    hold for their diamond."""
    if _blocked(st.get(LADDER_ID, {}), today):
        return None
    rows = [u for u in _unassessed(root, today) if not _blocked(st.get(u["id"], {}), today)]
    if not rows:
        return None
    lead = rows[0]
    if len(rows) == 1:
        text = lead["text"]
    else:
        rest = ", ".join(f"{r['diamond']} ({r['text'].split('(', 1)[1].split(')', 1)[0]})"
                         for r in rows[1:])
        text = f"{lead['text']} Also waiting: {rest}."
    text += lead.get("hint", "")
    done = [str(r.get("assessed_at")) for r in rows if r.get("assessed_at")]
    return {"id": LADDER_ID, "diamond": lead["diamond"], "since": lead["since"], "text": text,
            "command": lead["command"], "assessed_at": max(done) if done else None,
            "why": "the path to a release moves only when a ruling on a diamond is recorded"}


def _product_paths_item(root: Path, today: str, st: dict) -> dict | None:
    """Ask once where the product's own files live (v0.270.0). The delivery gate knows code by its
    extension; a service's documents, a course's lessons or a publication's chapters it can only
    know by where the project keeps them. E2E second world: a bookkeeping service wrote its whole
    client pack with only an L0 in discover and the gate never fired. Asked as soon as an L0
    exists, of every product type: `app/` for software, `pilot/` for a service, `[]` for code
    only."""
    iid = "product-paths"
    if _blocked(st.get(iid, {}), today):
        return None
    p = root / ".claude" / "diamonds" / "active.yml"
    if yaml is None or not p.exists():
        return None
    try:
        doc = _yaml_load.safe_load(p.read_text(encoding="utf-8")) or {}
    except (yaml.YAMLError, OSError):
        return None  # SPEAKS: _fired_proposals reads the same file and reports it unreadable
    if not isinstance(doc, dict) or "product_paths" in doc:
        return None
    if not any(isinstance(d, dict) and str(d.get("scale", "")).upper() == "L0"
               for k in ("active_diamonds", "completed_diamonds") for d in doc.get(k) or []):
        return None
    return {"id": iid, "since": today, "command": "/mycelium:diamond-assess",
            "text": ("Say where this product's own files live, as `product_paths` at the top of "
                     ".claude/diamonds/active.yml: folders or patterns (`app/` for software, "
                     "`pilot/` for a service's documents, `course/` for lessons), or "
                     "`product_paths: []` if the product is code only. New files there are built "
                     "through the ladder, whatever their kind; code is gated either way."),
            "why": "the delivery gate cannot see a product it does not know the place of"}


#: The id the question about a product already live is asked and answered under (v0.322.0).
ALREADY_LIVE = "already-live"


def _unrecorded_deploy_sign(root: Path) -> tuple[str, str]:
    """(the file that shows this project deploys, when no diamond records who it reaches, else "";
    a note when either half could not be read). The note is printed by main() beside whatever
    item leads: a place nobody could look must not read as "this project does not deploy", nor an
    unreadable diamonds file as "nothing is recorded"."""
    if sl is None:
        return "", ("scale_locks unavailable; whether something from this project is already "
                    "live was not asked")
    sign, unread = sl.deploy_sign(str(root))
    note = ""
    if unread and not sign:
        note = (f"{', '.join(unread)} could not be read, so whether this project deploys is "
                "unknown and whether something is already live was not asked")
    elif sign:
        try:
            if sl.any_exposure_record(str(root)):
                sign = ""  # someone has recorded who this project reaches: nothing to ask
        except (sl.UnreadableError, sl.CannotCheckError) as exc:
            note = (f"the repository has {sign}, and whether an exposure is recorded could not "
                    f"be read ({exc}), so whether something is already live was not asked")
            sign = ""
    return sign, note


def _already_live_item(root: Path, today: str, st: dict) -> tuple[dict | None, str]:
    """Ask once whether something from this project is already in front of real people
    (v0.322.0), and a note when the question could not be worked out.

    The release gate judges a deploy the AGENT runs, against exposure records. A product somebody
    put live by hand has no record and runs no command here. E2E run of 2026-09-26: a product was
    live at two sites with real people's data and was being offered to eight more owners; no
    diamond covered it, it sat outside Security and Privacy for six sessions, and the builder found
    it by hand. Founder ruling, 2026-10-11: ask and offer to record it; never block.

    Asked when the project uses Mycelium, the repository shows it deploys
    (`scale_locks.deploy_sign`) and no diamond carries an exposure record
    (`scale_locks.any_exposure_record`). The sign says the project CAN deploy, not that it is
    live, so this is a question, it claims no more than "can deploy", and it names the file.

    It stops in one of two ways, both existing: a record is written (the condition is gone), or
    the person's answer is ruled in the advisory ledger under `already-live`: a no as `drop`, a
    not-yet as a snooze to a date, and a yes that no open diamond can carry yet as a snooze until
    asked with their words in the note, which `conditions_line` then puts before the agent each
    sitting. Nothing here is read by any gate."""
    # Not a Mycelium project (neither folder): the hooks do nothing there either (v0.318.0).
    uses_mycelium = any((root / ".claude" / f).is_dir() for f in ("canvas", "diamonds"))
    if _blocked(st.get(ALREADY_LIVE, {}), today) or not uses_mycelium:
        return None, ""
    sign, note = _unrecorded_deploy_sign(root)
    if not sign:
        return None, note
    return {
        "id": ALREADY_LIVE, "since": today, "command": "/mycelium:diamond-progress",
        # The person reads this, cut at 240 characters (render_human): the longest sign leaves
        # it whole, and a test holds that.
        "text": (f"This project can deploy ({sign}). Is something from it already in front of "
                 "real people? If yes, say who it reaches, so its security and privacy get "
                 "checked. If no, say so once and this stops."),
        # For the agent only (render): how each answer is recorded. The skill the item names
        # carries the rest (skills/diamond-progress, "Something already live with no record").
        "agent_note": (
            "FOR YOU, NOT THE USER: ask it as a question. The file shows this project can "
            "deploy, not that anything is live. IF YES: record who it reaches as an exposure "
            "record on the diamond that carries that work (`exposures[]`: recorded_at, audience, "
            "channel, until; `reconstructed: true`; `data_class` and `consent` only as they "
            "state them; no gate marked passed), then run Security and Privacy for it. If no "
            "open diamond carries it, say so, offer /mycelium:security-review and "
            "/mycelium:privacy-check on what is live now, and keep their yes: `--ruling snooze "
            '--until asked --note "yes: <who it reaches>; record it when its diamond opens"`. '
            'IF NO: `--ruling drop` with their words; "not yet" is a snooze to a date. It asks '
            "and blocks nothing."),
        "why": "something put live by hand is outside every check until someone records it",
    }, ""
