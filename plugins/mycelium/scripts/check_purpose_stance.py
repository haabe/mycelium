#!/usr/bin/env python3
"""check_purpose_stance.py — does a proposed sub-element contradict the product's own definition?

THE GAP THIS CLOSES (dogfood 2026-08-22/23). A project states a `why`, a `how` and a
`what`, and **nothing below ever checks a proposed sub-element against them**. Measured
in plugin 0.119.0: two scripts opened `purpose.yml` and neither read those fields; four
hooks checked whether the file EXISTED or had CHANGED; `theory-gates.md` named nine
theorists and not Sinek, whose model is the shape of the file. The founder's words: *"if
I can't trust that the outcome of the why/how/what is used to guide anything below, I
believe drifting from the goal is guaranteed."*

TWO EXAMPLES THAT BOUND THE DESIGN, both the founder's:
  * healthcare app — *why* users deserve care without anxiety about their data, *how* accessible and
    secure. A solution storing data unencrypted CONTRADICTS it.
  * microblog — *what* anonymous users post short emoji strings, *why* unknown. A solution requiring
    login CONTRADICTS it.

The second is why this cannot key off `ethical_boundaries` or a typed constraint field: anonymity is
not an ethical boundary, it is the `what`, and "because unknown reason" has no
category at all. **The
constraint is whatever the user wrote.** It also cannot key off those fields for a duller reason:
`/mycelium:start` populates only why/how/what, so anything else is absent in a fresh project.

WHAT THIS CHECKS, AND WHAT IT REFUSES TO CHECK. It never asks whether a solution
SERVES the purpose —
that is the judgement class third-party benchmarks measure frontier models at 39-77% on, and a
checker that accurate on its own subject is a second opinion wearing a gate's clothes. It asks
whether a stance was DECLARED, whether the declaration carries a reason, and whether a declared
contradiction was overridden by a human. **Silence is the failure being caught, not wrongness.**

WHAT IT READS. Two files: every solution in `opportunities.yml`, and every diamond in
`diamonds/active.yml`. **The diamond half was specified from day one and implemented in
0.123.0** — for one release the wiring doc said stances go on "solutions AND DIAMONDS
ENTERING DEVELOP OR DELIVER" while this script opened only the first file. `diamond-progress`
was already calling it `--strict` at exactly those transitions, so the gate ran, read the
solutions, found them clean and returned green **without ever opening `active.yml`**. A
BLOCK-tier check that cannot see the artifact it guards is the blind-green defect this
framework exists to catch, and it was sitting inside the checker.

THE THREE WAYS THIS COULD ROT, and the tests that stop them:

  1. IT FIRES ON PROJECTS THAT NEVER OPTED IN. Every project predating this field would drown in
     warnings for a defect it did not introduce. Absent `purpose_properties` means silence, always.
  2. IT ACCEPTS A QUALITY ADJECTIVE AS BINDING. Measured 2026-08-23 by blind subagent: "accessible
     and secure" yields NO checkable property, because every candidate solution
     claims to satisfy it.
     A binding property with nothing that could contradict it produces a stance field answered
     `preserves` by every solution forever — populated, green, and meaningless. That is this
     mechanism's own failure mode reintroduced at its entry point, so it is checked FIRST.
  3. AN AGENT CLEARS ITS OWN CONTRADICTION. Founder, deciding the override rule: *"I don't think an
     agent should override this."* Without a human actor on the override, an agent could declare a
     contradiction and clear it in the same run, and the mechanism nullifies itself while every
     record looks complete.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _yaml_load  # the C parser when PyYAML has one (0.339.4)

VERDICTS = ("preserves", "not_applicable", "contradicts")


#: Marker recorded next to `derived_from_hash` saying which algorithm stamped it.
#: Absent means pre-v0.141.0, i.e. intent AND evidence were hashed together, and a
#: mismatch is then UNINTERPRETABLE rather than a staleness finding. Saying so is the
#: point: a check that cannot tell must not report a verdict it has not earned.
HASH_ALGORITHM = "intent-v1"

#: Key SUFFIXES (and one exact key) whose values are accreting EVIDENCE about the purpose
#: rather than statements OF it. Stripped before hashing.
#:
#: WHY THIS EXISTS (v0.141.0). Measured on the dogfood canvas 2026-08-28: `what` held 483
#: characters of intent (`name`, `description`, `positioning`) and 43,210 characters of
#: evidence (`positioning_evidence`, `positioning_candidates`). The hash was therefore
#: 98.9% evidence, and appending ONE citation marked nine human-confirmed, backtested
#: properties as superseded. `why` and `how` were byte-identical across the change.
#:
#: That is the failure this whole mechanism exists to prevent, pointed at itself: a
#: staleness signal that fires on healthy activity teaches its reader to ignore it, and
#: then it is not there on the day the purpose really moves. Evidence accretion is the
#: single most frequent write a live canvas takes.
EVIDENCE_KEY_SUFFIXES = ("_evidence", "_candidates", "_signals")
EVIDENCE_KEYS_EXACT = ("provenance",)

#: The framework's own REVIEWED MARKERS (v0.317.3). Each records that someone checked
#: something and when (check_source_authenticity.py reads `handles_checked`,
#: check_merge_markers.py reads `checked_skills` / `checked_against`), so each is a fact
#: ABOUT the purpose, never part of it. Measured on the dogfood canvas 2026-10-08: one
#: `handles_checked` line added under `what` on 2026-10-03 superseded all sixteen
#: founder-confirmed properties, while why/how/what were otherwise byte-identical. The
#: v0.141.0 suffix rule could not see it, because a marker's name declares a review, not
#: evidence.
REVIEW_MARKER_KEYS = (
    "handles_checked",
    "reply_not_owed",
    "stale_prose_reviewed",
    "checked_skills",
    "checked_against",
)


def _is_evidence_key(key, markers: bool = True) -> bool:
    """True for a key that carries evidence ABOUT the purpose rather than the purpose.

    `markers=False` is the v0.141.0 rule, kept only to accept hashes stamped under it.
    """
    if not isinstance(key, str):
        return False
    if markers and key in REVIEW_MARKER_KEYS:
        return True
    return key in EVIDENCE_KEYS_EXACT or key.endswith(EVIDENCE_KEY_SUFFIXES)


def strip_evidence(node):
    """Recursively drop evidence-bearing keys, leaving the statement of intent.

    Deliberately narrow: it removes keys whose NAME declares them evidence, and nothing
    else. It does not guess from value size or shape, because a long `description` is
    still intent and a short `positioning_evidence` is still evidence.
    """
    return _strip(node, markers=True)


#: A date in a key's NAME (`added_2026_08_28`), the shape check_key_shape.py reports. Such a key
#: is a dated annotation ABOUT the purpose, and the key-shape guard asks for it to be moved into
#: `notes: [{date, kind, note}]`. v0.333.0 strips both forms, so that move leaves the hash where
#: it was. Measured on the dogfood canvas 2026-11-06: folding purpose.yml's 13 dated keys made
#: this check say every stance was superseded, while no word of why/how/what had changed.
_DATED_KEY = re.compile(r"\d{4}_\d{2}_\d{2}")


def _is_dated_note(entry) -> bool:
    return isinstance(entry, dict) and "date" in entry and "kind" in entry


def _strip(node, markers: bool, dated: bool = False):
    if isinstance(node, dict):
        out = {}
        for k, v in node.items():
            if _is_evidence_key(k, markers):
                continue
            if dated and isinstance(k, str) and _DATED_KEY.search(k):
                continue
            value = v
            if dated and k == "notes" and isinstance(v, list) and any(map(_is_dated_note, v)):
                value = [e for e in v if not _is_dated_note(e)]
                if not value:
                    continue
            out[k] = _strip(value, markers, dated)
        return out
    if isinstance(node, list):
        return [_strip(v, markers, dated) for v in node]
    return node


#: The fields the staleness hash is over. Read at TOP LEVEL of purpose.yml only.
#: "All three absent" is NOT a hashable state — three nulls hash to one constant that is
#: identical for every such project and can never mismatch. See _list_findings.
GOVERNING_FIELDS = ("why", "how", "what")


def _governing_absent(purpose: dict) -> bool:
    """True when no governing field carries intent, so the hash carries none either.

    EMPTY COUNTS AS ABSENT, and that is the case that actually occurs. The LEGACY (pre-plugin,
    v0.1.x) canvas template wrote `why: ""`, `how: []`, `what: []`, so any legacy-migrated project
    can carry one; the framework repo's own v0.1.0 scaffold still held that shape on 2026-08-31.
    A None-only test passes those through and hashes them to a SECOND constant — the same defect
    with a different fingerprint. Whitespace-only strings count too.
    """
    for key in GOVERNING_FIELDS:
        value = purpose.get(key)
        if isinstance(value, str) and value.strip():
            return False
        if not isinstance(value, str) and value:
            return False
    return True


def _hash_fields(purpose: dict, strip: bool, markers: bool = True, dated: bool = False) -> str:
    parts = []
    for key in GOVERNING_FIELDS:
        value = purpose.get(key)
        if strip:
            value = _strip(value, markers, dated)
        parts.append(json.dumps(value, sort_keys=True, ensure_ascii=False, default=str))
    return hashlib.sha256("\x1f".join(parts).encode("utf-8")).hexdigest()


def purpose_hash(purpose: dict) -> str:
    """Hash of the INTENT in the governing fields. A mismatch means stances are superseded.

    Normalised so that reformatting (indentation, list order in `how`) does not read as a change of
    intent, while any edit to the words does. Since v0.141.0, evidence-bearing keys are stripped
    first — see EVIDENCE_KEY_SUFFIXES for the measurement that forced it. Since v0.333.0, dated
    annotations are stripped too, in both their forms (see _DATED_KEY).
    """
    return _hash_fields(purpose, strip=True, dated=True)


def v0317_purpose_hash(purpose: dict) -> str:
    """The v0.317.3 to v0.332.0 hash: evidence and review markers stripped, dated keys kept.

    Accepted on the same argument as the two older hashes: a recorded hash matching it proves the
    intent AND the dated annotations are unchanged, which is strictly stronger, so every project
    stamped before v0.333.0 upgrades without a false staleness warning.
    """
    return _hash_fields(purpose, strip=True)


def v0141_purpose_hash(purpose: dict) -> str:
    """The v0.141.0 to v0.317.2 hash: evidence stripped, review markers kept.

    Accepted for the same reason as the legacy hash. A recorded hash matching it proves the
    intent AND the markers are unchanged, which is strictly stronger than proving the intent
    is unchanged, so accepting it weakens nothing and spares every project stamped before
    v0.317.3 a false staleness warning on upgrade.
    """
    return _hash_fields(purpose, strip=True, markers=False)


def legacy_purpose_hash(purpose: dict) -> str:
    """The pre-v0.141.0 hash, over intent AND evidence.

    Kept so the algorithm change does not hand every existing project a false staleness
    warning on upgrade. A recorded hash matching this one proves the whole subtree is
    unchanged, which is STRICTLY STRONGER than proving the intent is unchanged — so
    accepting it weakens nothing.
    """
    return _hash_fields(purpose, strip=False)


def _load(path: Path):
    try:
        return _yaml_load.safe_load(path.read_text()) or {}
    except (yaml.YAMLError, OSError):
        return None  # parse failures belong to the fail-loud pass, not here


def _iter_solutions(opportunities: dict):
    """Every solution in the tree, with the opportunity that owns it."""
    for opp in opportunities.get("opportunities") or []:
        if not isinstance(opp, dict):
            continue
        for sol in opp.get("solutions") or []:
            if isinstance(sol, dict):
                yield opp.get("id", "<no id>"), sol


#: A diamond's stance blocks once it has DECIDED TO BUILD (founder ruling e, 2026-09-30: purpose
#: stance fires at the decision to build a solution), read from the gate table's decisions since
#: v0.299.0 (`scale_locks.phases_after("commit_to_build")`). A completed diamond is closed, not
#: live.
try:
    import scale_locks as _sl

    BLOCKING_PHASES = tuple(p for p in _sl.phases_after("commit_to_build") if p != "complete")
except ImportError:  # a partial install: the phases that decision reaches today
    _sl = None
    BLOCKING_PHASES = ("develop", "deliver")


def _phase_of(d: dict) -> str:
    """Where a diamond is (v0.305.0): its decision log through scale_locks, else its phase."""
    if _sl is not None:
        return _sl.phase_of(d)
    return str(d.get("phase") or "").strip().lower()


def _iter_diamonds(diamonds: dict):
    """Every diamond in active.yml. Shape mirrors _iter_solutions deliberately."""
    for dm in diamonds.get("active_diamonds") or []:
        if isinstance(dm, dict):
            yield dm


def _diamond_stance_findings(diamonds_path: Path, binding: list[dict],
                             grandfathered: set,
                             diamond_id: str | None = None,
                             known_decisions: set | None = None) -> tuple[list[str], list[str]]:
    """Diamonds, against every binding property. Returns (blocking, advisory).

    THE GAP THIS CLOSES (dogfood 2026-08-23). The wiring doc has said since the day this
    mechanism shipped that stances go on "solutions (`sol-*`) AND DIAMONDS ENTERING
    DEVELOP OR DELIVER", and named three firing points for them: 4 and 5 at the phase
    transitions (BLOCK) and 7 in the validator (WARN, never fail). Only the solution half
    was ever implemented. So `diamond-progress` was already invoking this script with
    `--strict` at exactly those transitions, and the script it called could not open
    `active.yml` — it read the solutions, found them clean, and returned green.
    **A BLOCK-tier gate that runs, passes, and cannot see the event it guards.** That is
    the blind-green defect this framework exists to catch, sitting inside the checker.

    Measured on the dogfood canvas the day it was found: 0 of 4 diamonds carried a stance,
    and none were grandfathered — the 53-entry exemption list is solution IDs only. The
    founder's question that surfaced it was whether an L1 outcome re-specified eight days
    BEFORE the current why/what still fits them. Nothing could answer it.

    TWO TIERS, AND THE SPLIT IS THE SPEC'S, NOT THIS FUNCTION'S:
      * BLOCKING — phase is Develop or Deliver. Firing points 4 and 5. This is where a
        thing becomes real, and where the doc says blocking is earned.
      * ADVISORY — any other phase, when the diamond carries a `definition_of_done`.
        Firing point 7, "WARN, never fail". A definition of done written against a
        superseded purpose is the drift this whole mechanism exists to surface, and it
        is readable long before the diamond transitions. It must never fail a build:
        downstream projects predate the field, same reasoning as every other WARN here.

    PARKED DIAMONDS ARE NEVER BLOCKING. A parked diamond is not transitioning, and this
    script is invoked as a whole-canvas sweep — so blocking on one would fail an unrelated
    diamond's transition for a diamond nobody is moving. It still reports advisory.

    NEITHER IS ANY DIAMOND EXCEPT THE ONE BEING MOVED, when `diamond_id` is given.
    Firing points 4 and 5 are transitions — "L2 -> L3", "L3 -> L4" — so the thing they
    block is THIS transition, not the canvas. Without the scope, moving a diamond out of
    Discover would fail on a DIFFERENT diamond's missing stance, which is collateral: the
    builder is told to stop for a reason that has nothing to do with the step they took.
    The doc's own warning against blocking too early ("turns exploration into paperwork,
    which is the L0 friction already recorded against this framework") applies exactly
    here. Every other diamond still reports, at the never-fail tier.
    """
    diamonds = _load(diamonds_path)
    if not isinstance(diamonds, dict):
        return [], []
    ids = [p.get("id") for p in binding]
    blocking: list[str] = []
    advisory: list[str] = []
    for dm in _iter_diamonds(diamonds):
        did = dm.get("id", "<no id>")
        if did in grandfathered:
            continue
        phase = _phase_of(dm)
        parked = str(dm.get("state") or "").strip().lower() == "parked"
        is_blocking = (
            phase in BLOCKING_PHASES
            and not parked
            and (diamond_id is None or did == diamond_id)
        )
        out = blocking if is_blocking else advisory
        stance = dm.get("purpose_stance")
        if not isinstance(stance, dict):
            if not is_blocking and not dm.get("definition_of_done"):
                continue  # nothing to drift yet: no bar written, not in a real phase
            here = _sl.position(dm) if _sl is not None else f"phase {phase or '<unset>'}"
            where = f"{here}{', parked' if parked else ''}"
            out.append(
                f"{did} (diamond, {where}): no purpose_stance against {len(ids)} binding "
                f"propert{'y' if len(ids) == 1 else 'ies'} "
                f"({', '.join(str(i) for i in ids)}). Silence is the finding — the "
                f"diamond's definition of done may be fine, but nothing says so."
            )
            continue
        for pid in ids:
            out.extend(_one_stance(did, pid, stance.get(pid), known_decisions))
    return blocking, advisory


DECISION_REF_RE = re.compile(r"^DL-\d{4}$")
#: A date may lead the heading (v0.291.1): the dogfood log switched to date-first headings
#: (`## 2026-09-24 <dash> DL-1361: Title`) around DL-1286, and every override citing a later
#: decision read as dangling. The dashes are written as escapes: em, en, and a hyphen.
_DECISION_HEADING_RE = re.compile(
    r"^#{2,4}\s*(?:\d{4}-\d{2}-\d{2}\s*[\u2014\u2013-]+\s*)?\[?(DL-\d{4})\]?", re.MULTILINE)


def decision_ids(log_path) -> set:
    """Every decision-log entry ID. Empty set if the log is absent or unreadable.

    Tolerant of the three heading forms this convention has worn -- `### [DL-0974] Title`
    as originally specified, the `### DL-1116 - Title` form later entries use, and the
    date-first `## 2026-09-24 — DL-1361: Title` form (v0.291.1).
    A validator that only accepted the documented spelling would report every real
    entry as missing, which is a worse failure than the one it is checking for.
    """
    try:
        return set(_DECISION_HEADING_RE.findall(Path(log_path).read_text(encoding="utf-8")))
    except OSError:
        return set()


def default_decision_log(canvas_dir: Path) -> Path:
    """`.claude/harness/decision-log.md`, the same location check_log_reconcile uses."""
    return canvas_dir.parent / "harness" / "decision-log.md"


def _property_findings(pp: dict) -> tuple[list[str], list[dict]]:
    """Findings about the property list itself, and the binding subset.

    Checked FIRST because a binding property nothing can contradict is worse than no
    property at all: it produces a stance answered `preserves` by every solution
    forever. Measured 2026-08-23 by blind subagent — "accessible and secure" yields no
    checkable property, because every candidate solution claims to satisfy it.
    """
    out: list[str] = []
    binding: list[dict] = []
    for prop in pp.get("properties") or []:
        if not isinstance(prop, dict) or not prop.get("binding"):
            continue
        # AN UNLOCK THAT HAS FIRED RELEASES THE CONSTRAINT. Without this, `unlocked_at` is a
        # date nothing reads — decorative, and unable to ever take effect. That is the same
        # defect as a kill_criterion.date with no reader, introduced in the same release that
        # fixed it (2026-08-31). The unlock is only honoured when its `state` was named up
        # front, so a constraint cannot be released by writing a bare date after the fact.
        unlock = prop.get("unlock")
        if isinstance(unlock, dict) and unlock.get("unlocked_at") and unlock.get("state"):
            out.append(
                f"purpose_properties {prop.get('id', '<no id>')} "
                f"({prop.get('property')!r}): RELEASED on {unlock['unlocked_at']} by its "
                f"named unlock ({unlock['state']!r}), so it is no longer enforced. Said out "
                f"loud because a constraint that quietly stops being checked is "
                f"indistinguishable from one that was never checked."
            )
            continue
        binding.append(prop)
        if not prop.get("contradicted_by") and not prop.get("aspiration_reason"):
            out.append(
                f"purpose_properties {prop.get('id', '<no id>')} "
                f"({prop.get('property')!r}): marked binding with nothing that could "
                f"contradict it. Quality adjectives ('secure', 'accessible') yield no "
                f"checkable property — every solution claims to satisfy them. Name what "
                f"a violation looks like, or record it as an aspiration."
            )
    return out, binding


def _list_findings(pp: dict, purpose: dict) -> list[str]:
    """Staleness and confirmation: the anti-drift half, and it needs no judgement."""
    out: list[str] = []
    # REFUSE TO COMPARE BEFORE COMPARING. With no governing field at top level the hash is
    # sha256("null\x1fnull\x1fnull") — one constant, shared by every project in this shape,
    # unchanged by any rewrite of the purpose. A match then proves nothing, so reporting it as
    # a pass is the silent-green this checker was built to remove. Found 2026-08-31 on a
    # project whose purpose lived under a nested `purpose_statement:` mapping.
    governing_absent = _governing_absent(purpose)
    if governing_absent:
        out.append(
            "purpose.yml has no why/how/what at TOP LEVEL, so the staleness hash is taken "
            "over three nulls. It is the same constant for every project in this shape and "
            "CANNOT MISMATCH, which makes drift below this purpose undetectable rather than "
            "merely unreported. A nested mapping (e.g. `purpose_statement:` holding `why:`) "
            "is the shape that produces this. Move the governing fields to the top level and "
            "re-derive with /mycelium:purpose-properties."
        )
    recorded = pp.get("derived_from_hash")
    known = (purpose_hash(purpose), v0317_purpose_hash(purpose), v0141_purpose_hash(purpose),
             legacy_purpose_hash(purpose))
    if recorded and not governing_absent and recorded not in known:
        if pp.get("hash_algorithm") == HASH_ALGORITHM:
            out.append(
                "purpose_properties: derived_from_hash does not match the INTENT of the "
                "current why/how/what. Evidence-bearing keys are excluded from this hash, "
                "so this is not evidence accretion — the words of the purpose itself have "
                "moved, and every stance below is superseded. Re-derive with "
                "/mycelium:purpose-properties before trusting any stance."
            )
        else:
            out.append(
                "purpose_properties: derived_from_hash was stamped by the pre-v0.141.0 "
                "algorithm, which hashed evidence along with intent. THIS CHECK CANNOT "
                "TELL YOU WHETHER YOUR PURPOSE MOVED — the old hash changed every time a "
                "citation was appended, so a mismatch now means nothing either way. "
                "Re-derive once with /mycelium:purpose-properties and record "
                f"`hash_algorithm: {HASH_ALGORITHM}` alongside the new hash; from then on "
                "a mismatch here means what it says."
            )
    if pp.get("confirmed_by") != "human":
        out.append(
            "purpose_properties: confirmed_by is not 'human'. Extraction is "
            "agent-proposed and human-confirmed by design — an unconfirmed list is the "
            "framework's own words standing in for the builder's."
        )
    return out


def _one_stance(sid: str, pid: str, entry, known_decisions: set | None = None) -> list[str]:
    """Findings for a single property's stance on a single solution."""
    if entry is None:
        return [f"{sid}: purpose_stance says nothing about {pid}."]
    if not isinstance(entry, dict):
        return [f"{sid}: purpose_stance[{pid}] is not an object with a verdict and note."]
    verdict = entry.get("verdict")
    if verdict not in VERDICTS:
        return [f"{sid}: purpose_stance[{pid}] verdict {verdict!r} is not one of {VERDICTS}."]
    out = []
    if not entry.get("note"):
        out.append(
            f"{sid}: purpose_stance[{pid}] is {verdict!r} with no note. A null must be a "
            f"claim with an author, including 'not_applicable' — otherwise the field "
            f"fills with whatever makes the record look complete."
        )
    if verdict == "contradicts":
        override = entry.get("override")
        if not isinstance(override, dict) or not override.get("human"):
            out.append(
                f"{sid}: purpose_stance[{pid}] declares a CONTRADICTION with no human "
                f"override. An agent may not clear this. Record who accepted the "
                f"trade-off and the decision-log entry carrying it, or change the solution."
            )
        else:
            # THE DECISION REFERENCE WAS SHIPPED AND NEVER READ (fixed 2026-09-04).
            # `docs/purpose-stance.md` shows `override: {human: ..., decision: "DL-1234"}`
            # as the canonical form and the message above tells the author to record
            # "the decision-log entry carrying it" -- while this function only ever
            # looked at `human`. So an override could cite a decision that has never
            # existed, and the one mechanism the framework has for "a person owned this
            # trade-off" rested on a string nothing resolved.
            #
            # Enforced now rather than later because there are currently ZERO
            # purpose_stance overrides in existence, so nothing is grandfathered into a
            # rule it could not have known about. That window closes the first time
            # someone writes one.
            ref = override.get("decision")
            if not ref:
                out.append(
                    f"{sid}: purpose_stance[{pid}] has a human override with no "
                    f"`decision:` reference. Name the decision-log entry that carries "
                    f"the trade-off (e.g. DL-1234); a named human with no record is a "
                    f"signature on a document nobody can read."
                )
            elif not DECISION_REF_RE.match(str(ref)):
                out.append(
                    f"{sid}: purpose_stance[{pid}] override decision {ref!r} is not a "
                    f"decision-log ID. Expected the form DL-1234."
                )
            elif known_decisions and str(ref) not in known_decisions:
                # OPT-IN BY PRESENCE, deliberately. Resolution is only checked when the
                # decision log actually uses IDs. A project whose log has none is not
                # using the convention, and failing its overrides would be inventing a
                # requirement it never adopted -- the same JiT rule the rest of the
                # framework follows: detect and generate, never pre-impose.
                out.append(
                    f"{sid}: purpose_stance[{pid}] override cites {ref}, which is not "
                    f"in the decision log. A dangling reference clears a contradiction "
                    f"with a record that does not exist."
                )
    return out


