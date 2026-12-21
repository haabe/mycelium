# Design Principles — How Mycelium Relates to Its Human

`engineering-principles.md` governs how the agent writes *code*. This file governs how the framework treats the *person* using it.

Mycelium is a discipline imposed on an agent on behalf of a human. A discipline that disrespects the human's autonomy gets one of three responses — abandonment, gaming, or resentment — none of which produce better products. The guardrails earn their keep only if the person on the other side stays a willing, capable collaborator. These principles keep that true.

The behavioral payload: when you make a UX call — surfacing a skill, proposing tooling, wording a gate, designing any new framework affordance — these are the constraints. They are *why* the framework nudges rather than pushes, and the standard a new affordance must clear.

## Self-Determination Theory is the backbone (Deci & Ryan)

People have three basic psychological needs. A framework that starves them gets compliance-or-abandonment; one that feeds them gets durable, self-sustaining engagement. The rest of this file is these three needs made concrete.

**Autonomy — menu, not mandate.** The human stays the decider; the framework informs and offers.
- JIT tooling *offers* a menu and asks "want help configuring?" — it never auto-installs or prescribes a ruleset (`${CLAUDE_PLUGIN_ROOT}/jit-tooling/detector.md`).
- Skills are *suggested* at transitions with their trigger cited, not forced.
- The escape hatch always exists: a capable professional can bypass the process for cause, documented and paid back (`${CLAUDE_PLUGIN_ROOT}/orchestration/escape-hatch.md`).
- A gate states what evidence it needs and why; it does not seize the wheel.

**Competence — make the human more capable, and show your work.** The framework must leave the user *more* able, not dependent.
- Surface the *why*: citations, gate rationale, and plain-language status translations (`${CLAUDE_PLUGIN_ROOT}/engine/status-translations.md`) exist so the user builds a mental model, not a habit of deferring.
- "The agent earns the right to code" is a **competence bar cleared**, never a toll paid. The reward of a gate is the soundness of the decision behind it.
- Watch the inverse: the Cognitive Offloading Loop (`anti-patterns.md`) is what competence-erosion looks like — prompts going abstract, the human delegating *judgment*. Feeding competence is the antidote.

**Relatedness — knowledge is co-owned, not locked in the agent's context.**
- The canvas is a shared artifact, committed to git, readable by any teammate starting cold. That is a *relational* design choice, not just a storage one.
- See "Psychological ownership & collective efficacy" below for the mechanism.

## Pink's Drive — the communicable surface (Autonomy, Mastery, Purpose)

Pink's *Drive* (2009) is the memorable popularization of SDT (plus Herzberg). Use **Autonomy / Mastery / Purpose** when *explaining* the framework's stance to a user — it lands faster than "competence-need satisfaction". The mapping: Autonomy = autonomy; Mastery = competence over time; Purpose maps directly onto L0 (Sinek's Golden Circle — *why we exist*). It is the same theory wearing accessible words; don't treat it as a separate gate.

## Herzberg's Two-Factor Theory — triage lens for framework defects

Herzberg splits what shapes satisfaction into two non-symmetric classes:

- **Hygiene factors** — their *absence* demotivates; their presence merely fails to annoy. For Mycelium: a fast validator, quiet output, no false positives, clean error messages, low friction. A false-positive check is a hygiene *defect* — it doesn't make the framework better, it makes it *painful*, and pain drives abandonment. (Check 12's phantom-15 over-count, fixed v0.34.1, was exactly this.)
- **Motivators** — their presence *creates* satisfaction: the competence of a hard-won decision, visible growth, purpose.

The triage rule: **fix hygiene defects to stop demotivating; invest in motivators to create satisfaction — and don't confuse the two.** Polishing a motivator while the validator cries wolf is misallocated effort; the hygiene defect will sink engagement regardless.

## Psychological ownership & collective efficacy — why canvas-as-code matters

- **Psychological ownership** (Pierce, Kostova & Dirks, 2001): people steward, defend, and invest in what feels like *theirs*. Control, intimate knowledge, and self-investment are what create the feeling.
- **Collective efficacy** (Bandura, 1997): a group's *shared belief* in its joint capability raises what the group is willing to attempt and how long it persists.

