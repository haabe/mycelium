# Diamond Rules

Diamonds are the core workflow unit in Mycelium. Each diamond is one learning loop at one scale, and each decision in it fans out to options, then narrows to one by comparing them.

## The Loop: Decisions and Two Modes

Every level below purpose runs a learning loop (founder rulings D and E, 2026-09-30; DL-1366,
DL-1368). It moves by the decisions it records, never by a phase name:

1. **`set_target`**: the target is chosen, from options compared.
2. **`start_experiment`**: the lightest test toward it is named and started.
3. **`commit_to_build`**: what the experiments showed is committed to be built (recorded together
   with `start_experiment` the first time).
4. **`release`**: what was built reaches people, through its exposure records.
5. **`close`**: the cycle ends, with its Definition of Done met. (Shown wrong at its kill
   criterion, a cycle is killed or adjusted, never closed: see **killed** below.)

**Two modes, read off the decisions** (DL-1368 S1): **discovery** until `commit_to_build`,
**delivery** after. Where a diamond is, is said by what it has decided: "no decision yet", "target
set", "committed to build", "released", "closed" (`scale_locks.position`). **A loop iterates by
appending** (DL-1373): a new experiment is another `start_experiment`, a re-chosen front runner
another `commit_to_build`; **a recorded decision stays recorded** (DL-1374; the scale-lock gate
refuses a write that removes or rewrites one). **An L0 is not a loop** (DL-1368 S2): it records
`state_purpose` once, and `review` when its purpose drifts.

Until v0.306.0 a diamond recorded one of four phases (Discover, Define, Develop, Deliver); since then
the decisions are the record, and since v0.309.2 this file says them. The internal name `phase_of`
and the persisted next-item ids keep the old words (DL-1372 V3).

## The Six Scales (L0-L5)

Diamonds operate at different scales of abstraction:

| Scale | Name | Focus | Primary Theories | Duration | Example |
|-------|------|-------|-----------------|----------|---------|
| **L0** | Purpose | Why we exist | Sinek (Golden Circle), JTBD (Christensen) | Months-years | "We help teams ship better products" |
| **L1** | Strategy | Where to play | Wardley Mapping, North Star, Team Topologies (Skelton) | Weeks-months | "Focus on AI-assisted product development" |
| **L2** | Opportunity | What to solve | Torres (CDH/OST), Allen (User Needs), Cynefin (Snowden) | Days-weeks | "Teams struggle with discovery-delivery handoff" |
| **L3** | Solution | How to solve it | Gilad (GIST) / Ellis (ICE), Cagan (Inspired), Downe (Good Services) | Days-weeks | "An AI agent that enforces theory gates" |
| **L4** | Delivery | Build and ship | Forsgren (DORA), OWASP, DRY/KISS/YAGNI/SOLID/SoC | Hours-days | "Implement bias-check skill with tests" |
| **L5** | Market | Reach users | Lauchengco (Loved), Shotton (behavioral science) | Days-weeks | "Position and launch the product" |

**Note on L4 sub-diamonds**: Complex features within L4 can spawn their own sub-L4 diamonds (e.g., a large feature broken into independently deliverable slices). These are still L4 scale but nested. Atomic tasks within delivery do NOT need their own diamond -- they are simply tasks within the L4's delivery, after its `commit_to_build`.

**A continuous delivery stream is measured in `dora-metrics.yml`, not on a diamond** (founder ruling 2026-11-12). An L4 is one increment: it is built, released and closed. A project that ships continuously also has a stream (deploy frequency, lead time, change failure rate, time to restore), and the stream has no close. Its home is `.claude/canvas/dora-metrics.yml`, which `/mycelium:dora-check` writes and the session-start reminder reads on its own 30-day cadence (`last_measured`). Do not model the stream as a long-lived L4, and do not give a diamond a Definition of Done `measure` keyed on the stream: a `measure` is read only after its diamond closes (session start's outcome loop, `/mycelium:metrics-pull` Step 8b), a stream never closes, so that measure is read by nothing, ever, and `close` cannot honestly be recorded on it. `scripts/validate_canvas.py` warns (`WARN (stream measure)`) when a diamond that has not closed carries a `measure` whose `source` is `dora-metrics`. Dogfood 2026-09-19: an L4 modelling the delivery stream carried `measure: {source: dora-metrics, field: overall_classification, target: elite}` and sat open 48 days with that block evaluated by nothing.

## What each level RECURS ON — and why no scale has a catalogue door

**Read this before proposing a catalogue door for any scale.** Added v0.242.3, when L2 and L3 still
had catalogue doors (v0.301.0 removed both, below), after an agent enumerated the doors, found two,
and filed the asymmetry as a probable defect — twice, in one
session, the second time after a blind reviewer had already corrected the first attempt. The
reasoning existed; it was not on this page.

A level's unit is one diverge→converge cycle that **emits** something and **recurs** on something.
The shape is uniform; the trigger is not, and the trigger is what decides whether a door is possible.

| scale | the inquiry emits | recurs on | entered by |
|---|---|---|---|
| L0 | a WHY (once), and Just Causes (plural) | drift | founding; there is one purpose |
| L1 | triggers | **a decision** | an event offer when a strategic decision arises: `/wardley-map` after gameplay, or `/diamond-progress` when an L0 records `state_purpose` (v0.243.0) |
| L2 | a map of the opportunities under one outcome, and a target re-chosen as it learns | **an outcome** set by its L1 | the L1→L2 spawn: `/ost-builder` offers an L2 on an outcome no L2 maps (v0.301.0) |
| L3 | a front runner, or "none works" | **a target** chosen by its L2 | the L2→L3 spawn: `/ost-builder` offers an L3 on a target no L3 works (v0.301.0) |
| L4 | an increment; a closed session | **per increment** | an event offer when an increment is ready to build: `/preflight` passing on a solution (v0.243.0) |
| L5 | a launch | **a release categorised as a major launch** | the L4→L5 spawn (v0.232.0) |

**NO LEVEL RECURS ON A PILE, SO NONE HAS A CATALOGUE DOOR (v0.301.0, DL-1367; ruling C).** L1, L4 and L5 recur on events (a decision, an increment, a categorisation). L2 and L3 recur on their parent's decisions: an L2 on each outcome its L1 sets, an L3 on each target its L2 chooses. From v0.217.0 to v0.300.0 both were drawn from a pile of records (an L2 per scored opportunity, an L3 per top-ranked leaf), which ruling C reversed: the opportunities are one map under the outcome, and the solutions one set under the target.

**BUT EVERY SCALE MUST BE ENTERABLE, AND THAT IS THE HIGHER RULE (v0.243.0).** The founder's
principle, stated when this page was found to leave L1 and L4 unreachable: *"If there's no way to
progress into and out of all or any of the diamonds, the model is wrong."* No pile means no
catalogue door; it does not mean no entrance. **A scale that recurs on an event is entered by an
EVENT OFFER**: the skill that is running when the event happens offers to open the cycle, names
what the cycle is on, and records one line if it is declined. L1's event is a strategic decision
(`/wardley-map`, and `/diamond-progress` when an L0 records `state_purpose`); L4's is an increment ready to
build (`/preflight`); L5's is a release categorised as a major launch (`/launch-tier`). Until
v0.243.0 L1 and L4 had only a sentence saying they would be spawned, and no skill that did it:
in dogfood full-ladder runs 6 to 20 neither was ever created, including three runs in which L0
reached define. **A route that is documented and never fires is no route.**

**Every entrance in the table passes through its scale's entry lock** (Spawning Rules, Entry locks,
v0.245.0): a door or event offer is made only once the parent has established what the child builds
on. Being enterable and being locked are both required; v0.243.0 got the first and dropped the second.