def _stance_findings(canvas_dir: Path, binding: list[dict],
                     grandfathered: set,
                     known_decisions: set | None = None,
                     scope: set | None = None) -> tuple[list[str], list[str]]:
    """Every solution, against every binding property. Silence is the finding.
    Returns (blocking, advisory); with `scope` None every finding is blocking.

    SCOPED TO THE DIAMOND BEING MOVED, when `scope` is a set of solution ids. Until then
    `--diamond-id` scoped only the diamond half: every solution in the tree still blocked, so
    one unresolved contradiction or one unstanced idea anywhere blocked every diamond's
    commit_to_build and release. Dogfood 2026-10-16: l3-opp-087's commit_to_build failed on
    sol-085d, under another L3's opportunity, and on six siblings the replay did not pick. With a
    scope, only those solutions block; every other one reports at the never-fail tier, as other
    diamonds already did.

    EXCEPT for solutions that existed when the property list was derived. A solution
    written before the properties existed could not have declared a stance against
    them, and flagging it says nothing about the work — it says the project adopted
    the mechanism. Measured on the dogfood canvas 2026-08-23: retrofitting there would
    have produced 53 solutions x 8 binding properties = 424 findings on day one, on the
    only project then able to adopt. A check that floods on adoption is one nobody
    adopts.

    The exemption is an explicit recorded LIST, not a date comparison: only 10 of those
    53 solutions carried any date at all, so an inference would have silently exempted
    the wrong 43.
    """
    opportunities = _load(canvas_dir / "opportunities.yml")
    if not isinstance(opportunities, dict):
        return [], []
    ids = [p.get("id") for p in binding]
    blocking: list[str] = []
    advisory: list[str] = []
    for opp_id, sol in _iter_solutions(opportunities):
        sid = sol.get("id", "<no id>")
        if sid in grandfathered:
            continue
        out = blocking if scope is None or sid in scope else advisory
        stance = sol.get("purpose_stance")
        if not isinstance(stance, dict):
            out.append(
                f"{sid} (under {opp_id}): no purpose_stance against {len(ids)} binding "
                f"propert{'y' if len(ids) == 1 else 'ies'} "
                f"({', '.join(str(i) for i in ids)}). Silence is the finding — the "
                f"solution may be fine, but nothing says so."
            )
            continue
        for pid in ids:
            out.extend(_one_stance(sid, pid, stance.get(pid), known_decisions))
    return blocking, advisory


