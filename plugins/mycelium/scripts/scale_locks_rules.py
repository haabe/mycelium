"""The rules the scale locks are read from: the scales, the decisions and the gates each needs,
and the small readers of a diamond record that every other part uses.

Part of scale_locks.py, which imports every name here; callers go through scale_locks.
Split out in 0.339.9, text unchanged.
"""
from __future__ import annotations

import datetime as _dt
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
try:
    import _yaml_load  # the C parser when PyYAML has one (0.339.4)
    import yaml
except ImportError:  # SPEAKS: every entry point returns exit 3 with the reason, see _require_yaml
    yaml = None


SCALES = ("L0", "L1", "L2", "L3", "L4", "L5")
DELIVERY_SCALES = ("L3", "L4", "L5")
CLOSED = {"complete", "completed", "killed", "parked", "archived", "retargeted"}
#: States that end an L3 without completing it (v0.302.0): its learning delivery must
#: still say how it ended. Parked is a pause, not an end.
ENDS_BY_STATE = {"killed", "archived", "retargeted"}
DEAD = {"killed", "archived"}
MEDIUM_OR_BETTER = {"data-supported", "test-validated", "launch-validated"}
EVIDENCE_RANK = ["none", "speculation", "anecdotal", "data-supported", "test-validated",
                 "launch-validated"]
#: Where a test design is named on a solution's riskiest assumption (same keys as
#: check_idle_opportunities.py and derive_closing_path.py read).
TEST_KEYS = ("cheapest_test", "smallest_test", "falsifier", "test_design")
MIN_TEST_TEXT = 20  # shorter is a label, not a design
ASSUMPTION_VALIDATED = {"validated", "passed", "held"}
ASSUMPTION_FAILED = {"invalidated", "failed", "falsified", "refuted"}
PASSED = {"pass", "passed", "pass-with-risk"}
NOT_APPLICABLE = {"n/a", "not-applicable"}
#: THE MATRIX, AS DATA (v0.248.0). engine/theory-gates.md, "Summary of which gates apply to which
#: transitions", REQUIRED rows only (NUDGE rows excluded): gate -> {transition: its scales}.
#: One table serves the code and exposure checks (0.246.0/0.247.0) and the phase-move check
#: (0.248.0), so the three can never disagree about what a transition needs.
PHASE_ORDER = ("discover", "define", "develop", "deliver", "complete")
_ALL = ("L0", "L1", "L2", "L3", "L4", "L5")
_L1_4, _L1_3 = ("L1", "L2", "L3", "L4"), ("L1", "L2", "L3")
_L2_4, _L2_5 = ("L2", "L3", "L4"), ("L2", "L3", "L4", "L5")
_L3_5 = ("L3", "L4", "L5")
#: THE DECISIONS THE GATES GUARD (v0.298.0, phase migration stage 3b-1; founder ruling DL-1366).
#: Every level runs a learning loop (Rother's kata): set the next target, start an experiment toward
#: it, commit what worked to be built, release it, close the cycle. A gate belongs to the decision
#: it guards (the inventory, `2026-09-30-phase-inventory.md`, cell by cell): Cynefin to choosing the
#: method, Four Risks and the regulatory classification to committing to build, BVSSH to closing,
#: Bias and Corrections to every decision. The safety gates also sit under the exposure records
#: (stages 1-2); here they stay on the moves between positions, which are read from decisions.
#: `_MATRIX` below is DERIVED from this table, and a test pins it to the 0.297.0 table cell by cell.
DECISIONS: dict[str, dict[str, tuple[str, ...]]] = {
    "set_target": {"evidence": _ALL, "jtbd": _L1_3, "bias": _ALL, "corrections": _ALL},
    "start_experiment": {"evidence": _ALL, "cynefin": _ALL, "bias": _ALL, "corrections": _ALL},
    "commit_to_build": {"four_risks": _L1_4, "jtbd": _L1_3, "bias": _ALL, "privacy": _L2_4,
                        "corrections": _ALL, "regulatory": _L3_5},
    # L5 gains Privacy and Service Quality before it reaches people (founder ruling f, 2026-09-30):
    # a sign-up form, analytics or a campaign collects data from people who did not build it.
    "release": {"evidence": _ALL, "four_risks": _L1_4, "bias": _ALL, "security": _L3_5,
                "privacy": _L2_5, "service_quality": _L2_5, "corrections": _ALL,
                "regulatory": _L3_5, "explainability": _L3_5},
    # Delivery Metrics at L3-L4 only (v0.297.0): the gate's own definition and the 0.235.0
    # correction ("a market diamond has no deploys of its own"). Security and Service Quality at
    # close are the record after exposure (founder ruling b), not its gate.
    "close": {"evidence": _ALL, "bias": _ALL, "security": _L3_5, "bvssh": _ALL,
              "service_quality": _L2_5, "delivery_metrics": ("L3", "L4"), "corrections": _ALL,
              "explainability": _L3_5},
}
#: L0 IS NOT A LOOP (v0.303.0, DL-1368 S2; Part 2: purpose is found, not targeted). It records its
#: purpose once and reviews it when it drifts, with the L0 gates; it has no target, experiment,
#: build or release.
_L0_GATES = dict.fromkeys(("evidence", "cynefin", "bias", "bvssh", "corrections"), ("L0",))
DECISIONS["state_purpose"] = dict(_L0_GATES)
DECISIONS["review"] = dict(_L0_GATES)
L0_DECISIONS = ("state_purpose", "review")
#: Which decisions each phase move makes (the phase names are read off the decisions since
#: v0.306.0, by `phase_of`). A move needs the
#: gates of every decision it makes, and its `progression_history` entry names them.
TRANSITION_DECISIONS: dict[str, tuple[str, ...]] = {
    "discover->define": ("set_target",),
    "define->develop": ("start_experiment", "commit_to_build"),
    "develop->deliver": ("release",),
    "deliver->complete": ("close",),
}
#: The order gates are reported in (the order of theory-gates.md's summary table).
_GATE_ORDER = ("evidence", "four_risks", "jtbd", "cynefin", "bias", "security", "privacy",
               "bvssh", "service_quality", "delivery_metrics", "corrections", "regulatory",
               "explainability")


