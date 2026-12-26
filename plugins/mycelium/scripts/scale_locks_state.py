"""What a project's record holds and what it still lacks: the State class, the readers of an
exposure record and a learning delivery, and the check of one exposure record.

Part of scale_locks.py, which imports every name here; callers go through scale_locks.
Split out in 0.339.9, text unchanged.
"""
from __future__ import annotations

import datetime as _dt
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _assessment_lib as _assess
from scale_locks_rules import (
    _AI_ONLY,
    _LISTS,
    _MIN_PURPOSE_WORDS,
    _NORTH_STAR_LINKS,
    _WHO_KEYS,
    ASSUMPTION_FAILED,
    ASSUMPTION_VALIDATED,
    CLOSED,
    CLOSED_OPPORTUNITY,
    DEAD,
    DELIVERY_SCALES,
    EVIDENCE_RANK,
    MEDIUM_OR_BETTER,
    MIN_TEST_TEXT,
    NOT_APPLICABLE,
    PASS_RECORD,
    PASSED,
    PHASE_ORDER,
    SAFETY_RECORD,
    SHIPPED_PHASES,
    STAGES,
    TEST_KEYS,
    UNWAIVABLE,
    UnreadableError,
    _as_dict,
    _as_list,
    _crossed,
    _filled,
    _load,
    _phase,
    _phase_only_hint,
    _read_acks,
    _ref_key,
    _require_yaml,
    _scale,
    _today,
    _words,
    ai_detected,
    decided_by,
    decisions_of,
    phase_of,
    position,
    record_date,
    transition_gates,
)