#: Solution statuses that are out of the set (scale_locks.build_solutions' list).
_DEAD_SOLUTION = frozenset({"killed", "archived", "discarded", "dropped", "parked"})


def _ref_key(ref) -> str:
    """`opportunities.yml#sol-002, swap` -> `sol-002`: scale_locks' one parser for a reference."""
    if _sl is not None:
        return _sl._ref_key(ref)  # noqa: SLF001 - the one reference parser, not a copy
    if ref is None or isinstance(ref, (dict, list)):
        return ""
    words = str(ref).split("#")[-1].split(",")[0].split()
    return words[0] if words else ""


def diamond_solutions(canvas_dir: Path, diamonds_path: Path, diamond_id: str) -> set:
    """THE SOLUTIONS A DIAMOND'S DECISION IS ABOUT, by id: the ones it names, as `front_runner`
    (an L3 at commit_to_build) or `object_ref` (an L4 names the solution it delivers); with
    neither naming a solution, the live solutions under the opportunity its `object_ref` names,
    which is the set an L3 that has not chosen yet builds from (scale_locks' build_solutions and
    delivered_solutions read it the same way). Empty when the diamond names no solution and no
    opportunity: then only its own stance blocks."""
    diamonds = _load(diamonds_path)
    found = [d for d in _iter_diamonds(diamonds) if d.get("id") == diamond_id] \
        if isinstance(diamonds, dict) else []
    opportunities = _load(canvas_dir / "opportunities.yml")
    if not found or not isinstance(opportunities, dict):
        return set()
    dm = found[0]
    sols = [(str(o), s) for o, s in _iter_solutions(opportunities)]
    named = {_ref_key(dm.get("front_runner")), _ref_key(dm.get("object_ref"))} - {""}
    hit = {str(s.get("id")) for _o, s in sols if str(s.get("id")) in named}
    if hit:
        return hit
    ref = _ref_key(dm.get("object_ref"))
    return {str(s.get("id")) for o, s in sols if ref and o == ref
            and str(s.get("status", "")).lower() not in _DEAD_SOLUTION}


