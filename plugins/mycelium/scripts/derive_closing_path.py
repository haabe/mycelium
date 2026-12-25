#!/usr/bin/env python3
"""derive_closing_path.py — what would close this diamond's current phase, read off the record.

WHY THIS EXISTS (dogfood, 2026-09-09). `/diamond-assess` reports where a diamond stands and which
gates pass. That morning it gave status; the founder had to ask twice ("what's needed to close
define?", "work through the distance points") before the closing path was derived, and every input
to it was already on disk: leaf assumptions with null verdicts, a dated read four days out, a gate
status field stale since a review three days earlier, a ruling already on the founder's desk. His
words, verbatim, on the framework: "too passive about keeping up with data and progress ... The user
most certainly doesn't have the state of every nitbits of the project, and can't tell the agent what
is needed to progress." This script derives the path so the skill prints it rather than the human
asking for it.

WHAT IT DERIVES, per diamond, from three files:
  GATES     `theory_gates_status` entries that are not `pass` (pending, fail, pass-with-risk).
  LEAVES    under opportunities that roll up to or cite the diamond, or that its `object_ref`
            names (an L2's outcome; an L3's opportunity; the opportunity holding an L4's
            solution): candidate/proposed/open leaves
            with an assumption lacking a verdict, and whether a test is named for it (the input the
            Four Risks and Cynefin gates wait on).
  TASKS     open human tasks whose `diamond_ref` names the diamond, with their `horizon`: the dated
            reads the path waits on. Since 0.197.0 also each task's `read_dates` (a pre-registered
            intermediate read such as "+48h"): a read whose date has passed with no activity on the
            task on or after it is printed as READ DUE. Dogfood 2026-09-10: two 48-hour reads were
            registered on two tasks, five sessions ran that day, and nothing read them, because only
            `horizon` was watched.
  STALE     a gate marked pending/fail while every live leaf under the diamond's opportunities
            carries a four_risks block (the 2026-09-09 case: `four_risks: pending` three days after
            a blind review wrote the blocks). Reported as a field to reconcile, not as a pass.
  OWED      `what_would_move_it` / `reader` text on those opportunities that names a ruling or the
            founder: rulings already asked, so the skill says owed rather than re-asking.

It prints a table: gate | what would flip it | owner (agent or human) | date if the record holds
one. It does NOT flip anything, score anything, or move confidence. Where the record holds no input
for a gate it says so ("nothing on record"), which is itself the finding.

PRECONDITION UNMET SPEAKS. No active.yml or no such diamond: prints N/A and exits 0.
Exit 0 always except 2 on a usage error; this is a derivation, not a gate.
"""

from __future__ import annotations

import argparse
import datetime as _dt
import json
import re
import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _yaml_load  # the C parser when PyYAML has one (0.339.4)
import scale_locks as sl  # the transition matrix the gates are read against (0.278.0)
from safe_replace import check_parses, write_checked  # parse-before-write (0.220.0)

TERMINAL_TASK = {"completed", "closed", "cancelled", "abandoned", "done", "scored", "withdrawn"}
LIVE_LEAF = ("candidate", "proposed", "open")
TEST_KEYS = ("cheapest_test", "smallest_test", "falsifier", "test_design")
LINK_KEYS = ("rolls_up_to", "diamond_ref", "diamond", "canvas_refs", "parent_diamond")
#: A four_risks block with fewer dimensions than this is a note, not a block.
FOUR_RISK_DIMS = 4
_RULING = re.compile(r"\b(ruling|founder|human|decide|decision)\b", re.IGNORECASE)


#: A gate the next transition needs with no status at all (v0.278.0).
NOT_RECORDED = "not recorded"


def _unrecorded_gates(d: dict, ai: bool = True) -> dict:
    """Gates the matrix requires for this diamond's next transition that have no status at all
    (v0.278.0). E2E rung L4-define on 0.276.0: an L4 with an empty `theory_gates_status` printed
    "every gate reads pass; nothing to store", the builder read that as nothing to do, and the L4
    stayed in discover for three sessions. A gate never evaluated is pending, not passed."""
    t = _next_transition(d)
    if t is None:
        return {}
    have = d.get("theory_gates_status") or {}
    return {g: NOT_RECORDED for g in sl.transition_gates(str(d.get("scale") or "").upper(), t,
                                                          ai=ai)
            if g not in have}


def _next_transition(d: dict) -> str | None:
    """The phase move this diamond makes next, or None once it is complete."""
    phase = sl.phase_of(d)  # from the decision log only (v0.306.0)
    order = list(sl.PHASE_ORDER)
    if phase not in order or order.index(phase) + 1 >= len(order):
        return None
    return f"{phase}->{order[order.index(phase) + 1]}"


#: Safety gates: the release gate also reads them per exposure record (v0.295.0).
_SAFETY = frozenset(sl.EXPOSURE_GATES) | {"explainability"}


def _gate_groups(r: dict) -> list[tuple[str, list[str]]]:
    """THE PENDING GATES BY WHAT THEY ARE OWED BEFORE (v0.299.0, phase migration stage 3b-2). An
    evidence gate is owed before the decision it guards; a safety gate before anyone outside the
    team meets the work, and the release gate reads it per exposure record as well. One flat list
    showed a gate a later move needs beside the ones the next move waits on."""
    d = r["diamond"]
    t = _next_transition(d)
    need = set(sl.transition_gates(str(d.get("scale") or "").upper(), t)) if t else set()
    made = " and ".join(x.replace("_", " ") for x in sl.transition_decisions(t or ""))
    risk = [g for g in r["gates"] if str(r["gates"][g]).lower() in sl.PASSED]
    owed = [g for g in r["gates"] if g not in risk]
    groups = [
        (f"owed before the next decision ({made})",
         [g for g in owed if g in need and g not in _SAFETY]),
        ((f"safety gates the next decision ({made}) needs; the release gate also reads them per "
          "exposure record"), [g for g in owed if g in need and g in _SAFETY]),
        ("not passed, and not needed for the next decision", [g for g in owed if g not in need]),
        ("passed with a risk recorded (counts as passed; not owed)", risk),
    ]
    return [(h, gs) for h, gs in groups if gs]


def load_yaml(p: Path):
    try:
        return _yaml_load.safe_load(p.read_text(encoding="utf-8")) or {}
    except (yaml.YAMLError, OSError) as e:  # speaks
        print(f"closing-path: cannot parse {p.name}: {e}")
        return {}


def _find_diamond(doc, did: str):
    for key in ("active_diamonds", "parked_diamonds", "diamonds"):
        for d in doc.get(key) or []:
            if isinstance(d, dict) and d.get("id") == did:
                return d
    return None


def _is_live(leaf: dict) -> bool:
    return str(leaf.get("status") or "candidate").lower().startswith(LIVE_LEAF)


def _outcome_key(v) -> str:
    """`opportunities.yml#desired_outcomes.adoption`, `desired_outcomes.adoption` and `adoption`
    all name the same outcome: the last dotted segment, lowercased."""
    s = str(v or "").strip()
    if " " in s:
        # Prose ("l0-purpose - evidence that ...") is a note, not an id. Dogfood 2026-09-11: a
        # definition_of_done.rolls_up_to holding a paragraph keyed to "" by luck of a trailing
        # full stop and the diamond read as unlinked for two days; without the full stop it
        # would have keyed to the last sentence fragment and matched nothing, silently.
        return ""
    return s.split("#")[-1].split(".")[-1].strip().lower()