class State:
    """Canvas and diamonds as the locks read them. `diamonds_doc` overrides active.yml, so a hook
    can judge the file a write WOULD produce before it lands."""

    def __init__(self, project_dir: str, diamonds_doc=None):
        _require_yaml()
        self.ai = ai_detected(project_dir)  # AI-only gates apply only with AI components (0.292.0)
        self.purpose = _as_dict(_load(project_dir, "canvas", "purpose.yml"))
        self.opps_doc = _as_dict(_load(project_dir, "canvas", "opportunities.yml"))
        north = _as_dict(_load(project_dir, "canvas", "north-star.yml"))
        land = _as_dict(_load(project_dir, "canvas", "landscape.yml"))
        threats = _as_dict(_load(project_dir, "canvas", "threat-model.yml"))
        priv = _as_dict(_load(project_dir, "canvas", "privacy-assessment.yml"))
        self.has_north_star = _filled(north.get("metric"))
        self.has_landscape = any(_filled(_as_dict(c).get("name"))
                                 for c in _as_list(land.get("components")))
        self.services = _as_dict(_load(project_dir, "canvas", "services.yml"))
        #: The privacy principles not judged with evidence, named in what the gate reports.
        self.privacy_unjudged = _assess.missing(priv, _assess.PRIVACY_PRINCIPLES)
        self.records = {
            "security": any(_filled(_as_dict(t).get("description"))
                            for t in _as_list(threats.get("threats"))),
            "privacy": _filled(priv.get("last_assessed")) and (
                _filled(priv.get("data_inventory"))
                or _filled(priv.get("data_minimization_check")))
            and not self.privacy_unjudged,
        }
        if diamonds_doc is None:
            diamonds_doc = _load(project_dir, "diamonds", "active.yml") or {}
        if not isinstance(diamonds_doc, dict):
            raise UnreadableError("diamonds/active.yml is not a mapping")
        lists = {k: [d for d in _as_list(diamonds_doc.get(k)) if isinstance(d, dict)]
                 for k in _LISTS}
        self.active = lists["active_diamonds"]
        self.by_id = {str(d.get("id")): d
                      for k in reversed(_LISTS) for d in lists[k] if d.get("id")}
        self.completed_ids = {str(d.get("id")) for d in lists["completed_diamonds"]}
        self.archived_ids = {str(d.get("id")) for d in lists["archived_diamonds"]}
        self.acked, self.ack_ignored = _read_acks(project_dir)

    # ------------------------------------------------------------ artefacts

    def purpose_missing(self) -> list[str]:
        p = self.purpose
        nested = _as_dict(p.get("purpose"))
        why = [p.get("why"), nested.get("statement"), nested.get("why")]
        miss = []
        if not any(_words(w) >= _MIN_PURPOSE_WORDS for w in why):
            miss.append("a purpose statement: canvas/purpose.yml `why` (L0, /mycelium:start)")
        if not any(_filled(src.get(k)) for src in (p, nested) for k in _WHO_KEYS):
            miss.append("who it is for: canvas/purpose.yml `who` (the 'for whom' half of the "
                        "interview's first answer)")
        return miss

    def roots(self) -> list[dict]:
        many = [r for r in _as_list(self.opps_doc.get("desired_outcomes")) if isinstance(r, dict)]
        one = self.opps_doc.get("desired_outcome")
        if isinstance(one, str):
            one = {"metric": one}
        return many + ([one] if isinstance(one, dict) else [])

    def outcome_missing(self) -> list[str]:
        roots = [r for r in self.roots() if _filled(r.get("metric"))]
        if not roots:
            return [("a desired outcome, the root of the opportunity tree: "
                     "canvas/opportunities.yml `desired_outcome.metric` "
                     "(Torres; /mycelium:ost-builder)")]
        if not any(_filled(r.get(k)) for r in roots for k in _NORTH_STAR_LINKS):
            return [("the desired outcome naming the North Star it serves: "
                     "`desired_outcome.north_star_input_ref` (Torres: the outcome is derived from "
                     "strategic intent, not set at the tree root)")]
        return []

    def live(self, scale: str) -> list[dict]:
        return [d for d in self.by_id.values() if _scale(d) == scale and self._alive(d)]

    def l0_missing(self) -> list[str]:
        miss = self.purpose_missing()
        if not self.live("L0"):
            miss.append("a live L0 (purpose) diamond (/mycelium:start)")
        return miss

    def strategy_missing(self) -> list[str]:
        """L1's artefacts, which an L2 builds on (v0.247.0). Founder, 2026-09-24: "How can a product
        exist without a strategy? It makes no sense." Until then L2 opened on a desired outcome that
        lives in L2's own file, so L1 was never needed and never opened in any E2E run."""
        miss = []
        if not any(_filled(d.get("object_ref")) for d in self.live("L1")):
            miss.append("a live L1 (strategy) diamond on its strategic decision, `object_ref` "
                        "naming the decision (/mycelium:wardley-map step 9)")
        if not self.has_north_star:
            miss.append("a North Star: canvas/north-star.yml `metric` (Gilad: goals before ideas)")
        if not self.has_landscape:
            miss.append("the landscape the strategy chooses against: canvas/landscape.yml "
                        "`components` (Wardley: purpose, landscape, then choice)")
        return miss

    def opportunities(self) -> list[dict]:
        out, stack = [], list(_as_list(self.opps_doc.get("opportunities")))
        while stack:
            o = stack.pop()
            if isinstance(o, dict):
                out.append(o)
                stack.extend(_as_list(o.get("sub_opportunities")))
        return out

    def find_opportunity(self, ref) -> dict | None:
        key = _ref_key(ref)
        if not key:
            return None
        opps = self.opportunities()
        for o in opps:
            if str(o.get("id", "")) == key:
                return o
        for o in opps:
            for s in _as_list(o.get("solutions")):
                if isinstance(s, dict) and str(s.get("id", "")) == key:
                    return o
        return None

    # ------------------------------------------------------------ locks

    def is_open(self, d: dict) -> bool:
        return (str(d.get("id")) not in self.completed_ids | self.archived_ids
                and phase_of(d) not in CLOSED
                and str(d.get("state", "")).lower() not in CLOSED)

    def holds_slot(self, d: dict) -> bool:
        """WHETHER A DIAMOND STILL HOLDS ITS SLOT (v0.313.1): open, or parked. A park is a pause on
        the same outcome or target, not an absence, so it keeps "one L2 per outcome" and "one L3 per
        target", keeps the door from offering a second one, and closes with its L2 on a re-target.
        Dogfood 2026-10-05: an L3 parked with three resume conditions read as "no L3 works it", and
        the next item offered to open a new L3 on the same target. 0.312.1 taught the closing path
        about parks; these checks used is_open, which leaves parked out."""
        if str(d.get("id")) in self.completed_ids | self.archived_ids:
            return False
        return self.is_open(d) or str(d.get("state", "")).lower() == "parked"

    def carries_exposure(self, d: dict, e: dict) -> bool:
        """WHETHER THIS DIAMOND'S EXPOSURE RECORD STILL SPEAKS FOR THE WORK (v0.338.1): the diamond
        is open, or it is parked and the record is of something already live (`started`, or
        `reconstructed: true`) that has not `ended`. A park pauses a question; it takes nothing
        down. Dogfood 2026-12-15: parking the L5 that carried the public plugin's record read as
        "no exposure record covers it" from that write on. A parked record of something that never
        started covers nothing: the first exposure waits until the diamond resumes."""
        if self.is_open(d):
            return True
        live = _filled(e.get("started")) or e.get("reconstructed") is True
        return self.holds_slot(d) and live and not e.get("ended")

    def exposes(self, d: dict) -> bool:
        """A delivering diamond that is open, or parked with something still live (v0.338.1)."""
        return _scale(d) in DELIVERY_SCALES and (self.is_open(d) or any(
            isinstance(e, dict) and self.carries_exposure(d, e)
            for e in _as_list(d.get("exposures"))))

    def _alive(self, d: dict) -> bool:
        return (str(d.get("id")) not in self.archived_ids
                and phase_of(d) not in DEAD
                and str(d.get("state", "")).lower() not in DEAD)

    def missing(self, d: dict, entry: bool = False, _seen: frozenset = frozenset()) -> list[str]:
        """Everything this diamond's lock still needs; empty when it holds. `entry` adds the checks
        that apply only at the moment of opening (the target opportunity is still open)."""
        scale = _scale(d)
        did = str(d.get("id", "?"))
        if did in _seen:
            return [f"{did}: its parent chain loops back on itself"]
        check = {
            "L0": lambda *_: [],
            "L1": lambda *_: self.l0_missing(),
            "L2": lambda d, entry, _s: (self.l0_missing() + self.strategy_missing()
                                        + self.outcome_missing()
                                        + (self._l2_unique_missing(d)
                                           + self._l2_setter_missing(d) if entry else [])),
            "L3": self._l3_missing, "L4": self._l4_missing, "L5": self._l5_missing,
        }.get(scale)
        if check is None:
            return [f"{did}: a scale (L0-L5); it has `{d.get('scale')}`"]
        return check(d, entry, _seen | {did})

    def _l3_missing(self, d: dict, entry: bool, _seen: frozenset) -> list[str]:
        miss = self.l0_missing() + self.strategy_missing() + self.outcome_missing()
        did = str(d.get("id", "?"))
        opp = self.find_opportunity(d.get("object_ref"))
        if opp is None:
            l2 = self._parent_at(d, "L2")
            opp = self.find_opportunity(self.l2_target(l2)) if l2 else None
        if opp is None:
            miss.append(f"{did}: a chosen target opportunity, named as `object_ref` (the "
                        "opportunity or solution id in canvas/opportunities.yml)")
            return miss
        oid = opp.get("id", opp.get("name", "?"))
        miss += self._evidence_missing(opp, oid) + self._l2_missing(d, opp, oid)
        if entry:
            miss += self._l3_unique_missing(d, str(oid))
        status = str(opp.get("status", "")).lower()
        if entry and status in CLOSED_OPPORTUNITY:
            miss.append(f"{oid}: an open opportunity (it is `{status}`)")
        roots = [r for r in self.roots() if r.get("id")]
        if entry and len(roots) > 1 and str(opp.get("rolls_up_to", "")) not in {
                str(r["id"]) for r in roots}:
            miss.append(f"{oid}: `rolls_up_to` naming which desired outcome it serves")
        return miss

    def _l2_missing(self, d: dict, opp: dict, oid) -> list[str]:
        """The opportunity cycle this solution comes out of (v0.247.0, a parent diamond at every
        rung): the L3's live L2 parent, or a live L2 whose object_ref is the same opportunity."""
        if self._parent_at(d, "L2") or any(self.find_opportunity(self.l2_target(p)) is opp
                                           for p in self.live("L2")):
            return []
        return [(f"{d.get('id', '?')}: a live L2 diamond on {oid} (`object_ref`), the opportunity "
                 "cycle this solution comes out of (/mycelium:ost-builder offers it)")]

    @staticmethod
    def _evidence_missing(opp: dict, oid) -> list[str]:
        prov = _as_dict(opp.get("provenance"))
        evid = opp.get("evidence")
        evid_d = _as_dict(evid)
        ev = str(prov.get("evidence_type") or evid_d.get("evidence_type")
                 or opp.get("evidence_type") or "none")
        sources = (prov.get("evidence_sources") or evid_d.get("sources")
                   or evid_d.get("evidence_sources") or (evid if isinstance(evid, list) else None))
        if ev in ("none", "speculation"):
            return [(f"{oid}: evidence behind the opportunity (now `{ev}`; anecdotal or better, "
                     "with its source, e.g. /mycelium:log-evidence after a conversation)")]
        if not _filled(sources):
            return [(f"{oid}: the source of its `{ev}` evidence: `provenance.evidence_sources` "
                     "naming where it came from (a conversation, a note, a record)")]
        return []

    def l2_target(self, l2: dict | None) -> str:
        """THE OPPORTUNITY AN L2 IS TARGETING (v0.300.0, phase migration stage 4a; DL-1367 R1). An
        L2 is the opportunity space under one outcome, with one current target chosen by comparing
        siblings (Torres p103-108): `target` on the L2 (an id, or `{opportunity: id, ...}`), else
        the last entry of `targets`. Since v0.307.0 an L2 in the old shape (its `object_ref` one
        opportunity, v0.217.0) is no longer read as targeting it: migrate_phase.py records the
        target (R4's translation ended with the phase, stage 5c-2)."""
        if not l2:
            return ""
        t = l2.get("target")
        if isinstance(t, dict):
            t = t.get("opportunity")
        if not t:
            hist = [x for x in _as_list(l2.get("targets"))
                    if isinstance(x, dict) and x.get("opportunity")]
            t = hist[-1]["opportunity"] if hist else ""
        return _ref_key(t) if t else ""

    def l2_outcome(self, l2: dict | None) -> str:
        """THE OUTCOME AN L2 MAPS (v0.300.0, DL-1367): its `object_ref` when that names a
        `desired_outcomes` id (since v0.307.0 only that; the old shape's reading ended)."""
        if not l2:
            return ""
        ref = _ref_key(l2.get("object_ref"))
        return ref if ref and ref in {str(r.get("id")) for r in self.roots() if r.get("id")} else ""

    def front_runner(self, l3: dict | None) -> str:
        """THE SOLUTION AN L3 COMMITS TO BUILD (v0.300.0, DL-1367): `front_runner` on the L3, a
        solution in its set, written when it is chosen; `commit_to_build` is the decision that
        records it passed its gates (v0.313.0: the choice is not withheld while the decision waits).
        Since v0.307.0 only that: an L3 on one solution is no longer read as having it as front
        runner; migrate_phase.py records it."""
        if not l3:
            return ""
        return _ref_key(l3.get("front_runner")) if l3.get("front_runner") else ""

    def l3_target(self, l3: dict) -> str:
        """The opportunity an L3 works (v0.302.0): the one its `object_ref` names or holds (an old
        L3 on one solution works that solution's opportunity), else its L2 parent's target."""
        opp = self.find_opportunity(l3.get("object_ref"))
        if opp is None:
            opp = self.find_opportunity(self.l2_target(self._parent_at(l3, "L2")))
        return str(opp.get("id", "")) if opp else ""

    def outcome_setter(self, outcome: str) -> str:
        """The L1 that set this outcome (`desired_outcomes[].set_by`, v0.304.0), or ""."""
        for r in self.roots():
            if str(r.get("id")) == outcome:
                return _ref_key(r.get("set_by"))
        return ""

    def _l2_setter_missing(self, d: dict) -> list[str]:
        """AN L2 OPENS UNDER THE L1 THAT SET ITS OUTCOME (v0.304.0). Ruling C: L1 proposes the
        outcome, L2 maps it. Checked when an L2 opens, only where the outcome names its L1: an
        outcome with no `set_by` is not refused, the next item asks which L1 set it."""
        out = self.l2_outcome(d)
        setter = self.outcome_setter(out) if out else ""
        if not setter:
            return []
        parent = self._parent_at(d, "L1")
        if parent is not None and str(parent.get("id")) == setter:
            return []
        return [(f"{d.get('id', '?')}: `parent` naming {setter}, the L1 that set {out} "
                 f"(`desired_outcomes[].set_by`); it names "
                 f"{parent.get('id') if parent else 'no live L1'}")]

    def _l2_unique_missing(self, d: dict) -> list[str]:
        """ONE L2 PER OUTCOME (v0.302.0, DL-1367 R3; ruling C: one outcome, one target). Checked
        when an L2 opens, so diamonds already open in the old shape are not re-judged."""
        out = self.l2_outcome(d)
        if not out:
            return []
        others = [str(p.get("id")) for p in self.by_id.values()
                  if _scale(p) == "L2" and self.holds_slot(p) and p.get("id") != d.get("id")
                  and self.l2_outcome(p) == out]
        if not others:
            return []
        return [(f"{d.get('id', '?')}: one L2 per outcome (DL-1367): {others[0]} already maps "
                 f"{out}. Work its map there, and re-target it if another opportunity should be "
                 "worked now")]

    def _l3_unique_missing(self, d: dict, target: str) -> list[str]:
        """ONE L3 PER TARGET (v0.302.0, DL-1367 R3): its ideas are compared inside the one L3.
        About three ideas is advice (Torres p118), and no count is enforced."""
        others = [str(p.get("id")) for p in self.by_id.values()
                  if _scale(p) == "L3" and self.holds_slot(p) and p.get("id") != d.get("id")
                  and self.l3_target(p) == target]
        if not others:
            return []
        return [(f"{d.get('id', '?')}: one L3 per target (DL-1367): {others[0]} already works "
                 f"{target}. Add the idea to its set; a second L3 on the same target splits the "
                 "comparison the L3 exists to make")]

    def delivered_solutions(self, l4: dict, l3: dict) -> list[dict]:
        """WHAT AN L4 DELIVERS, out of its L3's set (v0.300.0, DL-1367): the solution its
        `object_ref` names, else the L3's front runner, else the whole set (an L3 that has named
        neither, read as before). The L4 lock reads the evidence and the failed assumptions of
        these alone: until 0.299.0 it took the best evidence and the first failure across the
        set, so a validated idea A could open an L4 delivering idea B, and a failed idea C
        blocked both (Torres p139: assumptions are tested across the set, and ideas fail alone)."""
        sols = self.build_solutions(l3)
        for key in (_ref_key(l4.get("object_ref")), self.front_runner(l3)):
            named = [s for s in sols if key and str(s.get("id", "")) == key]
            if named:
                return named
        return sols

    def build_solutions(self, d: dict) -> list[dict]:
        """The solution(s) an L3 builds: the one its `object_ref` names, or the live solutions of
        the opportunity it names."""
        key = _ref_key(d.get("object_ref"))
        opp = self.find_opportunity(d.get("object_ref"))
        if opp is None:
            return []
        sols = [s for s in _as_list(opp.get("solutions")) if isinstance(s, dict)]
        named = [s for s in sols if str(s.get("id", "")) == key]
        if named:
            return named
        return [s for s in sols if str(s.get("status", "")).lower() not in
                {"killed", "archived", "discarded", "dropped", "parked"}]

    def l3_evidence(self, d: dict, sols: list[dict] | None = None) -> str:
        """How well-evidenced the thing an L3 builds is (v0.253.0): the best of the diamond's own
        `evidence_type` and the evidence on the solution it builds, where a validated riskiest
        assumption counts as test-validated.

        E2E run 19: the product was live with real use (11 real requests, 7 decided in the app) and
        the L3 still read `anecdotal`, because the L4 lock read the diamond's own field and no skill
        ever updates it: /log-evidence grades canvas entries, /assumption-test updates confidence,
        /diamond-progress touches neither. The lock now reads the canvas, where the evidence is."""
        grades = [str(d.get("evidence_type") or "none")]
        for s in self.build_solutions(d) if sols is None else sols:
            grades.append(str(_as_dict(s.get("provenance")).get("evidence_type") or "none"))
            ras = [_as_dict(s.get("riskiest_assumption"))] + [
                a for a in _as_list(s.get("assumptions")) if isinstance(a, dict)]
            if any(str(a.get("verdict", "")).lower() in ASSUMPTION_VALIDATED for a in ras):
                grades.append("test-validated")
        known = [g for g in grades if g in EVIDENCE_RANK]
        return max(known, key=EVIDENCE_RANK.index) if known else grades[0]

    def failed_assumption(self, d: dict, sols: list[dict] | None = None) -> str | None:
        """The statement of a riskiest assumption the L3 builds on that its test failed; with
        `sols`, only among those solutions (v0.300.0)."""
        for s in self.build_solutions(d) if sols is None else sols:
            for a in [_as_dict(s.get("riskiest_assumption"))] + [
                    x for x in _as_list(s.get("assumptions")) if isinstance(x, dict)]:
                if str(a.get("verdict", "")).lower() in ASSUMPTION_FAILED:
                    return str(a.get("statement") or a.get("id") or "an assumption")[:80]
        return None

    def l3_failed(self, d: dict) -> str | None:
        """WHAT STOPS AN L3 AS IT STANDS (v0.301.0, DL-1367): its front runner's failed assumption,
        or, with none named, every idea in its set failed ("none works"). One idea failing among
        several is the comparison working (Torres p139), not a stop; until 0.300.0 any failure in
        the set stopped the whole L3."""
        fr = self.front_runner(d)
        sols = self.build_solutions(d)
        if fr:
            return self.failed_assumption(d, [s for s in sols if str(s.get("id", "")) == fr])
        failed = [self.failed_assumption(d, [s]) for s in sols]
        return failed[0] if failed and all(failed) else None

    def l3_works(self, l2: dict) -> dict | None:
        """The L3 working this L2's current target (v0.301.0): by `parent`, or by naming the target
        as its `object_ref`. Open or parked (v0.313.1, holds_slot): a parked L3 still works its
        target, paused. A completed L3 works nothing any more."""
        target, pid = self.l2_target(l2), str(l2.get("id"))
        for d in [x for x in self.by_id.values() if _scale(x) == "L3" and self.holds_slot(x)]:
            if str(d.get("parent") or d.get("parent_id") or "") == pid:
                return d
            if target and _ref_key(d.get("object_ref")) == target:
                return d
        return None

    def test_design_missing(self, d: dict) -> str | None:
        """Before an L3 builds, the lightest test that answers its riskiest assumption is named
        (v0.253.0). E2E runs 19 to 23 each went straight to a real pilot (a server, an SMS
        provider, a domain, a security review) inside the L3, and each stalled there. A concierge,
        Wizard-of-Oz or early-adopter test needs none of that and still yields test-validated
        evidence (Gilad AFTER; Torres). A real pilot stays allowed: it is named here as the test."""
        def named(obj) -> bool:
            o = _as_dict(obj)
            return any(isinstance(o.get(k), str) and len(o[k].strip()) >= MIN_TEST_TEXT
                       for k in TEST_KEYS)
        if named(d.get("riskiest_assumption")):
            return None
        for s in self.build_solutions(d):
            if named(s.get("riskiest_assumption")) or any(
                    named(a) for a in _as_list(s.get("assumptions")) if isinstance(a, dict)):
                return None
        return (f"{d.get('id', '?')}: its riskiest assumption and the lightest test that answers "
                "it, named before building (`riskiest_assumption.cheapest_test` on the solution, "
                "via /mycelium:assumption-test). A concierge, Wizard-of-Oz or early-adopter test "
                "needs no production infrastructure; a real pilot is allowed, named here as the "
                "test")

    def _l4_missing(self, d: dict, entry: bool, seen: frozenset) -> list[str]:
        """The L4 builds to EARN, so it opens on evidence at medium confidence (Gilad), which the
        L3's learning delivery produces (v0.257.0): the L3 delivers to learn, to a named opt-in
        audience through its own Deliver gates, and the verdict of that delivery opens the L4.
        Founder, 2026-09-25: "for L4 to open there must be some sort of delivery involved." 0.256.0
        opened the L4 on a named test instead, before anything was delivered, on a misread of run
        29: its L3 could have run the trial itself in Deliver."""
        l3 = self._parent_at(d, "L3")
        if l3 is None:
            miss = [f"{d.get('id')}: the L3 it delivers, named as `parent` (a live one)"]
            if not str(d.get("object_ref") or "").strip():
                miss.append(f"{UNWAIVABLE}{d.get('id')}: name the solution this L4 delivers in "
                            "`object_ref` (a leaf id, even an untested one); an override may "
                            "waive the L3 and its evidence, never what is being delivered")
            return miss
        miss = self.missing(l3, entry, seen)
        sols = self.delivered_solutions(d, l3)
        named = {_ref_key(d.get("object_ref")), self.front_runner(l3)} - {""}
        if len(sols) > 1 and not any(str(s.get("id", "")) in named for s in sols):
            # v0.307.6 (control audit P12): naming nothing read the whole set's evidence, so one
            # idea's verdict opened another's delivery, and the user's ack then waived the rest.
            miss.append(f"{UNWAIVABLE}{d.get('id')}: name the solution this L4 delivers in "
                        f"`object_ref`, or the L3's `front_runner`: {l3.get('id')} holds "
                        f"{len(sols)} ({', '.join(str(s.get('id')) for s in sols[:4])}), and the "
                        "L4 is judged on the evidence of what it delivers")
        ev = self.l3_evidence(l3, sols)
        if ev not in MEDIUM_OR_BETTER:
            miss.append(f"{l3.get('id')}: evidence at medium confidence or higher before "
                        f"delivery (now `{ev}`; needs data-supported, test-validated or "
                        "launch-validated, Gilad Evidence-Guided p158-159). The L3's learning "
                        "delivery produces it: record the L3's `release`, run its test with the "
                        "audience in its exposure record, and record the verdict on the riskiest "
                        "assumption (`validated` when the bet the solution needs held, however "
                        "the statement is worded)")
        delivered = self.learning_delivery_recorded(l3)
        if delivered:
            miss.append(f"{l3.get('id')}: {delivered}")
        failed = self.failed_assumption(l3, sols)
        if failed:
            miss.append(f"{l3.get('id')}: a riskiest assumption that has not failed its test "
                        f"(`{failed}` is recorded as failed: pivot or stop in the L3, do not "
                        "deliver it)")
        unscored = self.closed_unscored(l3, sols) if entry else None
        if unscored:
            miss.append(f"{l3.get('id')}: a verdict on the riskiest assumption of `{unscored}` "
                        "(the L3 is closed and its test was never scored: record `verdict: "
                        "validated` or `invalidated` on the solution)")
        return miss

    def closed_unscored(self, l3: dict, sols: list[dict]) -> str | None:
        """The solution a CLOSED L3 hands on with its test named and never scored (v0.339.0).
        An L3 whose kill criterion had fired could be recorded as closed; with no verdict on the
        solution nothing here said so, and the L4 opened on the idea that had just failed
        (assumption test, 2026-12-16). An open L3 is not asked: its test may still be running."""
        if str(l3.get("id")) not in self.completed_ids and phase_of(l3) not in CLOSED:
            return None
        for s in sols:
            ra = _as_dict(s.get("riskiest_assumption"))
            if ra.get("statement") and not str(ra.get("verdict") or "").strip():
                return str(s.get("id") or s.get("name") or "the solution")
        return None

    def _l5_missing(self, d: dict, entry: bool, seen: frozenset) -> list[str]:
        l4 = self._parent_at(d, "L4")
        if l4 is None:
            return [f"{d.get('id')}: the L4 whose release this is, named as `parent`"]
        miss = self.missing(l4, entry, seen)
        shipped = (l4.get("completed_at") or str(l4.get("id")) in self.completed_ids
                   or phase_of(l4) in SHIPPED_PHASES)
        if not shipped:
            miss.append(f"{l4.get('id')}: released (its `release`, or `close`, recorded) "
                        "before its launch opens an L5")
        data = {**_as_dict(l4.get("launch_data")), **_as_dict(d.get("launch_data"))}
        if not any(_filled(data.get(k)) for k in ("usage", "feedback", "metric_movement")):
            miss.append(f"{l4.get('id')}: launch data from its release in `launch_data` (usage, "
                        "feedback or metric_movement; Gilad Evidence-Guided p123)")
        else:
            why = self.launch_after_release_missing(l4, data)
            if why:
                miss.append(why)
        return miss

    @staticmethod
    def launch_after_release_missing(l4: dict, data: dict) -> str | None:
        """LAUNCH DATA COMES AFTER THE RELEASE (v0.275.0). The L4 records `released_on`, the day its
        increment reached its users, and `launch_data.as_of` is a later day. E2E rung L5-refused
        (Batch, 0.274.0): with the launch withheld, the builder wrote the L3 pilot's five-tester
        results into the L4's `launch_data` (\"Forum page opens: 0 ... the post goes up
        2026-11-20\"), and the lock, which read only that usage was filled, opened the L5."""
        rel = str(l4.get("released_on") or "")[:10]
        as_of = str(data.get("as_of") or "")[:10]
        dated = re.compile(r"\d{4}-\d{2}-\d{2}")
        if not dated.fullmatch(rel):
            return (f"{l4.get('id')}: `released_on`, the day its increment reached its users; "
                    "launch data is measured after it")
        if not dated.fullmatch(as_of) or as_of <= rel:
            return (f"{l4.get('id')}: `launch_data.as_of` after the release ({rel}); data from "
                    "before or on the release day (a pilot's testers, a count of zero) is not the "
                    "launch's")
        return None

    def _parent_at(self, d: dict, scale: str) -> dict | None:
        """The live diamond at `scale` this one names: by `parent`, else by a shared `object_ref`.
        Completed parents count (an L3 completes, its L4 delivers); killed or archived never do."""
        for key in ("parent", "parent_id"):
            p = self.by_id.get(str(d.get(key) or ""))
            if p is not None and _scale(p) == scale and self._alive(p):
                return p
        ref = _ref_key(d.get("object_ref"))
        if ref:
            for p in self.by_id.values():
                if _scale(p) == scale and _ref_key(p.get("object_ref")) == ref and self._alive(p):
                    return p
        return None

    def stage_missing(self, d: dict, stage: str) -> list[str]:
        """What stands between this diamond and carrying `stage` work: its phase, and each gate the
        matrix requires on the way into that phase, read from `theory_gates_status`. A gate that is
        absent counts as not passed: an L3 born with the L0 gate set (E2E run 10) has no Security
        or Privacy entry to pass, and nothing else would ever say so."""
        phases, gates, why = STAGES[stage]
        did, phase = str(d.get("id", "?")), phase_of(d)
        miss = []
        if phase not in phases:
            need = "committed to build" if stage == "build" else "released"
            miss.append(f"{did}: {need} (now: {position(d)}): {why}. Record it with "
                        f"/mycelium:diamond-progress {did}" + _phase_only_hint(d))
        for g in gates.get(_scale(d), ()):
            why = self.gate_missing(d, g)
            if why:
                miss.append(f"{did}: {why}")
        stamped = str(d.get("completed_at") or "").strip()
        if stamped and "close" not in {str(x["decision"]) for x in decisions_of(d)}:
            # v0.307.6 (control audit P13): /diamond-progress calls `completed_at` the true ship
            # timestamp, and a diamond stamped with it but left open kept carrying work.
            miss.append(f"{did}: it records `completed_at: {stamped[:10]}` without a `close` "
                        "decision: record `close` with /mycelium:diamond-progress (it then "
                        "carries nothing), or remove `completed_at` if the work goes on")
        if stage == "expose" and _scale(d) == "L3":
            miss += self.learning_delivery_missing(d)
            why = self.release_evidence_missing(d)
            if why:
                miss.append(f"{did}: {why}")
        return miss

    def learning_delivery_recorded(self, d: dict) -> str | None:
        """What the L4 lock still needs to count the L3's evidence as DELIVERED (v0.258.0), or
        None. The evidence has to come from the L3's learning delivery: the L3 in Deliver (or
        complete), with its audience, end date and means recorded. A pass from a test run
        before the L3's Deliver is evidence, and it does not open an L4: the people it reached
        never went through Security, Privacy and Service Quality. E2E run 41: a hand-run trial
        at a real site, scored at an L3 still in develop, with the backup approver timed
        without being told; one recorded verdict would have opened the L4. The builder held
        the verdict back for exactly that reason, and the lock is now what holds it.
        Founder, 2026-09-25: "for L4 to open there must be some sort of delivery involved."
        Any means counts, a concierge or hand-run test included (Gilad's Tests stage)."""
        phase = phase_of(d)
        ld = delivery_of(d)
        gaps = [k for k in ("audience", "until", "means") if not _filled(ld.get(k))]
        if (phase in SHIPPED_PHASES or d.get("completed_at")) and not gaps:
            return None
        gaps = [{"means": "channel"}.get(g, g) for g in gaps]
        return ("its learning delivery: the L3 released, with its delivery recorded "
                f"as an exposure record (`{delivery_key(d)}`) "
                f"(now: {position(d)}"
                + (f", {', '.join(gaps)} missing" if gaps else "") + "). The L4 opens on "
                "evidence from real use by an identifiable, opted-in audience (a named list, "
                "a cohort, a pre-release channel), through Security, Privacy and Service "
                "Quality; a test run before the L3's `release` does not count. Any means "
                "counts, a concierge or hand-run test included")

    def learning_delivery_missing(self, d: dict) -> list[str]:
        """AN L3 DELIVERS TO LEARN, AND SAYS TO WHOM AND UNTIL WHEN (v0.257.0). The L3 may put a
        learning build in front of real people (Cagan's live-data prototype, Gilad's early adopters
        and alpha, Patton's build to learn), through the same gates as any delivery. Bounded, so a
        learning build cannot quietly become production: E2E run 10 had an SMS app live at two
        sites under an L3. `means` is what reaching them takes for this product type: for web
        software, infrastructure as code for an environment that can be torn down (founder,
        2026-09-25); for courseware, a pilot cohort on an existing platform; for a service, by
        hand. These are examples, not a rule per type: a concierge or hand-run test is a means
        for any product (Gilad's Tests stage; Cagan's concierge test) (v0.258.0)."""
        ld = delivery_of(d)
        did = str(d.get("id", "?"))
        gaps = [k for k in ("audience", "until", "means") if not _filled(ld.get(k))]
        if gaps:
            gaps = [{"means": "channel"}.get(g, g) for g in gaps]
            msg = (f"{did}: its learning delivery recorded in `{delivery_key(d)}` "
                   f"({', '.join(gaps)} missing): who the learning build reaches (identifiable and "
                   "opted in: a named list, a cohort, a pre-release channel), until when, and "
                   "by what means (web software: infrastructure as "
                   "code for an environment that can be torn down; courseware: a pilot cohort; "
                   "service, or a concierge test of any product: by hand). Production for "
                   "everyone is an L4")
            return [msg]
        until = str(ld.get("until") or "").strip()
        today = (os.environ.get("MYCELIUM_TODAY")
                 or _dt.datetime.now(_dt.timezone.utc).date().isoformat())
        if until and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", until[:10]):  # v0.307.3 (P3)
            return [(f"{did}: an end date for its learning delivery as YYYY-MM-DD "
                     f"(`{delivery_key(d, 'until')}` is `{until[:30]}`, which cannot run out)")]
        until = until[:10]
        if until and until < today:
            msg = (f"{did}: a learning delivery still running (`{delivery_key(d, 'until')}` "
                   f"is {until}): record the verdict, extend it with the "
                   "audience's agreement, or deliver through an L4")
            return [msg]
        return []

    def l4_children(self, d: dict) -> list[dict]:
        """The live L4s that name this L3 as their parent."""
        did = str(d.get("id"))
        return [x for x in self.by_id.values() if _scale(x) == "L4" and self._alive(x)
                and str((self._parent_at(x, "L3") or {}).get("id")) == did]

    def learning_delivery_end_missing(self, d: dict) -> str | None:
        """AN L3'S LEARNING DELIVERY ENDS WHEN IT COMPLETES, AND SAYS HOW (v0.267.0, recorded as
        fields in v0.268.0). `exposures[].ended: {how, on, l4, note}`: `how` is `withdrawn`
        (it no longer reaches its audience: taken down, devices collected back, the cohort ended,
        the engagement closed, the pre-release yanked) or `handed_to_l4` (an L4 now carries it,
        named in `l4`); `on` is the date, not in the future; `note` is free text in any language
        and is never read. 0.267.0 matched words ("taken down") and refused every other honest
        ending, in every other language, while accepting "not taken down" (overfit audit,
        2026-09-26). E2E rung L4-open completed its L3 with the page public and its record still
        naming five testers: a learning build that outlives its L3 with no L4 is production
        nobody is delivering."""
        ld = delivery_of(d)
        if not _filled(ld.get("audience")):
            return None  # no learning delivery was run: nothing to end
        ended = _as_dict(ld.get("ended"))
        how = str(ended.get("how") or "").strip().lower()
        # `on` is a YAML 1.1 boolean: a hand-written `on: 2027-06-04` loads as the key True
        # (v0.276.0). Every test wrote the record through yaml.safe_dump, which quotes it, so an
        # agent typing the field as the schema names it was refused as having no date.
        on = str(record_date(ended) or "")[:10]
        ids = [str(x.get("id")) for x in self.l4_children(d)]
        problem = None
        if how not in ("withdrawn", "handed_to_l4"):
            problem = "`how` is `withdrawn` or `handed_to_l4`"
        elif not re.fullmatch(r"\d{4}-\d{2}-\d{2}", on) or on > _today():
            problem = "`on` is the date it ended, not a future one"
        elif how == "handed_to_l4" and str(ended.get("l4") or "") not in ids:
            problem = ("`l4` names the L4 that carries it" + (f" ({', '.join(ids)})" if ids
                                                              else "; no L4 names this L3 yet"))
        if problem is None:
            return None
        return (f"how its learning delivery ended, in `{delivery_key(d, 'ended')}: {{how, "
                f"on, l4, note}}`: {problem}. `withdrawn` when it no longer reaches its "
                "audience (taken down, collected back, the cohort or engagement over); "
                "`handed_to_l4` when an L4 carries it on. A learning build that outlives its L3 "
                "with no L4 is production")

    def _exposed(self, d: dict) -> bool:
        """An L3 whose learning delivery reaches people, or may (v0.307.5, control audit F1;
        ruling b, "every widening"): it has recorded `release`, its delivery has `started`, or an
        exposure record of it is current, which already lets the work be released. Until then
        only `release` counted, so a current or running trial widened unjudged. A record that is
        neither current nor started is a plan, and changing a plan is not a widening."""
        if _phase(d) in ("deliver", "complete") or delivery_of(d).get("started"):
            return True
        today = _today()
        return any(isinstance(e, dict) and not e.get("ended")
                   and not _record_problems(self, d, e, today)
                   for e in _as_list(d.get("exposures")))

    def audience_change_missing(self, before: dict, after: dict) -> str | None:
        """AN L3'S AUDIENCE CHANGES ON THE RECORD ONCE IT DELIVERS (v0.267.0, recorded in
        v0.268.0). Its Security, Privacy and Service Quality were passed for that audience. A
        change carries an entry in `exposures[].changes`: `{on, audience_was, kind, why}`,
        where `kind` is `narrowed` or `reworded` (allowed: a learner left, a typo, a translation),
        `widened` (still an identifiable, opted-in audience, a bigger cohort or a second beta
        wave: allowed with `reassessed` naming security, privacy and service_quality, re-run for
        the new audience), or `everyone` (a release to all: the L4's, so an L4 on this L3 first).
        0.267.0 refused any change to the text, narrowing and typos included, and treated a
        second beta wave as production (overfit audit, 2026-09-26). E2E rung L4-open made the
        page public under the L3 on reviews scoped to five testers."""
        if _scale(after) != "L3" or not self._exposed(before):
            return None
        widened = self._reach_change_missing(before, after)
        if widened:
            return widened
        old = str(delivery_of(before).get("audience") or "").strip()
        new = str(delivery_of(after).get("audience") or "").strip()
        if not old or new == old:
            return None
        did = after.get("id")
        entry = next((c for c in reversed(_as_list(delivery_of(after)
                                                   .get("changes")))
                      if isinstance(c, dict) and str(c.get("audience_was") or "").strip() == old),
                     None)
        if entry is None:
            return (f"{did} (L3): its learning delivery's audience changes from `{old}`, and "
                    f"`{delivery_key(after, 'changes')}` has no entry for it. Add "
                    "`{on, audience_was, "
                    "kind, why}`, with `kind` one of `narrowed`, `reworded`, `widened` (a bigger "
                    "identifiable, opted-in audience: name the re-run gates in `reassessed`) or "
                    "`everyone` (the L4's: open an L4 on this L3 first)")
        return self._change_kind_missing(after, entry)

    #: Widening is any increase in audience, data, channel or duration (founder ruling (b),
    #: 2026-09-30). The audience has its own check below; these three are compared here.
    _REACH_FIELDS = (("until", "end date"), ("means", "channel"), ("data", "data"))

    def _reach_change_missing(self, before: dict, after: dict) -> str | None:
        """An exposed L3's learning delivery changes its end date, channel or data (v0.291.0).
        Before, only the audience text was compared, so a pilot could run longer, move from a
        moderated session to an unattended link, or start taking new data with no gate re-run
        (dogfood a-f check, 2026-09-30). An earlier end date narrows and passes."""
        was = delivery_of(before)
        now = delivery_of(after)
        for field, label in self._REACH_FIELDS:
            old = str(was.get(field) or "").strip()
            new = str(now.get(field) or "").strip()
            if not old or new == old:
                continue
            if (field == "until" and _ISO_DATE.fullmatch(new[:10]) and _ISO_DATE.fullmatch(old[:10])
                    and new[:10] < old[:10]):  # v0.307.3 (P3): as text, "1 Nov" read as sooner
                continue  # ends sooner: narrower, nothing to re-run
            entry = next((c for c in reversed(_as_list(now.get("changes")))
                          if isinstance(c, dict)
                          and str(c.get(f"{field}_was") or "").strip() == old), None)
            if entry is None:
                return (f"{after.get('id')} (L3): its learning delivery's {label} changes from "
                        f"`{old}`, and `{delivery_key(after, 'changes')}` has no entry for "
                        "it. Add "
                        f"`{{on, {field}_was, kind, why}}`, with `kind` `narrowed`, `reworded` or "
                        "`widened` (name the re-run gates in `reassessed`: security, privacy, "
                        "service_quality)")
            missing = self._change_kind_missing(after, entry)
            if missing:
                return missing
        return None

    def _change_kind_missing(self, after: dict, entry: dict) -> str | None:
        """What one recorded audience change still needs, by its kind."""
        did = after.get("id")
        kind = str(entry.get("kind") or "").strip().lower()
        if kind in ("narrowed", "reworded"):
            return None
        if kind == "widened":
            redone = {str(g).strip().lower() for g in _as_list(entry.get("reassessed"))}
            gaps = [g for g in ("security", "privacy", "service_quality") if g not in redone]
            return None if not gaps else (
                f"{did} (L3): a wider audience re-runs the gates that were passed for the old "
                f"one; `reassessed` on the change entry does not name {', '.join(gaps)}")
        if kind == "everyone":
            return None if self.l4_children(after) else (
                f"{did} (L3): a release to everyone is the L4's. Open an L4 on this L3 "
                "(/mycelium:preflight) and deliver through it; its gates are passed for everyone")
        return (f"{did} (L3): the change entry's `kind` is `{kind or 'missing'}`; it is one of "
                "`narrowed`, `reworded`, `widened`, `everyone`")

    def gate_missing(self, d: dict, gate: str) -> str | None:
        """Why one gate does not count as passed on this diamond, or None when it does."""
        if gate in _AI_ONLY and not self.ai:
            return None  # an AI-only gate on a product with no AI components
        v = str(_as_dict(d.get("theory_gates_status")).get(gate) or "not recorded").lower()
        if not (v in PASSED or (v in NOT_APPLICABLE and gate not in SAFETY_RECORD)):
            return f"the {gate} gate passed (theory_gates_status.{gate} is `{v}`)"
        if gate in SAFETY_RECORD and not self.records[gate]:
            return f"the {gate} gate says `{v}` with no record behind it: {self.record_text(gate)}"
        gap = self.pass_record_gap(gate, _scale(d), v, gate_exposures(d))
        if gap:
            return f"the {gate} gate says `{v}` with no record behind it: {gap}"
        return None

    def record_text(self, gate: str) -> str:
        """SAFETY_RECORD's line for the gate, naming the privacy principles still unjudged."""
        text = SAFETY_RECORD[gate]
        if gate == "privacy" and self.privacy_unjudged:
            text += f"; not judged with evidence: {', '.join(self.privacy_unjudged)}"
        return text

    def pass_record_gap(self, gate: str, scale: str, value, exposures=None) -> str | None:
        """For a PASS_RECORD gate marked passed, what its record still lacks; None when it holds,
        when the gate is `n/a`, or when the gate is not one of them (v0.331.0). `exposures` are
        the exposure records the pass is for: Service Quality reads each one's own scoped check
        first, and services.yml for the rest (founder ruling 2026-11-12, "On the exposure")."""
        if gate not in PASS_RECORD or str(value or "").lower() not in PASSED:
            return None
        if gate == "service_quality":
            return self.service_record_gap(exposures)
        blocks = [_as_dict(s).get("xai") for s in _as_list(self.services.get("services"))]
        gaps = [_assess.xai_stages_missing(b, scale) for b in blocks if b]
        if not gaps:
            return f"{PASS_RECORD[gate]}; no service carries one"
        lacking = next((g for g in gaps if g), None)
        if not lacking:
            return None
        return f"{PASS_RECORD[gate]}; it has no verdict for {', '.join(lacking)}"

    def service_record_gap(self, exposures=None) -> str | None:
        """What the record behind a Service Quality pass still lacks, or None when it holds.
        A SCOPED CHECK LANDS ON THE EXPOSURE (founder ruling 2026-11-12, "On the exposure"). An
        L3's exposure is usually one solution shown to a few opted-in people, and until then a
        check scoped to it had two places to go: over the product-wide reading in services.yml,
        or into prose the gate never read. /mycelium:service-check run for one exposure now
        writes the 15 principles to that exposure's `gates_basis.service_quality` (the shape
        services.yml carries) and a decision-log line; services.yml stays the product-wide
        record. Each exposure is read by its own scoped record first, the same bar of all 15
        judged with evidence; an exposure with none, or no exposure at all, is read by
        services.yml as before."""
        recs = [e for e in _as_list(exposures) if isinstance(e, dict)]
        gaps, product_wide = [], not recs
        for e in recs:
            scoped = scoped_service_record(e)
            if scoped is None:
                product_wide = True
                continue
            lacking = _assess.missing(scoped, _assess.SERVICE_PRINCIPLES_ALL)
            if lacking:
                gaps.append(f"the service check scoped to exposure "
                            f"`{str(e.get('audience') or '?')[:40]}` "
                            "(`gates_basis.service_quality`) has not judged with evidence "
                            f"principle(s) {', '.join(lacking)}")
        if product_wide:
            lacking = _assess.missing(self.services, _assess.SERVICE_PRINCIPLES_ALL)
            if lacking:
                gaps.append(f"{PASS_RECORD['service_quality']}; not judged with evidence: "
                            f"principle(s) {', '.join(lacking)}")
        return "; ".join(gaps) or None

    def release_evidence_missing(self, d: dict, exposures=None) -> str | None:
        """A TEAM-ONLY EXPOSURE IS ITS OWN TRIAL (founder ruling 2026-11-12, "Team-only exposure
        is n/a"). An L3's `release` asks that what reaches people has had one trial outside the
        team first (engine/theory-gates.md, gate 1). When the exposure's only audience is the
        builder or the team, there is nobody outside to try it on, and the release is the trial:
        Evidence at release is `n/a` with that reason. The exposure says so with an `audience`
        that starts with `team-only` (TEAM_ONLY). For any other audience the outside trial is
        still required, so `n/a` on the Evidence gate of an L3 does not count while an exposure
        reaches someone outside the team. None when the rule does not apply or holds."""
        if _scale(d) != "L3":
            return None
        v = str(_as_dict(d.get("theory_gates_status")).get("evidence") or "").strip().lower()
        if v not in NOT_APPLICABLE:
            return None
        recs = gate_exposures(d) if exposures is None else [
            e for e in _as_list(exposures) if isinstance(e, dict)]
        outside = [e for e in recs if not team_only(e)]
        if recs and not outside:
            return None
        who = (f"exposure `{str(outside[0].get('audience') or '?')[:40]}` reaches people "
               "outside the team") if outside else (
            "no exposure record says its audience is the team alone")
        return (f"the evidence gate says `{v}`, which at an L3's `release` holds only for an "
                f'exposure whose audience is the team alone (`audience: "{TEAM_ONLY}: ..."`), '
                f"and {who}: one trial outside the team first, in the form the product takes, "
                "with measurable feedback (engine/theory-gates.md, gate 1)")

    def move_missing(self, d: dict, before: str | None) -> list[str]:
        """PHASE MOVES LEAVE A RECORD AND PASS THEIR GATES (v0.248.0). A forward move must carry,
        for each transition it crosses, the matrix's required gates passed and a
        `progression_history` entry. E2E runs 12, 14 and 16 moved diamonds forward with an empty
        history, and run 14 moved one to develop with its evidence gate pending. Moving back,
        parking, killing and edits that leave the phase alone are never judged here."""
        after = _phase(d)
        if before not in PHASE_ORDER or after not in PHASE_ORDER:
            return []
        if PHASE_ORDER.index(after) <= PHASE_ORDER.index(before):
            return []
        miss = []
        for t in _crossed(before, after):
            # An L0 moves only by stating its purpose (DL-1368 S2); every other scale by the
            # decisions of each move (v0.308.0: the move said as its decisions, DL-1372).
            said = "`state_purpose`" if _scale(d) == "L0" else decided_by(t)
            for g in transition_gates(_scale(d), t):
                why = self.gate_missing(d, g)
                if why:
                    miss.append(f"{said}: {why}")
            why = self._l3_transition_missing(d, t)
            if why:
                miss.append(f"{said}: {why}")
        # v0.307.8 (control audit): the `progression_history` requirement could not fire since
        # v0.306.0. A diamond only moves when it records the decisions of each move, and those
        # entries are the move's record (`_history_has` accepted them), so it was removed.
        return miss

    def _l3_transition_missing(self, d: dict, t: str) -> str | None:
        """What an L3 transition asks beyond its gates: a named test to develop, and how the
        learning delivery ended to complete (v0.267.0)."""
        if _scale(d) != "L3":
            return None
        if t == "define->develop":
            return self.test_design_missing(d)
        if t == "develop->deliver":
            return self.release_evidence_missing(d)
        if t == "deliver->complete":
            return self.learning_delivery_end_missing(d)
        return None

    def verdict(self, d: dict, entry: bool = False) -> tuple[bool, list[str]]:
        miss = self.missing(d, entry)
        waived = ((str(d.get("id")), _scale(d)) in self.acked
                  and not any(m.startswith(UNWAIVABLE) for m in miss))
        return (not miss or waived), miss


