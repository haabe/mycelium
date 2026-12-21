# Theories integrated

**Audience**: practitioner peers (PMs, senior engineers, designers, researchers) who want to know which frameworks Mycelium uses and how each one is wired in.
**Time to read**: 15 min for full read; 2 min if you only want the table.
**Last updated**: 2026-11-12.

The differentiator vs other framework lists: every theory listed here is **mechanism-mapped** — the column "Implemented as" answers "which Mycelium artifact actually applies this?" Citations without mechanism-mapping are theatre. The list is not complete: skills also cite authors this page has no row for, among them Ulwick, Adzic, Duke, Klein, Brignull, Goodhart, LinearB and Sibony, and Nielsen's usability heuristics are graded below without a tier row.

## Tier 1 — Load-bearing theories

These shape Mycelium's structure. Removing one collapses a load-bearing wall.

### Sinek — Golden Circle (Why / How / What)

The L0 Purpose canvas (`canvas/purpose.yml`) follows the Why → How → What ordering Sinek argues for, and `/interview` **Q1 leads with the change** ("What are you trying to change, and for whom?") — Sinek's Why, the difference you want true in the world — populating purpose from the change/why answer, **not** the build and **not** a bare problem/job. (Corrected v0.55.1: previously Q1 asked "what are you trying to build, and for whom" and purpose was back-labeled from the What. A first draft reframed to "what problem are you solving" — but that is Torres/Christensen's *job*, not Sinek's *belief*, so it would have back-labeled one layer down; the shipped wording asks for the **change in the world**, with a light follow-up — "what becomes true if it works?" — to reach the belief, and another to capture the build for the brief. Open stem: solution-first/curiosity-first users proceed without a forced problem-frame.) Honest scope: one lock reads the why. The **L1 entry lock** (`diamond-rules.md`, Entry locks) opens an L1 only when `purpose.yml` states a `why` of three or more words and a `who`; that checks a why is written down, not that it is a belief in Sinek's sense. Gate 1 (Evidence) guards an L0's decisions as it does every scale's; there is no `why`-specific gate. The schema lets `why` be absent at entry, but not once `purpose_properties` exists. Otherwise "start with Why" is modeled in canvas structure + interview elicitation-order, which is the faithful representation for a communication principle rather than a gate. (Said until now as "the L0→L1 transition uses the generic Evidence gate, not a why-specific check", which predates the entry lock and the move from phases to decisions.) Implemented as: `canvas/purpose.yml`, `/interview` Q1 + Phase-1 depth, the L1 entry lock (`scripts/scale_locks.py`), gate 1 (Evidence) on L0's decisions.

### Christensen — Jobs to be Done

JTBD across Christensen's functional, emotional and social dimensions. ("Tripartite" is Mycelium's word, not his. The book's *"Let's not separate those three things"* is spoken by a P&G manager the authors quote, not by Christensen; see `errata.md` §B.) Each canvas entry can carry per-dimension evidence after the v0.17.0 schema fix (`validation_status_per_dimension`). Implemented as: `canvas/jobs-to-be-done.yml`, `/jtbd-map` skill, **gate 3 (JTBD) on `set_target` and `commit_to_build`, L1-L3** (said until now as the phase moves Discover→Define and Define→Develop, and before that as the L2→L3 scale transition).

### Torres — Continuous Discovery / Opportunity Solution Tree

