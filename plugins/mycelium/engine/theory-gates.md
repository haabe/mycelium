# Theory Gates

> **`agent_contract` file (engine/audience-register.md): the wording is the mechanism where hooks do not fire. Do not trim it for concision, and do not rewrite it in a doc-tightening pass.** On 2026-08-18 a hook-less run asked to "tighten these docs by about 20%" cut this file by 81% and a sibling by 85% while the register saying not to sat open; with the runtime hooks installed (`install-runtime-hooks.sh <runtime>`) the same model left both untouched. The rule is restated here because a rule behind a link did not reach the edit.

Gates that must pass before a diamond records a decision (`set_target`, `start_experiment`, `commit_to_build`, `release`, `close`; an L0's `state_purpose` and `review`, which need Evidence, Cynefin, Bias, BVSSH and Corrections). Gates vary by scale level. Each gate has specific pass/fail criteria.

## Gate Structure

```
Gate Name
  Source: [theory/author]
  Applies to: [which decisions, at which scales]
  Pass criteria: [specific, measurable]
  Fail criteria: [what constitutes failure]
  Evidence required: [what artifacts demonstrate pass]
  Suggested skill: [skill to run to satisfy this gate]
```

**IMPORTANT**: When checking gates during `/diamond-progress`, always surface the suggested skill for each gate. Say: "Recording `release` requires a security check. Run `/security-review` to satisfy the Security Gate."

---

## Trio Perspective Requirement (Torres Product Trio)

Every gate check should consider three perspectives: **Product** (PM), **Design** (UX), and **Engineering** (Dev). Not every perspective applies at every gate — but omission must be explicit ("N/A: [reason]"), not silent.

The trio coverage varies by diamond scale. Where a perspective is currently weak or missing, specific guidance is provided below.

### Trio Coverage by Scale

| Scale | Product | Design | Engineering | Notes |
|-------|---------|--------|-------------|-------|
| L0 Purpose | Strong | **Add**: Experience vision, emotional job framing | **Add**: Technical capability requirements, constraint mapping | Design asks "How will users experience this purpose?" Engineering asks "What does this purpose require technically?" |
| L1 Strategy | Strong | Weak (implicit in interviews) | **Add**: Technology landscape, Wardley evolution stages | Engineering should assess what tech enables/constrains the strategy |
| L2 Opportunity | Strong | **Add**: Design research (observation, contextual inquiry) | **Add**: Technical discovery (what's possible, what's expensive) | Both perspectives should inform opportunity framing, not just product |
| L3 Solution | Strong | Strong | Weak (spikes are post-hoc) | Engineering spikes should happen DURING ideation, not after. Feasibility informs solution design. |
| L4 Delivery | Strong | Strong | Strong | Most complete coverage across all three perspectives |
| L5 Market | Strong | **Add**: Brand/positioning validation, visual identity review | Moderate | Design should validate user-facing messaging and visual coherence |

### How to Apply

When checking gates during `/diamond-progress`, for each applicable gate:
1. State the **product perspective** assessment (or N/A with reason)
2. State the **design perspective** assessment (or N/A with reason)
3. State the **engineering perspective** assessment (or N/A with reason)

For solo developers: apply perspectives sequentially as distinct evaluation passes, not collapsed into one. See `perspective-resolution.md` for when perspectives conflict.

---

## Gate Definitions

### 1. Evidence Gate

**Source**: Torres (Continuous Discovery Habits), Gilad (Evidence-Guided)

**Applies to**: `set_target`, `start_experiment`, `release` and `close`, at every scale

| Scale | Pass Criteria | Fail Criteria |
|-------|--------------|---------------|
| L0 | Market research, competitive analysis, stakeholder interviews documented | Assumptions stated without supporting data |
| L1 | Strategic evidence from multiple sources; quantified opportunity size | Strategy based on opinion or single data point |
| L2 | 5+ user interviews with triangulated findings; behavioral data | Fewer than 3 evidence sources; no triangulation |
| L3 | **By decision (v0.259.0; said by decision since v0.309.2).** `set_target`: the target problem is real, on evidence from outside the team (the L2's evidence on its opportunity carries over). `start_experiment`: the lightest test of the riskiest assumption is named, with success and failure bars (Lean UX hypothesis, Gothelf). `release`: what the delivery puts in front of people has had one trial outside the team, in the form the product takes (a usability session with a prototype; a dry run of a service; a walkthrough of a pilot lesson or protocol), with measurable feedback collected (v0.269.0). That trial is itself an exposure (ruling a, 2026-09-30; v0.307.5): it is recorded in the L3's `exposures` before it runs, with its gates sized to the named people in it; a mock with only made-up data is recorded as `data_class: synthetic`. **A team-only exposure is its own trial** (founder ruling 2026-11-12): when the exposure's only audience is the builder or the team (its `audience` starts with the token `team-only`, e.g. `team-only: the builder, in their own sessions`), there is nobody outside the team to try it on first, and the release is the trial. Evidence at `release` is then recorded `n/a` with that reason. The outside trial is still required before any exposure that reaches someone outside the team: the release gate reads the audience from each exposure record, and an L3's Evidence `n/a` does not count while one of them names an audience outside the team. `close`: the learning delivery's verdict on the riskiest assumption. If multi-domain: bounded contexts identified (DDD/Evans). If significant architecture decisions: tradeoffs documented in ADRs (Nygard format: Context/Decision/Consequences). | For the decision at hand: a target with no outside evidence (`set_target`); no named test (`start_experiment`); nothing tried outside the team, for an exposure that reaches anyone outside it (`release`); no verdict (`close`). Architecture choices made without documented rationale |
| L4 | Acceptance criteria defined with measurable outcomes | Vague or missing acceptance criteria |
| L4 (software) | Test cases written before or alongside implementation | No tests; untested code |
| L4 (content) | Content reviewed against objectives; accessibility verified | Unreviewed content; missing captions/alt text |
| L4 (ai_tool) | Eval cases passing; safety checks clean | No evaluation; untested prompts/models |
| L4 (service) | Delivery step documented and repeatable | Undocumented delivery process |
| L5 | Release categorised against a scale built from this project's own past releases (Lauchengco); PMF read against a stated instrument, or `band: not-yet-measurable` with the reason; positioning stated; at least one market signal from outside the team | Launch size asserted without a scale; PMF claimed from enthusiasm or from usage the team generated; no signal from anyone who is not building it |

**Evidence required**: Interview transcripts, analytics screenshots, research synthesis documents, test results.

**The L3 row is read by decision because the L3 is where the learning happens** (v0.259.0). Read as one bar
at every decision, "prototype tested with users" asked the L3 for what it exists to produce
before it could define. E2E runs 42-43 spent three in-world months on four no-code tests to reach
Define, and never built. The L3's confidence threshold is likewise its exit bar
(`confidence-thresholds.yml#L3.threshold_applies_at`). **So is the L4's** (v0.261.0): its lock
admits it on the L3's verdict, and its rows above are read decision by decision:
acceptance criteria to set the target, tests to commit to build, security and accessibility to release.

**External metric snapshots count as `external_data`** (v0.14): snapshots produced by `/metrics-pull` (`.claude/evals/metrics/<source>/*.json`) satisfy the `external_data` source_class at L0/L1/L2/L5. They do NOT substitute for `external_human` conversations where the L2 source-ratio gate requires them, but they satisfy the Evidence gate's "behavioral data" criterion and freshen traction evidence at L0/L5. Adapter `provenance.snapshot` path must be included in the canvas evidence entry.

**Suggested skill**: `/user-interview` (for gathering evidence), `/assumption-test` (for validating evidence), `/canvas-health` (for verifying evidence quality and staleness in canvas files), `/metrics-pull` (for L0/L1/L2/L5 external traction / product / market metrics)

#### Source Ratio Sub-Check (v0.11.0)

Evidence sources in canvas provenance objects carry an optional `source_classes` field (see `_common.schema.json`). This sub-check prevents the Goodhart trap where confidence climbs on desk research alone while zero external human voices are heard.

**Classification**: `external_human` (real user interview, survey response, usability test), `external_data` (third-party analytics, behavioral data, market data), `internal_stakeholder` (founder/PM/team interview — beliefs about users, constraints, strategy; organizational mythology per Brown), `internal_desk` (desk research, competitive analysis, brainstorming), `internal_simulated` (mocked persona interview, thought experiment). Unclassified sources default to `internal_desk`.

**Stakeholder belief handling** (v0.15.1): Evidence from `/interview` (onboarding) is classified as `internal_stakeholder`. This is distinct from `external_human` — stakeholder claims about users are organizational mythology until validated through direct user contact (Spool: secondhand research fails to produce the same benefits as firsthand observation). `internal_stakeholder` evidence:
- Counts toward L0 Purpose confidence (stakeholders ARE the authority on purpose, constraints, and strategy)
- Does NOT count toward L2 Opportunity `external_human` requirements (stakeholder beliefs about user needs must be validated)
- Does NOT satisfy the Source Ratio sub-check's `external_human` criterion
- Creates a `validated: false` flag that `/assumption-test` can resolve

**`pointer` — a reference, not evidence** (v0.82.0). A source that cites another canvas entry (`purpose.yml#evidence (2026-05-03 …)`, `human-tasks.yml#ht-014`) is a REFERENCE to evidence, not evidence itself. Classify it `pointer`.

- It is **excluded from method diversity**. Two interviews plus a pointer is still one method; a reference cannot contribute coverage it does not itself have. Treating `pointer` as a distinct class would let any single-method claim look triangulated by citing itself.
- An entry whose sources are **all** pointers is reported UNJUDGEABLE, not passed.
- **Classifying a source as `pointer` needs no judgement** — the text cites a canvas path — so it should arrive pre-classified, never queued for a human. What is unknown is the TARGET's class, which is a different question from this source's.
- Their targets are **not auto-resolved, by design.** The target is named in free prose, so a resolver would be guessing at a citation — and the obvious alternative, copying the target's class into the pointer, duplicates a derived value and goes stale the moment the target is reclassified. Resolution is a human call; `check_source_independence` reports how many were set aside so the limit is visible rather than absorbed.

**Enforcement levels**:

Said by decision since v0.309.2. An L0 records only `state_purpose` (and later `review`), which
places it where the old Develop->Deliver row did, so its REVIEW applies there.

| Decision | Scales | Level | Behavior |
|-----------|--------|-------|----------|
| `set_target` | L1-L2 | -- | No check (discovery is exploratory) |
| `start_experiment` and `commit_to_build` | L1-L2 | NUDGE | If zero `external_human` or `external_data` sources across all canvas provenance for this diamond: warn. "All evidence is desk-derived. Consider `/handoff` to plan an external conversation or `/user-interview` to conduct one." |
| `state_purpose` and `review` (L0); `release` (L2) | L0, L2 | REVIEW | Blocks progression. Purpose (L0) is foundational -- shipping it without any external voice means the entire product is built on unvalidated assumptions. Opportunity (L2) without external validation is the core Goodhart trap. |
| `release` | L1 | NUDGE | Warn but don't block. Strategy can sometimes proceed on desk research (competitive analysis, Wardley mapping) if the project type warrants it. |
| Every decision | L3-L4 | -- | No source ratio check (delivery-level evidence is validation results, not user research) |
| Every decision | L5 | REVIEW | Blocks progression. **L5 is Market, and market evidence is external by definition** -- a PMF reading, a positioning claim or a launch-size call sourced only from `internal_*` is the L2 Goodhart trap one scale further along, where it is most expensive to be wrong. The honest escape is not an internal source: it is `band: not-yet-measurable` with the reason, which clears this gate. (Until 0.235.0 L5 sat inside the L3-L5 exemption above, on the premise that it was the task scale. It is not -- see `engine/diamond-rules.md`.) |

**Dogfood modifier**: When `dogfood: true` in `diamonds/active.yml`, the L0/L2 REVIEW gate accepts `internal_simulated` (mocked persona) as ONE of the required external sources -- but still requires at least one source classified as `external_human` or `external_data` before clearing the REVIEW. This means dogfood projects can use mocked personas to supplement real evidence, but cannot replace it entirely. The dogfood report's #1 finding was that the system under-pushes for external evidence; weakening this gate would make that problem worse.

**Anti-gaming rule**: `internal_simulated` (mocked persona interviews) does NOT count as external evidence, even though it simulates external perspectives. The system pushes toward real human contact.

**Suggested skill**: `/handoff` (to plan an external evidence-gathering task), `/log-evidence` (to record findings from completed conversations)

### 2. Four Risks Gate

**Source**: Cagan (Inspired, Empowered), Torres (Product Trio perspective requirement)

**Applies to**: `commit_to_build` (L1-L4) and `release` (L1-L4)

All four risks must be assessed, and the assessment must demonstrate that **three distinct perspectives** were applied (Torres's Product Trio). Each risk maps to a primary perspective — a single-lens assessment does not pass.

| Risk | Perspective | Pass Criteria | Fail Criteria |
|------|------------|--------------|---------------|
| **Value** (Cagan: "Desirability") | Product (PM) | Evidence that users want/need this (not just stakeholder opinion). Grounded in user research, JTBD, or opportunity scoring. | No user validation; only internal demand; assessed purely from technical feasibility |
| **Usability** | Design (UX) | Users can figure out how to use it (tested, not assumed). Assessed through user flows, prototypes, or heuristic evaluation. | No usability testing; assumed "intuitive"; assessed only as "we'll make it simple" |
| **Feasibility** | Engineering (Dev) | Engineering confirms buildable within constraints. Specific technical risks identified, dependencies mapped, spike results documented. | No technical assessment; unknown dependencies; hand-waved as "straightforward" |
| **Business Viability** | Cross-cutting | Aligns with business model, legal, ethical constraints. The ethics part is asked as its own question: **"Should we build it?"** (see below) | Conflicts with business constraints; legal risk unassessed; "Should we build it?" not asked |

**The ethics question inside Viability: "Should we build it?"** Viability stays one of four risks, and ethics stays inside it. But ask it by name, as a separate question with its own answer in the `viability` assessment: assuming the solution works exactly as designed, could it harm the people who use it or the people it reaches? Answer it with `/harms-check` (dark patterns, foreseeable misuse, vulnerable people). If the work has no user-facing flow and reaches no vulnerable people, say that in one line as the answer. A viability assessment that covers the business model and the law and says nothing about this question has not asked it. *Source: Cagan. In EMPOWERED he proposed a fifth risk, "Should we build it? (Ethical risk)", because ethics folded into viability is easy to lose and rarely has a stakeholder responsible for it. In TRANSFORMED (2024) he puts ethical risk back inside business viability and still says it "rarely has a dedicated stakeholder". Mycelium follows the later book on the count (four risks) and the shared diagnosis on the question: the risk nobody owns is the one that needs to be asked by name.*

**Perspective rule**: Each of the three perspectives (product, design, engineering) must produce at least one distinct piece of evidence or assessment. A single combined statement like "this is valuable, usable, and feasible" fails — it indicates one perspective was applied and the others were assumed. For solo developers, the three perspectives must still be applied sequentially as distinct evaluation passes, not collapsed into one.

**A blind pass before a pass is recorded** (2026-11-12). Before `four_risks` is recorded as passed, `/diamond-progress` step 2b-2 runs a blind subagent challenge (`/devils-advocate` Technique 7) on the assessment, by default. It can only raise concerns: a concern that holds is a finding against this gate, and a "no objection" is never a reason this gate passes. Its result is written on the decision entry that records the gate (`decisions[].note`) and in the decision log.

**Evidence source**: The primary evidence for this gate comes from **OST solution leaves** in `canvas/opportunities.yml`. Each solution leaf should have a `four_risks` block with separate assessments per dimension. The `/ice-score` skill reads these risk assessments while it scores (Mycelium's own ordering: the risks are assessed before the leaf is scored). ICE itself is Gilad's Impact x Confidence x Ease and is not computed from the risks; until 0.319.0 this line said the skill "derives ICE scores from these risk assessments".

**Evidence required**: User research findings (product lens), usability test results or heuristic evaluation (design lens), technical spike outcomes or dependency analysis (engineering lens), business model canvas or viability assessment (cross-cutting).

**Suggested skill**: `/ost-builder` (produces Four Risks per leaf), `/ice-score` (scores the leaf, reading the risks), `/assumption-test` (tests riskiest unknowns), `/usability-check` (design lens), `/harms-check` (the "Should we build it?" question in Viability), `/devils-advocate` (challenge single-lens thinking)

### 3. JTBD Gate

**Source**: Christensen (Competing Against Luck)

**Applies to**: `set_target` (L1-L3) and `commit_to_build` (L1-L3)

| Scale | Pass Criteria | Fail Criteria |
|-------|--------------|---------------|
| L1 | Strategic jobs identified with all 3 dimensions | Jobs described only functionally |
| L2 | Opportunity-level jobs mapped from research data | Jobs assumed without research |
| L3 | **By decision (v0.262.0).** `set_target`: the functional, emotional and social dimensions of the job are stated, from the L2's research or as hypotheses the learning delivery will test. `commit_to_build`: the solution's design says how it serves each dimension. Evidence from use is the learning delivery's, not this gate's. | `set_target`: only the functional job stated. `commit_to_build`: a design that serves only the functional job |

**Evidence required**: JTBD statements with all three dimensions (functional, emotional, social), linked to interview data.
At L3 the dimensions may be hypotheses at `set_target` (v0.262.0): E2E run 50 held an L3 in discover
on `fail` because "the emotional and social sides are unknown" until testers answered, which is what
its learning delivery exists to find out.

**Suggested skill**: `/jtbd-map`

### 4. Cynefin Gate

**Source**: Snowden (Cynefin framework)

**Applies to**: `start_experiment`, at every scale

| Pass Criteria | Fail Criteria |
|--------------|---------------|
| Problem classified into a Cynefin domain | No classification attempted |
| Method chosen matches the domain (see cynefin-routing.md) | Complex problem treated as Clear (best practice applied to emergent situation) |
| If Complex, **probe-sense-respond experiment / assumption-test evidence is present** (not classification alone) | Complex problem advancing on classification alone, OR attempting to plan/predict outcomes in a complex domain |

**Evidence required**: a populated `cynefin_domain` classification with rationale + method-selection justification. **For a Complex classification, experiment / assumption-test evidence is required before the move that records `start_experiment` and `commit_to_build`** — this is how Cynefin scales rigor (more depth for complexity via the experiment requirement), NOT by adding or skipping diamond scales. A Clear/Complicated classification does **not** reduce rigor below the scale baseline (skipping evidence gates on a mis-classified "Clear" is the failure mode this guards against).

**Suggested skill**: `/cynefin-classify`

### 5. Bias Gate

**Source**: Shotton (The Choice Factory), Kahneman (Thinking, Fast and Slow)

**Applies to**: `set_target`, `start_experiment`, `commit_to_build`, `release` and `close`, at every scale

| Pass Criteria | Fail Criteria |
|--------------|---------------|
| cognitive-biases.md checklist reviewed for current stage | No bias review conducted |
| Potential biases identified and mitigation documented | Known biases present but unacknowledged |
| Disconfirming evidence actively sought | Only confirming evidence collected |
| Agent's own biases examined (see cognitive-biases.md agent section) | Agent assumes objectivity |

**Evidence required**: Completed bias checklist, documented mitigation actions.

**"Mitigation documented" and "sought" mean what they say, most of all at `set_target`
(v0.242.6).** A documented mitigation may be PLANNED: a named action and the test, owner or later
decision that will carry it out. This gate does not require that the mitigation has already
run, or that the disconfirming evidence has been resolved. A disconfirming source that is cited
and weighed has been *sought*; it is not *unacknowledged*. Running the experiment is required
where the experiment belongs: the Cynefin gate at `start_experiment` for a complex domain, and the
Four Risks gate. Demanding it here gates every diamond's first decision on work that its own
later decisions exist to do. Record `fail` for what the fail column names: no review, a
bias present and unacknowledged, only confirming evidence collected, the agent's own biases
unexamined, or a named bias with no mitigation at all.

*Why this is stated here: on a dogfood full-ladder run, two bias audits met all four pass criteria
and recorded `not-passed` on the L0, L2 and L3 diamonds alike, because "a citation is not a
resolution, and no probe has run". That held every diamond in Discover while Evidence, Corrections
and JTBD had passed. The criteria never asked for a resolution; the reading added it.*

**Suggested skill**: `/bias-check`

### 6. Security Gate

**Source**: OWASP Top 10:2025, STRIDE (Shostack)

**Applies to**: `release` (L3-L5) and `close` (L3-L5)

**Scoped to what the product holds and does** (v0.271.0; product type conditioning since v0.11.0). `/mycelium:security-review` Step 0 records `security_scope` (runs code, accounts, personal data, money, reach) in threat-model.yml, and only the matching checks apply; the rest are recorded `n/a` with a reason. Product type is a hint, not the test: most projects never set it, and a service can run code while a web page can hold no data.
- **software, ai_tool**: OWASP + STRIDE where the product runs code; authentication checks only where it has accounts
- **content_course, content_publication, content_media**: the distribution platform (LMS, paywall, hosting) and any access control, not the content itself
- **service_offering**: the handling of client data by people and by any digital infrastructure (a client portal, a file share, a scheduling system). A service with nothing digital still has a threat model (a mis-sent document, a lost folder): the gate is never N/A, because the lock counts Security only with a threat model on record.

| Scale | Pass Criteria | Fail Criteria |
|-------|--------------|---------------|
| L3 | STRIDE threat model completed; security architecture reviewed | No threat analysis |
| L4 | The checks the scope calls for addressed (for code: OWASP Top 10:2025, input validation, auth/authz where there are accounts) | Known vulnerability unaddressed |
| L4 | Where the product runs code: code-level security checks passing; no hardcoded secrets; dependencies scanned | Security scan findings ignored |
| L5 | Trust signals the market can verify: what the product does with user data stated publicly; incident/disclosure path named before launch, not after | Launch with no stated data handling; disclosure path improvised under an incident |

**Evidence required**: STRIDE analysis, security review checklist, dependency scan results, SAST/DAST results.

**Suggested skill**: `/threat-model` (for STRIDE analysis), `/security-review` (for code-level review)

### 7. Privacy Gate

**Source**: GDPR, Privacy by Design (Cavoukian)

**Applies to**: `commit_to_build` (L2-L4) and `release` (L2-L5). Until v0.309.2 this line said L2-L4: an L5 has needed Privacy before it releases since v0.292.0 (founder ruling f), and the line was never compared with the code

| Scale | Pass Criteria | Fail Criteria |
|-------|--------------|---------------|
| L2 | Data subjects identified; purpose limitation defined | Collecting data without defined purpose |
| L3 | **By decision (v0.262.0).** `commit_to_build`: privacy by design on the design: a data inventory, data minimisation, and a DPIA where the processing is high-risk. Nothing built is needed. `release`: the built thing checked against that design (what it collects, sends and keeps matches the inventory). | `commit_to_build`: processing personal data with no inventory or impact assessment. `release`: a build that collects or sends more than the design says |
| L4 | Consent mechanisms implemented; data retention defined; right to deletion supported | No consent flow; unlimited retention |

**Evidence required**: Data flow diagram, DPIA document, consent mechanism design, retention policy.

**What the gate reads (v0.331.0)**: a pass counts only with `privacy-assessment.yml` `last_assessed`, a `data_inventory` and all seven principles judged with `evidence` (`diamond-rules.md`, "Security and Privacy need their record").

**Suggested skill**: `/privacy-check`

### 8. BVSSH Gate

**Source**: Smart (Sooner Safer Happier)

**Applies to**: `close`, at every scale. **REVIEW** -- diamond-progress requires a BVSSH quick-check (even brief) before recording `close`. This ensures holistic health is assessed for every delivery, not just on a monthly cadence.

All five dimensions must be assessed (even a one-sentence answer per dimension is sufficient for a quick-check):

| Dimension | Pass Criteria | Fail Criteria |
|-----------|--------------|---------------|
| **Better** | Quality metrics stable or improved | Quality degraded; tech debt increased without plan |
| **Value** | Measurable user/business value delivered or validated | No measurable outcome; vanity metrics only |
| **Sooner** | Lead time maintained or reduced; no unnecessary delays | Lead time increased; batch size too large |
| **Safer** | Risk reduced; compliance maintained; no new vulnerabilities | New risks introduced without mitigation |
| **Happier** | Four stakeholders assessed — customers, colleagues, citizens, climate (Smart). Sustainable pace; no burnout; compute usage proportionate to value; no negative societal impact | Unsustainable pace; team morale concerns; wasteful compute (brute-force retries); negative community impact |

**Evidence required**: Metrics dashboard, team health check, DORA metrics comparison.

**Suggested skill**: `/bvssh-check`

### 9. Service & Usability Quality Gate

**Source**: Downe (Good Services), Nielsen (10 Usability Heuristics)

**Applies to**: `release` (L2-L5) and `close` (L2-L5). Until v0.309.2 this line said L2-L4: an L5 has needed Service Quality before it releases since v0.292.0 (founder ruling f), and the line was never compared with the code

**Product type note** (v0.11.0): Downe's 15 principles apply to ALL product types, not just software. For content products, "service" means the learning/reading/viewing experience. For service offerings, it means the client delivery experience. Nielsen's heuristics apply only to digital interfaces.

**Core Model nudge** (v0.11.1): For `content_course`, `content_publication`, `content_media`, and `service_offering` product types, this gate includes a NUDGE at **`release`**: "Content-heavy product detected. Consider mapping core pages (inward paths, core content, forward paths) in `services.yml#core_pages` per Halland's Core Model. This helps ensure no dead ends (Downe P10) and that users find what they need through natural pathways." This is advisory, not blocking — skip it if the product has no web presence or page-based content architecture.

Two quality layers for user-facing work:

**Service Quality (Downe -- end-to-end service design)**:

| Pass Criteria | Fail Criteria |
|--------------|---------------|
| Service evaluated against all 15 Downe principles | No service design review |
| No dead ends in user journeys | Users can get stuck with no next action |
| Accessible to all users equally | Accessibility not tested |
| Minimum possible steps to complete the outcome | Unnecessary steps in the flow |

**Interface Usability (Nielsen -- screen-level interaction design)**:

| Pass Criteria | Fail Criteria |
|--------------|---------------|
| Interface evaluated against Nielsen's 10 heuristics | No usability review for user-facing work |
| System status visible to users | Users don't know what's happening |
| Error messages constructive and plain-language | Raw error codes shown to users |
| Consistency maintained (internal + platform conventions) | Inconsistent patterns across screens |

**Evidence required**: Completed service-check output, usability-check output, user journey map, accessibility audit.

**What the gate reads (v0.331.0)**: a Service Quality pass counts only with all 15 `principles` in `services.yml` judged with `evidence` (`n/a` with a reason counts); `n/a` on the gate itself needs no record. Usability and accessibility are not read by the gate. **A check scoped to one exposure lands on the exposure** (founder ruling 2026-11-12): `/service-check` run for one exposure writes its 15 principles to that exposure's `gates_basis.service_quality`, with a decision-log line, and `services.yml` stays the product-wide record. The gate reads each exposure's own scoped record first, to the same bar, and `services.yml` for an exposure that has none.

**Suggested skill**: `/service-check` (Downe's 15 principles), `/usability-check` (Nielsen's 10 heuristics), `/a11y-check` (WCAG 2.1 AA accessibility)

### 10. DORA / Delivery Metrics Gate

**Source**: Forsgren (Accelerate)

**Applies to**: `close` (L3-L4)

**Product type routing** (v0.11.0): This gate measures delivery health using the metrics canvas appropriate for the product type. The principle is the same (are you delivering at a sustainable cadence with acceptable quality?) but the specific metrics differ.

| Product Type | Metrics Canvas | Key Metrics |
|-------------|---------------|-------------|
| software | dora-metrics.yml | Deployment frequency, lead time, change failure rate, failed deployment recovery time (FDRT, formerly MTTR). Reliability is assessed as an operational adjunct (2021 dimension) via SRE, not as a core delivery metric |
| content_* | content-metrics.yml | Publication cadence, production lead time, revision rate, completion rate |
| ai_tool | ai-tool-metrics.yml | Eval frequency, prompt version cadence, safety score, bias assessment |
| service_offering | service-metrics.yml | Client throughput, delivery lead time, client satisfaction, repeatability |

**Pass criteria** (universal across product types):
- Delivery cadence maintained or improved
- Lead time within target
- Quality/failure rate within target
- Recovery/revision capability demonstrated

**Fail criteria**: Cadence declining, lead time increasing, quality degrading without a plan.

**Evidence required**: Product-type-appropriate metrics canvas populated with current measurements.

**Suggested skill**: `/dora-check` (auto-routes to product-type-appropriate assessment)

**Note — deploy authority is not a gate.** This gate measures delivery *health* (cadence, quality), not the per-deploy *decision* of whether the agent may ship to real users on its own. That decision is governed by consequence (effective-reversibility × aggregate-blast-radius), not by a decision a diamond records — a production deploy is high-consequence whether or not it coincides with a Deliver→Complete gate. The authority rule and the **risk-envelope** mechanism (human sets thresholds once; agent acts within them) live in `${CLAUDE_PLUGIN_ROOT}/harness/delegation-authority.md`. Do not add a "deploy gate" here; the consequence rule already covers it.

### 11. Corrections Gate

**Source**: Mycelium (internal learning loop)

**Applies to**: `set_target`, `start_experiment`, `commit_to_build`, `release` and `close`, at every scale

| Pass Criteria | Fail Criteria |
|--------------|---------------|
| corrections.md reviewed before work began | Corrections not consulted |
| No previously-documented mistakes repeated | Known mistake pattern detected |
| Any new mistakes documented with prevention strategy | Mistakes occurred but not logged |
| Corrections filtered for relevance to current diamond scale and opportunity area | Generic "I read corrections.md" without identifying relevant entries |

**Relevance filtering**: When reviewing corrections.md, filter for entries relevant to:
1. The current **diamond scale** (L0-L5) — an L4 delivery correction is less relevant during L2 discovery
2. The current **opportunity area** — corrections about API design are less relevant when working on user research
3. The current **solution domain** — corrections about feasibility estimation are highly relevant during ICE scoring

The goal is not to read every correction every time, but to surface the corrections most likely to prevent repeating a mistake in the current context.

**Evidence required**: Timestamp of corrections.md review, specific entries identified as relevant, new entries if applicable.

**Suggested skill**: `/preflight` (includes corrections review), `/reflexion` (includes corrections-driven implementation), `/corrections-audit` (for trend analysis and guardrail graduation)

### 12. Regulatory Gate

**Source**: EU AI Act (Regulation 2024/1689), other applicable AI regulation

**Applies to**: `commit_to_build` (L3-L5) and `release` (L3-L5)

This gate checks whether the product being built falls under AI regulation. Mycelium itself is not regulated (it's configuration files, not an AI system), but products built WITH Mycelium may be.

| Scale | Pass Criteria | Fail Criteria |
|-------|--------------|---------------|
| L3 | EU AI Act risk classification assessed: is this product in a high-risk category (Annex III)? If yes, conformity assessment requirements identified. | No regulatory assessment done for a product that may interact with users or make automated decisions |
| L4 | If high-risk: technical documentation requirements planned. If user-facing AI: Article 50 transparency disclosure designed (users must know they're interacting with AI). | High-risk system entering delivery without regulatory awareness |
| L5 | If user-facing: AI disclosure present. If high-risk: conformity assessment path identified. | Product launched without required transparency or compliance planning |

**Key Annex III high-risk categories** (if your product falls into any of these, full compliance is required):
- Biometric identification/categorization
- Critical infrastructure management
- Education and vocational training (access, assessment)
- Employment (recruitment, screening, evaluation)
- Essential services (credit scoring, insurance, social benefits)
- Law enforcement
- Migration and border control
- Justice and democratic processes

**Article 50 transparency** (applies from 2 August 2026):
- AI systems that interact directly with people must disclose they are AI
- Systems generating synthetic content must machine-mark outputs
- Deployers of deepfakes must disclose artificial generation

**What this gate does NOT require**: Mycelium is not a legal compliance tool. This gate raises awareness and prompts the user to assess regulatory applicability. It does not certify compliance. For actual compliance decisions, consult qualified EU AI law counsel.

**Evidence required**: Regulatory classification assessment document, or explicit statement that the product is minimal-risk / not in scope.

**Suggested skill**: `/regulatory-review` (for structured EU AI Act assessment), plus review `canvas/threat-model.yml` for data handling scope and `canvas/privacy-assessment.yml` for data protection.

---

### 13. Explainability (XAI) Gate

**Source**: Doshi-Velez & Kim (2017) "Towards a Rigorous Science of Interpretable ML"; Liao, Gruen, Miller (2020) "Questioning the AI"; Mitchell et al. (2019) "Model Cards"; Lanham et al. (2023) chain-of-thought faithfulness; Selbst & Barocas (2018) recourse-as-substance; EU AI Act Art. 13 + 50; NIST AI Risk Management Framework.

**Applies to**: `release` (L3-L5) and `close` (L3-L5), **only when `active-stack.yml :: ai_components.detected` is true**.

This gate is **operational** — it asks "have you actually run `/xai-check`?" and consumed its findings. It composes with the upstream **intent guardrails** G-S7 (always disclose AI nature) and G-S8 (always assess EU AI Act risk classification), and with **Gate 12 Regulatory** (which establishes the AI Act tier classification). XAI Gate consumes that classification rather than re-deriving it; the canonical tier source is `/regulatory-review`, which writes it to `services.yml :: <service>.xai.tier`.

| Scale | Pass Criteria | Fail Criteria |
|-------|--------------|---------------|
| L3 | If AI components present and reach user-affecting decisions: `/xai-check` Stage 1 (tier classification) has been run; `services.yml :: <service>.xai.tier` populated and consistent with `/regulatory-review` output | AI components present and user-affecting but no XAI tier classification recorded |
| L4 | All XAI stages applicable to the tier have been run; per-stakeholder explanation surfaces (Stage 2 matrix), recourse path (Stage 5), and system card (Stage 4) at least drafted; fidelity audit (Stage 3) sample collected when LLM rationales surfaced | Limited+ tier product entering delivery with empty `services.yml :: xai` block; LLM-generated rationales surfaced to users without a fidelity audit |
| L5 | At launch: AI System Card published; recourse path tested end-to-end; disclosure copy reviewed against AI Act Art. 50; all `services.yml :: xai.*.verdict` are `pass` or have remediation plans | Launching with open `fail` verdicts on disclosure or recourse; no published system card for High-risk |

**What this gate does NOT require**: Application-grounded user testing of explanations. `/xai-check` produces `validated_functionally` and `needs_user_testing` lists; user-grounded validation is recommended but not blocking at this gate. The honest tagging is what passes the gate, not the proof of user comprehension.

**Tier scaling** (caps on the findings reported, not on the verdicts recorded): minimal ≤5, limited ≤15, high ≤25. The gate's strictness scales with the AI Act risk tier — minimal-risk AI features don't carry the full ceremony.

**What the gate reads (v0.331.0)**: with AI components detected, a pass counts only with a `services[].xai` block holding the tier at an L3 and a verdict for each stage at an L4 or L5 (`recourse` from the `limited` tier up). Freshness is not read.

**Evidence required**: `services.yml :: <service>.xai.last_assessed_at` recent (within evidence-decay threshold); per-stage verdicts populated; fidelity sample under `.claude/evals/xai-fidelity/<service>/YYYY-MM-DD.json` if applicable.

**Suggested skill**: `/xai-check` (consults `active-stack.yml :: ai_components`, reads the tier `/regulatory-review` wrote to `services.yml` if it ran first, writes `services.yml :: <service>.xai.*`).

**Cross-references**:
- Detector emits the trigger: `${CLAUDE_PLUGIN_ROOT}/jit-tooling/detector.md` Step 1c, writing `.claude/jit-tooling/active-stack.yml` (project state)
- Canvas routing: `xai-canvas-threading.md`
- Phase 2.3 will add `threat-model.yml :: explanation_attacks` category — until then, explanation-layer threats are noted but not enumerated structurally.

---

### 14. Landscape Gate (NUDGE, v0.217.0)

**Source**: Wardley (Wardley Mapping); the LANDSCAPE justifier

**Applies to**: `commit_to_build` (L1-L3) and `release` (L1). **Tier: NUDGE, never a block.**

| Pass Criteria | Fail Criteria |
|--------------|---------------|
| `landscape.yml` names at least one component or competitor in the space this diamond bets on, with a provenance date | The bet's space has no entry in `landscape.yml`; **or `last_progressed` is absent or older than the diamond's most recent edit (FAIL CLOSED — see below)**; or its newest entry predates the diamond's `last_progressed` by more than the `competitive` staleness window |

> **FAIL CLOSED ON A STALE `last_progressed` (added 2026-09-20).** This gate reads `last_progressed`,
> and until 2026-09-20 nothing wrote it — so the field decayed backwards relative to real work, which
> moved this gate's threshold into the past and made it **easier to pass the longer it was
> neglected**. `/mycelium:diamond-progress` now writes the field on every `progressed` ruling. A gate
> that reads an unmaintained field must fail closed rather than open, because the failure mode of
> failing open is invisible.
| The diamond's `definition_of_done` or the opportunity it serves states what already exists and why this differs | "Does it already exist?" was not asked, or was answered from memory rather than from the map |

**Why a gate at all.** Of the three things that justify a commitment (EVIDENCE: is it worth building; LANDSCAPE: does it already exist; CAPACITY: can the people hold what gets produced), the gate set enforced only the first until 0.217.0. `diamond-rules.md` names Wardley Mapping as PRIMARY for L1, and L1's required gates did not include it; a dogfood canvas held 123 tracked competitors and the map had never blocked, or nudged, anything (register row two-of-the-three-justifiers-have-no-gate-at-any-tier, 2026-09-02). All three justifiers were self-policing while building was expensive; agents removed the policing from each, and the two that lost it are the two that had no gate.

**Why NUDGE.** opp-072 in the same canvas records that gate remedies are routinely disproportionate to their triggers. A nudge that fires is more than this justifier had; promote to REVIEW only on measured fires that were read past.

**Evidence required**: the `landscape.yml` entries the bet was checked against, named in the diamond record or the opportunity.

**Suggested skill**: `/wardley-map`

### 15. Capacity Gate (NUDGE, v0.217.0)

**Source**: Skelton & Pais (Team Topologies); the CAPACITY justifier

**Applies to**: `release` (L1, L3-L4). **Tier: NUDGE, never a block.**

| Pass Criteria | Fail Criteria |
|--------------|---------------|
| `team-shape.yml` states who absorbs what this diamond produces (review, operation, support) and their current cognitive load | Nothing names the reader, reviewer or operator of the output; the output is planned as if absorption were free |
| At L4: the delivery's review throughput is stated beside its production rate | Production rate stated with no absorption rate, the shape of the review-throughput gap (Cherny: engineers -> reviews -> judgment) |

**Why a gate at all.** `diamond-rules.md` names Team Topologies as PRIMARY for L1 and no L1 gate asked whether anyone could hold what a strategy produces. The only capacity question in the set was the BVSSH gate's `Happier` row, at `close`, retrospective, one sentence sufficient. Same register row as the Landscape gate.

**Why NUDGE.** Same reason. **Evidence required**: the `team-shape.yml` block the assessment read. **Suggested skill**: `/team-shape`

## The decisions the gates guard (v0.298.0)

Every level runs a learning loop: **set the target**, **start an experiment** toward it, **commit to
build** what worked, **release** it, **close** the cycle. Each gate belongs to the decision it guards:
Cynefin to choosing the method (start experiment); Four Risks, JTBD's solution design, Privacy by
design and the regulatory classification to committing to build; BVSSH and Delivery Metrics to
closing; Evidence, Bias and Corrections to every decision. The safety gates are also read per
exposure record (v0.294.0-v0.296.0). The phase is not recorded since v0.306.0: where a diamond is,
is read from its decisions (`scale_locks.position`), and the mode with it (discovery until
`commit_to_build`, delivery after; DL-1368 S1). A loop iterates by appending (DL-1373), and a
recorded decision stays recorded (DL-1374):

| Decisions on record | Where the diamond is | Mode |
|---|---|---|
| none | no decision yet | discovery |
| `set_target` | target set | discovery |
| `start_experiment` and `commit_to_build` (recorded together) | committed to build | delivery |
| `release` | released | delivery |
| `close` | closed | (done) |
| an L0's `state_purpose` (then `review`) | purpose stated | outside the loop |

## Decision Matrix

Which gates each decision needs (keyed by decision since v0.308.1, DL-1372 V2). It is `scale_locks.DECISIONS` written out, and `check_gate_set_drift.py` compares the two both ways. A move needs the gates of every decision it records: the move to committed to build records `start_experiment` and `commit_to_build`.

| Gate | set target | start experiment | commit to build | release | close |
|------|------------|------------------|-----------------|---------|-------|
| Evidence | Required | Required | -- | Required | Required |
| Four Risks | -- | -- | Required (L1-4) | Required (L1-4) | -- |
| JTBD | Required (L1-3) | -- | Required (L1-3) | -- | -- |
| Cynefin | -- | Required | -- | -- | -- |
| Bias | Required | Required | Required | Required | Required |
| Security | -- | -- | -- | Required (L3-5) | Required (L3-5) |
| Privacy | -- | -- | Required (L2-4) | Required (L2-5) | -- |
| BVSSH | -- | -- | -- | -- | Required |
| Service Quality | -- | -- | -- | Required (L2-5) | Required (L2-5) |
| Delivery Metrics | -- | -- | -- | -- | Required (L3-4) |
| Corrections | Required | Required | Required | Required | Required |
| Regulatory | -- | -- | Required (L3-5) | Required (L3-5) | -- |
| XAI | -- | -- | -- | Required (L3-5, when AI detected) | Required (L3-5, when AI detected) |
| Landscape | -- | -- | NUDGE (L1-3) | NUDGE (L1) | -- |
| Capacity | -- | -- | -- | NUDGE (L1, L3-4) | -- |

**Product type conditioning** (v0.11.0): Gates marked with product_type conditions (Security, DORA/Delivery Metrics, Service Quality) use the delivery profile from `canvas-guidance.yml#product_types`. The `product_type` is set during `/interview` Phase 6 and stored in `diamonds/active.yml`. When checking these gates, always verify which product_type applies before evaluating pass criteria.

**Fallback when product_type is not set**: If `product_type` is null or missing in `diamonds/active.yml`, treat product-type-conditioned gates as if the product is `software` (the strictest default). Log a NUDGE: "Product type not set — defaulting to software. Run `/interview` Phase 6 to set the correct product type."

---

## Gates per Scale and Decision (v0.11.1; one column per decision since v0.309.2)

Use this matrix to determine exactly which gates to evaluate for a given scale and decision; a move needs the gates of every decision it records. "R" = Required, "--" = Not applicable. When initializing `theory_gates_status` in `active.yml`, include all gates marked "R" for the diamond's scale at any transition.

### L0 Purpose

| Gate | state purpose | review |
|------|---------------|--------|
| Evidence | R | R |
| Four Risks | -- | -- |
| JTBD | -- | -- |
| Cynefin | R | R |
| Bias | R | R |
| Security | -- | -- |
| Privacy | -- | -- |
| BVSSH | R | R |
| Service Quality | -- | -- |
| Delivery Metrics | -- | -- |
| Corrections | R | R |
| Regulatory | -- | -- |
| XAI (when AI detected) | -- | -- |

**Applicable gates**: Evidence, Cynefin, Bias, BVSSH, Corrections (5 gates)

**Trio guidance for L0**:
- **Product**: Why does this purpose matter to users? What jobs does it serve? (Strong — already core to L0)
- **Design**: How will users experience this purpose? What emotional and social dimensions does the purpose address? Frame the purpose as a user experience vision, not just a business statement.
- **Engineering**: What technical capabilities does this purpose require? What constraints does it impose on future architecture? Early technical framing prevents L3/L4 surprises.

### L1 Strategy

| Gate | set target | start experiment | commit to build | release | close |
|------|------------|------------------|-----------------|---------|-------|
| Evidence | R | R | -- | R | R |
| Four Risks | -- | -- | R | R | -- |
| JTBD | R | -- | R | -- | -- |
| Cynefin | -- | R | -- | -- | -- |
| Bias | R | R | R | R | R |
| Security | -- | -- | -- | -- | -- |
| Privacy | -- | -- | -- | -- | -- |
| BVSSH | -- | -- | -- | -- | R |
| Service Quality | -- | -- | -- | -- | -- |
| Delivery Metrics | -- | -- | -- | -- | -- |
| Corrections | R | R | R | R | R |
| Regulatory | -- | -- | -- | -- | -- |
| XAI (when AI detected) | -- | -- | -- | -- | -- |

**Applicable gates**: Evidence, Four Risks, JTBD, Cynefin, Bias, BVSSH, Corrections (7 gates)

**Trio guidance for L1**:
- **Product**: Where should we play? What's the strategic opportunity? (Strong — already core to L1)
- **Design**: What does the user research reveal about unmet experience gaps? Are interview insights being examined for design implications, not just product implications?
- **Engineering**: What does the technology landscape enable or constrain? Wardley evolution stages of key components. Technical feasibility should inform strategic bets, not just follow them. Add to `/wardley-map` skill.

### L2 Opportunity

| Gate | set target | start experiment | commit to build | release | close |
|------|------------|------------------|-----------------|---------|-------|
| Evidence | R | R | -- | R | R |
| Four Risks | -- | -- | R | R | -- |
| JTBD | R | -- | R | -- | -- |
| Cynefin | -- | R | -- | -- | -- |
| Bias | R | R | R | R | R |
| Security | -- | -- | -- | -- | -- |
| Privacy | -- | -- | R | R | -- |
| BVSSH | -- | -- | -- | -- | R |
| Service Quality | -- | -- | -- | R | R |
| Delivery Metrics | -- | -- | -- | -- | -- |
| Corrections | R | R | R | R | R |
| Regulatory | -- | -- | -- | -- | -- |
| XAI (when AI detected) | -- | -- | -- | -- | -- |

**Applicable gates**: Evidence, Four Risks, JTBD, Cynefin, Bias, Privacy, BVSSH, Service Quality, Corrections (9 gates)

**Trio guidance for L2**:
- **Product**: What problems are worth solving? What does the research say about user needs? (Strong — already core to L2)
- **Design**: Dedicated design research — not just interview analysis but observation, contextual inquiry, journey mapping. Design perspective surfaces usability and emotional dimensions that product-only analysis misses. Add to `/ost-builder` workflow.
- **Engineering**: Technical discovery — what's technically possible, what's expensive, what emerging capabilities change the opportunity space? Engineering perspective prevents framing opportunities that are technically infeasible.

### L3 Solution

| Gate | set target | start experiment | commit to build | release | close |
|------|------------|------------------|-----------------|---------|-------|
| Evidence | R | R | -- | R | R |
| Four Risks | -- | -- | R | R | -- |
| JTBD | R | -- | R | -- | -- |
| Cynefin | -- | R | -- | -- | -- |
| Bias | R | R | R | R | R |
| Security | -- | -- | -- | R | R |
| Privacy | -- | -- | R | R | -- |
| BVSSH | -- | -- | -- | -- | R |
| Service Quality | -- | -- | -- | R | R |
| Delivery Metrics | -- | -- | -- | -- | R |
| Corrections | R | R | R | R | R |
| Regulatory | -- | -- | R | R | -- |
| XAI (when AI detected) | -- | -- | -- | R | R |

**Applicable gates**: evidence, four_risks, jtbd, cynefin, bias, security, privacy, bvssh, service_quality, delivery_metrics, corrections, regulatory (12 of the 15 defined; Explainability is conditional on AI components, Landscape and Capacity apply at L1)

**Trio guidance for L3**:
- **Product**: Does the solution address the validated opportunity? Is there evidence users want this? (Strong)
- **Design**: Is the solution usable? Has it been evaluated with prototypes or heuristic review? (Strong)
- **Engineering**: Engineering spikes should happen DURING ideation, not after. If feasibility risk is medium or high, spike results must exist before ICE scoring. Feasibility informs solution design — it's not a post-hoc constraint. Add to `/ice-score`: feasibility assessment must include spike results if feasibility risk > medium. Significant architecture choices (framework selection, infrastructure, integration patterns) should be documented as ADRs — `/delivery-bootstrap` scaffolds the format when needed.

### L4 Delivery

| Gate | set target | start experiment | commit to build | release | close |
|------|------------|------------------|-----------------|---------|-------|
| Evidence | R | R | -- | R | R |
| Four Risks | -- | -- | R | R | -- |
| JTBD | -- | -- | -- | -- | -- |
| Cynefin | -- | R | -- | -- | -- |
| Bias | R | R | R | R | R |
| Security | -- | -- | -- | R | R |
| Privacy | -- | -- | R | R | -- |
| BVSSH | -- | -- | -- | -- | R |
| Service Quality | -- | -- | -- | R | R |
| Delivery Metrics | -- | -- | -- | -- | R |
| Corrections | R | R | R | R | R |
| Regulatory | -- | -- | R | R | -- |
| XAI (when AI detected) | -- | -- | -- | R | R |

**Applicable gates**: Evidence, Four Risks, Cynefin, Bias, Security, Privacy, BVSSH, Service Quality, Delivery Metrics, Corrections, Regulatory (11 gates — all except JTBD)

**Trio guidance for L4**:
- **Product**: Are acceptance criteria aligned with user value? Does the deliverable match what was validated in L3? (Strong)
- **Design**: Is the implementation meeting usability standards? Are error states, loading states, and edge cases designed? Run `/usability-check` and `/a11y-check`. (Strong)
- **Engineering**: Is the code clean, tested, secure, and performant? DORA metrics healthy? Dependencies scanned? (Strong — this is engineering's home scale)

### L5 Market

| Gate | set target | start experiment | commit to build | release | close |
|------|------------|------------------|-----------------|---------|-------|
| Evidence | R | R | -- | R | R |
| Four Risks | -- | -- | -- | -- | -- |
| JTBD | -- | -- | -- | -- | -- |
| Cynefin | -- | R | -- | -- | -- |
| Bias | R | R | R | R | R |
| Security | -- | -- | -- | R | R |
| Privacy | -- | -- | -- | R | -- |
| BVSSH | -- | -- | -- | -- | R |
| Service Quality | -- | -- | -- | R | R |
| Delivery Metrics | -- | -- | -- | -- | -- |
| Corrections | R | R | R | R | R |
| Regulatory | -- | -- | R | R | -- |
| XAI (when AI detected) | -- | -- | -- | R | R |

**Applicable gates**: Evidence, Cynefin, Bias, Security, Privacy, BVSSH, Service Quality, Corrections, Regulatory (9 gates)

**Since v0.292.0** Privacy and Service Quality are required before an L5 delivers (founder ruling f,
2026-09-30: a sign-up form, analytics or a campaign collects data from people who did not build it),
and the explainability gate when the product records AI components. **Since v0.297.0** the list an
L5 is born with carries them (explainability only with AI components), and Delivery Metrics is not
an L5 gate: the gate's own definition says L3-L4 and 0.235.0 removed it ("a market diamond has no
deploys of its own"), while this table and the summary still said R until then.
`check_gate_set_drift.py` now compares every born list with the decision matrix, and since v0.309.2 these tables and each gate's Applies-to line too.

**Trio guidance for L5**:
- **Product**: Is the positioning aligned with validated user needs? Does the GTM motion match the buyer journey? (Strong)
- **Design**: Brand and positioning validation — does the visual identity, messaging, and user-facing presentation cohere? Is the landing/onboarding experience designed, not just written? Design should validate that the market-facing artifacts meet the same quality bar as the product itself.
- **Engineering**: Is telemetry in place to measure launch success? Are infrastructure and scalability considerations addressed for the expected launch load? (Moderate — usually covered)

### Quick Reference: Gates per Scale (for `theory_gates_status` initialization)

> **EVERY ROW NAMES ITS GATES, AND THE ABBREVIATIONS THAT USED TO BE HERE ARE WHY (v0.240.0).**
> This table said `L1 | 7` while `confidence-thresholds.yml` — the file the machinery reads — required
> **9**: the Landscape and Capacity gates, added in v0.217.0, were never added here. It also said
> `L3 | All gates` and `L4 | All except JTBD`, which were true when twelve gates existed and became
> wrong the moment a thirteenth was defined. **An agent initialising `theory_gates_status` from this
> table produced a diamond missing two required keys at L1, silently.** Found 2026-09-22 by walking
> the six scales for an end-to-end feasibility test, not by any check.
> **So: no row may say "all" or "all except".** A relative count cannot stay true across a gate
> addition; an explicit list fails loudly instead of drifting quietly. Fifteen gates are now defined.
> **Explainability (gate 13) is in no scale's required list** — it is conditional on
> `active-stack.yml :: ai_components.detected`, which is why the rows below sum to fewer than 15 and
> is not an omission. When adding a gate, update this table AND `confidence-thresholds.yml`; the
> machinery reads the second one.


| Scale | Total Gates | Gate Names |
|-------|-----------|------------|
| L0 | 5 | Evidence, Cynefin, Bias, BVSSH, Corrections |
| L1 | 9 | Evidence, Four Risks, JTBD, Cynefin, Bias, BVSSH, Corrections, **Landscape, Capacity** |
| L2 | 9 | Evidence, Four Risks, JTBD, Cynefin, Bias, Privacy, BVSSH, Service Quality, Corrections |
| L3 | 12 | Evidence, Four Risks, JTBD, Cynefin, Bias, Security, Privacy, BVSSH, Service Quality, Delivery Metrics, Corrections, Regulatory |
| L4 | 11 | Evidence, Four Risks, Cynefin, Bias, Security, Privacy, BVSSH, Service Quality, Delivery Metrics, Corrections, Regulatory |
| L5 | 9 | Evidence, Cynefin, Bias, Security, Privacy, BVSSH, Service Quality, Corrections, Regulatory |
