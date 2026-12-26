"""Advisory findings on the records a project keeps: blockers, measures, the DPIA determination,
task lists, calibration, cycle records, id prefixes per section, and open tasks with no criterion.

Part of validate_canvas.py, which imports every name here; callers go through validate_canvas.
Split out in 0.339.9, text unchanged.
"""
from __future__ import annotations

import importlib.util
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
try:
    import yaml
except ImportError:
    print("ERROR: PyYAML not installed. Run: pip install PyYAML")
    sys.exit(2)
import _yaml_load  # the C parser when PyYAML has one (0.339.4)
from validate_canvas_io import load_yaml

ID_PREFIX_RE = re.compile(r"^([a-z][a-z0-9]*(?:-[a-z0-9]+)*?)-\d+$")


def _collect_id_prefixes(node, section, seen):
    """Record which top-level section each ID PREFIX is DEFINED under.

    Only entries carrying an `id` count. A cross-reference to an id inside prose or a
    field is not a definition and must not register, or every canvas that cites its
    own entries would look misfiled. Nor does an id inside a `closes_on` block, which points
    (v0.325.3, `_inside_closes_on`): an archived and an active diamond naming one assumption on
    their closing paths read as that prefix defined under two sections.
    """
    if isinstance(node, dict):
        ident = node.get("id")
        if isinstance(ident, str):
            match = ID_PREFIX_RE.match(ident)
            if match:
                seen.setdefault(match.group(1), set()).add(section)
        for key, value in node.items():
            if key != "closes_on":
                _collect_id_prefixes(value, section, seen)
    elif isinstance(node, list):
        for value in node:
            _collect_id_prefixes(value, section, seen)


_CONF_IN_PROSE = re.compile(r"[Cc]onfidence (?:of |at |is |was |reads )?(\d\.\d+)")
_CONF_TOLERANCE = 1e-9


def stale_blocker_findings(canvas_dir):
    """WARN-tier: a diamond's blocker or ruling still describes a confidence that moved.

    v0.210.0 (dogfood 2026-09-04 to 09-06). `l1-strategy.confidence` moved 0.48 to 0.60 with the
    derivation written as a field; `progression_blockers` kept quoting "Confidence 0.48 against
    an effective threshold of 0.578" as the only blocker, and two days later an agent read it as
    current and reported the diamond blocked. Two one-read comparisons, no history: a blocker
    reason quoting a confidence value that differs from the diamond's current one, and a
    needs-evidence or blocked ruling stamped before the confidence derivation last changed.
    Report, never rewrite: the reconciliation is a judgement.
    """
    path = Path(canvas_dir).parent / "diamonds" / "active.yml"
    if not path.exists():
        return []
    try:
        data = _yaml_load.safe_load(path.read_text()) or {}
    except (yaml.YAMLError, OSError):
        return []
    diamonds = data.get("active_diamonds") if isinstance(data, dict) else None
    if not isinstance(diamonds, list):
        return []
    out = []
    for dm in diamonds:
        if not isinstance(dm, dict):
            continue
        did = dm.get("id", "?")
        current = dm.get("confidence")
        for b in dm.get("progression_blockers") or []:
            reason = b.get("reason", "") if isinstance(b, dict) else str(b)
            m = _CONF_IN_PROSE.search(reason)
            moved = (m is not None and current is not None
                     and abs(float(m.group(1)) - float(current)) > _CONF_TOLERANCE)
            if moved:
                out.append(
                    f"diamonds/active.yml: {did} has a blocker quoting confidence {m.group(1)} "
                    f"while the diamond's confidence is {current} — the blocker describes a "
                    f"state that moved; re-read it against the current derivation"
                )
        ruling = dm.get("progression_ruling")
        ruled_at = str(dm.get("progression_ruled_at") or "")[:10]
        derivation = dm.get("confidence_derivation")
        changed = ""
        if isinstance(derivation, dict):
            changed = str(derivation.get("changed_at") or "")[:10]
        if ruling in ("needs-evidence", "blocked") and ruled_at and changed and ruled_at < changed:
            out.append(
                f"diamonds/active.yml: {did} is ruled {ruling} on {ruled_at}, but its confidence "
                f"derivation changed on {changed} — the ruling predates the evidence it rests on"
            )
    return out


#: Measure sources that name the delivery stream rather than an outcome a diamond can close on.
#: The dogfood shape: `measure: {source: dora-metrics, field: overall_classification, ...}`.
_STREAM_SOURCES = {"dora-metrics", "dora"}
#: States that end a diamond without a close: a measure nobody reads there is not owed any more.
_ENDED_STATES = {"killed", "archived", "retargeted", "complete", "completed"}