def _derive_matrix() -> dict[str, dict[str, tuple[str, ...]]]:
    """gate -> {transition: scales}, the union over the decisions each transition makes."""
    out: dict[str, dict[str, tuple[str, ...]]] = {}
    for g in _GATE_ORDER:
        rows = {}
        for t, decisions in TRANSITION_DECISIONS.items():
            scales = {s for dec in decisions for s in DECISIONS[dec].get(g, ())}
            if scales:
                rows[t] = tuple(s for s in _ALL if s in scales)
        if rows:
            out[g] = rows
    return out


#: THE PER-TRANSITION TABLE (v0.248.0; derived from DECISIONS since v0.298.0). One table serves
#: the code and exposure checks and the phase-move check, so they can never disagree.
_MATRIX = _derive_matrix()
#: Gates that apply only when the product has AI components (`ai_components.detected` in
#: `.claude/jit-tooling/active-stack.yml`, written by /mycelium:delivery-bootstrap).
_AI_ONLY = frozenset({"explainability"})


def gate_matrix() -> dict[str, dict[str, tuple[str, ...]]]:
    """The per-transition gate table, read-only, for checks that compare it to its documentation."""
    return {g: dict(rows) for g, rows in _MATRIX.items()}


def transition_gates(scale: str, transition: str, *, ai: bool = True) -> tuple[str, ...]:
    """The gates the matrix requires for one transition at one scale, in matrix order. With
    `ai=False` the AI-only gates are left out (a product with no AI components)."""
    return tuple(g for g, rows in _MATRIX.items() if scale in rows.get(transition, ())
                 and (ai or g not in _AI_ONLY))


def decision_gates(scale: str, decision: str, *, ai: bool = True) -> tuple[str, ...]:
    """The gates one decision needs at one scale, in report order (v0.298.0)."""
    rows = DECISIONS[decision]
    return tuple(g for g in _GATE_ORDER if scale in rows.get(g, ())
                 and (ai or g not in _AI_ONLY))


def transition_decisions(transition: str) -> tuple[str, ...]:
    """The decisions a phase move makes (v0.298.0), e.g. define->develop starts an experiment and
    commits to build."""
    return TRANSITION_DECISIONS.get(transition, ())