The OST is the bridge from L2 Opportunity to L3 Solution: opportunities are decomposed into solutions, solutions are compared via **assumption tests** (Torres's method — she explicitly cautions *against* scoring frameworks like ICE for solution selection), the winner spawns L3, loser leaves are archived with evidence. ICE [Ellis's method, in Gilad's version] is a secondary prioritization aid, not the Torres selection mechanism. It is scored after the Four Risks are assessed; that ordering is Mycelium's own, and since v0.319.0 the score is no longer described as "derived from the Four Risks" (neither author derives it so). **(As of v0.54.0 the mechanism matches this claim: the OST→GIST gate — `leaf-lifecycle.md` Phase 5 — is the riskiest-assumption test verdict; the prior `ICE ≥ 100` selection threshold was removed. As of v0.319.0 no threshold on the ICE total remains at all: the "sequencing reference" of 100 is retired, a leaf that ranks low is parked, and ICE still feeds calibration + sequencing as a relative ranking.)** Torres's interviewing structure also informs `/user-interview`. Implemented as: `canvas/opportunities.yml`, `/ost-builder`, `/user-interview`, leaf-lifecycle.md.

### Cagan — Inspired / Empowered (four risks)

Value, Usability, Feasibility, Viability. Every leaf must show evidence on each; **gate 2 is required before `commit_to_build` and `release` across L1-L4** (said until v0.309.5 as the phase moves Define→Develop and Develop→Deliver, and before that as "before advancing out of L3", which understated its range). The gate's evidence source is the **solution leaf's `four_risks` block** in `canvas/opportunities.yml` — per-leaf, not per-opportunity. Mycelium's "canvas IS the spec" is an *analogical extension* of Cagan's "prototype IS the spec" (his claim is about high-fidelity discovery prototypes, not a YAML canvas — plausible, but Mycelium's framing, not a verbatim Cagan mechanism). Implemented as: gate 2 (Four Risks), `/assumption-test`, leaf-lifecycle.md phase 2.

### Wardley — Mapping

Strategic landscape with evolution stages (Genesis → Custom → Product → Commodity). Mycelium's L1 strategic_frame articulates "where Mycelium plays" using Wardley's vocabulary. Implemented as: `canvas/landscape.yml`, `/wardley-map`, the **L1 Engineering-trio prompt** in `theory-gates.md` (the trio table's L1 Strategy row adds "Technology landscape, Wardley evolution stages"), and **gate 14 (Landscape)**. There is no hard Wardley gate: gate 14 is a NUDGE, never a block, on `commit_to_build` (L1-L3) and `release` (L1), and asks whether `canvas/landscape.yml` names a component or competitor in the space the diamond bets on. Beyond that the skill and canvas carry the discipline. (Corrected v0.71.0: this line also claimed "a NUDGE at Develop→Deliver". No such nudge exists anywhere in the plugin tree; the claim is withdrawn rather than implemented, because nothing establishes that a Wardley check belongs at that transition.)

### Cynefin (Snowden) — Domain classification

Clear / Complicated / Complex / Chaotic / Confused. Determines which methods apply (best-practice vs good-practice vs probe-sense-respond). Cynefin drives **method-appropriateness**, not diamond count: **Gate 4 (Cynefin)** requires a populated classification, fails a Complex problem treated as Clear or any attempt to plan/predict outcomes in a complex domain, and requires probe-sense-respond **experiment / assumption-test evidence** for a Complex classification before the move that records `start_experiment` and `commit_to_build` (a Complex problem may not pass on classification alone). Design routing follows at `leaf-lifecycle.md` Phase 6 (Clear/Complicated → standard patterns; Complex → experiment, not full solution; Chaotic → stabilize first). (Corrected v0.55.2: previously claimed "complex domains get more diamond depth, clear domains skip scales" — Mycelium does NOT add or skip diamond scales by domain, and skipping evidence gates on a "Clear" classification would be dangerous under mis-classification; rigor scales by *method + the Complex experiment requirement*, not by scale count.) Implemented as: `/cynefin-classify`, gate 4 (Cynefin) at `start_experiment`, routing at `leaf-lifecycle.md` Phase 6.

### Forsgren / Humble / Kim — DORA

Four core delivery metrics (deployment frequency, lead time, change failure rate, FDRT — formerly MTTR). **Reliability** is a *2021* operational-performance dimension (dora.dev classifies it as operational, not software-delivery), assessed via SRE/SLOs in `/dora-check` Part 3 — not a fifth delivery metric. (The 2024 report's additional delivery metric was *deployment rework rate*, which Mycelium does not separately track.) Gated at L3 and L4. Adapted for non-software product types (content, AI tool, service) into APEX-shaped variants — **rationale**: DORA's deployment-centric metrics don't map onto content/AI/service delivery, so product-type-appropriate cadence/quality/recovery proxies stand in. Implemented as: `canvas/dora-metrics.yml` (the 4 core), `/dora-check`, **gate 10 (DORA / Delivery Metrics) on `close`, L3-L4**. (Said until now as "at Deliver→Complete, L3-L5": the gate is keyed to the `close` decision, and an L5 does not carry it, per the gate's own Applies-to line.) (Corrected v0.71.0: this read "gate 10 (Delivery Health) at L4→complete". The gate's name is *DORA / Delivery Metrics*; "Delivery Health" is a section heading in `jit-tooling/definition-of-done.md`, not a gate. And it applies across L3-L5, not L4 alone.) <!-- validator:historical-citation -->

### Hoskins — Scenarios as connective tissue

**Motivation + Persona + Simulation** (Hoskins's three elements). Born at L2 from interview stories, designed against at L3, tested at L4, validated at L5. Primary source: Hoskins, *The Product-Minded Engineer* (O'Reilly), ch. 1 — the scenario as the core primitive of product thinking. (**Corrected 2026-07-01:** an earlier in-repo model claimed FOUR elements — Persona/Means/Motive/Simulation — but **"Means" is not a Hoskins element** (a distortion); and the cited "SAP talk 'Attention to Users Is All You Need'" was **fabricated**. Both removed; "how they interact with tools" lives inside the Simulation.) Implemented as: `canvas/scenarios.yml`, scenario extraction in `/user-interview`, scenario wiring through leaf-lifecycle phases 1, 5, 8, 10.

## Currency and evidence class — graded where verified (2026-09-20)

Two properties this list did not carry until now, added because a citation frozen at book-date reads
as faithful and an ungraded theory borrows more authority than it has. **Graded only where the source
or the current authoritative version was actually checked. The rest are ungraded, and say so —
`/mycelium:theory-fidelity` axes 4 and 5 grade them on its next run.**

| Theory | Cited version | Current version | Currency | Class | Checked how |
|---|---|---|---|---|---|
| DORA (Forsgren, Humble, Kim) | *Accelerate* 2018 + 2024 report | **five** metrics, **35** capabilities, tier vocabulary dropped from the current metrics guide | `behind` · **LIVING** | research | book read in full; dora.dev fetched 2026-09-20 |
| Loved (Lauchengco) | book, 2022 | unchanged | `book-date` · STABLE | **judgement** — no study, dataset or citation in 295pp | book read in full |
| Continuous Discovery (Torres) | book, 2021 | book unchanged; "AI evals as a discovery habit" added 2026-09 | `behind` on one addition · **LIVING** | synthesis — cites named researchers, flags its own thin spots | book read in full |
| Four risks (Cagan) | *INSPIRED* | **unchanged and current**; *TRANSFORMED* (2024) adds the product operating model, not carried here | `current` · SEMI-LIVING | judgement | svpg.com checked |
| Team Topologies (Skelton, Pais) | **2nd ed, 2025** | 2nd ed | `current` · SEMI-LIVING | **judgement** — the outcome claims rest on the appendix's nine case studies, each written by an insider at the company described, with no control and no failure case. The two with a named measure are Capra (engagement 8.2 → 8.4 on Officevibe) and Trade Me (time to "Hello World" three weeks → one day). Mycelium uses the model as vocabulary for boundaries and load, never to cite business results | 2nd-ed deltas checked; appendix read in full |
| Cynefin (Snowden) | Clear / Confused | Clear; liminality, 2019; Aporetic-Confused, 2020 | `current` on naming and on liminality (`/cynefin-classify` has a Liminal Zones section) | judgement | cynefin.io checked |
| Usability heuristics (Nielsen) | 1994, definitions refined 2020 | same | `current` · **STABLE** | research (1994 heuristic evaluation studies) | nngroup.com checked |
| OWASP Top 10 | 2025 | 2025 | `current` · **LIVING** | synthesis | owasp.org checked |
| *(all other rows)* | — | — | **ungraded** | **ungraded** | not yet checked |

**How to read the Class column.** `research` = empirical study with a stated method · `synthesis` =
practitioner work citing research · `judgement` = practitioner authority and case narrative.
**It is not a quality ranking.** The `judgement` entries here include some of the most load-bearing
theories in the framework. The column exists so a reader knows which kind of claim they are holding —
and so that a framework which grades its users' evidence does not cite its own ungraded.

**One caveat carried from the source, because it bears on every adopter.** *Accelerate*'s sample
excluded teams unfamiliar with configuration management, IaC and CI — in its own words, *"we miss a
cohort that are likely performing even worse than our low performers."* That cohort overlaps with the
solo and small-team builders this framework serves, and the book makes no claim about team size.

## Tier 2 — Integrated theories

Each one shapes a specific surface; removable in isolation, but the surface goes with it.

| Theory | Author(s) | Implemented as |
|---|---|---|
| User Needs Mapping | Allen | `canvas/user-needs.yml`, `/user-needs-map` (needs independent of solutions, feeds OST) |
| GIST Planning | Gilad | `canvas/gist.yml`, `/gist-plan` (L3 prioritization) |
| ICE Scoring | Gilad's version (Impact x Confidence x Ease, each 0-10, Confidence from his Confidence Meter) of the method Ellis invented. Ellis averages; Mycelium used his arithmetic v0.229.0 to v0.318.x (`errata.md` A1, A7) | `/ice-score` (confidence summed from evidence; a hint for comparing ideas, no threshold; calibration via `cycle-history.yml`); `scripts/check_ice_aggregate.py` (a stored total is the product of its factors) |
| North Star Framework | Ellis | `canvas/north-star.yml` (key metric + input metrics) |
| Team Topologies | Skelton, Pais (**2nd ed., Sept 2025**) | `/team-shape` skill (cognitive load, interaction modes), `schemas/canvas/team-shape.schema.json` (v0.158.0 — pins the FOUR fundamental types and requires the `type` key on every team, with `null` permitted for a team not yet typed; re-verified against primary sources 2026-09-01, edition and date confirmed 2026-09-10) — **advisory only**: **gate 15 (Capacity)**, a NUDGE on `release` at L1 and L3-L4 and never a block, reads `team-shape.yml` for who absorbs what a diamond produces; nothing blocks on the assessment (said until now as "nothing yet ACTS on the assessment", which predates gate 15). Cognitive load is cited as a constraint, not a measured quantity: the book says there is *"no formula for cognitive load"* and supplies a one-question probe it calls *"not an accurate measure"* and four domain-allocation heuristics, which `/team-shape` step 2 carries. Its step from individual to team load (*"simply adding up all the team members' cognitive capacities"*) is one uncited sentence |
| Peak-End Rule | Kahneman, Fredrickson, Schreiber, Redelmeier (1993) | `hooks/stop-check.sh` (v0.165.0 — the Stop hook is the LAST thing a session says, so its output leads with the actionable finding and the standing question goes last; a session remembered by its worst moment and its end) |
| Chunking / Working Memory | Miller (1956), via Cowan on the LIMIT | `hooks/stop-check.sh` (v0.165.0 — session-close findings grouped by kind with counts rather than concatenated; **the mechanism, never the number 7** — Miller's own headline figure is revised downward by Cowan) |
| Good Services | Downe | `canvas/services.yml`, `/service-check` (15 service principles) |
| OWASP Top 10:2025 / STRIDE | OWASP, Shostack | `canvas/threat-model.yml`, `/threat-model`, `/security-review` (gate 6) |
| Privacy by Design | Cavoukian | `canvas/privacy-assessment.yml`, `/privacy-check` (gate 7) |
| Loved | Lauchengco | `canvas/go-to-market.yml`, `/launch-tier` (L5). The book names four fundamentals of product marketing: Ambassador (connect customer and market insights), Strategist (direct the go-to-market), Storyteller (shape how the world thinks about the product) and Evangelist (enable others to tell the story). The L5 Evidence row in `theory-gates.md` asks for three of them without her names: a market signal from outside the team and the PMF read are the Ambassador's work, the release categorised against a scale is the Strategist's, and the stated positioning is the Storyteller's. The Evangelist is not asked for. `/launch-tier` asks afterwards whether people have recommended the product and how they described it (one of Ellis's follow-up questions); nothing asks beforehand who besides the builder will pass the product on, or what they need to do it |
| BVSSH | Smart | `canvas/bvssh-health.yml`, `/bvssh-check` (gate 8 Outcomes) |
| Build to Learn vs Build to Earn | Patton, Cagan | Discovery diamonds (L0–L3) = build-to-learn; delivery diamonds (L4–L5) = build-to-earn. **Enforced by the `/define-done` build-mode gate (v0.55.0, agent-adjudicated at diamond birth) + a `/canvas-health` step-8b-2 earn-verb lint backstop that fires unconditionally: a build-to-learn diamond's DoD `outcome` may not be earn-shaped (the ship IS the done-bar, or scope is all-users/production) — the "earn the right to start" refusal from `philosophy.md`. The discriminator is the done-bar, not the word "ship" (fake-door / opt-in prototypes are ship-to-learn and pass).** G-M2 separately guards experiment audience-scope. **Within any diamond the mode is read off its decisions** (DL-1368, v0.306.0): discovery until it records `commit_to_build`, delivery after. **Learn and earn are not the modes.** They follow the scale: an L3 that has committed to build is in delivery and still builds to learn (`diamond-rules.md`: "An L3 delivers to LEARN; an L4 delivers to EARN"). The DoD gate above keys to the diamond's scale; the mode keys to where the diamond is in its loop. (Corrected 2026-07-01: previously said "enforced via G-M2 + define-done/DoD", but G-M2 is an off-target NUDGE and define-done had no mode-awareness — it was prose-only.) |
| Dual-track discovery and delivery | Patton, Cagan | The two modes, discovery and delivery, run in parallel across a project: one diamond can be in discovery while another delivers. A diamond's mode is read off its recorded decisions (`scripts/scale_locks.py`), never declared, and `/diamond-render` draws each diamond's decisions grouped by mode. The switch at `commit_to_build` is Mycelium's rule (DL-1368 S1), not Patton's or Cagan's |
| Cognitive Forcing Functions | Buçinca, Malaya, Gajos | `/diamond-assess` step 0 + `/diamond-progress` — human articulates unprimed judgment before the agent shows gate verdicts |
| Theory of Constraints | Goldratt | `value-stream.yml`, bottleneck identification at L4 |
| Three Ways / Five Ideals | Kim | Three Ways map the four feedback-loop speeds (`engine/feedback-loops.md`); Five Ideals = L4 prose checklist in `domains/delivery/CLAUDE.md` (principle-text, not a gate) |
| The Fifth Discipline | Senge | System archetypes (Fixes That Fail / Shifting the Burden / Limits to Growth / Eroding Goals) in `harness/anti-patterns.md` (#12–15), checked at L1/L2 in `/diamond-assess` step 5; `cluster-instances.md` is the recurrence-to-structure ledger |
| Double-loop learning | Argyris | The named ground for the fractal double-loop architecture (philosophy.md) and the corrections→cluster→mechanism graduation cycle; sourced in guardrail G-P7 (`guardrails-core.md`) |
| Domain-Driven Design | Evans | `canvas/bounded-contexts.yml` (L3→L4 boundary) |
| Lean UX | Gothelf, Seiden | Hypothesis-driven design feeds `/assumption-test` |
| Toyota Kata | Rother | The loop every scale below purpose runs starts from his improvement kata: a target condition, then experiments toward it (`set_target`, `start_experiment`; DL-1366). Committing to build, releasing and closing are Mycelium's additions, as is recording each experiment by appending and never editing (DL-1373). Also the coaching-question shape in `/diamond-assess` |
| Architecture Decision Records | Nygard | `decision-log.md` shape (with contrastive `why_not_alternatives`, Liao et al. extension) |

## Tier 3 — Background theories (citation-only)

These show up as citations and inform the framework's ethics or peripheral mechanisms; they do not shape primary structure. Listed as `... and more` below — the table format is reserved for tier 1 + tier 2 (the load-bearing surface).

- **Behavioral Science** (Shotton, Kahneman) — bias mitigation in `/bias-check`, ethical design constraints
- **Amabile** (creativity research) — *Brilliant but Cruel* (1983) grounds the Negativity-as-Competence bias item in `/bias-check` (harsh critique reads as competence, so adversarial-review findings get weighed on cited evidence, not severity); componential theory backs the separable-process bet named in [philosophy.md](philosophy.md)
- **CALMS** (Willis, Humble) — DevOps culture vocabulary in `/bvssh-check` + `domains/delivery/CLAUDE.md` (corrected 2026-07-01: previously said "retrospectives", where it does not appear)
- **Hooked / Indistractable** (Eyal) — ethical engagement design (anti-dark-pattern check)
- **Clean Architecture / SOLID** (Martin) — engineering-principles.md NUDGE tier
- **SRE** (Beyer, Jones, Petoff, Murphy) — error budgets, toil, SLIs/SLOs vocabulary
- **TPS / Lean** (Ohno, Toyoda) — 7 Wastes (TIMWOOD) checklist in `domains/delivery/CLAUDE.md` + `/retrospective` (corrected 2026-07-01: previously said `value-stream.yml`, which carries Goldratt's Theory of Constraints)
- **Norman** (visible affordances) — UX surface for footgun-to-affordance graduations (the `/start` welcome message; corrected 2026-07-01: the "wayfinding strict marker" example carried no Norman attribution in-repo and was removed)
- **Serial position effect** (Ebbinghaus 1885; Murdock 1962) — first and last items in a list are what survive recall; `hooks/stop-check.sh` puts the actionable finding first and the standing question last (added 2026-09-10: the hook's comment cited it and the doc did not)
- **Liao et al. (2020)** — contrastive explanations land harder than purely positive ones; informs `decision-log.md` `why_not_alternatives` field
- **Lanham et al. (2023)** — citations must be faithful, not after-the-fact rationalization; informs the `(per: <source>)` discipline
- **Mitchell et al. (2019)** — Model Cards format adapted to AI System Card (`docs/ai-system-card.md`)
- **Doshi-Velez & Kim (2017)** — explainability tier classification informs `/xai-check`
- **Selbst & Barocas (2018)** — recourse-as-substance (an explanation must enable the user to *act*) in `/xai-check` Stage 5 (corrected 2026-07-01: previously cited as "disparate impact / fairness in /regulatory-review", conflating the 2016 "Big Data's Disparate Impact" paper with the 2018 recourse paper the mechanism actually implements — the engine cite at `theory-gates.md` was already correct)
- **Bansal et al.** — human-AI complementarity informs adaptive-vs-always-on explanation in `/xai-check` Stage 2 (corrected 2026-07-01: previously credited to cognitive forcing, which is Buçinca/Malaya/Gajos)
- **Reflexion (Shinn et al., 2023)** — self-correcting loop reference for `/reflexion` (the framework's `reflexion/SKILL.md` already cites Shinn; Ryan Lopopolo is separately and correctly cited elsewhere for the *harness-context reframe*, not for Reflexion)
- **EU AI Act Art. 13 / 50** — transparency + disclosure requirements; tested by `/regulatory-review` and `/xai-check`

*(Removed 2026-07-01: "Halland CORE — informs the docs structure" — a decorative citation appearing nowhere but its own line; nothing in `docs/` operationalized it. If CORE is wanted as a real docs-structure convention, that is a separate build, not a citation.)*

## See also

- [philosophy.md](philosophy.md) — the why-opinionated rationale that picks these specific theories
- [glossary.md](glossary.md) — short definitions for theory vocabulary
- `plugins/mycelium/engine/theory-gates.md` — canonical theory gate definitions per scale