def _rolls_up_to_prose(d: dict) -> list[str]:
    """`rolls_up_to` values on the diamond that are prose rather than an outcome id."""
    vals = [d.get("rolls_up_to"), (d.get("definition_of_done") or {}).get("rolls_up_to")]
    return [v.strip() for v in vals if isinstance(v, str) and v.strip() and " " in v.strip()]


# WHAT A DIAMOND WORKS ON IS ITS `object_ref` (v0.300.0, DL-1367): a desired outcome for an L1 or
# L2, the target opportunity for an L3, the solution for an L4 or L5. The doors in
# /mycelium:ost-builder open an L2 and an L3 with `object_ref` and no `rolls_up_to`, and no
# opportunity names a diamond id, so through v0.334.1 this script read every door-opened diamond as
# linked to nothing. Dogfood 2026-10-28: five diamonds headlined "NOTHING ON RECORD moves a pending
# gate" while two of them had a dated next step on the opportunity their object_ref names.
_OUTCOME_REF_SCALES = ("L1", "L2")


def _is_open_opp(o) -> bool:
    return isinstance(o, dict) and str(o.get("status", "open")).lower() == "open"


def _diamond_outcomes(d: dict) -> set[str]:
    """Outcomes the diamond rolls up to, read from its top level and its definition_of_done,
    and for an L1 or L2 its `object_ref`. A tree rooted on outcomes ("one root, one tree")
    links opportunities to a diamond only through these; nothing there carries a diamond id."""
    vals = [d.get("rolls_up_to"), (d.get("definition_of_done") or {}).get("rolls_up_to")]
    if str(d.get("scale") or "").upper() in _OUTCOME_REF_SCALES:
        vals.append(d.get("object_ref"))
    return {k for k in (_outcome_key(v) for v in vals if isinstance(v, str)) if k}


def _object_opps(opps_doc, d: dict) -> list[dict]:
    """The open opportunity an L3, L4 or L5's `object_ref` names, or the one holding the solution
    it names, read the way the L3 lock reads it (scale_locks.State.find_opportunity: an
    opportunity id first, then a solution id, sub-opportunities included)."""
    if str(d.get("scale") or "").upper() in _OUTCOME_REF_SCALES:
        return []
    key = sl._ref_key(d.get("object_ref"))  # noqa: SLF001 - the one reference parser, not a copy
    if not key:
        return []
    every, stack = [], list(opps_doc.get("opportunities") or [])
    while stack:
        o = stack.pop(0)
        if isinstance(o, dict):
            every.append(o)
            stack.extend(o.get("sub_opportunities") or [])
    def holds(o: dict) -> bool:
        return any(isinstance(s, dict) and str(s.get("id", "")) == key
                   for s in o.get("solutions") or [])

    hit = [o for o in every if str(o.get("id", "")) == key] or [o for o in every if holds(o)]
    return [o for o in hit[:1] if _is_open_opp(o)]


def _opps_for(opps_doc, did: str, outcomes: set[str] | None = None,
              diamond: dict | None = None) -> list[dict]:
    """Open opportunities that cite the diamond by id in a link key, OR roll up to an outcome
    the diamond itself rolls up to, OR are the one its `object_ref` names (an L3 or below).
    Without the second branch an outcome-rooted tree reads as 0 of 0 leaves for every diamond,
    which the dogfood repo hit the day this script shipped; without the third, so does every
    diamond opened through a door."""
    out = []
    for o in opps_doc.get("opportunities") or []:
        if not _is_open_opp(o):
            continue
        links = yaml.dump({k: v for k, v in o.items() if k in LINK_KEYS}, allow_unicode=True)
        by_outcome = bool(outcomes) and _outcome_key(o.get("rolls_up_to")) in outcomes
        # Whole-id match: a bare substring test let a short id ("d", "l2") match any link
        # text containing it, so unrelated opportunities were counted as this diamond's.
        cited = re.search(r"(?<![\w-])" + re.escape(did) + r"(?![\w-])", links) is not None
        if cited or by_outcome:
            out.append(o)
    for o in _object_opps(opps_doc, diamond or {}):
        if not any(x is o for x in out):
            out.append(o)
    return out


def _test_named(leaf: dict, a: dict) -> bool:
    if any(str(k).startswith(("test", "cheapest")) for k in a):
        return True
    ra = leaf.get("riskiest_assumption")
    return isinstance(ra, dict) and any(isinstance(ra.get(k), str) for k in TEST_KEYS)


def _leaf_rows(opps: list[dict]) -> list[dict]:
    rows = []
    for o in opps:
        for s in o.get("solutions") or []:
            if not isinstance(s, dict) or not _is_live(s):
                continue
            for a in s.get("assumptions") or []:
                if not isinstance(a, dict) or a.get("verdict") not in (None, "", "pending"):
                    continue
                rows.append(
                    {
                        "opp": o.get("id"),
                        "leaf": s.get("id"),
                        "assumption": a.get("id"),
                        "statement": str(a.get("statement", ""))[:90],
                        "test_named": _test_named(s, a),
                    }
                )
    return rows


def _leaf_totals(opps: list[dict]) -> tuple[int, int]:
    total = reviewed = 0
    for o in opps:
        for s in o.get("solutions") or []:
            if not isinstance(s, dict) or not _is_live(s):
                continue
            total += 1
            fr = s.get("four_risks")
            if isinstance(fr, dict) and len(fr) >= FOUR_RISK_DIMS:
                reviewed += 1
    return total, reviewed


_READ_DATE = re.compile(r"(\d{4})[-_](\d{2})[-_](\d{2})")


def _activity_dates(t: dict) -> list[str]:
    """Every ISO date the task itself carries: touch_log dates, dated field NAMES
    (`read_48h_2026_09_11`, `reply_sent_2026_08_11`), updated_at. The same sources
    session-start's staleness label reads, so a read counts as recorded by exactly the
    activity that would refresh the task's clock."""
    out = []
    for k in ("updated_at", "reopened_at", "commitment_received_at"):
        v = t.get(k)
        if isinstance(v, str) and _READ_DATE.match(v):
            out.append(v[:10])
    for lk in ("touch_log", "partial_findings"):
        for e in t.get(lk) or []:
            d = e.get("date") if isinstance(e, dict) else None
            if isinstance(d, str) and _READ_DATE.match(d):
                out.append(d[:10])
    for k in t:
        m = _READ_DATE.search(str(k))
        if m:
            out.append("-".join(m.groups()))
    return out


def reads_for(t: dict, today: str) -> list[dict]:
    """Pre-registered reads on a task, from `read_dates` (strings led by a date, or
    {date, what} mappings). A read is DUE when its date is on or before `today` and the task
    holds no activity dated on or after it; UPCOMING when its date is after today; RECORDED
    otherwise. Reads with no parseable date are skipped: a string nothing can date is prose."""
    out = []
    acts = _activity_dates(t)
    for r in t.get("read_dates") or []:
        if isinstance(r, dict):
            date, what = str(r.get("date") or ""), str(r.get("what") or "")
        else:
            date, what = str(r), ""
        m = _READ_DATE.search(date)
        if not m:
            continue
        iso = "-".join(m.groups())
        if not what:
            what = date[m.end() :].strip(" :()-")
        if iso > today:
            state = "upcoming"
        elif any(a >= iso for a in acts):
            state = "recorded"
        else:
            state = "DUE"
        out.append({"date": iso, "what": what, "state": state})
    return out