def default_diamonds_path(canvas_dir: Path) -> Path:
    """`.claude/canvas` -> `.claude/diamonds/active.yml`, the layout /mycelium:setup creates."""
    return canvas_dir.parent / "diamonds" / "active.yml"


def purpose_stance_findings(canvas_dir: Path, diamonds_file: Path | None = None,
                            include_advisory: bool = True,
                            diamond_id: str | None = None) -> list[str]:
    """Return findings. Empty means nothing to report OR the project never opted in.

    `include_advisory=False` drops the never-fail tier (firing point 7) so a caller in
    --strict mode can block on 4 and 5 alone. The validator keeps the default and treats
    everything as WARN, which is the contract it already had.
    """
    purpose_path = canvas_dir / "purpose.yml"
    if not purpose_path.exists():
        return []
    purpose = _load(purpose_path)
    if not isinstance(purpose, dict):
        return []

    pp = purpose.get("purpose_properties")
    if not isinstance(pp, dict) or not pp.get("properties"):
        return []  # ADOPTION PATH: never opted in, stay silent. See rot-mode 1.

    out, binding = _property_findings(pp)
    out.extend(_list_findings(pp, purpose))
    if binding:
        grandfathered = set(pp.get("grandfathered") or [])
        known = decision_ids(default_decision_log(canvas_dir))
        dpath = diamonds_file or default_diamonds_path(canvas_dir)
        scope = diamond_solutions(canvas_dir, dpath, diamond_id) if diamond_id else None
        sol_block, sol_advisory = _stance_findings(canvas_dir, binding, grandfathered, known,
                                                   scope)
        blocking, advisory = _diamond_stance_findings(
            dpath, binding, grandfathered, diamond_id, known)
        out.extend(sol_block + blocking)
        if include_advisory:
            out.extend(sol_advisory + advisory)
    return out


