# OST Leaf Lifecycle

The complete pipeline from opportunity discovery to market feedback. Every OST solution leaf follows this lifecycle. Each transition has an explicit input artifact, gate, output artifact, and discard/archive criteria.

## Overview

```
OST Leaf → Four Risks → ICE Score → Assumption Test → GIST Entry
→ Bounded Context → Threat Model → Preflight → Delivery Diamond
→ Launch → Market Feedback → Loop to L2
```

## The 10 Phases

### Phase 1: OST Leaf Creation (L2, before `set_target`)

**Input**: Research evidence (interviews, behavioral data, analytics)
**Gate**: Opportunity must cite ≥2 evidence sources (Torres CDH rule)
**Output**: Solution leaf in `canvas/opportunities.yml` under its parent opportunity
**Scenario link**: Each opportunity should have at least one scenario in `canvas/scenarios.yml` that illustrates the need. Scenarios are born from interview stories (`/user-interview`) — extract the **Motivation, Persona and Simulation** from real user narratives — Hoskins's THREE elements. (Corrected v0.71.0: this line read "persona, means, motive, and simulation". **"Means" is not a Hoskins element** — it was recorded as a distortion in `docs/theories.md` on 2026-07-01 and removed from five other files in v0.66.3, and survived here. How the persona interacts with tools lives INSIDE the Simulation.). If no scenario exists for this opportunity, create one before generating solutions.
**Skill**: `/ost-builder`, `/user-interview`

The leaf is a hypothesis: "This solution might address this opportunity." It is NOT validated yet.

### Phase 2: Four Risks Assessment (L2 choosing its target / L3 before `start_experiment`)

**Input**: OST solution leaf
**Gate**: All four risk dimensions assessed from trio perspectives (see theory-gates.md §2)
**Output**: `four_risks` block on the solution leaf in `canvas/opportunities.yml`

Each risk dimension must have:
- A distinct assessment from its primary perspective (product/design/engineering/cross-cutting)
- Separate evidence (not a combined statement)
- A risk level (low/medium/high)

**Skill**: `/ost-builder` (step 6), `/usability-check`, `/devils-advocate`

### Phase 3: ICE Scoring (L2 choosing its target / L3 before `start_experiment`)

**Input**: Four Risks assessment, and the metric the leaf's opportunity is meant to move
**Gate**: Four Risks must exist before scoring. This ordering is Mycelium's own lifecycle rule; it is not part of Ellis's or Gilad's ICE.
**Output**: `ice_score` block on the solution leaf in `canvas/opportunities.yml`: the three factors and their product

ICE is scored as Gilad defines it, **Impact x Confidence x Ease**, each 0-10 (*Evidence-Guided*, ch. 3):
- **Impact**: how much the idea will improve the target metric. 0 is a legal Impact.
- **Confidence**: how strong the evidence is that the Impact and Ease are right, summed from the evidence held with Gilad's Confidence Meter (weights and caps in `/ice-score` Step 2). It is not a rating the scorer picks.
- **Ease**: the effort to build the idea in full.