**Every product has some kind of delivery**, so L4 is never optional. Its form follows the product
type, as the Evidence gate's L4 rows already say: tested code for software, reviewed and accessible
content, passing evals for an AI tool, a documented and repeatable step for a service.

**L1 SPECIFICALLY, because its files DO carry id-bearing records and that is the trap.**
`landscape.yml#components[]`, `landscape.yml#climatic_predictions[]` and `doctrine.yml#doctrine[]`
all have ids, and none of them is a proposal awaiting a decision to work on it. Wardley separates
them himself: doctrine is *"universally applicable... Don't pick and choose, apply them all"* —
a class you apply in full, not a menu; climate *"will apply to you regardless of your choice"*, so
it has no producer and **must not be given a diamond**, which would invent a maker for something the
world makes. Gameplay is the one Wardley output that IS a proposal — and he states the gameplay and
doctrine sets are **open**, so it is a library you choose FROM, not a project backlog you draw DOWN.

**ONE DIAMOND TYPE, AND L1 CARRIES A TRIGGER SET (founder ruling 2026-11-12, "Triggers on L1
only").** The table above says L1 emits triggers; this is what that means and where they are kept.
Team Topologies' second edition says the most important thing in designing an organisation is *"not
the shape of the organization itself but the decision rules and heuristics used to adapt and change
the organization as new challenges arise; that is, we need to design the design rules, not just the
organization"* (Skelton & Pais, ch. 8). Wardley's strategy cycle is looped, not finished, and
reaches the same place. So what an L1 produces is a set of triggers, not a state. Each trigger has
three parts: the event, stated so someone who was not there can check it (`when`); what the L1 then
does, the decision it takes again or the child cycle it offers (`then`); and, where one is known,
what else would produce the same signal and has to be ruled out first (`rule_out`; the book's own
example is a slower delivery cadence that may be accrued technical debt). State the event as the
limit that matters, not as a size: the book puts the real limit at *"the limit on cognitive capacity
to handle changes to the system in an effective way"*, not at headcount. The set is kept on the L1
diamond as `triggers` (`schemas/diamonds/active.schema.json`), written by `/mycelium:wardley-map`
step 9 and listed on every run of `scripts/check_scale_occupancy.py` (`/mycelium:diamond-assess`
step 2c). It is listed mechanically because the authors name the detection problem: *"it's often
difficult to have the required organizational self-awareness to detect when it's time to evolve."*
The listing cannot tell whether an event has happened; a person reads that. Trigger sets are on L1
only: the other scales recur on their parent's decision or on an event a skill already offers (the
table above). The chapter's support is author assertion and practitioner narrative, not measurement,
so the triggers it lists (software too large for one team, a slower delivery cadence, many business
services relying on a large set of underlying services) are examples to adapt, not a shipped default.

**WHY THERE IS NO CONTAINER TYPE.** The candidates behind the ruling argued for two object types:
a container that carries triggers and never closes (L1), and a unit that closes (every other
scale). That is the distinction Team Topologies' second edition added after typing its *"platform
grouping"* as a team type had *"caused some inadvertent confusion"*. The founder ruled for one type,
with the trigger set on L1. The record behind the ruling shows three things. (1) A container type
changes four things at once: the noun, the rendering (`/mycelium:diamond-render`), the composition
rule, and the count ("six scales"). The book shows the cost of doing it by halves: it redrew its
figure with a dotted line and kept the old count, *"but we'll still refer to them as the four team
types."* (2) The general container is announced in the source and not developed: *"In a future book,
we expect to expand this idea further,"* so the source gives no rule for how containers nest or how
many levels there are. (3) What the container was for, the rules under which the units below open
and close, is what the trigger set carries, on the one scale that needs it. L1 still recurs on a
decision, is entered by an event offer, and records its decisions like every other scale.

