"""Advisory findings on the opportunity tree: sub-opportunities, scenarios, review triggers,
needs acted on, what an entry affects, what would move an opportunity, and sources not yet scanned.

Part of validate_canvas.py, which imports every name here; callers go through validate_canvas.
Split out in 0.339.9, text unchanged.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
try:
    import yaml
except ImportError:
    print("ERROR: PyYAML not installed. Run: pip install PyYAML")
    sys.exit(2)
import _yaml_load  # the C parser when PyYAML has one (0.339.4)


def sub_opportunity_findings(canvas_dir):
    """WARN-tier: a `sub_opportunities` string id must name an opportunity in this file.

    The field was a bare array read by nothing from v0.1 to v0.207.0, while ost-builder
    step 4 told every run to "identify parent-child relationships" (dogfood 2026-09-02:
    the instruction had been followed into an inert field, so a founder's proposal to nest
    52 opportunities was correctly NOT done — it would have produced structure nothing
    consumed). This is the smallest reader: string items resolve or are reported; object
    items are inline sub-cases and must carry id and name (the schema enforces that).
    """
    path = Path(canvas_dir) / "opportunities.yml"
    if not path.exists():
        return []
    try:
        data = _yaml_load.safe_load(path.read_text()) or {}
    except (yaml.YAMLError, OSError):
        return []
    opps = data.get("opportunities") if isinstance(data, dict) else None
    if not isinstance(opps, list):
        return []
    ids = {o.get("id") for o in opps if isinstance(o, dict) and o.get("id")}
    return [
        f"opportunities.yml: {o.get('id', '?')} lists sub-opportunity '{child}' and no "
        f"opportunity with that id exists in this file — a child nothing can find is a "
        f"parent-child relationship recorded for nobody"
        for o in opps if isinstance(o, dict)
        for child in o.get("sub_opportunities") or []
        if isinstance(child, str) and child not in ids
    ]


#: How many opportunity ids the scenario-coverage line names before summarising.
_SCENARIO_COVERAGE_NAMED = 5


def _scenario_link_inputs(canvas_dir):
    """(scenarios, opportunities, problem). Absent files mean nothing to check and no problem;
    a file that exists and cannot be read is a problem the check reports rather than a silent pass
    (anti-pattern #9, fail-open)."""
    found = {}
    for name in ("scenarios.yml", "opportunities.yml"):
        path = Path(canvas_dir) / name
        if not path.exists():
            return [], [], ""
        try:
            found[name] = _yaml_load.safe_load(path.read_text()) or {}
        except (yaml.YAMLError, OSError) as exc:
            return [], [], (f"{name} could not be read ({type(exc).__name__}); "
                            "scenario links not checked")

    def records(name, key):
        doc = found[name]
        items = doc.get(key) if isinstance(doc, dict) else None
        return [x for x in items or [] if isinstance(x, dict)]
    return records("scenarios.yml", "scenarios"), records("opportunities.yml", "opportunities"), ""


def scenario_link_findings(canvas_dir):
    """WARN-tier: the link from a scenario to the opportunities it illustrates (v0.314.0).

    ost-builder step 5 asks whether every leaf opportunity has a scenario, and step 6 told each
    solution to name its scenarios, but no schema declared either link and nothing read one, so
    the check was a sentence nothing could run.
    The scenario side carries the link (`addresses_opportunities`); a solution's scenarios are
    derived from its opportunity, never stored. Two findings: a scenario naming an opportunity
    that does not exist, and one line counting open opportunities with solutions that no
    scenario addresses. Only for a project that keeps scenarios at all.
    """
    scenarios, opps, problem = _scenario_link_inputs(canvas_dir)
    if problem:
        return [problem]
    if not scenarios:
        return []
    ids = {o.get("id") for o in opps if o.get("id")}
    out = [f"scenarios.yml: {s.get('id', '?')} addresses '{ref}' and no opportunity with that id "
           "exists in opportunities.yml; a scenario linked to nothing illustrates nothing"
           for s in scenarios for ref in s.get("addresses_opportunities") or []
           if isinstance(ref, str) and ref not in ids]
    bare = [str(o["id"]) for o in _unscenarioed(scenarios, opps) if not _gap_recorded(o)]
    if bare:
        more = " ..." if len(bare) > _SCENARIO_COVERAGE_NAMED else ""
        named = ", ".join(bare[:_SCENARIO_COVERAGE_NAMED]) + more
        one = len(bare) == 1
        out.append(f"{len(bare)} open opportunit{'y has' if one else 'ies have'} solutions and "
                   f"no scenario naming {'it' if one else 'them'} in `addresses_opportunities` "
                   f"({named}); ost-builder step 5 extracts one from the research, or records the "
                   "evidence gap in `scenario_gap`")
    return out


def _unscenarioed(scenarios, opps):
    covered = {ref for s in scenarios for ref in s.get("addresses_opportunities") or []}
    closed = {"closed", "discarded", "resolved", "addressed"}
    return [o for o in opps
            if o.get("id") and str(o.get("status", "open")).lower() not in closed
            and o.get("solutions") and o["id"] not in covered]


def _gap_recorded(opp) -> bool:
    """A `scenario_gap` that says what is missing (v0.334.0). An empty one is not a record."""
    gap = opp.get("scenario_gap")
    return isinstance(gap, dict) and bool(str(gap.get("missing") or "").strip())


def scenario_gap_coverage(canvas_dir):
    """COVERAGE-tier: open opportunities waiting on a scenario, with the gap recorded (v0.334.0).

    ost-builder step 5 tells a run with no research behind an opportunity to flag the evidence
    gap rather than invent a story. Until v0.334.0 nothing could read the flag, so the WARN named
    every flagged opportunity on every run and the only edit that cleared it was an ungrounded
    scenario (dogfood 2026-11-06: 16 such, each with its gap written in prose). A recorded gap is a
    standing state, not a defect, so it is counted here and not on the WARN tier.
    """
    scenarios, opps, problem = _scenario_link_inputs(canvas_dir)
    if problem or not scenarios:
        return None
    waiting = [str(o["id"]) for o in _unscenarioed(scenarios, opps) if _gap_recorded(o)]
    if not waiting:
        return None
    more = " ..." if len(waiting) > _SCENARIO_COVERAGE_NAMED else ""
    return (f"{len(waiting)} open opportunit{'y waits' if len(waiting) == 1 else 'ies wait'} on a "
            f"scenario with the evidence gap recorded in `scenario_gap` "
            f"({', '.join(waiting[:_SCENARIO_COVERAGE_NAMED])}{more})")


#: Sections of landscape.yml whose items can carry `review_trigger` (v0.334.0).
_REVIEW_TRIGGER_SECTIONS = ("components", "movements", "climatic_predictions")


def review_trigger_coverage(canvas_dir):
    """COVERAGE-tier: landscape items waiting on an event, each with the event (v0.334.0).

    A watched item's reason to look again is often an event ("they open a public API"), not a
    date, and a date-only check cannot raise it. `review_trigger` names the event; this line puts
    every one in front of the reader on each run, so a trigger whose event has happened is seen.
    It cannot tell whether the event happened: that is a reading of the world, not of the file.
    """
    path = Path(canvas_dir) / "landscape.yml"
    if not path.exists():
        return None
    try:
        doc = _yaml_load.safe_load(path.read_text()) or {}
    except (yaml.YAMLError, OSError):
        return None  # SPEAKS elsewhere: validate_all_yaml_parses reports the parse failure
    rows = []
    for section in _REVIEW_TRIGGER_SECTIONS:
        for item in doc.get(section) or []:
            trig = item.get("review_trigger") if isinstance(item, dict) else None
            if isinstance(trig, str) and trig.strip():
                name = item.get("id") or item.get("component") or section
                rows.append(f"{name}: {' '.join(trig.split())[:_TRIGGER_SHOWN]}")
    if not rows:
        return None
    return (f"{len(rows)} landscape item(s) wait on an event (`review_trigger`); look again if "
            "one has happened: " + " | ".join(rows))


_TRIGGER_SHOWN = 90

#: `acting_on[].answer` values that show the need ACTED ON; `lived_with` is voiced only
#: (founder ruling 2026-11-12).
_ACTED_ON = ("under_way", "tried_options")
#: How many opportunities the acted-on line names before summarising.
_ACTED_ON_NAMED = 8


def acted_on_counts(opp):
    """(acted on, voiced only) for one opportunity's `acting_on` answers. An answer outside the
    enum is counted in neither: the schema reports it, and guessing its side would be a reading."""
    answers = [a.get("answer") for a in opp.get("acting_on") or [] if isinstance(a, dict)]
    return (sum(1 for a in answers if a in _ACTED_ON),
            sum(1 for a in answers if a == "lived_with"))


def acted_on_coverage(canvas_dir):
    """COVERAGE-tier: per opportunity, how much of its story evidence shows the need acted on.

    Founder ruling 2026-11-12 (candidate
    l2-evidence-never-asks-whether-anyone-is-acting-on-the-need): an L2 could clear its interview
    floor and choose its target on voiced pains alone, because a need someone was working on
    and a pain they lived with were recorded alike. user-interview's snapshot now records, per
    story, `acting_on` (under_way / tried_options / lived_with). This line counts them for each
    open opportunity that has any, so the L2's comparison of siblings
    (ost-builder, "Choosing the target") can say which rest on action and which on words. Only
    opportunities with answers are named: one with none was never asked, which is not the same as
    a need nobody acts on, and a count of those would score silence as a finding.
    """
    path = Path(canvas_dir) / "opportunities.yml"
    if not path.exists():
        return None
    try:
        doc = _yaml_load.safe_load(path.read_text()) or {}
    except (yaml.YAMLError, OSError):
        return None  # SPEAKS elsewhere: validate_all_yaml_parses reports the parse failure
    opps = doc.get("opportunities") if isinstance(doc, dict) else None
    closed = {"closed", "discarded", "resolved", "addressed"}
    rows = []
    for o in opps or []:
        if not isinstance(o, dict) or str(o.get("status", "open")).lower() in closed:
            continue
        acted, voiced = acted_on_counts(o)
        if acted or voiced:
            name = o.get("id") or o.get("name", "?")
            rows.append(f"{name}: {acted} acted on, {voiced} voiced only")
    if not rows:
        return None
    more = " ..." if len(rows) > _ACTED_ON_NAMED else ""
    return (f"{len(rows)} open opportunit{'y records' if len(rows) == 1 else 'ies record'} whether "
            "people were acting on the need (`acting_on`; under_way or tried_options = acted on, "
            "lived_with = voiced only): " + " | ".join(rows[:_ACTED_ON_NAMED]) + more)


def affects_entries_findings(canvas_dir):
    """WARN-tier: an `affects_entries[].id` must name a component in landscape.yml.

    v0.207.0. The relation an entry claims to another entry (sharpens, contradicts,
    supersedes, ...) had no declared key, so it was carried in 18 one-off key names across
    110 components and nothing could say whether the claim was acted on. Now it has one
    key, a `landed` flag, and this resolver.
    """
    path = Path(canvas_dir) / "landscape.yml"
    if not path.exists():
        return []
    try:
        data = _yaml_load.safe_load(path.read_text()) or {}
    except (yaml.YAMLError, OSError):
        return []
    comps = data.get("components") if isinstance(data, dict) else None
    if not isinstance(comps, list):
        return []
    ids = {c.get("id") for c in comps if isinstance(c, dict) and c.get("id")}
    out = []
    for c in comps:
        if not isinstance(c, dict):
            continue
        for rel in c.get("affects_entries") or []:
            if not isinstance(rel, dict):
                continue
            target = rel.get("id")
            if target not in ids:
                out.append(
                    f"landscape.yml: {c.get('id', '?')} says it {rel.get('relation', '?')} "
                    f"'{target}', which is not a component in this file"
                )
            elif rel.get("landed") is False and not rel.get("note"):
                out.append(
                    f"landscape.yml: {c.get('id', '?')} {rel.get('relation', '?')} '{target}' "
                    f"with landed: false and no note — a deliberate non-action needs its reason"
                )
    return out


MINT_RULES_SINCE = "2026-09-15"


def _captured_on(entry: dict):
    prov = entry.get("provenance")
    stamp = prov.get("captured_at") if isinstance(prov, dict) else None
    stamp = stamp or entry.get("captured_at") or entry.get("date") or entry.get("added")
    return str(stamp)[:10] if stamp else None


def opportunity_mover_findings(canvas_dir):
    """WARN-tier: an opportunity minted on or after MINT_RULES_SINCE names what would move it.

    v0.209.0. ost-builder gated a mint on two independent voices and asked nothing about what
    would change the node afterwards; the dogfood tree grew 33 open opportunities with no leaf
    and no task (2026-09-09). The reader half (`check_idle_opportunities` reads
    `what_would_move_it` / `reader`) shipped in 0.183.0; this is the mint half, date-gated so
    the existing tree is listed by the idle check rather than failed by this one.
    """
    path = Path(canvas_dir) / "opportunities.yml"
    if not path.exists():
        return []
    try:
        data = _yaml_load.safe_load(path.read_text()) or {}
    except (yaml.YAMLError, OSError):
        return []
    opps = data.get("opportunities") if isinstance(data, dict) else None
    if not isinstance(opps, list):
        return []
    return [
        f"opportunities.yml: {o.get('id', '?')} was minted {_captured_on(o)} with no "
        f"`what_would_move_it` (or `reader`) — a node nothing can move is a parking space; "
        f"name a task id, a leaf with a test, a sweep, or a dated review"
        for o in opps if isinstance(o, dict)
        if (_captured_on(o) or "") >= MINT_RULES_SINCE
        and not (o.get("what_would_move_it") or o.get("reader"))
    ]


LONG_SOURCE_CHARS = 2500
SOURCE_CANVASES = ("go-to-market.yml", "landscape.yml")


def _long_text(entry: dict) -> bool:
    return any(isinstance(v, str) and len(v) >= LONG_SOURCE_CHARS for v in entry.values())


_SOURCE_WALK_DEPTH = 8


def _unscanned_in(node, name: str, label: str, out: list, depth: int = 0) -> None:
    if depth > _SOURCE_WALK_DEPTH:
        return
    if isinstance(node, dict):
        stamp = _captured_on(node)
        if (stamp and stamp >= MINT_RULES_SINCE and _long_text(node)
                and not node.get("scan_status")):
            out.append(
                f"{name}: {node.get('id') or label} ({stamp}) carries a long external text and "
                f"no `scan_status` — nothing says whether it was scanned for opportunities; "
                f"write `scan_status: unscanned`, or `scanned YYYY-MM-DD` after running "
                f"ost-builder over it"
            )
        for k, val in node.items():
            if isinstance(val, (dict, list)):
                _unscanned_in(val, name, f"{label}.{k}", out, depth + 1)
    elif isinstance(node, list):
        for i, val in enumerate(node):
            _unscanned_in(val, name, f"{label}[{i}]", out, depth + 1)


def unscanned_source_findings(canvas_dir):
    """WARN-tier: a research source landed on or after MINT_RULES_SINCE says whether it was
    scanned for opportunities.

    v0.209.0. Founder, 2026-09-09, after two transcripts were filed on go-to-market: "Scan it
    for opportunities and solutions. I thought this was automated." It is not, and the hand-run
    scan that day mapped nineteen voiced needs onto nodes. The scan stays human-invoked (it
    mints tree nodes); what this makes visible is which sources never had one. An entry in a
    source canvas with a date on or after the release date, carrying a long external text and
    no `scan_status` (`unscanned` | `scanned YYYY-MM-DD`), is listed. Date-gated: 87 long texts
    on the dogfood canvases predate the rule and are not the finding.
    """
    out: list = []
    for name in SOURCE_CANVASES:
        path = Path(canvas_dir) / name
        if not path.exists():
            continue
        try:
            data = _yaml_load.safe_load(path.read_text()) or {}
        except (yaml.YAMLError, OSError):
            continue
        _unscanned_in(data, name, name.split(".")[0], out)
    return out