# EACH SCALE HAS ITS OWN OBJECT, AND ONLY TWO OF THEM ARE LEAVES (v0.227.0). L0 is a purpose
# and L1 a strategy bet; neither is closed by a solution leaf, and both say in their own
# definition_of_done what closes them and where that is read. Dogfood 2026-09-17: a verdict
# landed on a solution-level assumption, this script announced "the path can now be chosen" on
# the L1 diamond, and the founder ruled that it could not, because that diamond is decided by its
# bar, read from one task. So for L0 and L1, when a bar exists, the inputs are the bar's: its
# date, and the tasks its live fields name. Leaves stay the inputs for L2 and L3, and for an L0
# or L1 diamond with no bar, where there is nothing else to read.
DOD_SCALES = ("L0", "L1")
#: The bar's LIVE fields. `log` and `testimony_instances` are history and name many tasks.
_DOD_LIVE_KEYS = ("signal", "signal_source", "threshold", "kill_criterion", "branches",
                  "measure", "evidence_ref", "offers")
_TASK_REF = re.compile(r"\bht-\d+\b")


def _dod_inputs(d: dict) -> dict | None:
    dod = d.get("definition_of_done")
    if str(d.get("scale") or "").upper() not in DOD_SCALES or not isinstance(dod, dict):
        return None
    live = {k: dod[k] for k in _DOD_LIVE_KEYS if k in dod}
    if not live:
        # A definition_of_done that only points at an outcome (`rolls_up_to`) is not a bar:
        # nothing in it says what closes the diamond, so the leaf derivation still applies.
        return None
    kc = dod.get("kill_criterion") if isinstance(dod.get("kill_criterion"), dict) else {}
    if kc and "premortem" in kc:
        # v0.318.1: a premortem is "the failure it was generated from" (define-done), a story told
        # in the past tense; a task it mentions is history, not an input. Dogfood 2026-10-09: an
        # L1's premortem named another diamond's task "(ht-130)" and the check made it a closing
        # input of the L1.
        live["kill_criterion"] = {k: v for k, v in kc.items() if k != "premortem"}
    return {
        "date": str(kc.get("date") or ""),
        "tasks": sorted(set(_TASK_REF.findall(yaml.safe_dump(live, allow_unicode=True)))),
    }


def _open_tasks_for(
    tasks_doc, did: str, today: str | None = None, named: tuple[str, ...] = ()
) -> list[dict]:
    out = []
    if not isinstance(tasks_doc, dict):
        return out
    today = today or _dt.datetime.now(tz=_dt.timezone.utc).date().isoformat()
    for key, lst in tasks_doc.items():
        if not isinstance(lst, list) or key == "completed_tasks":
            continue
        for t in lst:
            if not isinstance(t, dict) or str(t.get("status", "")).lower() in TERMINAL_TASK:
                continue
            if did in str(t.get("diamond_ref", "")) or str(t.get("id")) in named:
                out.append(
                    {
                        "id": t.get("id"),
                        "status": t.get("status"),
                        "horizon": t.get("horizon"),
                        "reads": reads_for(t, today),
                    }
                )
    return out


def _owed(opps: list[dict]) -> list[tuple[str, str]]:
    out = []
    for o in opps:
        for k in ("what_would_move_it", "reader"):
            v = o.get(k)
            if isinstance(v, str) and _RULING.search(v):
                out.append((str(o.get("id")), v.strip().split("\n")[0][:110]))
    return out


def derive(root: Path, did: str, today: str | None = None) -> dict | None:
    canvas = root / ".claude" / "canvas"
    active = root / ".claude" / "diamonds" / "active.yml"
    if not active.exists():
        return None
    d = _find_diamond(load_yaml(active), did)
    if d is None:
        return None
    opps_path, tasks_path = canvas / "opportunities.yml", canvas / "human-tasks.yml"
    outcomes = _diamond_outcomes(d)
    dod = _dod_inputs(d)
    opps = _opps_for(load_yaml(opps_path) if opps_path.exists() else {}, did, outcomes, d)
    tasks = _open_tasks_for(
        load_yaml(tasks_path) if tasks_path.exists() else {},
        did,
        today,
        tuple(dod["tasks"]) if dod else (),
    )
    gates = {
        k: v for k, v in (d.get("theory_gates_status") or {}).items() if str(v).lower() != "pass"
    }
    gates.update(_unrecorded_gates(d, ai=sl.ai_detected(str(root))))
    total, reviewed = _leaf_totals(opps)
    stale = [g for g in gates if g == "four_risks" and total and reviewed == total and not dod]
    today_s = today or _dt.datetime.now(tz=_dt.timezone.utc).date().isoformat()
    return {
        "diamond": d,
        "gates": gates,
        "dod": dod,
        "dod_date_passed": bool(dod and dod["date"] and dod["date"] < today_s),
        "leaves": [] if dod else _leaf_rows(opps),
        "tasks": tasks,
        "stale": stale,
        "owed": _owed(opps),
        "n_opps": len(opps),
        "leaf_totals": (total, reviewed),
        "outcomes": sorted(outcomes),
        "rolls_up_to_prose": _rolls_up_to_prose(d),
        "reads_due": [
            (t["id"], r) for t in tasks for r in t.get("reads") or [] if r["state"] == "DUE"
        ],
    }


def _print_gates(r: dict) -> None:
    """The gate table, grouped by what each gate is owed before (v0.299.0)."""
    print("gate | what would flip it | owner | date")
    if not r["gates"]:
        print("(none pending) | every gate the next decision needs reads pass | - | -")
    for heading, gs in _gate_groups(r):
        print(f"{heading}:")
        for g in gs:
            print(_gate_row(g, r["gates"][g], r))


def _gate_row(g: str, v, r: dict) -> str:
    if v == NOT_RECORDED:
        did = r["diamond"].get("id", "?")
        return (
            f"{g} ({v}) | never evaluated: the assessment judges it and records the result "
            f"(/mycelium:diamond-progress {did}) | agent | now"
        )
    return _recorded_gate_row(g, v, r)


def _recorded_gate_row(g: str, v, r: dict) -> str:
    total, reviewed = r["leaf_totals"]
    if g in r["stale"]:
        return (
            f"{g} ({v}) | STALE FIELD: all {reviewed} of {total} live leaves carry a "
            "four_risks block; reconcile the status, do not re-review | agent | now"
        )
    if g == "four_risks" and r.get("dod"):
        scale = str(r["diamond"].get("scale") or "?")
        return (
            f"{g} ({v}) | sourced from solution leaves, which do not close an {scale} diamond; "
            f"this one closes on its definition of done | human | {r['dod']['date'] or '-'}"
        )
    if g == "four_risks":
        return (
            f"{g} ({v}) | a chosen leaf with four_risks and a validated riskiest assumption "
            f"({reviewed} of {total} live leaves have a block) "
            "| human chooses, agent tests | -"
        )
    if g == "cynefin":
        return f"{g} ({v}) | assumption-test evidence on record for a complex domain | agent | -"
    if g == "evidence":
        # SAY WHAT IS CHECKED, NOT WHAT WOULD BE NICE TO CHECK. Through v0.334.1 this row
        # read "an external source landed on a canvas entry this diamond cites", in the column of
        # conditions, while no code looked for one: the gate is `theory_gates_status.evidence`,
        # set by hand, and scale_locks reads only that field. Dogfood 2026-10-15: external
        # sources landed on l5-market's entries for ten days and the founder and the agent both
        # read the unchanged row as "nothing has landed".
        did = r["diamond"].get("id", "?")
        return (
            f"{g} ({v}) | ruled by hand: theory_gates_status.evidence moves only when someone "
            f"weighs the evidence on record and rules (/mycelium:diamond-progress {did}); no "
            "source is watched for it, so a source landing does not change this row "
            "| human + agent | -"
        )
    return f"{g} ({v}) | nothing on record names an input for this gate | - | -"