**L4 SPECIFICALLY.** No canvas schema carries an id-bearing record for a delivery increment:
`gist.yml#steps[]` and `#current_tasks[]` have no `id`, and GIST belongs to L3 in any case. L4's own
theories supply no catalogue — DORA measures a continuous stream, OWASP supplies checks, SOLID
supplies design rules. An increment is decomposed from the solution above it, not selected from a
pile. **What L4 was missing was a promotion trigger, not a door**: the `four_risks` gate fired and
nothing consumed its result to open the L4. Closed in v0.243.0 by the event offer in `/preflight`,
which is where `leaf-lifecycle.md` Phase 8 had always said the delivery diamond is spawned.

*Sources: Wardley (doctrine/climate/gameplay as quoted); Cagan (four risks as the discovery exit);
Lauchengco (release categorisation); Forsgren (DORA as stream measurement); Rother (target before
work). The per-level table is the consolidated reading recorded by a consumer project after reading
the books, three adversarial rounds and founder correction.*

## Spawning Rules

**A record and a cycle are different objects (v0.217.0).** An opportunity in `opportunities.yml` is a record; an L2 diamond is a cycle of work on it. Scoring, evidence and a resolving `rolls_up_to` make a good record and open nothing. A cycle is opened by a spawn from the parent (below), never from a catalogue (v0.301.0): `/ost-builder` offers an L2 on an outcome its L1 has set and an L3 on the target its L2 has chosen. Both doors open only when the scale's entry lock holds.

### Entry locks: each scale opens on what its parent has established (v0.245.0)

**Two questions, never answered with each other.** ENTRY: what must exist above a child before it opens. SPEED: once open, how fast it moves. The founder's model is a dependency tree — *"It might be unwise to build a strategy unless you have a purpose. It would be unwise to start looking into opportunities without knowing who to reach doing what (L0+L1). And so on."* — and the speed ruling of v0.243.0 (*"a child of the same L can progress faster than the parent"*) is about SPEED only. Between v0.217.0 and v0.243.0 every door offered its cycle regardless of the parent, which answered ENTRY with the speed ruling: every scale could open at once, and nothing stopped a user building the wrong thing straight away. An end-to-end dogfood run shipped a release over 31 commits under an L0 in discover.

| Child opens | when the parent has established | Read from | Source |
|---|---|---|---|
| **L1** Strategy | a stated purpose: who it is for and why (provisional; L1 may revise it) | `purpose.yml` `why` (3+ words) and `who` (or `target_users`) | Wardley p12; Cagan, *Empowered* p113-118 |
| **L2** Opportunity | the L1 lock, plus **a strategy** (v0.247.0): a live L1 diamond on its strategic decision, a North Star, and the landscape the choice is made against; and a desired outcome, derived from that strategy, naming the North Star it serves. A learning goal is enough to start | a live L1 with `object_ref`; `north-star.yml` `metric`; `landscape.yml` `components`; `opportunities.yml` `desired_outcome.metric` and `north_star_input_ref` | Gilad, *Evidence-Guided* p43; Wardley p12; Cagan, *Empowered* p113-118; Torres, *CDH* p27, p44-47 |
| **L3** Solution | the L2 lock, plus a chosen target opportunity with evidence behind it (anecdotal or better, with the source it came from), worked in **a live L2 diamond on that opportunity** (v0.247.0). The choice is reversible | the diamond's `object_ref` (or its L2 parent's) resolves to an opportunity with `provenance.evidence_type` and `evidence_sources`; at entry it must be open and, with several roots, name one in `rolls_up_to` | Torres p101-107; Gilad, *Testing Product Ideas* p9 |
| **L4** Delivery | the L3 lock on the L3 it delivers, plus that L3's evidence at **medium confidence or higher**: `data-supported`, `test-validated` or `launch-validated`. The bar rises with cost and risk | the L4's `parent` (or the L3 with the same `object_ref`), and the best of its `evidence_type` and the evidence on the solution it builds: `provenance.evidence_type`, or a `validated` riskiest assumption as test-validated (v0.253.0) | Gilad, *Evidence-Guided* p158-159; *ICE Done Right* p14 |
| **L5** Market | the L4 lock on its parent L4, that L4 shipped, and launch data: usage, feedback or movement in the target metric | the L5's `parent`, and `launch_data` on that L4 or the L5 | Gilad, *Evidence-Guided* p123 |

**Code sits inside the chain.** New source files are written under an open L3 (build to learn), L4 or L5 whose lock holds — the discovery gate's second stage reads it. An L3 opened straight after `/mycelium:start` does not qualify: the interview leaves a purpose and nothing else.

**Artefacts at L1-L3, a confidence band only at L4 and L5, and why.** Every source read orders the levels top-down (Wardley p12, Cagan p113-118, Torres p27, Gilad *Evidence-Guided* p43), and none locks the upper levels on a score: Torres works the tree "bottom-up … evolving the entire tree at once" (p35) and has strategy emerge from discovery decisions (p101); Wardley's purpose changes as you act (p32). Gilad's numbers are for ideas only, and he calls the ICE scores themselves "meaningless — they're just a way to compare ideas" (*ICE Done Right* p4). So the lock at L1-L3 is that the parent's artefact EXISTS, and the only numeric lock is the Confidence band where Gilad puts it, before delivery and launch. ICE ranks; it never unlocks.

**The locks are mechanical.** `scripts/scale_locks.py` is the one place they are defined. `hooks/scale-lock-gate.sh` refuses a write to `diamonds/active.yml` that OPENS a diamond (a new id, a rescaled one, or one moved back into the active list) whose lock does not hold, naming what is missing; the discovery gate refuses new source files outside a held chain; `scale_locks.py --check` reports every open diamond (canvas-health reads it); `--can-open <scale>` answers the doors. **Override:** only the user can open a diamond past its lock, with one line per diamond in `.claude/state/scale-lock-ack`: `<id> <scale> <YYYY-MM-DD> <their own words>`, valid for that id at that scale only (guarded state: the agent writing it gets an ASK).