def phases_after(decision: str) -> tuple[str, ...]:
    """The phases a diamond is in once `decision` is made (v0.299.0): every phase from the one the
    move that makes it arrives in. A rule keyed to a decision reads a diamond's state this way,
    the phase coming from `phase_of`, which reads the decision record (v0.306.0)."""
    for t, decisions in TRANSITION_DECISIONS.items():
        if decision in decisions:
            return PHASE_ORDER[PHASE_ORDER.index(t.split("->")[1]):]
    return ()


def ai_detected(project_dir: str) -> bool:
    """Whether the project records AI components (`ai_components.detected: true`)."""
    try:
        stack = _as_dict(_load(project_dir, "jit-tooling", "active-stack.yml"))
    except (UnreadableError, CannotCheckError):
        return False  # errs toward not requiring XAI; the regulatory gate still applies
    return bool(_as_dict(stack.get("ai_components")).get("detected"))


def _crossed(start: str, end: str) -> list[str]:
    """Each transition between two phases, forward only: define -> deliver is two."""
    i, j = PHASE_ORDER.index(start), PHASE_ORDER.index(end)
    return [f"{PHASE_ORDER[k]}->{PHASE_ORDER[k + 1]}" for k in range(i, j)]


def _reach(phase: str) -> dict[str, tuple[str, ...]]:
    """Every gate on the way from discover INTO `phase`, per delivering scale."""
    return {sc: tuple(dict.fromkeys(g for t in _crossed("discover", phase)
                                    for g in transition_gates(sc, t)))
            for sc in DELIVERY_SCALES}


#: PHASE FOLLOWS THE WORK (v0.246.0; full gate sets v0.247.0; from the matrix table v0.248.0).
#: 0.246.0 read two gates, and E2E run 11 wrote a new L3 straight into develop with exactly those
#: two marked passed and four others pending.
STAGES = {
    "build": ({"develop", "deliver"}, _reach("develop"),
              ("code is built once it has committed to build (`start_experiment` and "
               "`commit_to_build`, each with its gates, Four Risks and Privacy among them)")),
    "expose": ({"deliver"}, _reach("deliver"),
               ("real people meet it once it has released (`release`, with its gates: "
                "Security, Privacy and Service Quality among them)")),
}
#: The two safety gates count as passed only with their record on the canvas (v0.247.0): a status
#: word can be written without the work, and a threat model or a privacy assessment cannot.
SAFETY_RECORD = {
    "security": "a threat model: canvas/threat-model.yml `threats` (/mycelium:threat-model)",
    "privacy": ("a privacy assessment: canvas/privacy-assessment.yml `last_assessed`, "
                "`data_inventory` and all seven `principles` judged with `evidence` "
                "(/mycelium:privacy-check)"),
}
#: A PASS on these needs the record its skill writes behind it too (v0.331.0), but unlike the two
#: above `n/a` stays a legal answer: a headless product has no service to judge, and a product with
#: no AI component has nothing to explain. Until 0.331.0 both passed on the status word alone while
#: service-check and xai-check each write a full record; the bar is each skill's own text
#: (`_assessment_lib.py`).
PASS_RECORD = {
    "service_quality": ("a service check: canvas/services.yml `principles`, all 15 judged with "
                        "`evidence` (`n/a` with a reason counts), or a check scoped to the "
                        "exposure in its `gates_basis.service_quality` (/mycelium:service-check)"),
    "explainability": ("an explainability audit: canvas/services.yml `services[].xai` (an L3: the "
                       "tier; an L4 or L5: a verdict for each stage) (/mycelium:xai-check)"),
}
_NORTH_STAR_LINKS = ("north_star_input_ref", "north_star_ref", "north_star", "serves")
CLOSED_OPPORTUNITY = {"closed", "discarded", "resolved", "addressed"}
SHIPPED_PHASES = {"deliver", "complete", "completed"}
ACK_REL = os.path.join(".claude", "state", "scale-lock-ack")
#: What a scale-lock override can never waive (v0.288.0): WHAT an L4 delivers. An override may
#: waive the L3 behind it and that L3's evidence (shipping an untested bet is the user's call), but
#: not the bet itself. The dogfood L4 shipped five months of releases on an override with no L3
#: and no named solution; founder, 2026-09-29: "We can't create a delivery of something we don't
#: know what is."
UNWAIVABLE = "WHAT IS DELIVERED, which no override waives: "
_MIN_PURPOSE_WORDS = 3
_BOOKKEEPING = {"source_class", "evidence_type", "validated", "_meta", "confidence", "captured_at"}
_WHO_KEYS = ("who", "target_users", "for_whom")
_ACK_LINE = re.compile(r"^\s*(\S+)\s+(L[0-5])\s+(\d{4}-\d{2}-\d{2})\s+\S", re.IGNORECASE)
_LISTS = ("active_diamonds", "completed_diamonds", "archived_diamonds")