SCOPE_NOTE = (
    "scope: solutions in opportunities.yml and diamonds in active.yml. Conclusions "
    "written anywhere else in the canvas are not compared against purpose.yml"
)


def purpose_stance_coverage(canvas_dir: Path,
                            diamonds_file: Path | None = None) -> str | None:
    """One line saying what this check actually looked at. None if never opted in.

    THE GAP THIS CLOSES (dogfood 2026-09-14). The exemption count was printed by this
    script's `main()` and by nothing else. `validate_canvas.py` imports this module and
    calls `purpose_stance_findings()`, which returns FINDINGS and not the count — so the
    documented path printed "Canvas validation: PASS (25 canvas files, ...)" with no
    purpose-stance line at all, on a canvas where 53 of 72 solutions were exempt at
    derivation and 19 were actually checked. **A verdict reported without its denominator
    is the blind-green shape this framework exists to catch**, and it was sitting one
    import away from the checker built to catch it.

    Returning a STRING rather than a finding is deliberate. A coverage line is not a
    defect and must not be printed as one: a project with a large grandfather list has
    not done anything wrong, it has an unfinished backfill, and dressing that as a WARN
    trains readers to mute the tier that carries real contradictions.

    The rot-mode-1 silence is preserved exactly. A project that never opted in gets None,
    not "0 of 0 checked" — a coverage line on a canvas with no `purpose_properties` would
    be the same unasked-for noise the adoption path exists to prevent.
    """
    purpose = _load(canvas_dir / "purpose.yml")
    if not isinstance(purpose, dict):
        return None
    pp = purpose.get("purpose_properties")
    if not isinstance(pp, dict) or not pp.get("properties"):
        return None

    grandfathered = set(pp.get("grandfathered") or [])
    opportunities = _load(canvas_dir / "opportunities.yml")
    total = checked = agent_unconfirmed = 0
    if isinstance(opportunities, dict):
        for _opp, sol in _iter_solutions(opportunities):
            total += 1
            if sol.get("id") not in grandfathered:
                checked += 1
            # v0.207.0: `written_by` was the unwired half of a declared pair. Read here so
            # a block the agent wrote and nobody countersigned is a number, not a field
            # only a human scrolling the file would notice.
            ps = sol.get("purpose_stance")
            if (isinstance(ps, dict) and ps.get("written_by") == "agent"
                    and not ps.get("confirmed_by")):
                agent_unconfirmed += 1

    dpath = diamonds_file or default_diamonds_path(canvas_dir)
    diamonds = _load(dpath)
    n_diamonds = 0
    if isinstance(diamonds, dict):
        n_diamonds = sum(1 for dm in _iter_diamonds(diamonds)
                         if dm.get("id") not in grandfathered)

    n_exempt = len(grandfathered)
    line = (f"checked {checked} of {total} solution(s) and {n_diamonds} diamond(s)")
    if agent_unconfirmed:
        line += (f"; {agent_unconfirmed} stance block(s) written by the agent and not "
                 f"confirmed by a human")
    if n_exempt:
        # Said out loud every run: an exemption nobody sees is an exemption that
        # quietly becomes the permanent state of the canvas.
        line += (f"; {n_exempt} solution(s) grandfathered at derivation — not checked, "
                 f"and never will be until someone backfills them")
    return f"{line}. {SCOPE_NOTE}"