**Once open, a diamond moves at its own speed.** A child records its own decisions on its own gates and may be ahead of its parent; the parent stays active while children execute. **Findings flow upward**: a child may revise its parent (Torres p35, Wardley p32), and a parent revised under an open child marks the child for a re-check at its next `/diamond-assess`, it does not close it. **What entry means once a diamond is open:** the open-opportunity check applies at entry only, so an opportunity marked `addressed` after shipping re-locks nothing. What an open delivery cycle must still have to carry NEW source files is its chain: a purpose, an outcome, a target with evidence. **Diamonds opened before v0.245.0** are never blocked on edit, and `--check` lists any whose chain does not hold; such a diamond cannot carry new source files until the missing artefact exists or the user acks it.

**A parent diamond at every rung, and no scale is skipped (v0.247.0).** L1 opens under a live L0, L2 under a live L1 with its artefacts, L3 under a live L2 on its opportunity, L4 under its L3, L5 under its L4. Founder, 2026-09-24: *"How can a product exist without a strategy? It makes no sense."* Until then the desired outcome, which lives in L2's own file, stood in for the whole of L1, so no E2E run ever opened an L1, and `solo_hobby` projects skipped it by rule. **A small strategy is still a strategy**: for a hobby it may be one North Star line, one landscape component and one decision, but it is written down before opportunities are.

### The decisions on record say what work a diamond may carry (v0.246.0)

**The entry lock says a cycle may exist; its decisions say what work it may carry.** Code is built once a diamond has recorded **`commit_to_build`**, through Four Risks and Privacy (privacy by design). Real people meet it in **Deliver**, after Develop->Deliver has passed Security, Privacy and Service Quality. These are the matrix's own L3 and L4 gates (L5: Security at Develop->Deliver); nothing new is required, only that the work cannot walk around them. E2E dogfood run 10 on 0.245.0 had an SMS app holding staff phone numbers and private link tokens built, put live at one site and rolled out to a second, under an L3 still in define with every gate pending and no threat model or privacy assessment: the gates existed and were never reached because the phase never moved. **Build to learn is an evidence bar, not a safety bar** (founder, 2026-09-24: "Even a prototype should follow best practices, even if it is only a pilot").

**An L3 delivers to LEARN; an L4 delivers to EARN** (v0.257.0). When the L3's riskiest assumption can only be answered by real use (an alpha, early adopters, a live trial at a pilot site), the L3 records its own `release` for its learning build and runs the test there: Cagan's live-data prototype, Gilad's early adopters and alpha, Patton's build to learn. It is bounded: the L3 reaches real people only with an exposure record (`exposures[]`: audience, until, channel; v0.296.0, and since v0.307.0 the only record of it: the old `learning_delivery` field is not read, and `scripts/migrate_phase.py` moves it), a named and opted-in audience, an end date, and the means of reaching them, and only through Security, Privacy and Service Quality. The means follows the product type: for web software, infrastructure as code for an environment that can be torn down (founder, 2026-09-25: the infrastructure a learning delivery needs belongs in the L3); for courseware, a pilot cohort on an existing platform; for a service, by hand; for an AI tool, its evals and a few opted-in users. These are examples, not a rule per type: a concierge or hand-run test is a means for any product (Gilad places the concierge test in the same Tests stage as early adopters and alpha; Cagan lists it among discovery techniques). Past `until`, the build stops counting as exposed: record the verdict, extend with the audience's agreement, or deliver through an L4. The verdict of the learning delivery is the medium-confidence evidence the L4 opens on. **Only the verdict of a learning delivery counts (v0.258.0):** the L4 lock also requires the L3 released (or closed) with its exposure record. A pass from a test run before the L3's `release` is evidence, and it does not open an L4: the people it reached never went through Security, Privacy and Service Quality. E2E run 41 scored a hand-run trial at a real site with its L3 in develop and the backup approver timed without being told; one recorded verdict would have opened the L4, and only the builder's own judgement held it back. After such a pass the next item keeps proposing the L3's `release`. **The L3's bars rise with its decisions (v0.259.0):** it sets its target on a real problem, commits to build once its lightest test is named, releases once the prototype has met users, and its confidence threshold is its exit bar (`confidence-thresholds.yml#L3`). Applied at entry, that threshold held E2E runs 42-43 in discover through four no-code tests and three in-world months. The L4's threshold is its exit bar too (v0.261.0): its lock admits it on the L3's verdict, and E2E run 47's first L4 sat at 0.15 against 0.7 because the threshold was read again at its first transition. The next item proposes the L3's `release` (`deliver-l3:<l3>`; persisted ids keep their old word, DL-1372 V3) while its named test waits on real use. In 21 E2E runs only one L3 ever reached Deliver; 0.256.0 moved the test into the L4 on a misdiagnosis and is reverted.