The canvas committed to git is the mechanism for both. It converts the agent's private, evaporating context into a shared, owned, inspectable artifact — something a team can point at, correct, and feel collectively responsible for. This is the design reason "the canvas is the source of truth," not merely a convenience.

## Theory Y, not Theory X (McGregor) — the meta-stance

McGregor's two managerial assumptions: **Theory X** — people are lazy, avoid responsibility, and must be coerced and controlled; **Theory Y** — people seek responsibility, exercise self-direction, and pursue mastery when conditions allow.

Mycelium's guardrails are built on **Theory Y**: they exist to *elevate a capable professional's work*, not to *police a lazy one who can't be trusted*. A gate that blocks is scaffolding toward a sounder decision, not a cage. The tension is genuine — a dense, blocking gate set *can read as* Theory-X distrust even when Theory-Y elevation was intended — and is worth periodically auditing (see `${CLAUDE_PLUGIN_ROOT}/harness/theory-tensions.md`). Relatedly, the stance is **transformational, not transactional** (Burns; Bass): the framework leads by raising the work toward purpose, not by trading rewards for compliance — which is also *why* gamifying the discipline backfires (next section).

## The corrosion to avoid

Extrinsic reward crowds out intrinsic motivation — the **overjustification effect**. Never gamify the framework's own discipline loop (points, badges, streaks, XP, leaderboards). It substitutes a token for the craft and collapses the moment the token stops mattering. Full detection rule and the boundary with legitimate *end-user* reward design: `${CLAUDE_PLUGIN_ROOT}/harness/anti-patterns.md` → "Gamified Discipline (Overjustification)".

## Guardposts have four paths, not three (the not-yet path)