EXIT_HOLDS, EXIT_LOCKED, EXIT_BAD, EXIT_CANNOT = 0, 1, 2, 3


class CannotCheckError(Exception):
    """The locks cannot be read on this machine (PyYAML absent)."""


class UnreadableError(Exception):
    """A state file exists and does not parse; the locks are unknown, and the caller must say so."""


class EditNotAppliedError(Exception):
    """The proposed edit does not apply to the file; the tool itself will refuse the write."""


# ---------------------------------------------------------------- reading


def _require_yaml():
    if yaml is None:
        raise CannotCheckError(
            "PyYAML is not installed (pip install pyyaml); scale locks are not checked")


def _parse(text: str, label: str):
    _require_yaml()
    try:
        return _yaml_load.safe_load(text)
    except yaml.YAMLError as exc:
        raise UnreadableError(f"{label} does not parse: {str(exc).splitlines()[0]}") from exc


def _load(project_dir: str, *rel: str):
    path = os.path.join(project_dir, ".claude", *rel)
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            text = fh.read()
    except FileNotFoundError:
        return None  # SPEAKS: a missing file is a missing artefact, named by the lock that needs it
    except OSError as exc:
        raise UnreadableError(f"{'/'.join(rel)} cannot be read: {exc}") from exc
    return _parse(text, "/".join(rel))


def _today() -> str:
    """Mycelium's today: MYCELIUM_TODAY when set (a stated date, or a simulated world), else UTC."""
    return os.environ.get("MYCELIUM_TODAY") or _dt.datetime.now(_dt.timezone.utc).date().isoformat()


def _as_list(value) -> list:
    return value if isinstance(value, list) else []


def _as_dict(value) -> dict:
    return value if isinstance(value, dict) else {}


def record_date(record) -> object:
    """A record's `on` date, wherever YAML put it. `on` is a YAML 1.1 boolean, so a bare `on:` key
    (the way a person, or an agent copying a skill's example, types it) loads as the key True. Read
    both, so a decision, an ending or a harms check written either way has its date (v0.326.2).
    An unquoted date (`on: 2026-10-11`) loads as a date object; it comes back as its ISO text, so
    every reader that slices or checks for words gets the same thing a quoted date gives."""
    rec = _as_dict(record)
    value = rec.get("on")
    if value in (None, ""):
        value = rec.get(True)
    return value.isoformat() if isinstance(value, _dt.date) else value


def _words(value) -> int:
    return len(value.split()) if isinstance(value, str) else 0


def _filled(value) -> bool:
    """Something a reader could act on: a worded string, or a container holding one. Bookkeeping
    keys (source_class, validated, ...) do not count, so a `who:` holding only `validated: false`
    is empty."""
    if isinstance(value, str):
        return _words(value) > 0
    if isinstance(value, dict):
        return any(_filled(v) for k, v in value.items() if k not in _BOOKKEEPING)
    if isinstance(value, list):
        return any(_filled(v) for v in value)
    return False


def _ref_key(ref) -> str:
    """`opportunities.yml#sol-002, swap + approval` -> `sol-002`. One parser for every reference."""
    if ref is None or isinstance(ref, (dict, list)):
        return ""
    words = str(ref).split("#")[-1].split(",")[0].split()
    return words[0] if words else ""


def _scale(d: dict) -> str:
    return str(d.get("scale") or "").strip().upper()


def decisions_of(d: dict) -> list[dict]:
    """The decisions a diamond has recorded (v0.303.0, DL-1368 S1): `decisions: [{decision, on,
    gates, ruling, note}]`."""
    return [x for x in _as_list(d.get("decisions")) if isinstance(x, dict) and x.get("decision")]