- **Mechanical:** the discovery gate's second stage refuses new source files unless an L3/L4/L5 whose chain holds has recorded `commit_to_build` (committed to build or released) with Four Risks and Privacy passed; `hooks/exposure-gate.sh` refuses a deploy, publish or remote pull-and-restart the agent runs unless one is in Deliver with Security, Privacy and Service Quality passed. Gate outcomes are read from `theory_gates_status`; a gate the diamond never recorded is not passed.
- **Rule, where no hook can see:** a deploy the USER runs. Operating contract rule 14 and `/mycelium:preflight` carry it.
- **The full gate set, not a sample (v0.247.0).** Committing to build needs every gate the matrix requires on `set_target`, `start_experiment` and `commit_to_build` for that scale; releasing adds `release`'s. 0.246.0 read two, and E2E run 11 wrote a new L3 straight into develop with exactly those two marked passed and four others pending. `n/a` counts for a gate that genuinely does not apply, never for Security or Privacy.
- **Security and Privacy need their record, not a status word (v0.247.0).** Security counts as passed only with a threat model on the canvas (`threat-model.yml` `threats`; the L3 criterion is "STRIDE threat model completed"), Privacy only with a privacy assessment (`privacy-assessment.yml` `last_assessed`, `data_inventory`, and since v0.331.0 all seven `principles` judged with `evidence`). **Since v0.331.0 a pass on Service Quality and Explainability needs its record too**, while `n/a` stays legal for both: Service Quality all 15 `principles` in `services.yml` judged with `evidence` (`n/a` with a reason counts), Explainability a `services[].xai` block with the tier at an L3 and a verdict for each stage at an L4 or L5, asked only when AI components are detected. Each bar is the one its skill's own text sets (`scripts/_assessment_lib.py`); until 0.331.0 the Privacy gate passed on a date and an inventory with every principle unjudged, and the other two on the status word. A Service Quality check scoped to one exposure is recorded on that exposure's `gates_basis.service_quality` and read before `services.yml`, to the same bar (founder ruling 2026-11-12).
- **A decision leaves a record and passes its gates (v0.248.0).** The scale-lock gate refuses a write that records a decision unless the matrix's required gates for it are passed; since v0.306.0 the move is the decisions it records, so those entries are its record (`progression_history` is kept for readers and no longer required, v0.307.8); `scripts/scale_locks.py` holds the matrix as one table that the code, exposure and phase-move checks all read. Parking and killing are free. **A recorded decision stays recorded (v0.309.1, DL-1374):** a diamond does not move back; the gate refuses a write that removes a recorded decision or changes its name or date, and a loop iterates by appending (DL-1373).
- **A diamond is born with no decision recorded (v0.247.0).** The scale-lock gate refuses a new diamond written with decisions; they are recorded through `/mycelium:diamond-progress` and their gates.
- **The scale-lock override waives the chain, never a decision's gates.** Only `delivery-skip-ack` (the user declares the work untracked) lifts both, and since v0.293.0 only for the paths it `covers`, for releases only when it says `releases: true`, until it `expires` (30 days by default), with every use logged (founder ruling DL-1364).
- **The override never waives WHAT an L4 delivers (v0.288.0).** An L4 with no L3 behind it must still name the solution it delivers in `object_ref`, even an untested one. The override may waive the L3 and its evidence, which is the user's call to ship an untested bet; it cannot waive the bet. The dogfood L4 shipped five months of releases on an override with no L3 and nothing named; founder, 2026-09-29: *"We can't create a delivery of something we don't know what is."*
- **An L2 maps one outcome and targets one opportunity; an L3 is that target and its solutions (v0.300.0, DL-1367).** The L2's `object_ref` names a `desired_outcomes` id and its `target` the opportunity chosen by comparing siblings (a re-choice goes in `target`, and the old one is appended to `targets`). The L3 names the target; its set is the live solutions under it, and at `commit_to_build` it names `front_runner`. The L4 delivers a named solution from the set, and its lock reads that solution's evidence and failed assumptions alone: a sibling's verdict neither opens nor blocks it. An L2 on one opportunity, or an L3 on one solution, was read through a translation until v0.307.0 (the opportunity as the target, its `rolls_up_to` as the outcome, the solution as the front runner); since then it is not read, and the next item offers `scripts/migrate_phase.py`, which records the new shape, before any door that would ask again for a choice the old record holds.
- **A diamond records the decisions it makes (v0.303.0, DL-1368).** `decisions: [{decision, on, gates, ruling}]`: set_target, start_experiment, commit_to_build, release, close (an L0: state_purpose, review). Where a diamond is, is read from them (define -> develop needs both start_experiment and commit_to_build). **Since v0.306.0 the recorded `phase` is not read at all**: a diamond with no decisions is in discover, and a release needs an exposure record (no fallback to Deliver). Adding a decision is judged as the move it makes, and the decision entry is that move's record. `scripts/migrate_phase.py` rewrites a project's phase history as reconstructed decisions, shown first and written on request.
- **A diamond is born with its scale's gate set** (`engine/theory-gates.md`, Quick Reference). The run-10 L3 was initialised with the L0 set, so it had no Security or Privacy entry to pass.

**What the locks cannot do.** They check that the parent's artefact EXISTS, not that it is true: an evidence type and a source are fields an agent can write. The L3 lock therefore asks for a named source as well as a type, which makes an invented one visible in review; the truth of evidence stays with the evidence gates and the human.

Diamonds spawn child diamonds, each through its lock above:

- L0 spawns L1 when purpose is stated and a strategic question arises (the event offer: `/wardley-map`, `/diamond-progress`)
- L1 spawns L2 when it sets a desired outcome that no L2 maps (`/ost-builder`, v0.301.0)
- L2 spawns L3 when it chooses a target that no L3 works, with evidence behind it (`/ost-builder`, v0.301.0)
- **Each of these three is also proposed as the next item** (v0.255.0) once its lock holds and nothing at that scale is open (`door-l1:<l0>`, `door-l2:<l1>`, `door-l3:<l2>`). The skill offers above fire only when the agent runs that skill; the next item fires on the state. A door counts as wired only when a test asserts it is proposed in the state where it can open, and not before or after (`tests/python/test_ladder_walkthrough_l0_to_l5.py`).
- L3 spawns L4 when an increment is ready to build and the L3 is at medium confidence (the event offer: `/preflight`; since v0.254.0 the next item proposes it as soon as the L4 lock holds, because under test-first the L3 enters develop before its test raises the evidence). Since v0.257.0 that evidence comes from the L3's own learning delivery, which the next item proposes first
- L4 can spawn sub-L4 diamonds for complex features requiring their own discovery
- **L4 spawns L5 when a release is categorised as a MAJOR LAUNCH on the project's own release scale** and launch data exists (v0.232.0, written by `/launch-tier`). **A product's first release to its market counts as the top band** (founder, 2026-09-25): with no release history there is no scale to categorise against, and the first launch would otherwise never reach L5. Since v0.254.0 the next item proposes `/launch-tier` when an L4 ships
- L5 feeds the existing L2 when market feedback reveals new opportunities: they join the map of the outcome they bear on, and the L2 may re-target (v0.302.0, DL-1367; until then L5 spawned a new L2)