def _print_dod(r: dict) -> None:
    dod = r.get("dod")
    if not dod:
        return
    scale = str(r["diamond"].get("scale") or "?")
    print(f"definition of done (what closes an {scale} diamond; solution leaves do not):")
    print(f"  bar date {dod['date'] or 'NOT SET: a bar with no date cannot expire'}")
    print(f"  read from {', '.join(dod['tasks']) or 'NO TASK NAMED in the live fields of the bar'}")
    if r.get("dod_date_passed"):
        print(f"  DATE PASSED on {dod['date']}: apply the bar's first true line, or say why not")


def _print_inputs(r: dict) -> None:
    _print_dod(r)
    if r["leaves"]:
        print("leaf assumptions without a verdict (the inputs Four Risks and Cynefin wait on):")
        for lr in r["leaves"]:
            how = (
                "test named; agent can run or schedule it"
                if lr["test_named"]
                else "NO TEST NAMED; design one or archive the leaf"
            )
            print(f"  {lr['opp']} {lr['leaf']} {lr['assumption']} | {lr['statement']} | {how}")
    if r["reads_due"]:
        print(
            f"READ DUE on {len(r['reads_due'])} task(s): a pre-registered read whose date has "
            "passed with nothing recorded on the task since (run it, record it on the task):"
        )
        for tid, rd in r["reads_due"]:
            print(f"  {tid} | read dated {rd['date']} | {rd['what'] or 'no description'}")
    if r["tasks"]:
        print("open human tasks on this diamond (dated reads the path waits on):")
        for t in sorted(r["tasks"], key=lambda x: str(x.get("horizon") or "9999")):
            nxt = [x for x in t.get("reads") or [] if x["state"] == "upcoming"]
            tail = f" | next read {min(x['date'] for x in nxt)}" if nxt else ""
            print(f"  {t['id']} {t['status']} | horizon {t.get('horizon') or 'undated'}{tail}")
    if r["owed"]:
        print("rulings already asked (say owed, do not re-ask):")
        for oid, line in r["owed"]:
            print(f"  {oid} | {line}")
    if not (r["leaves"] or r["tasks"] or r["owed"]) and r["gates"]:
        print(
            "nothing on record moves any pending gate: no live assumption, no open task, "
            "no declared reader. That is the finding."
        )


# ---------------------------------------------------------------- store where it fires (v0.187.0)
#
# WHY (dogfood 2026-09-09, DL-1242). The closing path was derived twice into the decision log,
# which nothing reads at the moment the condition is met. Founder: "did you log what would close
# define so that when it happens it actually does so?" It had not been. The fix on the dogfood side
# was a hand-written field on the diamond plus `reader` on the assumptions and `on_close` on the
# tasks it names. `--write` does that from the derivation, and `--all --write` at session start
# re-derives every diamond, so a stored condition is never older than the last start (a stored
# condition can go stale against the tree; k8s re-reconciles rather than trusting the last write).
# What the controller ACTS on is deliberately narrow: it stores, it stamps readers, and it detects
# that a named input has landed (an assumption got a verdict, a task closed). It never flips a
# gate, moves confidence or chooses a path; those stay human and are PARKED as one proposal line
# with the options, per the 2026-09-09 discovery (F2: do the derivable step, park the ruling).
#
# Hand-written sub-keys under `closes_on` (`routes_on_record`, `then_do`, `caveat`, `why_a_field`)
# are PRESERVED across re-derivation; only the derived keys are replaced.

DERIVED_KEYS = ("stored_at", "gates", "inputs", "fired")
_INLINE_MAX = 80
_ROW_OWNER, _ROW_DATE = 2, 3
PRESERVED_KEYS = ("routes_on_record", "then_do", "caveat", "why_a_field", "does_not_close")

# WHAT THIS SCRIPT WRITES INSIDE THE DERIVED KEYS, AND NOTHING ELSE (v0.322.1).
# Session start re-derives every diamond and replaces `gates`, `inputs` and `fired` whole. Whatever
# a person had written inside them (a `note:` on a gate row, an input of their own, any other key
# under `closes_on`) was gone after the next start, and nothing said so. The script cannot carry
# what it does not understand, so it refuses instead: a stored block that holds anything outside
# the shapes below is left untouched, and one `CLOSING PATH NOT STORED` line names the diamond,
# the place and what to do. A hand edit to the VALUE of a key listed here is still replaced: it
# cannot be told from a stale derivation. A YAML comment inside the block is not seen either.
_ITEM_KEYS = {
    "gates": frozenset({"gate", "status", "what_would_flip_it", "owner", "date"}),
    "inputs": frozenset({"kind", "id", "ref", "state", "date"}),
    "fired": frozenset({"id", "kind", "landed_as", "noticed_at", "proposal", "ruling", "ruled_at"}),
}
#: An input is an assumption or a task; only a task carries a `date` (its horizon).
_INPUT_KINDS = ("assumption", "task")
#: What the renderer reads from every fired entry; one without them was not written here.
_FIRED_NEEDS = ("id", "kind", "landed_as", "noticed_at", "proposal")
_PLACES_SHOWN = 4
NOT_STORED = "CLOSING PATH NOT STORED"


def _hand_written_in(key: str, n: int, item) -> list[str]:
    """What one stored item of `gates`, `inputs` or `fired` holds that this script never writes."""
    if not isinstance(item, dict):
        return [f"{key}[{n}] (not a mapping)"]
    found = [f"{key}[{n}].{k}" for k in item if k not in _ITEM_KEYS[key]]
    if key == "inputs":
        kind = item.get("kind")
        if kind not in _INPUT_KINDS:
            found.append(f"inputs[{n}].kind ({kind})")
        elif kind == "assumption" and "date" in item:
            found.append(f"inputs[{n}].date")
    if key == "fired":
        found += [f"fired[{n}] (no {k})" for k in _FIRED_NEEDS if k not in item]
    return found


def hand_written(stored) -> list[str]:
    """Every place in a stored `closes_on` block that holds something this script never writes,
    so a rewrite would delete it. Empty for a block the script wrote itself, with or without the
    preserved keys and a ruling on a fired entry."""
    if not isinstance(stored, dict):
        return []
    found = [str(k) for k in stored if k not in DERIVED_KEYS and k not in PRESERVED_KEYS]
    for key in _ITEM_KEYS:
        items = stored.get(key)
        if items is None:
            continue
        if not isinstance(items, list):
            found.append(f"{key} (not a list)")
            continue
        for n, item in enumerate(items):
            found += _hand_written_in(key, n, item)
    return found


def not_stored_line(did: str, places: list[str]) -> str:
    """One line, because session-start.sh relays it by its first words."""
    shown = ", ".join(places[:_PLACES_SHOWN])
    if len(places) > _PLACES_SHOWN:
        shown += f" and {len(places) - _PLACES_SHOWN} more"
    return (
        f"{NOT_STORED} for {did}: its stored closes_on holds hand-written content this script "
        f"never writes ({shown}), and storing today's derivation would delete it, so nothing was "
        f"written to this diamond. Move that content to a key that is kept across derivations "
        f"({', '.join(PRESERVED_KEYS)}; under a fired entry, ruling and ruled_at); the next "
        f"session start then stores the path again."
    )


def _indent_of(line: str) -> int:
    return len(line) - len(line.lstrip(" "))