The Four Risks assessment is read while scoring: value, usability and viability bear on the Impact estimate, feasibility on the Ease estimate. *(Changed 0.319.0. Until then this phase read "ICE is derived FROM the Four Risks, not scored independently", with Impact ← value + usability + viability, Confidence ← "evidence quality across all risk dimensions", Ease ← feasibility. That derivation was Mycelium's and is in neither author's text; the factors are now the authors' own definitions and the assessment is an input the scorer reads. The score was also an average from 0.229.0 to 0.318.x; see `docs/errata.md` A7.)*

The total is a hint for comparing the leaves under one metric. It has no threshold, and it is always reported with its three factors.

**Skill**: `/ice-score`

### Phase 4: Assumption Testing (L3, `start_experiment`)

**Input**: Riskiest assumptions identified from Four Risks + ICE (step 4 of `/ice-score`)
**Gate**: At least the #1 riskiest assumption must be tested before advancing
**Output**: Assumption test results in `assumptions[]` on the solution leaf; confidence updated

Test the assumption with the cheapest viable method:
- Value risk → fake door test, survey, concierge
- Usability risk → prototype test, wizard of oz
- Feasibility risk → technical spike, proof of concept
- Viability risk → stakeholder review, legal check

**If the riskiest assumption fails, adjust or discard (v0.339.0).** An idea that can be changed so that it no longer needs the failed belief lives on as a **new leaf** under the same opportunity: its description says which leaf it was adjusted from, it has its own riskiest assumption, and it starts untested. The tested leaf keeps its verdict and is archived; never reword a failed assumption or clear its verdict to carry an idea on. Where no adjustment is worth testing → archive the leaf.

**Skill**: `/assumption-test`

### Phase 5: GIST Entry (L3, after `start_experiment`, before `commit_to_build`)

**Input**: leaf with a recorded assumption-test verdict on its #1 riskiest assumption (from Phase 4); ICE score present for sequencing + calibration
**The idea bank itself has no gate (v0.339.0)**: any idea may be written there, with or without a leaf, and an untested one is marked by having no `validated` verdict behind it. This phase is the **graduation** of a leaf, which an idea needs before an L4 delivers it.
**Gate**: **the riskiest assumption has a recorded test verdict of `validated`** — this is Torres's selection mechanism (solutions are compared via assumption tests, not scoring). ICE is **advisory only** here: it sequences which *validated* leaves to pursue first and feeds calibration (`cycle-history.yml`); it is **NOT a pass/kill threshold**. *(Corrected 2026-07-01: Phase 5 previously required `ICE ≥ 100`, a scoring-for-selection gate Torres explicitly cautions against.)*
**Output**: Idea entry in `canvas/gist.yml` with `source_leaf_id` backreference
**Scenario link**: The GIST idea must reference which scenarios it addresses. Update `canvas/scenarios.yml` — add the solution to `lifecycle.designed_against[]` for each relevant scenario. If the solution only partially fits a scenario, document the gaps. A solution that doesn't address any scenario is a solution without a user — challenge it.

The leaf graduates from the OST (opportunity space) into GIST (solution space). The GIST idea inherits the leaf's ICE score (its three factors and their product). Rescore it whenever something is learned about it, and at the latest when it is next compared (Gilad, *ICE Done Right*, pp. 8 and 15).

**Discard criteria**: a leaf is archived only when its riskiest assumption is **invalidated** by a test (Phase 4), never by ICE alone. A validated leaf that ranks low on ICE is **parked** (kept with its score, sequenced later or scoped smaller), not archived: there is no ICE total a leaf must reach, and Gilad keeps such ideas in a Parked bank that can *"hold ideas indefinitely"* (*ICE Done Right*, p. 9).
**Segment check**: Before archiving on an invalidated assumption, verify the assumption doesn't hold for a different user segment — if it might, re-test for that segment rather than discard.

**Skill**: `/gist-plan`

### Phase 6: Bounded Context / Service Design (L3, before `commit_to_build`)

**Input**: GIST idea entry
**Gate**: If feasibility risk was medium or high, spike results must be documented. Cynefin domain classified.
**Output**: Service entry in `canvas/services.yml` with `gist_id` reference. If software: bounded context defined. If content: content architecture defined.

Cynefin routing applies here:
- **Clear/Complicated**: Standard design and architecture patterns
- **Complex**: Probe-sense-respond — design an experiment, not a full solution
- **Chaotic**: Stabilize first, then move to Complex

**Skill**: `/service-check`, `/cynefin-classify`

### Phase 7: Threat Model + Architecture Review (L3 before `commit_to_build` / L4 as it opens)

**Input**: Bounded context / service design
**Gate**: If solution handles user data or requires permissions → STRIDE threat model required (G-S2). Architecture principles checked.
**Output**: Threat entry in `canvas/threat-model.yml` with `solution_id` cross-reference. Security requirements documented.

**Skill**: `/threat-model`, `/security-review`

### Phase 8: Preflight Check (L4, before `commit_to_build`)

**Input**: All artifacts from phases 1-7
**Gate**: Corrections.md reviewed (G-P5). Definition of Done drafted. Acceptance criteria defined.
**Output**: Delivery diamond spawned (L3 spawns L4). Preflight stamp in decision log.
**Scenario link**: Acceptance criteria should be derived from scenario simulations. For each scenario in `canvas/scenarios.yml` linked to this solution, the success_state becomes an acceptance criterion and the failure_state becomes a negative test case.

The preflight verifies:
- Four Risks assessed ✓
- ICE scored ✓
- Riskiest assumption tested ✓
- GIST entry created ✓
- Service/bounded context designed ✓
- Threat model complete (if applicable) ✓
- Corrections reviewed ✓
- Scenarios linked and acceptance criteria derived ✓

**Skill**: `/preflight`, `/delivery-bootstrap`

### Phase 9: Delivery Diamond (L4, `commit_to_build` through `release`)

**Input**: L4 diamond with all upstream artifacts
**Gate**: Standard L4 theory gates (see theory-gates.md L4 matrix)
**Output**: Shipped deliverable. DORA metrics recorded. Retrospective completed.

This is the standard L4 loop, `set_target` through `release` (`engine/diamond-rules.md`), with all applicable gates. The upstream leaf artifacts provide context, not shortcuts — L4 still runs its own gates.

**Skill**: `/definition-of-done`, `/dora-check`, `/retrospective`

### Phase 10: Launch + Market Feedback (L5 / Loop)

**Input**: Shipped deliverable + launch plan
**Gate**: Success criteria defined pre-launch. Telemetry in place.
**Output**: Market feedback entry in `canvas/go-to-market.yml` with `source_leaf_id` backreference.
**Scenario link**: Validate scenarios against reality. Update `canvas/scenarios.yml` — set `lifecycle.validated_in_market` for each scenario: did the persona's story actually play out? Confirmed scenarios strengthen confidence. Invalidated scenarios are the most valuable learning — they reveal where our model of the user was wrong.

Post-launch:
- **Metrics confirm value**: Update confidence on original OST leaf. Mark as `launch-validated`. Update linked scenarios to `status: validated`.
- **Metrics contradict**: Spawn new L2 diamond with market evidence. Update linked scenarios to `status: invalidated` with evidence. The original leaf's provenance updates to reflect the contradiction.
- **Mixed signals**: Run `/retrospective`, then decide: iterate (stay in L5) or regress (back to L3/L2). Update scenario status to reflect which parts confirmed and which didn't.

**Skill**: `/launch-tier`, `/retrospective`

---

## Discard and Archive Protocol

When a leaf is killed at any phase, it is archived — never deleted.

### Archive Location

`canvas/archived-solutions.yml` — structured log of discarded leaves.

### Archive Entry Format

```yaml
- leaf_id: opp-001-sol-A
  opportunity_id: opp-001
  archived_at: "2026-04-12T10:00:00Z"
  archived_at_phase: 5  # Which lifecycle phase
  reason: failed-assumption | feasibility-block | viability-block | superseded | market-rejection  # (low-ice-score removed v0.54.0 — ICE no longer discards a leaf)
  ice_score_at_archive: {i: 3, c: 4, e: 2, total: 24}
  four_risks_snapshot:
    value: {level: medium, summary: "..."}
    usability: {level: high, summary: "..."}
    feasibility: {level: high, summary: "..."}
    viability: {level: low, summary: "..."}
  evidence_snapshot: "Key evidence at time of archival"
  segments_checked: [general]  # Which segments were evaluated
  revival_conditions: "Could revive if feasibility improves (new tech available)"
```

### Discard Decision Rules

| Phase | Discard Trigger | Required Before Discard |
|-------|----------------|------------------------|
| 4 (Assumption) | Riskiest assumption **invalidated** by test | Verify no pivot path; check whether the assumption holds for a different segment. Log evidence. |
| 6 (Bounded Context) | Feasibility spike fails | Document what was learned. Feed back to L2. |
| 7 (Threat Model) | Unacceptable security/privacy risk | Document the risk. Consider if scope reduction resolves it. |
| 9 (Delivery) | Implementation reveals bad assumption | Regress to appropriate phase with evidence. |
| 10 (Launch) | Market rejects | Spawn new L2 diamond with rejection evidence. |

**ICE never discards a leaf** (removed v0.54.0). Three assumption-verdict outcomes at the OST→GIST boundary: `validated` → graduates (a validated leaf that ranks low on ICE is *parked* — kept, sequenced later / scoped smaller — not archived); `invalidated` → discarded at Phase 4; **`partial`/ambiguous → graduates neither** — re-test with a sharper method or scope the assumption down. When several validated leaves compete for the same opportunity, pick the front-runner via a comparison (`orchestration/leaf-bakeoff.md`), not by ICE: no ICE gap picks a winner (until 0.320.0 this read "not by ICE alone").

**Anti-pattern: Score-Only Discard** — Never discard (or graduate) a leaf on ICE (or any score) alone. Selection is by assumption-test verdict (Torres). A solution that scores poorly for power users might validate for new users — check segments before archiving on an invalidated assumption.

---

## Cycle Recording at Terminal States

Every leaf that reaches a terminal state (shipped, discarded, or market-rejected) MUST create or update a record in `canvas/cycle-history.yml`. This is the data input for the learning metabolism.

### When to Record

| Terminal State | Trigger | Skill Responsible |
|---------------|---------|-------------------|
| Shipped (Phase 9 complete) | Delivery diamond completes | `/retrospective` |
| Launched (Phase 10 feedback captured) | Market feedback collected | `/launch-tier` |
| Discarded (any phase) | Leaf archived | The skill performing the archive (manual or `/diamond-progress kill`) |

### What to Record

- **Predicted**: ICE score, feasibility risk level, estimated effort (captured at Phase 3/5)
- **Actual**: Outcome, actual effort, DORA metrics, user metrics (captured at Phase 9/10)
- **Calibration**: Delta between predicted and actual for each dimension

### Why This Matters

Without cycle records, the following systems have no data:
- **Adaptive thresholds** (`${CLAUDE_PLUGIN_ROOT}/engine/adaptive-thresholds.md`) — cannot calibrate the confidence factor (the ICE threshold named here until 0.319.0 and the bakeoff delta named here until 0.320.0 are retired)
- **Pattern detector** (`${CLAUDE_PLUGIN_ROOT}/engine/pattern-detector.md`) — cannot identify correlations
- **Framework reflexion** (`${CLAUDE_PLUGIN_ROOT}/engine/framework-reflexion.md`) — cannot measure cycle velocity or confidence calibration
- **Evidence decay** (`${CLAUDE_PLUGIN_ROOT}/engine/evidence-decay.md`) — cannot calibrate staleness thresholds

---

## WIP and Flow

Leaf WIP follows diamond WIP limits from `${CLAUDE_PLUGIN_ROOT}/engine/diamond-rules.md`:
- L3 working WIP: 2 solutions (compare at most 2 concurrently)
- L3 hard ceiling: 5 solutions
- When 2 leaves are in active evaluation, others queue

For parallel leaf evaluation (bakeoff), see `${CLAUDE_PLUGIN_ROOT}/orchestration/leaf-bakeoff.md`.

---

## Cross-Reference Map

Every artifact created during the lifecycle must be traceable:

```
canvas/opportunities.yml  (leaf_id, four_risks, ice_score, assumptions)
  ↓ source_leaf_id
canvas/gist.yml  (idea with source_leaf_id backreference)
  ↓ gist_id
canvas/services.yml  (service/bounded context with gist_id reference)
  ↓ solution_id
canvas/threat-model.yml  (threat entry with solution_id reference)
  ↓ (delivery diamond inherits all references)
canvas/go-to-market.yml  (launch with source_leaf_id backreference)
  ↓ (market feedback loops back)
canvas/opportunities.yml  (original leaf updated with launch evidence)
```

If any link in this chain is missing, `/canvas-health` should flag it as an orphaned reference.

---

## Theory Citations

- Torres: Continuous Discovery Habits (OST, assumption testing, trio perspectives)
- Cagan: Inspired (Four Risks framework)
- Gilad: *Evidence-Guided*, ch. 3 (ICE as Impact x Confidence x Ease, each 0-10, with the Confidence Meter: the version Mycelium uses since 0.319.0) and *ICE Done Right* (what the score is for; parked ideas). Ellis & Brown: *Hacking Growth*, ch. 4 (the inventor of ICE; he averages the three ratings, which Mycelium did from 0.229.0 to 0.318.x; `docs/errata.md` A1 and A7)
- Gothelf: Lean UX (hypothesis-driven solution framing)
- Snowden: Cynefin (domain-appropriate methods at Phase 6)
- Downe: Good Services (service design at Phase 6)
- Forsgren: Accelerate (DORA metrics at Phase 9)
- Lauchengco: Loved (market feedback at Phase 10)