**The L4→L5 edge was missing until v0.232.0, and its absence is why L5 never opened by itself.** Every
other rung had a spawn; the top one had only an exit (L5→L2) and no entry, so an L5 could be created
only by hand. The trigger is Lauchengco's, and it is mechanical rather than temporal — *"The
distinctions between a minor release and a major launch are really important... what does or doesn't
get done flows from how releases are categorized"* — so the categorisation `/launch-tier` already
makes IS the trigger. It was being made and nothing acted on it.

**Entry lock: launch data from the shipped L4** (Entry locks table above). Until v0.245.0 the L5 could
open with its entry condition "explicitly unmet", which made it the one scale whose lock was optional.
**Product/market fit is what the L5 works toward and measures** (Cagan), with Ellis's Must-Have Survey
typed on the diamond as `pmf`. **`band: not-yet-measurable` stays a first-class answer about PMF** —
below a real sample a percentage is not a percentage, and a manufactured 40% is theatre — but it is no
longer a way in: the launch data (usage, feedback, metric movement) must exist at any n. **Major launch
means the top band of YOUR scale**; a project with no release history has no scale, so it cannot
categorise and this cannot fire.

**One open L5 at a time.** L5 recurs on the market, not on the release: a second L5 for a later launch
splits one market question across two records. Add the release to the open one.

**Constraints:**
- Parent diamond remains active while children execute (smooth flow)
- Child diamond outcomes feed back into parent diamond evidence
- L5 Market feedback returns to the L2 that maps the outcome it bears on (the learning loop)

## WIP Limits (single source of truth)

Two limits apply: a hard ceiling per scale and a working WIP limit per scale.

**Hard ceiling per scale** (architectural maximum — advisory, not gate-enforced):

> **Enforcement is advisory.** `/diamond-progress` surfaces these ceilings but does not currently block an over-ceiling spawn. `Gated by:` a spawn-time count-and-block gate in `/diamond-progress` (count active diamonds per scale vs ceiling, block + suggest park candidates) — not yet built. Until then the ceiling is a convention the agent and team hold, not a hard stop.

| Scale | Max active | Rationale |
|---|---|---|
| L0 Purpose | 1 | A product has one purpose |
| L1 Strategy | 3 | Multiple strategic experiments are valid (e.g., Wardley + Team Topologies + Market) |
| L2 Opportunity | one per outcome | **Enforced when an L2 opens** (v0.302.0, DL-1367 R3): an L2 maps the whole opportunity space under one outcome |
| L3 Solution | one per target | **Enforced when an L3 opens** (v0.302.0, DL-1367 R3): its ideas are compared inside it, about three (Torres p118; advice, not enforced) |
| L4 Delivery | 10 | Hard ceiling — never exceed even briefly |
| L5 Market | 1 | One open L5 at a time (above); a later launch is a decision on it |

**Working WIP limit per scale** (recommended for healthy flow — exceed only with explicit rationale):

| Scale | Working WIP | Rationale |
|---|---|---|
| L0 Purpose | 1 | Always 1 |
| L1 Strategy | 1 | Focus one strategic bet at a time |
| L2 Opportunity | one per outcome | As above: the breadth is in its map, not in parallel L2s |
| L3 Solution | one per target | As above; compare about three ideas inside it |
| L4 Delivery | 2 | Maximum 2 active L4 delivery diamonds. If both are blocked, resolve blockers before starting a third. Prevents context-switching overhead. |
| L5 Market | 1 | One launch at a time |

**Why two limits**: the hard ceiling prevents architectural collapse; the working WIP enforces healthy flow. Working WIP can be temporarily exceeded under documented exceptions (e.g., a hotfix L4 alongside an in-progress feature L4), but the hard ceiling never moves.

## Regression Rules

When evidence invalidates a higher-level assumption, regress:

- If L4 Delivery reveals the L3 Solution is wrong -> the L3 iterates: another `start_experiment`, or a re-chosen front runner with another `commit_to_build` (DL-1373)
- If an L3's ideas all fail, or its testing shows the target is misframed -> revise the L2's map and re-target; the L3 closes as `retargeted` in the same write (v0.302.0, DL-1367 R2; Torres p34-35, p164)
- If L2 research reveals the L1 Strategy is flawed -> the L1 re-targets, recorded by appending; the decisions it has on record stay (DL-1373, DL-1374)
- If L5 Market feedback reveals the L2's target was wrong -> the L2 revises its map and re-targets (v0.302.0; until then a new L2 was spawned)

**Regression triggers** (what signals that the parent must iterate):
- User testing contradicts value assumption (Cagan four risks)
- Metrics don't move after delivery (North Star input metrics flat)
- Market feedback contradicts positioning (Lauchengco win/loss)
- Security incident reveals design flaw (OWASP)
- Assumption test fails after delivery (Torres)