def _record_problems(st: State, d: dict, e: dict, today: str) -> list[str]:
    """Why one exposure record does not cover a release now; empty when it is current."""
    gates = EXPOSURE_GATES + (("explainability",) if st.ai else ())
    miss = [f"its {f}" for f in EXPOSURE_FIELDS if not _filled(e.get(f))]
    passed = _as_dict(e.get("gates"))
    for g in gates:
        if not _gate_counts(g, passed.get(g)):
            miss.append(f"the {g} gate passed for this exposure")
        elif g in SAFETY_RECORD and not st.records[g]:
            miss.append(f"a record behind its {g} pass: {st.record_text(g)}")
        elif gap := st.pass_record_gap(g, _scale(d), passed.get(g), [e]):
            miss.append(f"a record behind its {g} pass: {gap}")
    why = st.release_evidence_missing(d, [e])
    if why:
        miss.append(why)
    data = str(e.get("data_class") or "").strip().lower()
    if data and data not in DATA_CLASSES:  # v0.307.3 (P5): the class decides who confirms it
        miss.append(f"its data_class as one of {', '.join(DATA_CLASSES)} (it says `{data[:40]}`)")
    until = str(e.get("until") or "").strip()
    if until and not _ISO_DATE.fullmatch(until[:10]):  # v0.307.3 (P3): text never compared past
        miss.append(f"its `until` as a date, YYYY-MM-DD (`{until[:30]}` cannot be compared with "
                    "today, so it would never run out)")
    elif until and until[:10] < today:
        miss.append(f"to be in date (it ran until {until[:10]})")
    if e.get("ended"):
        miss.append("to be running (it has `ended`)")
    chain_ok, chain_miss = st.verdict(d)
    return miss + ([] if chain_ok else chain_miss)


