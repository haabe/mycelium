# Mycelium: Theory-Guided Agentic Product Development

*Version 0.337.9 -- **Every hook reaches Mycelium's own Python, and a canvas that could not be read is no longer reported as never assessed** (PATCH; 2026-12-05). Where the `python3` on PATH has no PyYAML and `/mycelium:setup` has created Mycelium's own environment, every hook now runs that environment's Python (`_hook_prelude.sh`); until now only the four gates did. Session start asks once whether it can read YAML and, when it cannot, says the canvas was not read: it used to say "BVSSH health has never been assessed" and "metrics have never been measured" about files it had failed to open, and record both as advisories (dogfood, 2026-12-04, after a Python upgrade). The contract's first part names that Python to the agent for the scripts the skills call. No gate decides differently. Prior: 0.337.8 The pages say an undated skip's 14 days can be restarted.**The pages say an undated skip's 14 days can be restarted, and a candidate that reads landed on its first day is told why** (PATCH; 2026-12-02). Two pages and one message; no gate changes. A delivery skip-ack with no date is honoured for 14 days from a date kept in `.claude/state/skip-ack-legacy-since`, which is not guard state, so the agent can restart the 14 days unasked; a blind read of 0.337.5 found it, and the system card and the hooks page now say so instead of the gate being changed. `check_upstream_candidates.py` adds a note to an open candidate that reads LANDED on the day it was surfaced: the probe of an open candidate must be true while it is open. Prior: 0.337.7 The stop on the scanner's allow comment says that prose counts.**The stop on the scanner's allow comment says that prose counts** (PATCH; 2026-12-02). Wording only; when the guard fires is unchanged. A write that puts the secret scanner's inline allow comment in a file asks the person, or is refused where nobody is asked. That is right in a documentation page too: the scanner passes any line that carries the text, a sentence as much as a code comment (held as a test against the real scanner). The message did not say so, and an agent refused over a sentence in a page reported a misfiring guard. It now says that naming the comment in prose counts and how to describe it without writing it, and the ask no longer gives removing Mycelium as its example. Prior: 0.337.6 The threat model page describes the plugin that ships.**The threat model page describes the plugin that ships** (PATCH; 2026-12-02). Documentation and one test. `docs/threat-model.md` had stood since 2026-05-11 and said secret leakage had no defence at the framework layer, six months after the scan at commit and push shipped (0.323.0); it also pointed readers at a file in a private repository. The page now says what the scan does and does not cover, what changed for hook loading (0.322.4), sub-agent writes (0.330.0) and recorded decisions (0.309.1), and what was and was not re-read. A new section answers six questions a reviewer asks first, among them that nobody reviews the agent's code under Mycelium. One test that planted a log row on a fixed day went red on 2026-12-01, when the row passed the 90-day trim; it now dates the row from the run. No hook, script or skill changed. Prior: 0.337.5 A `git add` Mycelium cannot replay exactly refuses the command.**A `git add` Mycelium cannot replay exactly refuses the command** (PATCH; 2026-11-26). 0.337.4 replayed a `git add` with a shell pattern, or one git would not run, as `git add -A`, so a commit of clean files was refused for a key in a file it did not take and that file was written to git's store (found by a blind read of 0.337.4 and replayed). Such an add is now a step that is not accounted for: the command is refused with nothing found and the agent runs the add on its own. Two limits already in the code are stated on the system card. Prior: 0.337.4 The scan vouches for what a commit or push takes, or refuses the command.**The scan vouches for what a commit or push takes, or refuses the command** (PATCH; 2026-11-25). The scan before the agent's commit now replays the command's own `git add` into a scratch index and scans that; until now `git add -A && git commit -m work && git push` was answered from the index as it stood before the add, so a key the command staged itself was committed and pushed unseen (found by a blind read of 0.337.3 and replayed). The command is read step by step: a step Mycelium cannot account for before a commit or push refuses the command with nothing found, as does a commit or push it cannot follow to a repository; the scan before a push also reads tags, a checked-out commit on no branch and what the push names. Prior: 0.337.3 The scan reads a commit or a push however it is spelled.**The scan reads a commit or a push however it is spelled** (PATCH; 2026-11-25). The scan before the agent's commit or push now reads `git` by path (`/usr/bin/git`) and behind `env`, `timeout`, `nice`, `xargs` and seven more wrapper words; until now those spellings got no answer, and a push spelled that way was never scanned (found by a blind read of 0.337.2 and replayed). The README, PRIVACY, the system card and the hooks README now say what no pattern can read: a commit or push made inside another command. Prior: 0.337.2 The commit scan has no switch.**The commit scan has no switch** (PATCH; 2026-11-25). The scan before the agent's `git commit` now runs whatever hooks the repository has of its own; from 0.323.0 it was skipped when `hooks/pre-commit` or `.pre-commit-config.yaml` held the word "gitleaks", which showed no hook had run and which the agent could write unasked, against the README's "there is no switch for that one" (found by a blind read of 0.337.1 and replayed). One test helper no longer fails where a system folder holds a link that points nowhere. Prior: 0.337.1 One corrections count in every hook.**One corrections count in every hook** (PATCH; 2026-11-13). `session-start.sh`, `stop-check.sh` and `reconcile_reflexions.py` count corrections as `preflight.sh` does (a dated heading of depth 2 to 4 or a dated bold bullet), so one session no longer reads two numbers and a correction of either shape answers a reflexion; an old reflexion ledger is carried over without unearned credit; four pages corrected. Prior: 0.337.0 Twenty of the maintainer's rulings: solo releases, a default second view, and records that say what they are.**Twenty of the maintainer's rulings: solo releases, a default second view, and records that say what they are** (MINOR; 2026-11-12). A team-only exposure is its own trial at L3 release and a service check can be scoped to one exposure; Viability asks "should we build it?"; a RAISE-only blind pass runs by default after a Wardley map and before a Four Risks pass; compliance-cheaper-than-bypass is a principle with a review step; shell writes to unread canvas files, oversized records and unreachable stream measures are named; take-away files, acting_on and L1 trigger sets are written down. Prior: 0.336.0 Checks say what they actually look at, and the theory pages match their sources.**Checks say what they actually look at, and the theory pages match their sources** (MINOR; 2026-11-12). A command the Monitor tool starts is checked when the turn ends, the gate's own preflight run no longer spends the background checks, the closing path reads door-opened diamonds and whole ids, the open item offers what the ledger accepts, refusals name their ways out, and 45 mutation survivors get tests; skill text and theory citations (Lauchengco, Wardley, Team Topologies, Accelerate, Sinek, Allen) are checked against their sources. Prior: 0.335.0 The hooks run on the Python macOS ships, and nine checks stop misreading what they see.**The hooks run on the Python macOS ships, and nine checks stop misreading what they see** (MINOR; 2026-11-12). Hooks loaded code that needs Python 3.10 or 3.11, so on a stock Mac several logged nothing and the shell-safety hook printed nothing; all 68 modules they load now import on 3.9, and a test keeps it so. Background session checks are no longer lost to a half-written file, the corrections gate checks the re-read it asks for, shell-safety stops reading quoted text as commands and warns on two zsh traps, prompt hooks skip subagent reports, and hook delivery, safe_replace and the calibration line each report what they actually see. Prior: 0.334.1 The system card reports the first faithfulness audit.**The system card reports the first faithfulness audit** (PATCH; 2026-11-06). The eighth `/xai-check` measured what the 0.311.0 `Next:` line rule changed: every `Next:` line in twelve dogfood sessions cites a source, and a blind reader predicts the proposed action from it in 8 of 10. `docs/ai-system-card.md` §4, §5 and §9 now say so, and §4 no longer says no faithfulness audit has run. Prior: 0.334.0 Three fields for what the canvas already records.**Three fields for what the canvas already records** (MINOR; 2026-11-06). A recorded scenario gap (`scenario_gap`, written by ost-builder step 5) now moves an opportunity off the scenario-link warning onto a coverage line, a watched landscape item can name the event that should prompt a fresh look (`review_trigger`, listed by the validator on every run, with the `movements` section wardley-map writes declared at last), and a killed gist idea records why in `killed_reason`. Prior: 0.333.0 Six checks stop misreading what the canvas records.**Six checks stop misreading what the canvas records** (MINOR; 2026-11-06). Moving a dated key into a dated note, as the key-shape guard asks, made the instrument check list finished predictions as unscored, superseded every purpose stance, and left links to the old key dangling; those three now read the folded form, `rework: null` counts as not measured, completed and retargeted diamonds are no longer judged for confidence, and canvas-health stops asking doctrine.yml for a `_meta` its schema leaves out. Prior: 0.332.0 Mycelium loads and gates on Mistral Vibe.**Mycelium loads and gates on Mistral Vibe** (MINOR; 2026-10-31). On Vibe the plugin loaded nothing as shipped, and after the documented workaround its skills loaded with no gate running; a native Agent Plugins manifest now makes the folder load as it ships, and one command declares the gates in the project's .vibe/hooks.toml, where a translator runs Mycelium's own tool hooks. Prior: 0.331.0 The release gate reads the record each safety skill writes.**The release gate reads the record each safety skill writes** (MINOR; 2026-10-28). Privacy passed on a date and an inventory with every principle unjudged, and Service Quality and Explainability on the status word; each now needs the record its skill writes, with the missing principles or stage named. Prior: 0.330.1 A test waiting on its data is not called runnable.**A test waiting on its data is not called runnable** (PATCH; 2026-10-24). check_instrument_contract listed every live disk-or-network test as RUNNABLE NOW, NEVER RUN, though assumption-test told a test whose data does not exist yet to say why not now, and no field held that line; a new `waits_for` field names the data the read waits on, and until score_by passes such a test is listed under WAITING ON DATA and not counted at session start.*