def current_hash_if_unmoved(purpose: dict):
    """The current algorithm's hash, or None when the recorded stamp no longer matches.

    v0.333.0. A stamp made by an older algorithm stays valid only while the file is unchanged in
    that algorithm's terms, so a fold of dated keys (which v0.333.0's hash ignores and v0.317.3's
    does not) would strand it. Translating the stamp first is exact: a match under any accepted
    algorithm proves the intent is the derivation's, and the printed value is that same intent
    under the current algorithm. It is NOT a re-derivation and refuses when the intent moved.
    """
    pp = purpose.get("purpose_properties") or {}
    recorded = pp.get("derived_from_hash")
    known = (purpose_hash(purpose), v0317_purpose_hash(purpose), v0141_purpose_hash(purpose),
             legacy_purpose_hash(purpose))
    if not recorded or recorded not in known:
        return None
    return purpose_hash(purpose)


def _print_new_hash(canvas_dir: Path) -> int:
    """The hash a fresh derivation records. Refuses a purpose with no why/how/what, whose hash is a
    constant that says nothing."""
    purpose = _load(canvas_dir / "purpose.yml") or {}
    if _governing_absent(purpose):
        print("purpose-stance: purpose.yml has no why/how/what to hash", file=sys.stderr)
        return 1
    print(purpose_hash(purpose))
    return 0