def _block_scalar(key: str, text: str, indent: int) -> list[str]:
    pad = " " * indent
    out = [f"{pad}{key}: >-"]
    out += [f"{pad}  {ln}" if ln.strip() else "" for ln in text.rstrip("\n").split("\n")]
    return out


def _render_fired(fired: list[dict], indent: int) -> list[str]:
    pad = " " * indent
    if not fired:
        return [f"{pad}  fired: []"]
    out = [f"{pad}  fired:"]
    for f in fired:
        out.append(f"{pad}  - id: {f['id']}")
        out.append(f"{pad}    kind: {f['kind']}")
        out.append(f"{pad}    landed_as: {json.dumps(f['landed_as'])}")
        out.append(f"{pad}    noticed_at: '{f['noticed_at']}'")
        out += _block_scalar("proposal", f["proposal"], indent + 4)
        # A hand-written ruling on a fired entry is preserved: the block is script-owned but
        # the answer to its own question is not (dogfood 2026-09-11: the first FIRED was ruled
        # "does not choose a path" and the ruling had nowhere to live).
        if f.get("ruling"):
            out += _block_scalar("ruling", str(f["ruling"]), indent + 4)
        if f.get("ruled_at"):
            out.append(f"{pad}    ruled_at: '{f['ruled_at']}'")
    return out


def _render_closes_on(entry: dict, indent: int) -> list[str]:
    """Render the closes_on mapping as YAML lines at `indent` (the diamond's field indent)."""
    pad = " " * indent
    out = [f"{pad}closes_on:"]
    out.append(f"{pad}  stored_at: '{entry['stored_at']}'")
    out.append(f"{pad}  gates:")
    for g in entry["gates"]:
        out.append(f"{pad}  - gate: {g['gate']}")
        out.append(f"{pad}    status: {json.dumps(g['status'])}")
        out += _block_scalar("what_would_flip_it", g["what_would_flip_it"], indent + 4)
        out.append(f"{pad}    owner: {json.dumps(g['owner'])}")
        out.append(f"{pad}    date: {json.dumps(str(g['date']))}")
    out.append(f"{pad}  inputs:")
    if not entry["inputs"]:
        out[-1] = f"{pad}  inputs: []"
    for inp in entry["inputs"]:
        out.append(f"{pad}  - kind: {inp['kind']}")
        out.append(f"{pad}    id: {inp['id']}")
        out.append(f"{pad}    ref: {json.dumps(inp['ref'])}")
        out.append(f"{pad}    state: {json.dumps(inp['state'])}")
        if inp.get("date"):
            out.append(f"{pad}    date: '{inp['date']}'")
    out += _render_fired(entry.get("fired") or [], indent)
    for k in PRESERVED_KEYS:
        if k in entry and entry[k] is not None:
            out += _render_preserved(k, entry[k], indent + 2)
    return out


def _render_preserved(key: str, value, indent: int) -> list[str]:
    """Re-emit a preserved hand-written sub-key. Strings become block scalars; lists of dicts and
    dicts are emitted as simple YAML; anything else falls back to JSON-quoted scalars."""
    pad = " " * indent
    if isinstance(value, str):
        return _block_scalar(key, value, indent)
    if isinstance(value, list):
        out = [f"{pad}{key}:"]
        for item in value:
            if isinstance(item, dict):
                first = True
                for k, v in item.items():
                    lead = f"{pad}- " if first else f"{pad}  "
                    first = False
                    if isinstance(v, str) and ("\n" in v or ": " in v or len(v) > _INLINE_MAX):
                        out.append(f"{lead}{k}: >-")
                        out += [f"{pad}    {ln}" for ln in v.rstrip("\n").split("\n")]
                    else:
                        out.append(f"{lead}{k}: {json.dumps(v, ensure_ascii=False)}")
            else:
                out.append(f"{pad}- {json.dumps(item, ensure_ascii=False)}")
        return out
    if isinstance(value, dict):
        out = [f"{pad}{key}:"]
        for k, v in value.items():
            out += _render_preserved(k, v, indent + 2)
        return out
    return [f"{pad}{key}: {json.dumps(value, ensure_ascii=False)}"]


def _assumption_index(opps_doc) -> dict[str, dict]:
    """Every assumption in the tree by id, live or not, with its leaf and opp ids and verdict."""
    idx = {}
    for o in (opps_doc.get("opportunities") or []) if isinstance(opps_doc, dict) else []:
        for s in o.get("solutions") or []:
            if not isinstance(s, dict):
                continue
            for a in s.get("assumptions") or []:
                if isinstance(a, dict) and a.get("id"):
                    idx[str(a["id"])] = {
                        "opp": o.get("id"),
                        "leaf": s.get("id"),
                        "verdict": a.get("verdict"),
                    }
    return idx


def _task_index(tasks_doc) -> dict[str, dict]:
    idx = {}
    if not isinstance(tasks_doc, dict):
        return idx
    for key, lst in tasks_doc.items():
        if isinstance(lst, list):
            for t in lst:
                if isinstance(t, dict) and t.get("id"):
                    idx[str(t["id"])] = {
                        "status": t.get("status"),
                        "horizon": t.get("horizon"),
                        "list": key,
                    }
    return idx


def _route_refs(existing: dict | None, diamond: dict | None = None) -> list[str]:
    """Assumption and task ids named by hand in routes_on_record, so a route the script cannot
    derive (an outcome-rooted tree, a closed parent node) is still watched. Reads the stored
    closes_on AND any hand-written sibling field whose name ends in closes_on (the dogfood
    canvas wrote `define_closes_on` by hand before this existed)."""
    refs = []
    routes = list((existing or {}).get("routes_on_record") or [])
    for k, v in (diamond or {}).items():
        # A hand-written condition marked `superseded` is history: its routes stop being watched,
        # or a retired condition keeps firing proposals its owner has already ruled against.
        if (k != "closes_on" and str(k).endswith("closes_on") and isinstance(v, dict)
                and not v.get("superseded")):
            routes += list(v.get("routes_on_record") or [])
    for r in routes:
        if not isinstance(r, dict):
            continue
        for k in ("assumption", "task", "fires_when"):
            v = str(r.get(k) or "")
            refs += re.findall(r"\b(a-[0-9a-z]+-\d+|ht-\d+)\b", v)
    return refs


def _landed_as(pi: dict, aidx: dict, tidx: dict) -> str:
    """How a stored watched input has landed ("verdict held", "status completed"); "" if it has not.

    Only a watched input that was OPEN when stored can land: an input first watched in a landed
    state (a task already completed, a verdict already on record) is state, not news."""
    pid = str(pi.get("id"))
    prev_state = str(pi.get("state") or "").lower()
    if pi.get("kind") == "assumption":
        v = (aidx.get(pid) or {}).get("verdict")
        if prev_state == "no verdict" and v not in (None, "", "pending"):
            return f"verdict {v}"
    elif pi.get("kind") == "task":
        status = (tidx.get(pid) or {}).get("status")
        if prev_state not in TERMINAL_TASK and str(status or "").lower() in TERMINAL_TASK:
            return f"status {status}"
    return ""