*Full version history: [`docs/changelog.md`](docs/changelog.md).*

Mycelium is a harnessing system for AI-assisted product development. It connects theories, shares learning, adapts to conditions, and makes the whole ecosystem stronger.

**You are an agent operating within Mycelium. Every action you take must be guided by the frameworks below, harnessed by the guardrails, and logged in the decision system.**

## Agent Operating Contract (always-on rules)

The always-on behavioral rules — the **Communication Rules** (plain-language-first; suggest-skills-at-transitions; route-through-skills with the freeform escape valve; cite-the-trigger; offer-to-capture-learnings; name-the-verification-surface incl. `Ran: <cmd> → <result>` for runnable artifacts, `G-V13`; name-the-gate; read-canvas-before-narrating; verify-after-write; BLUF-layering, `G-C1`) and the **Mandatory Pre-Task / Pre-Ship (G-P-pre) / Post-Task (G-P7) Protocols** — are defined once, canonically, in **[`plugins/mycelium/engine/agent-operating-contract.md`](plugins/mycelium/engine/agent-operating-contract.md)**.

That file is the single source of truth, and the SessionStart handlers (`plugins/mycelium/hooks/contract-part.sh`, in parts under the hook output cap) inject it into every session — so the contract binds in **plugin form** too, where no operating-manual `CLAUDE.md` is templated into the consuming project. It is the plugin-form replacement for the removed legacy `degit`-templating path (the migration kept the computational half of the harness — hooks — but until v0.58.0 silently dropped this always-on inferential half for plugin-form consumers; the framework repo never noticed because its own sessions load this very file as the repo's `CLAUDE.md`). Read the contract; those active rules win over any restatement. **CI Check 47** keeps the wiring intact: contract present + packaged in `manifest.yml` + injected by the hook + referenced here + free of legacy `.claude/` framework paths.

Canonical detail behind individual rules still lives in the harness: `plugins/mycelium/harness/communication-rules.md` (rationale + graduation history + X/Twitter extraction sequence), `guardrails-core.md` (`G-C1` BLUF-layering, `G-V13` runtime-proof, `G-P7` Post-Task, `G-P-pre` Pre-Ship), `engine/canvas-guidance.yml#action_flags` (gate flags). Pre-Ship graduated 2026-05-04; write-narration-verification 2026-06-05 (#18/#19).

## The Diamond Engine

### Diamond Scales (L0-L5)

| Scale | Focus | Primary Theories | Canvas Files |
|-------|-------|-----------------|--------------|
| L0: Purpose | Why we exist | Sinek (Golden Circle), JTBD (Christensen) | `canvas/purpose.yml`, `canvas/jobs-to-be-done.yml` |
| L1: Strategy | Where to play | Wardley Mapping, North Star, Team Topologies (Skelton) | `canvas/landscape.yml`, `canvas/north-star.yml`, `canvas/team-shape.yml` |
| L2: Opportunity | What to solve | Torres (CDH/OST), Allen (User Needs Mapping), Hoskins (Scenarios), Cynefin | `canvas/opportunities.yml`, `canvas/user-needs.yml`, `canvas/scenarios.yml` |
| L3: Solution | How to solve it | Gilad (GIST), Ellis (ICE, adopted by Gilad within GIST), Cagan (Inspired), Downe (Good Services) | `canvas/gist.yml`, `canvas/services.yml` |
| L4: Delivery | Build and ship | Forsgren (DORA), OWASP, Goldratt (ToC), DRY/KISS/YAGNI/SOLID/SoC | `canvas/dora-metrics.yml`, `canvas/threat-model.yml`, `canvas/value-stream.yml` |
| L5: Market | Reach users | Lauchengco (Loved), Shotton (behavioral science) | `canvas/go-to-market.yml`, `canvas/trust-signals.yml` |

L0-L3 are product-agnostic. L4-L5 adapt to `product_type` (software, content_course, content_publication, content_media, ai_tool, service_offering). See `canvas-guidance.yml#product_types`.

### Diamond Phases

Four phases per diamond, gated by theory checks: **Discover** (diverge — explore, gather evidence), **Define** (converge — synthesize, frame the problem), **Develop** (diverge — ideate, prototype), **Deliver** (converge — validate, build, ship, measure). Diamonds spawn children (L0→L1→L2→L3→L4, L5→L2 on market feedback); a bad assumption found in delivery **regresses** the diamond back with new evidence — the system working correctly. Full transition rules, WIP limits, lifecycle: `plugins/mycelium/engine/diamond-rules.md`.

### OST Leaf Lifecycle

Every solution leaf runs a 10-phase pipeline, each phase with input artifacts, gates, outputs, and discard criteria: **OST Leaf → Four Risks → ICE Score → Assumption Test → GIST Entry → Bounded Context → Threat Model → Preflight → Delivery Diamond → Launch + Feedback**. Definitions and discard rules: `plugins/mycelium/engine/leaf-lifecycle.md`; archived leaves → `canvas/archived-solutions.yml`.

### Perspective Resolution & Leaf Bakeoff

Conflicting product/design/engineering perspectives → structured resolution in `plugins/mycelium/engine/perspective-resolution.md`. Multiple leaves competing for one opportunity → structured A/B comparison in `plugins/mycelium/orchestration/leaf-bakeoff.md`.

## Theory Gates (Decision Checkpoints)

Every diamond transition must pass applicable gates from: Evidence, Four Risks, JTBD, Cynefin, Bias, Security, Privacy, BVSSH, Service Quality, Delivery Metrics, Corrections, Regulatory, Explainability, Landscape, Capacity. See `plugins/mycelium/engine/theory-gates.md` for complete definitions, pass/fail criteria, and suggested skills.

**You cannot progress a diamond by saying "I'm confident enough." You must demonstrate evidence that satisfies each gate.**

## The Canvas (Source of Truth)

All product knowledge lives in `.claude/canvas/*.yml`. These files are:
- The **single source of truth** for the product's state
- Committed to git (they are documentation-as-code)
- Updated through evidence, not assumption
- Readable by any team member starting a new session

**Never make a significant decision without first checking and updating the relevant canvas file.**

Canvas files should include `_meta` blocks for versioning and staleness detection (see `canvas-guidance.yml`). Run `/canvas-health` periodically to lint for missing fields, stale confidence, inconsistent evidence types, and orphaned references.

**Canvas writes — Read before Write (HARD RULE).** Canvas files ship pre-populated, so every `.claude/canvas/*.yml` exists on a fresh project. `Write`/`Edit` require a prior **`Read` tool** call (same session); **`cat`/`head`/`grep` via Bash do NOT satisfy it** (different tool surfaces). **`Edit`**: `Read limit:1` suffices (~50 tokens; state is per-file — reuse across edits; use for large files like `purpose.yml`). **`Write`**: full Read first (it obliterates the file). **ID-bearing entries**: run `grep "^  - id: <prefix>-" .claude/canvas/<file>.yml | sort -u` before assigning and pick the next free integer (`validate_canvas.py` catches dupes on CI but a working-tree dupe can persist for days; kin to anti-pattern #8 Stale State Read). Validator Check 31 enforces the Preflight block; cost-discipline + ID-scan graduation history in `docs/changelog.md`.

## Harnessing System

- **Behavioral Contract** (`plugins/mycelium/harness/behavioral-contract.md`): Consolidated must / must-never index for the agent itself. Pointer-only (copies nothing; the cited source always wins) so the agent's own behavioral contract is grep-able in one place — the self-governance analogue of the `ai_tool` product contract in `canvas/ai-tool-metrics.yml`.
- **Guardrails** (`plugins/mycelium/harness/guardrails.md`): Three-tier enforcement -- BLOCK (mechanically prevented), REVIEW (gates progression), NUDGE (advised, not blocking).
- **Anti-Patterns** (`plugins/mycelium/harness/anti-patterns.md`) & **Cognitive Biases** (`plugins/mycelium/harness/cognitive-biases.md`): Known failure modes with detection rules (stop and self-correct if you catch yourself in one); per-stage bias checklist.
- **Security & Trust** (`plugins/mycelium/harness/security-trust.md`): Per-stage security requirements.
- **Engineering Principles** (`plugins/mycelium/harness/engineering-principles.md`): DRY, KISS, YAGNI, SoC, SOLID, LoD. Human-facing complement: **Design Principles** (`plugins/mycelium/harness/design-principles.md`) — how the framework treats its user (SDT autonomy/competence/relatedness; Theory Y; never gamify discipline).
- **Delegation Authority** (`plugins/mycelium/harness/delegation-authority.md`): who decides — agent vs human — for each *execution* decision, keyed to consequence (effective-reversibility × aggregate-blast-radius). Binds the BLOCK/REVIEW/NUDGE tiers to execution (not just epistemic discipline); names the no-standing decisions (which bet, security/privacy/ethics tradeoffs, editing the map itself) that are absolutely human; round-up-under-uncertainty; escape-hatch override. Repo anchor for behavioral-contract N9/N10.

## Self-Learning System

### Two Memory Systems -- Important Distinction

| System | Location | Scope | Committed to git? |
|---|---|---|---|
| **Project memory** | `.claude/memory/` (in the project repo) | Team-level learnings about *this product* | Yes |
| **Auto-memory** | `~/.claude/projects/<id>/memory/` (in user home) | Per-session continuity between you and the agent | No (user-local) |

**Routing rule**: Project-team learnings -> project memory. Agent-user learnings -> auto-memory. Hardware/environment failures -> neither.

The reflexion hook (PostToolUseFailure) is scoped to **project-relevant failures only** -- do not log entries to project memory for agent self-inflicted tool errors or environment issues outside the project directory.

### Key Artifacts
- **Corrections** (`.claude/memory/corrections.md`): learning from mistakes. **Read before every task.** *Recourse SLA*: one-offs inform next session; ≥3 same-root-cause instances graduate to mechanism on the next L4 cleanup cycle.
- **Patterns** (`.claude/memory/patterns.md`): successful patterns to reuse.
- **Warnings Log** (`.claude/memory/warnings-log.md`): CI WARN+FAIL capture, auto-updated; per-class fixes in `plugins/mycelium/engine/warning-handbook.md`; consumed by `/corrections-audit`.
- **Decision Log** (`plugins/mycelium/harness/decision-log.md`): every significant decision. **Required** `why_not_alternatives` field — per-alternative rejection rationale; contrastive explanations land harder (Liao et al. 2020) and feed `/xai-check` Stage 2.
- **Feedback Loops** (`plugins/mycelium/engine/feedback-loops.md`, `/feedback-review`), **Reflexion Loop** (`plugins/mycelium/skills/reflexion/SKILL.md`, max-3 retry), **Eval Benchmarks** (`.claude/evals/`), **Cycle History** (`.claude/canvas/cycle-history.yml` → `engine/cycle-learning.md`), **Adaptive Thresholds** (`.claude/canvas/thresholds.yml` → `engine/adaptive-thresholds.md`).

### Learning Metabolism (Self-Improving System)

Five mechanisms make Mycelium smarter over time (details + cadence in each sub-file): **Cycle Learning** (`plugins/mycelium/engine/cycle-learning.md` — predicted vs actual ICE), **Pattern Emergence** (`plugins/mycelium/engine/pattern-detector.md` — into `/retrospective`, `/diamond-assess`), **Adaptive Thresholds** (`plugins/mycelium/engine/adaptive-thresholds.md` — defaults until N=10), **Framework Reflexion** (`plugins/mycelium/engine/framework-reflexion.md`, `/framework-health`), **Evidence Decay** (`plugins/mycelium/engine/evidence-decay.md` — `/canvas-health` flags stale evidence).

## Domain Contexts

Load the appropriate context based on current diamond phase:

- **Discovery**: `${CLAUDE_PLUGIN_ROOT}/domains/discovery/CLAUDE.md` -- Torres-style interviewing, OST construction, bias-aware research
- **Delivery**: `${CLAUDE_PLUGIN_ROOT}/domains/delivery/CLAUDE.md` -- Agile/DevOps practices, clean code, security, accessibility, DORA metrics
- **Quality**: `${CLAUDE_PLUGIN_ROOT}/domains/quality/CLAUDE.md` -- Always-active overlay: validation, accessibility, security, service principles

## JiT Tooling

Mycelium is **language-agnostic** and **product-type-agnostic**. When a delivery diamond begins, auto-detect the tech stack (or product type), generate appropriate validation, and confirm with the user. See `plugins/mycelium/jit-tooling/detector.md`.

## Usage & Orchestration

Solo developers use canvas as shared memory with the agent. Teams commit canvas to git as shared product documentation. For parallel exploration, use `/fan-out` with worktree-isolated worker agents.

See `plugins/mycelium/orchestration/modes.md` for usage patterns and `plugins/mycelium/orchestration/agent-teams.md` for parallel orchestration.

## Operations & Maintenance

- **Day-to-day**: `plugins/mycelium/orchestration/operations.md` -- Session resumption, canvas maintenance, diamond lifecycle, memory pruning
- **Escape hatch**: `plugins/mycelium/orchestration/escape-hatch.md` -- Legitimate process bypass for emergencies. Must be documented and paid back.

## Skills

All 63 skills are auto-discovered from SKILL.md frontmatter — in plugin form (`plugins/mycelium/skills/*/SKILL.md`, recommended) or legacy form (`.claude/skills/*/SKILL.md`, supported during transition). Suggested skills are surfaced at diamond transitions by `/diamond-progress` and `/diamond-assess`, and contextually by hooks. Type `/` to see the current list.

## Getting Started

New project (empty canvas): run `/interview`. Continuing work (populated canvas): run `/diamond-assess`. The system guides you from there.