def _stream_source(measure) -> str:
    """The measure's source when it names the delivery stream, else ''."""
    if not isinstance(measure, dict):
        return ""
    raw = str(measure.get("source") or "").strip()
    name = raw.lower().rsplit("/", 1)[-1].split("#", 1)[0]
    name = name.removesuffix(".yml").removesuffix(".yaml")
    return raw if name in _STREAM_SOURCES else ""


def _phase_reader():
    try:
        from scale_locks import phase_of  # noqa: PLC0415 -- sibling, loaded on use
    except ImportError:                     # a partial install still warns on the recorded phase
        return lambda d: str(d.get("phase") or "")
    return phase_of


def stream_measure_findings(canvas_dir):
    """WARN-tier: an open diamond carries a measure it can never reach.

    Founder ruling 2026-11-12 (l4s-object-is-one-increment-but-every-shipping-project-also-has-a-
    stream, "Stream lives in dora-metrics"). A Definition of Done `measure` is read only after its
    diamond closes: session start's outcome loop and /metrics-pull Step 8b both start from a closed
    diamond. A continuous delivery stream never closes, so a measure keyed on the stream
    (`source: dora-metrics`) on a diamond that has not closed is read by nothing, ever, and the
    `close` it waits for cannot be recorded honestly either: the stream has no moment at which its
    signal is met. Dogfood 2026-09-19: an L4 carrying `{source: dora-metrics, field:
    overall_classification, target: elite, check_after: 30d}` sat open 48 days with that block
    evaluated by nothing. The stream is measured in dora-metrics.yml itself, which the session-start
    reminder reads on its own 30-day cadence (engine/diamond-rules.md, Scales).

    Report, never rewrite: whether the diamond should drop the measure, take one its close can
    reach, or close on something else is the owner's call.
    """
    path = Path(canvas_dir).parent / "diamonds" / "active.yml"
    if not path.exists():
        return []
    try:
        data = _yaml_load.safe_load(path.read_text()) or {}
    except (yaml.YAMLError, OSError):
        return []
    diamonds = data.get("active_diamonds") if isinstance(data, dict) else None
    if not isinstance(diamonds, list):
        return []
    phase_of = _phase_reader()
    out = []
    for dm in diamonds:
        if not isinstance(dm, dict):
            continue
        if phase_of(dm) == "complete" or str(dm.get("state") or "").lower() in _ENDED_STATES:
            continue
        dod = dm.get("definition_of_done")
        src = _stream_source(dod.get("measure")) if isinstance(dod, dict) else ""
        if src:
            out.append(
                f"diamonds/active.yml: {dm.get('id', '?')} has not closed and its "
                f"definition_of_done.measure reads `{src}`, the delivery stream. A measure is read "
                f"only after its diamond closes, and a stream never closes, so nothing will ever "
                f"read this one. Measure the stream in dora-metrics.yml (engine/diamond-rules.md, "
                f"Scales) and give this diamond a measure its own close can reach, or none"
            )
    return out


def dpia_determination_findings(canvas_dir):
    """WARN-tier: a `dpia_required: true` must point at the DPIA it says is needed.

    WHY THIS FUNCTION EXISTS AT ALL. `dpia_required` sat in the shipped privacy-assessment
    template with NO CONSUMER — nothing read it, so the determination could say anything and
    nothing downstream would notice. It stayed invisible until the canvas was given a schema on
    2026-09-01, at which point check_field_wiring flagged it as promise-shaped-and-unread and
    blocked the push. The field's purpose is unambiguously to be read: it is a compliance
    determination, not a note. So it gets a consumer here, per the founder rule of 2026-08-31.

    WHAT IT CHECKS, AND WHERE THAT COMES FROM. engine/theory-gates.md L3 requires "DPIA completed
    for high-risk processing" and names the DPIA document among its required evidence. So a
    `true` that points at nothing is the gap: the canvas asserts a DPIA is needed while recording
    nothing that shows one exists. This is DERIVED, not invented — unlike the schema's
    rationale-when-false rule, which is labelled in privacy-assessment.schema.json as the schema
    author's own judgement.

    THE `false` CASE IS DELIBERATELY NOT HERE. privacy-assessment.schema.json already requires a
    rationale when the determination is false, and enforcing the same rule in two places is the
    defect this repo keeps finding in itself.

    WARN AND NEVER FAIL: whether the reference is adequate is a human call, and a project that has
    genuinely completed a DPIA may record it somewhere this cannot see.
    """
    path = canvas_dir / "privacy-assessment.yml"
    if not path.exists():
        return []
    try:
        doc = load_yaml(path) or {}
    except Exception:  # noqa: BLE001 — parse failures belong to the fail-loud pass
        return []
    if not isinstance(doc, dict) or doc.get("dpia_required") is not True:
        return []   # false/absent is the schema's business, not this check's
    # Any non-empty prose or reference anywhere in the DPIA fields counts as pointing at one.
    for key in ("dpia_rationale", "dpia_reference", "dpia_document"):
        val = doc.get(key)
        if isinstance(val, str) and val.strip():
            return []
    return [
        ("privacy-assessment.yml declares `dpia_required: true` but records nothing that points "
         "at the DPIA — no `dpia_rationale`, `dpia_reference` or `dpia_document`. "
         "engine/theory-gates.md L3 names the DPIA document as required evidence at this gate, so "
         "a bare `true` asserts the obligation without showing it was met. Run "
         "/mycelium:privacy-check, or record where the DPIA lives.")
    ]