def landed_unnoticed(root: Path, kind: str) -> list[dict]:
    """Stored watched inputs of `kind` ("task" or "assumption") that have landed and are not
    under `fired` yet: one {diamond, id, landed_as} per input. Reads, writes nothing (v0.337.10).

    WHY (dogfood, 2026-12-06). `--write` stamps `on_close` on each watched task and `reader` on
    each watched assumption: "the session that closes it re-runs derive_closing_path.py ... and
    acts on the proposal it prints". Nothing read either stamp when the task closed or the verdict
    was written, so the landing was first noticed by the next session start. Two tasks the
    founder closed on 2026-12-02 were raised on 2026-12-05 as CLOSING PATH FIRED, "read its
    findings against the gate", to a session that had none of the findings in front of it.
    post-write-nudge.sh calls this after a write to human-tasks.yml or opportunities.yml, so the
    session that makes the landing is the one told. The canvas file is read only when some open
    diamond stores an open input of that kind: a project with no stored closing path pays for
    one read of active.yml."""
    active = root / ".claude" / "diamonds" / "active.yml"
    if not active.exists():
        return []
    doc = load_yaml(active)
    watched = []
    for key in ("active_diamonds", "diamonds"):
        for d in (doc.get(key) or []) if isinstance(doc, dict) else []:
            if not isinstance(d, dict) or not d.get("id") or _not_derived_line(str(d["id"]), d):
                continue
            co = d.get("closes_on") if isinstance(d.get("closes_on"), dict) else {}
            fired = {f.get("id") for f in (co.get("fired") or []) if isinstance(f, dict)}
            kept = bool(hand_written(co))
            watched += [
                (str(d["id"]), i, kept)
                for i in (co.get("inputs") or [])
                if isinstance(i, dict) and i.get("kind") == kind and i.get("id") not in fired
            ]
    if not watched:
        return []
    canvas = root / ".claude" / "canvas"
    name = "human-tasks.yml" if kind == "task" else "opportunities.yml"
    data = load_yaml(canvas / name) if (canvas / name).exists() else {}
    aidx = _assumption_index(data) if kind == "assumption" else {}
    tidx = _task_index(data) if kind == "task" else {}
    out = []
    for did, i, kept in watched:
        landed = _landed_as(i, aidx, tidx)
        if landed:
            out.append(
                {"diamond": did, "id": str(i["id"]), "landed_as": landed, "not_storable": kept}
            )
    return out


def landed_line(root: Path, kind: str) -> str:
    """The line the post-write hook hands the agent; "" when nothing has landed unnoticed."""
    found = landed_unnoticed(root, kind)
    if not found:
        return ""
    by_diamond: dict[str, list[str]] = {}
    for f in found:
        by_diamond.setdefault(f["diamond"], []).append(f"{f['id']} ({f['landed_as']})")
    not_storable = {f["diamond"] for f in found if f["not_storable"]}
    parts = []
    for did, items in by_diamond.items():
        if did in not_storable:
            # The re-derivation this line would ask for is refused on such a block (v0.322.1), so
            # the input would never move under `fired` and the same advice would repeat for good.
            parts.append(
                f"{', '.join(items)} is named on {did}'s closing path and has landed. This "
                f"session holds what it found, and the next one will not: read the finding "
                f"against the gate it was waiting on now, then run /mycelium:diamond-progress "
                f"{did} or record in the decision log why it chooses no path. The stored "
                f"closes_on holds hand-written content, so the script will not store over it "
                f"and this line repeats until that content is moved to a kept key (`python3 "
                f'"{Path(__file__).resolve()}" --project-dir . --diamond-id {did} --write` '
                f"names the places)."
            )
            continue
        parts.append(
            f"{', '.join(items)} is named on {did}'s closing path and has landed. This session "
            f"holds what it found, and the next one will not: run `python3 "
            f'"{Path(__file__).resolve()}" --project-dir . --diamond-id {did} --write` now, read '
            f"the finding against the gate it was waiting on, then run /mycelium:diamond-progress "
            f"{did}, or write `ruling:` and `ruled_at:` under its entry in "
            f"`closes_on.fired` saying why it chooses no path."
        )
    return "CLOSING PATH INPUT LANDED: " + " ".join(parts)


def build_closes_on(  # noqa: C901, PLR0912, PLR0915 — one derivation, three input kinds, two landings
    root: Path, did: str, today: str
) -> tuple[dict | None, dict | None]:
    """Derive the stored form: gates rows, watched inputs (assumptions without a verdict, open
    tasks, hand-named routes), and what has FIRED since the previous store. Returns
    (entry, previous)."""
    r = derive(root, did)
    if r is None:
        return None, None
    d = r["diamond"]
    prev = d.get("closes_on") if isinstance(d.get("closes_on"), dict) else None
    canvas = root / ".claude" / "canvas"
    aidx = _assumption_index(
        load_yaml(canvas / "opportunities.yml") if (canvas / "opportunities.yml").exists() else {}
    )
    tidx = _task_index(
        load_yaml(canvas / "human-tasks.yml") if (canvas / "human-tasks.yml").exists() else {}
    )
    gates = []
    for g, v in r["gates"].items():
        row = _gate_row(g, v, r).split(" | ")
        gates.append(
            {
                "gate": g,
                "status": str(v),
                "what_would_flip_it": row[1] if len(row) > 1 else "",
                "owner": row[_ROW_OWNER] if len(row) > _ROW_OWNER else "-",
                "date": row[_ROW_DATE] if len(row) > _ROW_DATE else "-",
            }
        )
    inputs = []
    seen = set()
    for lr in r["leaves"]:
        aid = str(lr["assumption"])
        if aid in seen:
            continue
        seen.add(aid)
        inputs.append(
            {
                "kind": "assumption",
                "id": aid,
                "ref": f"opportunities.yml#{lr['opp']}.{lr['leaf']}",
                "state": "no verdict",
            }
        )
    for t in r["tasks"]:
        tid = str(t["id"])
        if tid in seen:
            continue
        seen.add(tid)
        inputs.append(
            {
                "kind": "task",
                "id": tid,
                "ref": f"human-tasks.yml#{tid}",
                "state": str(t.get("status") or "open"),
                "date": t.get("horizon"),
            }
        )
    for ref in _route_refs(prev, d):
        if ref in seen:
            continue
        seen.add(ref)
        if ref.startswith("ht-"):
            inputs.append(
                {
                    "kind": "task",
                    "id": ref,
                    "ref": f"human-tasks.yml#{ref}",
                    "state": str((tidx.get(ref) or {}).get("status") or "unknown"),
                    "date": (tidx.get(ref) or {}).get("horizon"),
                }
            )
        else:
            a = aidx.get(ref) or {}
            inputs.append(
                {
                    "kind": "assumption",
                    "id": ref,
                    "ref": f"opportunities.yml#{a.get('opp', '?')}.{a.get('leaf', '?')}",
                    "state": "no verdict"
                    if a.get("verdict") in (None, "", "pending")
                    else f"verdict {a.get('verdict')}",
                }
            )
    # what fired: a previously watched input whose state moved to a landing
    fired = list((prev or {}).get("fired") or [])
    already = {f.get("id") for f in fired if isinstance(f, dict)}
    prev_inputs = {
        i.get("id"): i for i in ((prev or {}).get("inputs") or []) if isinstance(i, dict)
    }
    for pid, pi in prev_inputs.items():
        if pid in already:
            continue
        if not _landed_as(pi, aidx, tidx):
            continue
        if pi.get("kind") == "assumption":
            a = aidx.get(str(pid)) or {}
            v = a.get("verdict")
            if v not in (None, "", "pending"):
                fired.append(
                    {
                        "id": pid,
                        "kind": "assumption",
                        "landed_as": f"verdict {v}",
                        "noticed_at": today,
                        "proposal": (
                            f"{pid} has a verdict ({v}), the first input named on this "
                            f"diamond's closing path to land. The path can now be chosen: "
                            f"run /mycelium:diamond-progress "
                            f"{did}, or rule that this verdict does not choose one: write "
                            f"`ruling:` and `ruled_at:` under this fired entry and say why."
                        ),
                    }
                )
        elif pi.get("kind") == "task":
            t = tidx.get(str(pid)) or {}
            if str(t.get("status") or "").lower() in TERMINAL_TASK:
                fired.append(
                    {
                        "id": pid,
                        "kind": "task",
                        "landed_as": f"status {t.get('status')}",
                        "noticed_at": today,
                        "proposal": (
                            f"{pid} closed ({t.get('status')}); it was named on this "
                            f"diamond's closing "
                            f"path. Read its findings against the gate it was waiting on, then run "
                            f"/mycelium:diamond-progress {did} or say what still blocks."
                        ),
                    }
                )
    # A landed input is reported under `fired` and nowhere else (v0.226.3). A hand-named route
    # stays in routes_on_record for good, so _route_refs re-added it to `inputs` on every run:
    # one id in two lists, and validate_canvas rejects that as a duplicate id. The script was
    # failing the framework's own validator with its own output.
    landed = {f.get("id") for f in fired if isinstance(f, dict)}
    inputs = [i for i in inputs if i.get("id") not in landed]
    entry = {"stored_at": today, "gates": gates, "inputs": inputs, "fired": fired}
    for k in PRESERVED_KEYS:
        if prev and k in prev:
            entry[k] = prev[k]
    # Read by controller_line, never rendered into closes_on: a ruling is not a watched input.
    entry["owed_rulings"] = len(r["owed"])
    return entry, prev