def _print_current_hash(canvas_dir: Path) -> int:
    purpose = _load(canvas_dir / "purpose.yml") or {}
    h = current_hash_if_unmoved(purpose)
    if h is None:
        print("purpose-stance: the recorded derived_from_hash does not match the current purpose "
              "under any accepted algorithm, so it cannot be translated. Re-derive with "
              "/mycelium:purpose-properties.")
        return 1
    print(h)
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--canvas-dir", default=".claude/canvas")
    ap.add_argument(
        "--diamonds-file",
        default=None,
        help="active.yml to read diamonds from. Defaults to <canvas-dir>/../diamonds/active.yml.",
    )
    ap.add_argument(
        "--diamond-id",
        default=None,
        help="the diamond being transitioned. Scopes the BLOCK tier to it and to the "
        "solutions it names (front_runner, or the solution its object_ref names; with "
        "neither, the live solutions under the opportunity its object_ref names), so a "
        "transition is never failed by a different diamond's or solution's missing stance. "
        "Omit for a whole-canvas sweep, where every solution and every diamond that has "
        "committed to build is blocking-eligible.",
    )
    ap.add_argument(
        "--strict",
        action="store_true",
        help="exit 1 on findings. Use at a transition (L2->L3, L3->L4); advisory mode "
        "is for the validator, where a hard failure would break older projects.",
    )
    ap.add_argument(
        "--new-hash",
        action="store_true",
        help="print the hash of the why/how/what as it stands, for a FRESH derivation of "
        "purpose_properties. Use it only when the properties were just derived from this text: "
        "stamping it on old properties would say they still fit.",
    )
    ap.add_argument(
        "--current-hash",
        action="store_true",
        help="print the current algorithm's hash of purpose.yml, ONLY if the recorded "
        "derived_from_hash still matches the purpose under some accepted algorithm (so the "
        "intent has not moved since derivation); exit 1 otherwise. Record the printed value "
        "as derived_from_hash BEFORE moving dated keys inside why/how/what into notes.",
    )
    args = ap.parse_args()

    canvas_dir = Path(args.canvas_dir)
    if args.new_hash:
        return _print_new_hash(canvas_dir)
    if args.current_hash:
        return _print_current_hash(canvas_dir)
    diamonds_file = Path(args.diamonds_file) if args.diamonds_file else None
    findings = purpose_stance_findings(canvas_dir, diamonds_file,
                                       diamond_id=args.diamond_id)
    # The exit code follows the SPEC'S OWN TIERS, not the printed list: firing point 7 is
    # "WARN, never fail", so an advisory finding is shown and never blocks. Recomputing
    # without it is what keeps a coverage warning from becoming a surprise CI failure.
    blocking = (purpose_stance_findings(canvas_dir, diamonds_file, include_advisory=False,
                                        diamond_id=args.diamond_id)
                if args.strict else findings)
    coverage = purpose_stance_coverage(canvas_dir, diamonds_file)
    if coverage:
        print(f"purpose-stance: {coverage}")
    if not findings:
        print("purpose-stance: OK (or not in use)")
        return 0
    blocking_set = set(blocking)
    for f in findings:
        tier = "FAIL" if (args.strict and f in blocking_set) else "WARN"
        print(f"  {tier}: {f}")
    return 1 if (args.strict and blocking) else 0


if __name__ == "__main__":
    sys.exit(main())