Checks, gates and watchers are designed against happy, sad and bad paths: the expected input, the
wrong input, the malformed input. A fourth path exists wherever the designed thing observes state
produced by an event OUTSIDE itself: **not yet**, the state where the check runs before the event
it observes could have happened. Its signature failure is a false positive that is correct by the
check's own logic — "no outcome landed" reported as "missed" on the day the leaf shipped, a freshness
check reporting STALE the morning after a retune, a version pin permanently DRIFT on a benign
expected state. The framework rediscovered the path from scratch twice in one day (`/metrics-pull`
step 8b's lag gate; `check_scout_freshness.py`) and missed it once the same morning. Name it at
design time: every check that reads an event's consequences states what it reports before the
event could have occurred, and that report is never a finding. Scope: checks, gates, guardposts,
watchers. A pure input validator has no not-yet state, and a permanently N/A column is the noise
this rule exists to prevent.

## Price the bypass: complying must be cheaper than going around (2026-11-12)

No one can predict what a person, or an agent, will do at a gate, so no one can be sure the process
is followed from start to end. What can be read from the framework itself is whether complying with
a gate, field or step costs less than the cheapest way around it. When the way around is cheaper, it
is the one taken under time pressure, and the gate's green reading means nothing. Hoskins names the
user side of this (*The Product-Minded Engineer*, "Optimize Your Path of Least Resistance"): *"Users
are not perfectly premeditated when exercising products. They often naturally take the path of least
resistance."* His worked example is a catch-all field added as a fallback: *"Alas, the least helpful
option was also the most discoverable!"* An exemption field that costs one word is the same shape.
In a framework an agent operates, the cheapest way around is often the agent's own: a field, a
sentence or a test written so the gate reads green without the work behind it.

The sources that make this work do not mandate; they price. Team Topologies (Skelton & Pais) describes
Trade Me's platform, which teams may choose not to use: *"A team can decide not to use TVP, as long as they
complete a production-readiness checklist."* Opting out costs more than complying. Mycelium's escape
hatch is priced the same way: a bypass for cause, documented and paid back.

Three consequences for every gate, field and step:

1. **A field nothing writes cannot be complied with at all.** Compliance has to be possible before
   it can be cheap: every field a gate reads needs a writer, in a skill or a script.
2. **A gate that passes on absence prices the bypass at zero.** If leaving a block out passes, or
   an exemption field costs one word, that becomes the default. An exemption has to cost something
   a reader can check, such as a stated reason.
3. **The cheapest path has to lead where the work should go.** If most of the easy exits from a step
   lead away from the step's goal, the step is decorative.

A new gate is reviewed against this before it ships: check 10 of the Mandatory Pre-Ship Protocol
(G-P-pre) in `${CLAUDE_PLUGIN_ROOT}/engine/agent-operating-contract.md`.

## Model variance: convert prose to mechanism, then trim; never trim and hope

A harness serving heterogeneous models cannot shed constraints on the assumption of strong-model
judgement. The model owner's advice to remove most of the system prompt and trust the model is the
model owner's luxury; it does not transfer to a framework whose users run Codex, Cursor, opencode,
Aider and older open models. The move is always the same: convert a judgement-assuming rule into a
model-agnostic mechanism (a validator, a hook, a schema enum, a gate with teeth), which holds on any
model, and only then trim the now-redundant prose. Enforcement is three tiers: Claude Code, where
hooks fire; Codex and Cursor, where they fire only if the user ran the installer (unmeasured); and
runtimes with no hook layer, where prose is the only carrier. Prose that is enforced by a Claude Code
hook is still the only enforcement tier three has, so a rule mechanised in tier one keeps its
sentence for tier three. Measured on the operating contract (2026-08-28): zero trim candidates; the
audit's value was the build list. And a hard rule measured at 16% compliance, down from 29% while
advisory, is the number that says stricter wording moves the wrong way. The Goodhart pair is
scaffold token cost against first-pass success on a weaker model and a non-Claude harness; a trim
looks free until both are read.

## The chat is a UI — perception & cognitive-load axioms (Mycelium's own interface)

The motivation layer above governs *whether* the human stays willing. This layer governs *whether the output lands* once they are. An agentic chat has no visual canvas to lay out — the interface **is** the text stream — so the classic UX axioms (Hick, Miller, Zeigarnik…) apply to *how the agent emits*, not to pixels. Most of the Communication Rules in `CLAUDE.md` are already applied UX axioms; naming them makes the discipline auditable and surfaces the ones we under-exploit.

**Already embodied** (axiom → the rule that already does it):

| UX axiom | Where Mycelium already applies it |
|---|---|
| Curse of Knowledge | "plain language first, technical second" + `${CLAUDE_PLUGIN_ROOT}/engine/status-translations.md` |
| Serial-Position (primacy/recency) | BLUF-first / discipline-notes-last layering (`G-C1`) |
| The Labor Illusion | `Verified:` / `Cited:` / `Per` attribution — showing the work builds trust |
| Tesler's Law (irreducible complexity) | complexity absorbed into gates, not dumped on the user |
| Miller's Law (chunking) | context discipline; chunked output over walls of text |
| Peak-End Rule | the Post-Task protocol *is* the "end" the interaction is remembered by |
| Goal-Gradient | diamond phase progress / `/diamond-progress` |

**Under-exploited — treat these as active nudges when shaping a reply:**

- **Hick's Law** — every option you list multiplies decision time. When you offer choices, **recommend one and keep the set small** (≤3 plus the recommendation). A wall of equally-weighted options is a hidden tax on the human.
- **Options that cannot be told apart** — a short list is still hard when the person cannot tell its items apart, or has nothing to judge them by. Kohler (NN/g) sorts what makes a choice hard into the choice's side (how many options, how alike they look, how many attributes each has, how many decisions come in a row) and the person's side (whether they have met this decision before, what it costs them, how much time they have, whether they have criteria for it). Hick's Law above covers the first of those eight and no more. So when you put a set of options to the person, **say what separates them**: for each option, one line in the person's words on what happens if they pick it, and then what you would weigh between them. A set of labels does not do this: `keep | fix | drop` tells someone who has not ruled before nothing about which of the three stops a reminder they wanted. **A word of Mycelium's own in a question (a field name, a check number, a technique number, a record id) carries its plain meaning beside it**, or you draft the answer yourself and ask a question a yes or a no answers (`/mycelium:assumption-test`, *For a lighter test, ask a question, not for a reason*). **Help for someone meeting the question for the first time goes after the question, in a line a practised person can skip**; it is not a walkthrough they have to pass through first. `/mycelium:setup` already says this of its own questions ("give them the basis to decide, not just the menu"); this bullet makes it the rule for every ask. `/framework-health` step 4e audits skill templates and quoted prompts for it. Source: Tanner Kohler with Therese Fessenden, "Find the Sludge: Designing Easier Decisions", NN/g UX Podcast, 2026-12-18, and Kohler, "Clean the Sludge from Decision-Making Workflows" (nngroup.com/articles/sludge-decisions). The 70-page NN/g report behind both was not read.
- **Doherty Threshold (acknowledgment latency)** — in a chat, "responsiveness" is *narration*, not milliseconds. Before a long tool batch, **say what you're about to do in one line** so the user is never staring at silence wondering if you stalled. This is the perceptual grounding for the "state what you're about to do" rule.
- **Zeigarnik Effect** — open loops nag until closed. A **visible task list** turns the user's "did it forget?" anxiety into a tracked, closable loop. Use it for any multi-step arc.
- **Von Restorff (isolation)** — the distinctive item is the one remembered. A **blocker or gate must visually *pop*** (`ON HOLD (pending X)`, `Gated by:`), never blend into prose — otherwise the one line meant to stop the user scrolls past unseen. This governs *static* skill output templates too: a `## Output` block that renders a gate verdict (`Gate: [Pass/Fail]`) must instruct the agent to render the **Fail** case distinctly (a leading `BLOCKED:`/`Blocking:` line or bold `**FAIL**`), not as a value indistinguishable from `Pass`. `/framework-health` step 4e audits templates for this; the canonical fixed examples are `skills/regulatory-review` and `skills/diamond-assess`.
- **Service Recovery Paradox** — a mistake handled *visibly and well* builds **more** trust than no mistake. The `corrections.md` culture is this axiom institutionalized; the chat-facing version is: when you catch your own error, **surface the catch and the fix** rather than quietly patching it. (Pairs with the Labor Illusion.)
- **Anchoring** — the first number you emit anchors the human's judgment hard. This is *why* estimation honesty matters: a padded-then-beaten estimate is not generous, it is a corrupted anchor. State the estimate you would defend, or say you do not know.

**Persuasion axioms are dual-use.** Anchoring, Scarcity, Social Proof, Loss Aversion, Decoy, Framing — the axioms that *clarify* for a user can also *manipulate* one. Inside the framework's own interface they are bound by the same ethics line as Shotton at L5: use them to help the human decide well, never to steer them toward what the framework "wants." See `${CLAUDE_PLUGIN_ROOT}/harness/anti-patterns.md` → "Dark Pattern Marketing" (#10) — it governs the agent's own output, not just the delivered product.

The interaction/visual layer of these axioms (Fitts, Gestalt grouping, typography) is *delivery-context* UX, not chat UX — Mycelium nudges the complementary `haabe/ux-axioms-mcp` server for that at UI-delivery transitions rather than absorbing 44 axioms it would have to keep in sync. See `${CLAUDE_PLUGIN_ROOT}/skills/usability-check/SKILL.md`.

---

*Sources: Deci & Ryan (Self-Determination Theory, 1985; 2000); Pink (*Drive*, 2009); Herzberg (*The Motivation to Work*, 1959; "One More Time: How Do You Motivate Employees?", HBR 1968); Pierce, Kostova & Dirks (psychological ownership, 2001); Bandura (collective efficacy, *Self-Efficacy*, 1997); McGregor (*The Human Side of Enterprise*, 1960); Burns (*Leadership*, 1978) & Bass (transformational leadership, 1985); Lepper, Greene & Nisbett (overjustification, 1973); Deci, Koestner & Ryan (extrinsic-reward meta-analysis, 1999). UX axioms (chat-as-UI layer): Hick (1952), Miller (1956), Zeigarnik (1927), von Restorff (1933), Doherty & Thadani (1982), Kahneman & Tversky (anchoring, 1974), Norman (peak-end/service recovery) — full registry: `haabe/ux-axioms-mcp`.*