**Regression protocol:**
1. Document what was learned in `.claude/memory/product-journal.md`
2. Archive, do not delete, the invalidated diamond's artifacts in canvas
3. Mark the diamond's confidence as decreased with evidence citation
4. Return to the parent diamond, which iterates by appending (a new experiment, a re-chosen front runner, a new target); it does not move back, and no recorded decision is removed (DL-1374)
5. Update all affected canvas files with the new evidence
6. Log the regression decision in `.claude/harness/decision-log.md`
7. Never treat regression as failure -- it is the system working correctly

**Anti-pattern: Regression Avoidance** -- Refusing to regress because of sunk cost. If evidence says the assumption is wrong, the evidence wins. See `../harness/anti-patterns.md`.

## Smooth Flow

Optimize for flow across diamonds:

- **WIP limits**: Per the WIP table above. Working WIP is 1-2 per scale; hard ceiling is higher (see WIP Limits section). When in doubt, focus.
- **Pull, don't push**: Start new diamonds only when capacity allows.
- **Small batches**: Prefer many small diamonds over few large ones.
- **Unblock first**: If a diamond is blocked, resolve the blocker before starting new work.
- **Minimize handoffs**: Same agent/team should own a diamond from its first decision to its `close` when possible.
- **Scope flexing with MoSCoW (DSDM)**: When a delivery timebox is exceeded, flex scope — cut Could/Won't items before compromising Must/Should. Never cut quality to meet a deadline; cut scope instead. See `/gist-plan` for MoSCoW tagging of steps.

## Decisions Require Theory Gates

Recording a decision is not automatic. Each decision must pass its theory gates. **Which gates, at
which scale, is in one place: `theory-gates.md`'s Decision Matrix**, written out from
`scale_locks.DECISIONS` and compared with it on every push (`check_gate_set_drift.py`). It is not
copied here: every gate-set drift this project has had began in a copy.

| Decision | What its gates ask, in short |
|------------|-----------|
| `set_target` | the target is real, chosen from options, on evidence from outside the team |
| `start_experiment` | the domain is classified and the lightest test is named |
| `commit_to_build` | the risks are assessed and the design protects privacy |
| `release` | what reaches people is secure, private and of service quality, on an exposure record |
| `close` | the Definition of Done is met, with a BVSSH check |
| an L0's `state_purpose`, `review` | the purpose is grounded and its biases examined |

See `theory-gates.md` for detailed gate criteria per scale.

## Diamond State Tracking

Every diamond maintains:

```yaml
id: [unique identifier]
scale: [L0-L5]
decisions: [the record of where it is, one entry per decision: {decision, on, gates, ruling}]
phase: [optional label for people reading the file; not read since v0.306.0]
state: [killed | parked | archived | retargeted, when closed without completing]
confidence: [0.0 - 1.0]
parent: [parent diamond ID or null]
children: [list of child diamond IDs]
created: [timestamp]
last_updated: [timestamp]
evidence: [list of evidence references]
blockers: [list of current blockers]
definition_of_done: [outcome-based done-criterion, set at birth — see below]
in_scope_paths: [L4 only: the folders the work may write to; [] is "no hold"; written with `commit_to_build`, put to the person, read by hooks/scope-gate.sh (v0.324.0)]
theory_gates_status:  # by gate (theory-gates.md); each decision needs the gates the matrix names
  <gate>: [pass | pass-with-risk | fail | pending | n/a]   # the schema rejects any other word (it also takes `passed`, `not-applicable`, which the gate checks read)
```

Update state on every significant action. State is the source of truth for what the agent should do next.

### Definition of Done (outcome bar, per diamond)

Every diamond carries an explicit, **outcome-based** `definition_of_done`, pinned at birth — *a change in human behaviour that creates value* (Seiden), not "the feature shipped." Without it the bar defaults implicitly to the harshest, least-controllable outcome, which is both wrong for validating purpose and a demotivation engine. Set it with `/mycelium:define-done` (problem-first Socratic sequence); retrofit when missing. Distinct from the per-feature agile quality checklist run by `/mycelium:definition-of-done` at Deliver→Complete.

```yaml
definition_of_done:
  outcome:   "<what changes, for WHOM — a behaviour, not a feature>"   # required; problem-first
  signal:    "<the ONE observable thing you'd see them DO>"            # required; OMTM
  kind:      leading | lagging | mixed                                        # defaulted by scale (lead-low / lag-high)
  threshold: "<a target IF one genuinely fits>"                       # OPTIONAL — numbers not mandatory
  rolls_up_to: "<parent diamond id + parent outcome>"                 # child diamonds; contribution-not-summation
  kill_criterion: { state: "...", date: "YYYY-MM-DD", premortem: "..." }   # state+date, pre-committed via pre-mortem
  provenance: { source_class, validated, captured_at }
```

**`close`** passes only when the diamond's DoD `signal` is met. **When its `kill_criterion` fires instead** (the *invalidation criterion*: state+date, with evidence), the work was shown wrong, and the person chooses (v0.339.0): **adjust** it (`/mycelium:diamond-progress pivot`), so that it lives on in a changed shape with a new bar and its own test, or **kill** it. Until v0.339.0 a fired criterion could be recorded as `close`, and an L3 closed that way with no verdict written opened an L4 on the idea that had just failed. A child is done only when its outcome **rolls up** to move the parent — contribution, not summation. Full design + evidence grades: https://github.com/haabe/mycelium/blob/main/docs/definition-of-done.md ; per-scale defaults + the question sequence: `${CLAUDE_PLUGIN_ROOT}/skills/define-done/SKILL.md`.

## Diamond Lifecycle Management