def task_list_findings(canvas_dir):
    """WARN-tier: does a task's own `status` agree with the list it is filed in?

    THE DEFECT THIS EXISTS FOR, measured 2026-08-24 in the dogfood project: of 94 entries
    under `pending_tasks`, only **9 were pending**. 61 were `completed`, 7 `abandoned`, 1
    `cancelled`, 16 `in_progress`. One had been closed ten days earlier and was still being
    read as an open commitment.

    NOTHING CAUGHT IT, AND THE SCHEMA IS WHY. `pending_tasks.items.status` shares the full
    six-value enum, so a completed task inside the pending list is schema-VALID — the file
    passed validation for four months. The root cause is one layer further out: `/log-evidence`
    says to move a closed task to `completed_tasks`, that list did not exist in the canvas, so
    every closure set `status` in place instead. **An instruction whose destination does not
    exist does not fail; it silently does nothing**, which is the same shape as a specced field
    with no reader.

    WARN AND NEVER FAIL. The remedy is moving entries between lists, which is a judgement about
    someone's real commitments — and a hard failure would block every consumer on a defect the
    framework's own closure path created.
    """
    task_file = Path(canvas_dir) / "human-tasks.yml"
    if not task_file.exists():
        return []
    try:
        data = _yaml_load.safe_load(task_file.read_text(encoding="utf-8")) or {}
    except (OSError, UnicodeDecodeError, yaml.YAMLError):
        return []
    if not isinstance(data, dict):
        return []

    belongs = TASK_STATUS_HOMES
    findings, closed_seen = [], 0
    for list_name, allowed in belongs.items():
        misfiled = _misfiled_by_status(data.get(list_name), allowed)
        closed_seen += sum(len(v) for k, v in misfiled.items() if k in CLOSED_STATUSES)
        findings.extend(_misfile_finding(list_name, st, ids)
                        for st, ids in sorted(misfiled.items()))
    if closed_seen and not isinstance(data.get("completed_tasks"), list):
        findings.append(
            "closures exist but there is no `completed_tasks:` list to move them into — which "
            "is why they were left in place. /mycelium:log-evidence writes to that list; "
            "without it the instruction silently does nothing."
        )
    return findings


#: Statuses meaning the task is CLOSED. Used to decide whether a missing
#: `completed_tasks` list is the reason closures were left where they were.
CLOSED_STATUSES = ("completed", "abandoned", "cancelled", "stalled")

#: How many ids to name before summarising. Naming a few makes the WARN actionable;
#: naming 61 makes it scrollable-past, which is how a warning gets muted.
_IDS_SHOWN = 4


#: list name -> the statuses that BELONG in it. `pending_tasks` holds open work, so
#: `in_progress` is at home there; it is not a misfile.
#:
#: `waiting` and `watching` are OPEN states (v0.132.0) and belong there. Flagging them
#: would fire on the majority of a real project's open work: measured 2026-08-24,
#: 13 of 16 in_progress tasks were sent-and-awaiting and 3 of 9 pending were watches.
#:
#: Module-level since v0.141.0 because TWO checks need it and they had DISAGREED:
#: `id_prefix_section_warnings` warned that `ht-NNN` spans three sections while this
#: mapping, twenty lines away, declared all three to be its legitimate homes.
TASK_STATUS_HOMES = {
    "pending_tasks": {"pending", "in_progress", "waiting", "watching"},
    "completed_tasks": {"completed"},
    "closed_without_evidence": {"abandoned", "cancelled", "stalled"},
}