def write_closes_on(root: Path, did: str, entry: dict) -> bool:
    """Replace or insert the `closes_on:` block inside the diamond's entry in active.yml, touching
    no other line. Returns True when the file changed.

    The shell guard is told first (v0.325.1). Session start runs this script in the background,
    while the agent's first shell command may be running; the guard compares the diamonds file
    around that command and, until 0.325.1, put this write back as the command's and told the
    person the agent had changed the file (dogfood 2026-10-15, on a `git log`). So the same block
    is written into the guard's copies from before the command, and only this script's change is
    taken out of the comparison: anything else the command changed is still put back."""
    path = root / ".claude" / "diamonds" / "active.yml"
    old = path.read_text(encoding="utf-8")
    text = with_closes_on(old, did, entry)
    if text == old:
        return False
    check_parses(path, text)
    _tell_the_shell_guard(root, lambda t: with_closes_on(t, did, entry))
    path.write_text(text, encoding="utf-8")
    return True


def _tell_the_shell_guard(root: Path, change) -> None:
    try:
        import bash_state_guard  # noqa: PLC0415 - loaded only when a write happens
    except ImportError:
        return  # SPEAKS: the guard puts this write back and tells the person, as on 0.325.0
    bash_state_guard.own_writer_writes(root, change)


def with_closes_on(text: str, did: str, entry: dict) -> str:  # noqa: C901 — replace-or-insert
    """`text` with the diamond's `closes_on:` block replaced or inserted; `text` itself when the
    diamond is not in it. Bounds are indent-aware: a nested `- id:` (a fired entry, an input) must
    not end the diamond or the block; only a sibling item does."""
    lines = text.split("\n")
    id_re = re.compile(rf"^(\s*)- id: {re.escape(did)}\s*$")
    start = next((n for n, ln in enumerate(lines) if id_re.match(ln)), None)
    if start is None:
        return text
    item_indent = _indent_of(lines[start])
    field_indent = item_indent + 2

    def sibling_or_top(ln: str) -> bool:
        if not ln.strip():
            return False
        ind = _indent_of(ln)
        return (ind <= item_indent and ln.lstrip().startswith("- ")) or (
            ind == 0 and re.match(r"^[a-z_]+:", ln) is not None
        )

    end = start + 1
    while end < len(lines) and not sibling_or_top(lines[end]):
        end += 1
    rendered = _render_closes_on(entry, field_indent)

    def block_end(ln: str) -> bool:
        return bool(ln.strip()) and _indent_of(ln) <= field_indent

    cstart = next(
        (n for n in range(start + 1, end) if lines[n] == " " * field_indent + "closes_on:"), None
    )
    if cstart is not None:
        cend = cstart + 1
        while cend < end and not block_end(lines[cend]):
            cend += 1
        new = lines[:cstart] + rendered + lines[cend:]
    else:
        tstart = next(
            (
                n
                for n in range(start + 1, end)
                if lines[n] == " " * field_indent + "theory_gates_status:"
            ),
            None,
        )
        if tstart is not None:
            at = tstart + 1
            while at < end and not block_end(lines[at]):
                at += 1
        else:
            at = end
        while at > start + 1 and not lines[at - 1].strip():
            at -= 1
        new = lines[:at] + rendered + lines[at:]
    return "\n".join(new)


def _stamp_after_id(path: Path, id_line_re: str, key: str, text: str) -> bool:
    """Insert `key: >-` + text right after the line matching id_line_re, at that item's field
    indent, unless the item already carries `key`. Returns True when written."""
    if not path.exists():
        return False
    lines = path.read_text(encoding="utf-8").split("\n")
    rx = re.compile(id_line_re)
    start = next((n for n, ln in enumerate(lines) if rx.match(ln)), None)
    if start is None:
        return False
    item_indent = _indent_of(lines[start])
    field_indent = item_indent + 2
    end = start + 1
    while end < len(lines):
        ln = lines[end]
        if ln.strip() and _indent_of(ln) <= item_indent:
            break
        end += 1
    if any(ln.startswith(" " * field_indent + key + ":") for ln in lines[start + 1 : end]):
        return False
    ins = _block_scalar(key, text, field_indent)
    new = lines[: start + 1] + ins + lines[start + 1 :]
    write_checked(path, "\n".join(new))
    return True


def stamp_readers(root: Path, did: str, entry: dict) -> list[str]:
    """`reader` on each watched assumption, `on_close` on each watched task, only where absent."""
    canvas = root / ".claude" / "canvas"
    stamped = []
    for inp in entry["inputs"]:
        if inp["kind"] == "assumption":
            ok = _stamp_after_id(
                canvas / "opportunities.yml",
                rf"^\s*- id: {re.escape(inp['id'])}\s*$",
                "reader",
                f"Named on diamonds/active.yml#{did}.closes_on (derived {entry['stored_at']}). "
                f"A verdict here is an input to {did}'s next decision; the session that "
                f"scores it re-runs derive_closing_path.py --diamond-id {did} --write and acts on "
                "the proposal it prints.",
            )
        else:
            ok = _stamp_after_id(
                canvas / "human-tasks.yml",
                rf"^\s*- id: {re.escape(inp['id'])}\s*$",
                "on_close",
                f"Named on diamonds/active.yml#{did}.closes_on (derived {entry['stored_at']}). "
                f"Closing this task is an input to {did}'s next decision; the session that "
                f"closes it re-runs derive_closing_path.py --diamond-id {did} --write and acts on "
                "the proposal it prints.",
            )
        if ok:
            stamped.append(inp["id"])
    return stamped


def all_diamond_ids(root: Path) -> list[str]:
    active = root / ".claude" / "diamonds" / "active.yml"
    if not active.exists():
        return []
    doc = load_yaml(active)
    return [
        str(d["id"])
        for key in ("active_diamonds", "diamonds")
        for d in (doc.get(key) or [])
        if isinstance(d, dict) and d.get("id")
    ]