### Diamond States
- **active**: Currently being worked on or recently progressed
- **blocked**: Waiting on dependency, evidence, or decision (document the blocker)
- **completed**: The Definition of Done was **met, with evidence** (`completed_at` + `dod_verdict`, written by `/diamond-progress` Step 9b into `completed_diamonds`). Canvas data preserved.
- **parked**: Paused until its `resume_conditions` hold (`/diamond-progress` park). It stays in `active_diamonds`. A park pauses the question and takes nothing down: an exposure record of something already live (`started`, or `reconstructed: true`, and no `ended`) goes on covering it at the release gate and is still reported on (v0.338.1).
- **archived**: Work that **STOPPED without meeting its bar** — deliberately paused, superseded, or no longer tracked. Canvas data preserved. Removed from active tracking.

  *Until v0.230.0 this single state read "Completed or deliberately paused", putting two opposite outcomes in one bucket. With them merged, nothing downstream could tell work that MET its bar from work that merely stopped, so compliance with completion was unverifiable by construction — the count of finished cycles and the count of abandoned ones were the same number. `check_scale_occupancy.py` had been reading a `completed_diamonds` key that no schema defined and no skill wrote, so it counted zero completions at every scale no matter what shipped.*
- **killed**: Stopped for good, because it was **shown wrong** (its kill criterion fired, or its test failed and no adjustment is worth testing) or because it was **abandoned**. `killed_reason` says which. Being shown wrong at a point agreed beforehand is the plan working, not a failure. Canvas data preserved with "killed" marker.

### Stale Diamond Detection
**What runs, and what does not.** One mechanism proposes a diamond for a ruling: at session start, `scripts/next_item.py` (`_unassessed`) names an open diamond that has never been ruled on, or that has new evidence since its last ruling (a count of research notes and canvas evidence sources; a ruling recorded before 0.251.0 is compared by file times). A diamond with no new evidence since its last ruling is never proposed, however long it has stood. That is deliberate: the framework triggers on evidence, not on a date advancing (`scripts/check_confidence_managed.py`, "NO TIME THRESHOLD", dropped a 30-day threshold that missed the 20-day case it was built for). **No script measures how long a diamond has gone without a decision, and none checks whether a parent has stalled after its children closed.** The signs below are for a person, or an agent running the monthly cleanup, to look for by reading `diamonds/active.yml`; nothing computes them.

A diamond may be stale when:
- No decision has been recorded for two weeks or more, and no reason or blocker is documented (a month or more is the clear case)
- Its children are all complete but the parent has recorded no decision since

### Cleanup Process
1. Run `/diamond-assess`, and read each open diamond's last recorded decision against the signs above (the skill does not compute them)
2. For each stale diamond: decide to continue, complete, archive, or kill
3. **Complete**: DoD met — move to `completed_diamonds` with `completed_at` and a `dod_verdict` carrying `signal_observed` and `verified_by`. The schema rejects a completion without them, so this cannot be asserted in passing.
4. **Archive**: Stopped WITHOUT meeting the DoD — move to `archived_diamonds` in active.yml. Canvas data stays. Choosing archive over complete is a real answer; reaching for it because the verdict is awkward to write is the thing the split exists to expose.
5. **Kill**: Set `state: killed` on the diamond in active.yml, with `killed_at`, `killed_reason` and `learnings`; it stays in the file with its decisions. Log reason in decision-log.md. Canvas data stays with "killed" note.
6. **Never delete canvas artifacts** -- they're learning, even from killed work

See `../orchestration/operations.md` for full maintenance schedules.

## Human Actions at Each Decision

Each decision involves both agent and human actions. The agent executes skills and checks gates. The human participates through these actions (from AI Interaction Atlas's 23 human action primitives):

| Decision | Human Actions | Agent Actions |
|------------|--------------|---------------|
| (before the first) | **Provide-evidence**: share context, domain knowledge, existing research | Run /interview, /user-interview, /bias-check |
| `set_target` | **Validate**: confirm findings match reality. **Correct**: fix misinterpretations. **Prioritize**: choose the opportunity to pursue | Run /diamond-progress, /ost-builder |
| `start_experiment`, `commit_to_build` | **Approve**: accept the test, and the solution it supports | Run /assumption-test, /ice-score; /gist-plan once the test has passed |
| `release` | **Delegate**: hand off implementation decisions. **Review**: check solution design | Run /preflight, /delivery-bootstrap |
| `close` | **Accept**: confirm deliverable meets standards. **Escalate**: flag issues for re-work | Run /diamond-progress, /definition-of-done |
| Iteration (any) | **Override**: call for another experiment or a new target, with evidence. **Provide-evidence**: explain what changed | Run /diamond-progress to append the decision (DL-1373) |

**Key principle**: The human actions column defines what the framework EXPECTS from the human at each point. If the human is not performing these actions, the Cognitive Offloading Loop anti-pattern may be emerging.

**What is delegable at `release`** (the **Delegate**/**Review** seam above): not "hand off everything." Implementation decisions are delegated to the agent *up to the consequence line* — reversible, contained work is the agent's; the deploy decision, destructive/shared-state ops, and any no-standing tradeoff stay the human's. The authority map and the consequence rule (effective-reversibility × aggregate-blast-radius) live in `${CLAUDE_PLUGIN_ROOT}/harness/delegation-authority.md`. A human who delegates *past* that line is in the Cognitive Offloading Loop; an agent that acts *past* it violates behavioral-contract N9/N10.

*Source: AI Interaction Atlas (23 human actions), adapted for Mycelium's diamond model*

## Relationship to Other Methodologies

- **Disciplined Agile (DA)**: Mycelium's Cynefin-based domain routing + canvas-guidance project type classification IS DA's "Choose Your WoW" implemented for agentic development. The diamond engine adapts method to context, which is the core DA principle.
- **Feature-Driven Development (FDD)**: FDD's five processes (develop model, build feature list, plan by feature, design by feature, build by feature) map to the loop's decisions. Already covered by the diamond engine.
- **Kanban WIP Limits**: See the WIP Limits section above for the canonical table. The L4 working limit (2) is the most-cited example because L4 delivery work has the highest context-switching cost.