#: Section groups that ONE id prefix is SUPPOSED to span, because together they form a
#: single register split by lifecycle stage rather than by kind. An entry moving between
#: these is the closure path working, not a misfiling.
#:
#: Derived from TASK_STATUS_HOMES rather than written out again, so the two cannot drift.
LIFECYCLE_REGISTER_GROUPS = (frozenset(TASK_STATUS_HOMES),)

def _misfiled_by_status(entries, allowed):
    """{status: [ids]} for entries whose own status does not belong in this list."""
    out = {}
    if not isinstance(entries, list):
        return out
    for t in entries:
        if not isinstance(t, dict):
            continue
        status = str(t.get("status") or "").strip()
        if status and status not in allowed:
            out.setdefault(status, []).append(str(t.get("id") or "?"))
    return out


def _misfile_finding(list_name, status, ids):
    extra = len(ids) - _IDS_SHOWN
    shown = ", ".join(ids[:_IDS_SHOWN]) + (f", +{extra} more" if extra > 0 else "")
    return (
        f"{len(ids)} task(s) in `{list_name}` carry `status: {status}`, which belongs in "
        f"{_home_for(status)}. A closed task read as an open commitment is the defect; the "
        f"schema permits it because the status enum is shared. ({shown})"
    )


def _home_for(status):
    """The list a status belongs in, named so the WARN says where to move it."""
    if status == "completed":
        return "`completed_tasks`"
    if status in ("abandoned", "cancelled", "stalled"):
        return "`closed_without_evidence`"
    return "`pending_tasks`"


def calibration_coverage(canvas_dir):
    """COVERAGE-tier: thresholds uncalibrated for want of eligible cycles, in one line.

    Delegated to check_cycle_recording.calibration_coverage, as cycle_record_findings below
    delegates its WARN half. The "uncalibrated because" WARN is printed only when the
    thresholds file's `_meta.calibration_status` blames the cycle count; otherwise the state is
    reported here once, because no edit can clear it and a WARN that repeats on every push after
    its note was corrected teaches the reader to skip the WARN list (dogfood 2026-10-10).
    """
    if not (Path(canvas_dir) / "cycle-history.yml").exists():
        return None
    try:
        spec = importlib.util.spec_from_file_location(
            "_ccr", Path(__file__).with_name("check_cycle_recording.py")
        )
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod.calibration_coverage(canvas_dir)
    except Exception as exc:  # noqa: BLE001 — a broken advisory line must never fail a build
        # Say the line could not be computed rather than print nothing: silence here reads
        # as "nothing to report about calibration" while the check never looked.
        return f"not computed: check_cycle_recording.py could not run ({type(exc).__name__}: {exc})"


def cycle_record_findings(canvas_dir):
    """WARN-tier: do recorded cycles carry the fields the spec says feed framework-health?

    Delegated to scripts/check_cycle_recording.py so one definition serves the validator and
    any future gate — the same arrangement as purpose_stance_findings above.

    THIS DELIBERATELY DOES NOT INVOKE THE RELEASE-CADENCE HALF of that script. That half asks
    whether a cycle has been recorded recently, keyed on minor releases, and its unit is under
    review; running it here would put a green row on a dashboard over a stale log. Coverage has
    no threshold to get wrong.

    WARN AND NEVER FAIL, for the reason the other WARN-tier checks here give: measured across a
    real project, the fields are absent from every record, and failing on that would break every
    consumer for a defect they did not introduce.
    """
    cycle_file = Path(canvas_dir) / "cycle-history.yml"
    if not cycle_file.exists():
        return []
    try:
        spec = importlib.util.spec_from_file_location(
            "_ccr", Path(__file__).with_name("check_cycle_recording.py")
        )
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        # v0.199.0: the same module also checks the record against itself (summary vs list,
        # a pass row that caught something). Same WARN tier, same reasons.
        # v0.216.0: two more from the same module — a calibration that became possible
        # and did not happen, and a terminal leaf that never fed the loop.
        return (mod.cycle_field_coverage(cycle_file) + mod.cycle_integrity_findings(cycle_file)
                + mod.calibration_due_findings(canvas_dir)
                + mod.terminal_leaf_without_cycle_findings(canvas_dir))
    except Exception as exc:  # noqa: BLE001 — a broken advisory check must never fail a build
        # ...and it says that it did not run (0.339.9). Until then this returned an empty list,
        # which reads as "the cycle record has nothing to report". calibration_coverage above
        # speaks when the module cannot be loaded; a failure inside these four was said nowhere.
        why = f"{type(exc).__name__}: {exc}"
        return [f"not checked: check_cycle_recording.py could not run ({why})"]