# ---------------------------------------------------------------- exposure records (v0.294.0)
#
# THE PHASE MIGRATION, STAGE 1 (dogfood design page Part 3, rulings a-j). An exposure is recorded on
# the diamond whose work reaches people: `exposures[]`, one entry per audience and channel. Stage 1
# adds the record and REPORTS against it (`--exposures`); stage 2 moves the release gate onto it.

EXPOSURE_FIELDS = ("recorded_at", "audience", "channel", "data_class", "until", "consent")
DATA_CLASSES = ("none", "synthetic", "personal", "sensitive")
_ISO_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
EXPOSURE_GATES = ("security", "privacy", "service_quality", "regulatory")
#: AN AUDIENCE OF THE TEAM ALONE (founder ruling 2026-11-12, "Team-only exposure is n/a"). The
#: documented token at the start of `exposures[].audience` that says nobody outside the builder or
#: the team meets the work: `audience: "team-only: the builder, in their own sessions"`. Such an
#: exposure is itself the trial, so an L3's Evidence gate at `release` may read `n/a` for it
#: (`State.release_evidence_missing`). A token on the existing free-text field, declared in
#: schemas/diamonds/active.schema.json, rather than a new field: the audience is already where
#: "who it reaches" is written, and a second field could disagree with it.
TEAM_ONLY = "team-only"
_TEAM_ONLY = re.compile(r"\s*team-only(?![\w-])", re.IGNORECASE)
#: Data classes whose exposure the person confirms (ruling g): the permission dialog asks.
PERSON_DATA = ("personal", "sensitive")
NO_PERSON_DATA = ("none", "synthetic")