def controller_line(
    did: str, entry: dict, prev: dict | None, changed: bool, stamped: list[str]
) -> str:
    """One line per diamond: a receipt, or a parked proposal when something fired.

    `entry["owed_rulings"]` (never stored) counts the rulings already asked on the diamond's
    opportunities. They are not
    watched inputs (nothing fires when one is made), but they do move a gate, and the detail view
    already lists them and holds back its "nothing on record" line when there are any. Through
    v0.334.1 this line ignored them, so a diamond whose detail listed an owed ruling still
    headlined NOTHING ON RECORD, and session start counted it among the unmoved."""
    new_fired = [
        f
        for f in entry["fired"]
        if not any(p.get("id") == f["id"] for p in ((prev or {}).get("fired") or []))
    ]
    if new_fired:
        return f"CLOSING PATH FIRED for {did}: " + " ".join(f["proposal"] for f in new_fired)
    pend = len(entry["gates"])
    if pend == 0:
        return f"closing-path {did}: every gate reads pass; nothing to store"
    parts = [f"closing-path {did}: {pend} gate(s) pending, {len(entry['inputs'])} input(s) watched"]
    parts.append("stored" if changed else "unchanged since last derivation")
    if stamped:
        parts.append(f"readers stamped on {', '.join(stamped)}")
    owed = int(entry.get("owed_rulings") or 0)
    if not entry["inputs"] and owed:
        parts.append(
            f"only rulings already asked move a pending gate ({owed} owed; "
            f"derive_closing_path.py --diamond-id {did} lists them): say owed, do not re-ask"
        )
    elif not entry["inputs"]:
        parts.append("NOTHING ON RECORD moves a pending gate; that is the finding")
    return "; ".join(parts) + "."


def _not_derived_line(did: str, d: dict) -> str:
    """The line for a diamond whose `state` says nothing will close its phase; empty otherwise."""
    state = str(d.get("state") or "").lower()
    if state == "parked":
        # A PARK IS A RULING THAT NOTHING MOVES IT FOR NOW (v0.312.1). Dogfood 2026-10-04: an L1
        # parked with four resume conditions still printed "NOTHING ON RECORD moves a pending
        # gate", so session start kept flagging a deliberate pause as an unnoticed one.
        conds = d.get("resume_conditions") or []
        n = len(conds) if isinstance(conds, list) else 1
        return (f"closing-path {did}: parked since {d.get('parked_at') or '?'}; resumes on "
                f"{n} condition(s); not derived while parked.")
    if state in sl.CLOSED:
        # A CLOSED DIAMOND HAS NO PHASE TO CLOSE (v0.312.2). 0.312.1 handled parked and not the rest
        # of the set scale_locks and next_item already treat as closed. Dogfood 2026-10-04: an L4
        # archived in place kept a stored closing path, and an assumption verdict fired on it as
        # "run /mycelium:diamond-progress" for a diamond the founder had stopped five days earlier.
        return f"closing-path {did}: closed ({state}); not derived."
    return ""


def _stopped_line(root: Path, did: str) -> str:
    """The line for a closed or killed diamond, else empty (v0.339.0). The controller said a stopped
    diamond has nothing to close, and the single report went on to print what it owed."""
    d = _find_diamond(load_yaml(root / ".claude" / "diamonds" / "active.yml"), did) or {}
    return _not_derived_line(did, d) if str(d.get("state") or "").lower() in sl.CLOSED else ""


def run_controller(root: Path, ids: list[str], write: bool, today: str) -> None:
    """One line per diamond: store (when asked and something is pending), stamp, report."""
    if not ids:
        print(
            f"closing-path: N/A — no diamonds in {root}/.claude/diamonds/active.yml; "
            "nothing to store"
        )
        return
    doc = load_yaml(root / ".claude" / "diamonds" / "active.yml")
    for did in ids:
        stored_diamond = _find_diamond(doc, did) or {}
        skip = _not_derived_line(did, stored_diamond)
        if skip:
            print(skip)
            continue
        # Hand-written content inside the derived keys is never overwritten (v0.322.1). Asked
        # before anything reads the stored block, and only when this run would store: a diamond
        # with no pending gate is not written to, so nothing of it is at risk.
        kept = hand_written(stored_diamond.get("closes_on")) if write else []
        if kept and (derive(root, did) or {}).get("gates"):
            print(not_stored_line(did, kept))
            continue
        entry, prev = build_closes_on(root, did, today)
        if entry is None:
            print(f"closing-path: N/A — no diamond {did}")
            continue
        changed, stamped = False, []
        if write and entry["gates"]:
            changed = write_closes_on(root, did, entry)
            stamped = stamp_readers(root, did, entry)
        print(controller_line(did, entry, prev, changed, stamped))


def _print_unlinked(r: dict) -> None:
    """Say when no open opportunity links to the diamond, and through what it was looked for."""
    # A diamond that closes on its bar is not waiting on the tree: an unlinked tree is no finding.
    if r["n_opps"] == 0 and not r.get("dod"):
        if r["outcomes"]:
            via = f"by id or by outcome ({', '.join(r['outcomes'])})"
        elif r["rolls_up_to_prose"]:
            first = r["rolls_up_to_prose"][0][:60]
            via = (
                f"by id, and its rolls_up_to is prose that keys to no outcome id "
                f"('{first}...'); set rolls_up_to to the id the opportunities roll up to, "
                f"e.g. opportunities.yml#desired_outcomes.<id>"
            )
        else:
            via = "by id, and the diamond names no rolls_up_to outcome"
        print(
            f"no open opportunity links to this diamond {via}; the leaf rows below are the tree "
            "unread, not the tree empty"
        )


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Derive what would close a diamond's current phase.")
    ap.add_argument("--project-dir", type=Path, default=Path("."))
    ap.add_argument("--diamond-id", default="")
    ap.add_argument(
        "--all", action="store_true", help="every diamond in active.yml (controller mode)"
    )
    ap.add_argument(
        "--write",
        action="store_true",
        help="store the derivation as closes_on on the diamond; stamp reader/on_close on inputs",
    )
    ap.add_argument(
        "--landed",
        choices=("task", "assumption"),
        default="",
        help="print one line naming stored watched inputs of this kind that have landed and are "
        "not under `fired` yet, or nothing; reads only (the post-write hook calls this)",
    )
    ap.add_argument("--today", default=_dt.datetime.now(tz=_dt.timezone.utc).date().isoformat())
    args = ap.parse_args(argv)
    root = args.project_dir.resolve()
    if args.landed:
        line = landed_line(root, args.landed)
        if line:
            print(line)
        return 0
    if args.all or (args.write and args.diamond_id):
        ids = all_diamond_ids(root) if args.all else [args.diamond_id]
        run_controller(root, ids, args.write, args.today)
        if not args.diamond_id or _stopped_line(root, args.diamond_id):
            return 0
    if not args.diamond_id:
        ap.error("--diamond-id or --all is required")
    stopped = _stopped_line(root, args.diamond_id)
    if stopped:
        print(stopped)
        return 0
    r = derive(root, args.diamond_id, args.today)
    if r is None:
        print(
            f"closing-path: N/A — no diamond {args.diamond_id} in "
            f"{root}/.claude/diamonds/active.yml; nothing derived"
        )
        return 0
    d = r["diamond"]
    plural = "y" if r["n_opps"] == 1 else "ies"
    print(
        f"closing-path: {args.diamond_id} ({d.get('scale', '?')}, {sl.position(d)}, "
        f"confidence {d.get('confidence', '?')}); {r['n_opps']} open opportunit{plural} cite it"
    )
    _print_unlinked(r)
    _print_gates(r)
    _print_inputs(r)
    return 0


if __name__ == "__main__":
    sys.exit(main())