def _is_lifecycle_split(sections):
    """True when these sections are one register split by stage, not two kinds sharing a prefix.

    Subset rather than equality: a project whose canvas has open tasks but has never closed
    one has entries in `pending_tasks` only, and a project mid-migration may not have all
    three lists. Requiring an exact match would fire on both.
    """
    return any(set(sections) <= group for group in LIFECYCLE_REGISTER_GROUPS)


def id_prefix_section_warnings(canvas_dir):
    """WARN-tier: an ID prefix should define entries in exactly ONE top-level section.

    Found 2026-08-21, four days late. Two `comp-NNN` competitor entries had been
    appended to `out_of_scope` — which holds framework boundary/rationale entries —
    instead of `components`, in a 6,000-line file where both lists take `- id:` items.
    Nothing noticed: the scout's weekly harvest check greps the destination FILE for a
    detection token, so the token matched and it recorded the entry as landed in the
    register it was not in. A competitor outside the competitor register is invisible
    to every count and every render that reads that list.

    Measured before shipping: across the 25 canvas files of the dogfood project, every
    ID prefix already lived in exactly one section. Zero false positives, so the check
    fires on the defect and nothing else.

    THAT MEASUREMENT WAS WRONG WITHIN TWO DAYS, and the correction is the reason
    `_is_lifecycle_split` exists (v0.141.0). `human-tasks.yml` defines `ht-NNN` under
    `pending_tasks`, `completed_tasks` AND `closed_without_evidence` — by design, and
    this same module's `TASK_STATUS_HOMES` says so explicitly. The check was therefore
    reporting the framework's own closure path as a misfiling, on every run, forever.
    A permanent warning is worse than no warning: it trains the reader to scroll past
    the line where a real misfiling would appear.

    The distinction that matters: `comp-NNN` in `components` and `out_of_scope` is two
    KINDS in one prefix, which is the defect. `ht-NNN` across three task lists is one
    kind at three LIFECYCLE STAGES, which is the register working.

    WARN and never fail, for the same reason as the other WARN-tier checks here:
    downstream projects may carry a legacy misfiling they did not introduce.
    """
    out = []
    for path in sorted(canvas_dir.glob("*.yml")):
        try:
            data = _yaml_load.safe_load(path.read_text())
        except (yaml.YAMLError, OSError):
            continue  # reported by the fail-loud pass
        if not isinstance(data, dict):
            continue
        seen = {}
        for key, value in data.items():
            _collect_id_prefixes(value, key, seen)
        for prefix, sections in sorted(seen.items()):
            if len(sections) > 1 and not _is_lifecycle_split(sections):
                where = ", ".join(sorted(sections))
                out.append(
                    f"{path.name}: '{prefix}-NNN' entries are defined under "
                    f"{len(sections)} sections ({where}) — one is a misfiling, and an "
                    f"entry outside its register is invisible to every count that reads it"
                )
    return out


def open_task_criterion_warnings(canvas_dir):
    """WARN-tier: an OPEN human-task with no closure criterion cannot be closed on
    evidence, only abandoned by neglect.

    Found 2026-08-21 by a founder scanning the open list by eye, not by any check:
    five open tasks carried no `success_criteria`, no `pre_registered_outcomes`, no
    `scoring_rules` and no `stop_condition`, and two of those had no horizon either,
    so nothing would ever prompt a look at them. The same sweep closed three tasks
    whose outcomes had been recorded days earlier and left open regardless.

    WARN AND NEVER FAIL, deliberately. Downstream projects carry tasks created before
    this check existed, and a hard failure would break their CI for a defect they did
    not introduce — the same consumer-breakage reasoning applied to the empty-canvas
    case in this file. It surfaces the debt; it does not punish inheriting it.
    """
    tasks_path = canvas_dir / "human-tasks.yml"
    if not tasks_path.exists():
        return []
    try:
        data = _yaml_load.safe_load(tasks_path.read_text()) or {}
    except (yaml.YAMLError, OSError):
        return []  # parse and read failures are already reported by the fail-loud pass
    prefixes = (
        "success_criteria", "pre_registered_outcomes", "scoring_rules",
        "stop_condition", "watch_trigger", "reopen_trigger",
    )
    out = []
    for task in data.get("pending_tasks") or []:
        if not isinstance(task, dict):
            continue
        if task.get("status") not in ("pending", "in_progress"):
            continue
        if any(str(k).startswith(prefixes) for k in task):
            continue
        tid = task.get("id", "<no id>")
        horizon = task.get("horizon")
        tail = "" if horizon else " AND no horizon, so nothing will prompt a look"
        out.append(
            f"{tid}: open with no closure criterion{tail} — it cannot be closed on "
            f"evidence, only abandoned"
        )
    return out