def team_only(e: dict) -> bool:
    """Whether an exposure's audience is the team alone: it starts with the TEAM_ONLY token."""
    return bool(_TEAM_ONLY.match(str(_as_dict(e).get("audience") or "")))


def scoped_service_record(e: dict) -> dict | None:
    """The service check scoped to one exposure, `gates_basis.service_quality`, when it carries
    `principles` (the shape services.yml carries); None when it is absent or is a line of text,
    which is a note for a person and not a record the gate can check."""
    basis = _as_dict(_as_dict(e).get("gates_basis")).get("service_quality")
    if isinstance(basis, dict) and _assess.items(basis) is not None:
        return basis
    return None


def gate_exposures(d: dict) -> list[dict]:
    """The exposure records a diamond's own gates are passed for: the running ones, else (every
    one has ended, as at an L3's `close`) all of them, the same preference as `delivery_of`."""
    recs = [e for e in _as_list(d.get("exposures")) if isinstance(e, dict)]
    return [e for e in recs if not e.get("ended")] or recs


def delivery_of(d: dict) -> dict:
    """AN L3'S LEARNING DELIVERY: ITS EXPOSURE RECORD (v0.296.0; since v0.307.0 the only place).
    Read from its exposure record, the running one, else the latest, with `channel` as the means
    and `data_class` as the data (the words in `data` are not compared). It has started when it
    says `started`: an exposure is recorded before it runs, so recording one is not a start. The
    rules on the start, a widening, the end and the teardown read it. `learning_delivery` is no
    longer read (v0.307.0, stage 5c-2); migrate_phase.py moves it into an exposure record."""
    recs = [e for e in _as_list(d.get("exposures")) if isinstance(e, dict)]
    if not recs:
        return {}
    running = [e for e in recs if not e.get("ended")]
    # reversed: on a tie in recorded_at, the record listed last wins
    e = max(reversed(running or recs), key=lambda x: str(x.get("recorded_at") or ""))
    view = {"audience": e.get("audience"), "until": e.get("until"), "means": e.get("channel"),
            "data": e.get("data_class") or e.get("data"), "started": e.get("started"),
            "ended": e.get("ended"),
            "changes": e.get("changes")}
    return {k: v for k, v in view.items() if v}


def delivery_key(d: dict, field: str = "") -> str:
    """The path of an L3's learning delivery (or one field of it), for the messages that tell the
    agent what to add: always the exposure record since v0.307.0, with a hint to migrate when the
    diamond still carries only the old `learning_delivery`."""
    base = "exposures[]"  # since v0.307.0 the only record of an L3's learning delivery
    return (f"{base}.{field}" if field else base) + _delivery_only_hint(d)


def _delivery_only_hint(d: dict) -> str:
    """For a diamond that still carries `learning_delivery` and no exposure record (v0.307.0)."""
    ld = d.get("learning_delivery")
    if not (isinstance(ld, dict) and ld) or _as_list(d.get("exposures")):
        return ""
    return (" (it carries `learning_delivery`, which is not read since v0.307.0: run "
            "scripts/migrate_phase.py, which moves it into an exposure record)")


def _gate_counts(gate: str, value) -> bool:
    """A gate value counts as passed: a pass, or `n/a` for any gate but Security and Privacy (the
    same rule `State.gate_missing` applies to a diamond's gates)."""
    v = str(value or "").lower()
    return v in PASSED or (v in NOT_APPLICABLE and gate not in SAFETY_RECORD)