def phase_of(d: dict) -> str:
    """WHERE A DIAMOND IS (v0.303.0, DL-1368 S1): read from its decision log, the furthest phase
    whose moves' decisions are all recorded (define -> develop needs both `start_experiment` and
    `commit_to_build`); an L0 that has stated its purpose is in deliver. SINCE v0.306.0 THE
    RECORDED `phase` IS NOT READ (stage 5c, DL-1368 S4: retired once this repo's dogfood and the
    E2E fixtures were migrated): a diamond with no decisions has made none, and is in discover.
    `migrate_phase.py` turns a recorded phase into the decisions it stood for."""
    made = {str(x["decision"]) for x in decisions_of(d)}
    if not made:
        return "discover"
    if _scale(d) == "L0":
        return "deliver" if "state_purpose" in made else "discover"
    phase = "discover"
    for t, decs in TRANSITION_DECISIONS.items():
        if not all(x in made for x in decs):
            break
        phase = t.split("->")[1]
    return phase


def _phase(d: dict) -> str:
    return phase_of(d)


#: How Mycelium says where a diamond is (v0.308.0, stage 5d-1, DL-1372 V1): by the decisions it has
#: recorded and the mode they put it in (DL-1368 S1: discovery until `commit_to_build`, delivery
#: after). `phase_of` and the internal names stay (V3); people and the agent are told these.
_POSITION = {"discover": "no decision yet (discovery)", "define": "target set (discovery)",
             "develop": "committed to build (delivery)", "deliver": "released (delivery)",
             "complete": "closed"}


def position(d: dict) -> str:
    """Where a diamond is, as Mycelium says it."""
    if _scale(d) == "L0":
        return "purpose stated" if phase_of(d) == "deliver" else "no purpose stated yet"
    return _POSITION.get(phase_of(d), phase_of(d))


def decided_by(transition: str) -> str:
    """A move, said as the decisions it records: `start_experiment` and `commit_to_build`."""
    return " and ".join(f"`{x}`" for x in TRANSITION_DECISIONS.get(transition, ())) or transition


def _decisions_added(prev: dict | None, d: dict) -> str:
    """The decisions a write adds to a diamond, as recorded (an L0's are its own: `state_purpose`,
    `review`), in the order they appear."""
    had = {str(x["decision"]) for x in decisions_of(prev or {})}
    added = [str(x["decision"]) for x in decisions_of(d) if str(x["decision"]) not in had]
    return ", ".join(f"`{x}`" for x in dict.fromkeys(added)) or "its decisions"


def _phase_only_hint(d: dict) -> str:
    """For a diamond that still records only a phase (v0.306.0): it reads as discover now, and the
    migration says what it stood for."""
    recorded = str(d.get("phase") or "discover").strip().lower()
    if decisions_of(d) or recorded == "discover":
        return ""
    return (f". It records only `phase: {recorded}`, which is not read since v0.306.0: run "
            "scripts/migrate_phase.py, which turns it into the decisions it stood for")


def _history_has(d: dict, transition: str) -> bool:
    """A progression_history entry for `transition`: `transition: "define -> develop"` (any arrow or
    spacing), or `from:`/`to:` keys."""
    made = {str(x["decision"]) for x in decisions_of(d)}
    if _scale(d) == "L0" and "state_purpose" in made:
        return True  # the purpose statement is L0's record of its moves (DL-1368 S2)
    if made and all(x in made for x in TRANSITION_DECISIONS.get(transition, ("?",))):
        return True  # the decision entries are the move's record (v0.303.0)
    want = transition.replace("->", " ").split()
    for raw in _as_list(d.get("progression_history")):
        h = _as_dict(raw)
        text = str(h.get("transition") or "").lower().replace("→", " ").replace("->", " ")
        ends = [str(h.get("from", "")).lower(), str(h.get("to", "")).lower()]
        if want in (text.split(), ends):
            return True
    return False


def _read_acks(project_dir: str) -> tuple[set[tuple[str, str]], list[str]]:
    try:
        with open(os.path.join(project_dir, ACK_REL), encoding="utf-8", errors="replace") as fh:
            lines = fh.read().splitlines()
    except OSError:
        return set(), []  # SPEAKS: no ack file is no override, which is the locked direction
    acked, ignored = set(), []
    for line in lines:
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        m = _ACK_LINE.match(line)
        if m:
            acked.add((m.group(1), m.group(2).upper()))
        else:
            ignored.append(line.strip()[:80])
    return acked, ignored
