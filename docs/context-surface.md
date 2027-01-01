# Context Surface — what the agent reads when running Mycelium

**Audience**: practitioners + evaluators wanting to understand what the agent has access to mid-session, and operators auditing Mycelium against transparency expectations.
**Time to read**: 8 min.
**Last updated**: 2026-12-17.
**Hook surface reviewed:** 2027-01-01 (digest ef5de189363e)

This document answers a question the audit (`/xai-check` on `svc-mycelium`, 2026-05-04) flagged as a Stage 2 partial: **"What data does the agent see when it makes a recommendation under Mycelium?"** Today the answer is distributed across many files. This is the consolidated map.

---

## Per-task read order

In plugin form the always-on rules arrive by hook, not by file: `hooks/contract-part.sh` injects `engine/agent-operating-contract.md` at every session start (startup, resume, clear, fork), in up to four parts with one handler each, because Claude Code caps a single hook's `additionalContext` at 10,000 characters and shows only a short preview of anything longer (`scripts/contract_parts.py` does the split and fails CI when the contract outgrows the handlers). On a machine where the hooks use Mycelium's own Python because the `python3` on PATH has no PyYAML, part 1 also gives the agent that interpreter's path (0.337.9). `hooks/session-start.sh --fast` then runs the cheap checks (with no PyYAML at all it says once that the canvas was not read); a second `--async` tier runs the heavy checks in the background and delivers them at the next prompt. The hook also emits the ONE item the framework wants acted on (`next_item.py`, see "Hooks" below), and on resume and fork that item reaches the human as a `systemMessage`. Then, when the agent starts any non-trivial task, it loads context in this order (per the contract's Pre-Task Protocol):

1. **`.claude/diamonds/active.yml`** — which diamond is active. Determines scale (L0/L1/L2/L3/L4/L5) and where each diamond is, read from the decisions it has recorded (discovery until `commit_to_build`, delivery after).
2. **`${CLAUDE_PLUGIN_ROOT}/domains/{discovery|delivery|quality}/CLAUDE.md`** — the appropriate domain context for the active scale.
3. **`.claude/memory/corrections.md`** — past mistakes. The contract tells the agent to read it for relevant past mistakes. Nothing enforces that read, and a long file is not read whole; the one enforced case is a re-read after the file changes (system card §6). Recurring patterns inform present behavior.
4. **`../plugins/mycelium/harness/guardrails-core.md`** — always loaded — plus scale-scoped: `guardrails-discovery.md` (L0-L2), `guardrails-delivery.md` (L3-L4), `guardrails-market.md` (L5).

After loading: the agent reads any task-specific files the user references, then invokes the relevant skill (which may itself read further canvas state).

## Persistent state the agent has access to

### Canvas (`.claude/canvas/*.yml`)

The product's source of truth. Each file is committed to git; any session can read prior session state.

| File | Holds |
|---|---|
| `purpose.yml` | L0 Purpose — Sinek's Why, mission, market signals |
| `landscape.yml` | L1 Strategy — Wardley map, components, evolution stages |
| `north-star.yml` | L1 Strategy — North Star metric and inputs |
| `team-shape.yml` | L1 Strategy — Skelton team topologies |
| `bvssh-health.yml` | L1 Strategy — Better Value Sooner Safer Happier scores |
| `opportunities.yml` | L2 Opportunity — OST, problem framings |
| `user-needs.yml` | L2 Opportunity — Allen user needs map |
| `jobs-to-be-done.yml` | L2 Opportunity — Christensen JTBD |
| `scenarios.yml` | L2 Opportunity — Hoskins user scenarios |
| `gist.yml` | L3 Solution — Gilad GIST (goals, ideas, steps, tasks) |
| `services.yml` | L3 Solution — Downe service quality + per-service `xai` block |
| `bounded-contexts.yml` | L3 Solution — DDD bounded contexts |
| `archived-solutions.yml` | L3 Solution — discarded leaves |
| `threat-model.yml` | L4 Delivery — STRIDE threats |
| `privacy-assessment.yml` | L4 Delivery — Privacy by Design + GDPR scope |
| `dora-metrics.yml` | L4 Delivery — DORA-shaped metrics for software products |
| `ai-tool-metrics.yml` | L4 Delivery — eval/safety metrics for AI products |
| `content-metrics.yml` | L4 Delivery — content delivery metrics |
| `service-metrics.yml` | L4 Delivery — service-offering metrics |
| `value-stream.yml` | L4 Delivery — Rother & Shook VSM |
| `go-to-market.yml` | L5 Market — Lauchengco Loved framework |
| `trust-signals.yml` | L5 Market — digital trust architecture |
| `human-tasks.yml` | All scales — pending offline human tasks |
| `cycle-history.yml` | All scales — completed leaf lifecycles for calibration |
| `thresholds.yml` | All scales — adaptive thresholds (confidence, evidence-decay; the ICE threshold was retired in v0.319.0 and the bakeoff delta in v0.320.0) |

### Memory (`.claude/memory/`)

| File | Holds |
|---|---|
| `corrections.md` | Corrections register — agent-introduced failures with prevention rules (not Hoskins's friction log, which `/mycelium:friction-log` drafts; see `errata.md` §B) |
| `patterns.md` | Successful patterns to reuse |
| `cluster-instances.md` | Recurring correction shapes, their counts, and their graduation state — read by `check_cluster_reconcile.py` at session start |

### Decision log (`.claude/harness/decision-log.md`)

Every significant decision: context, alternatives, theory, evidence, confidence. The structured `why_not_alternatives` field (added 2026-05-04) requires per-alternative rejection rationale — contrastive explanations per Liao et al. (2020).

### State (`.claude/state/`)

| File | Holds |
|---|---|
| `upstream.json` | Dogfood instances: pointer to upstream framework repo (activates framework-guard) |
| `active-execution.json` | No longer read (0.324.0). While it exists, product writes are refused: move its folders to the delivery cycle's `in_scope_paths` in `diamonds/active.yml` and delete it. |
| `advisory-ledger.jsonl` | Per session start: which advisories fired, which cleared, which are muted, and human rulings (snooze/drop). Gitignored. |
| `next-item.json` | The one item last put in front of the human, and whether the Stop hook repeated it. Gitignored. |
| `read-log.jsonl` | Every Read (and inferred Bash read) the agent made, for citation auditing. Gitignored. |
| `*-guard-log.jsonl` | One line per advisory-guard fire: a timestamp, the hook, a count and a signature (a hash of the rules that fired). The discovery-trigger log keeps a digest of the matching sentence, not the sentence; the shell-safety log the rule's own message, not the command; the absence-claim and key-shape logs up to 120 characters of the text they matched in what the agent was writing. Gitignored. |
| `reflexion-log.jsonl` | One line per project-relevant command failure: time, exit code, program name, and why a documented non-failure is not a learning (since 0.318.0; never the command or its output unless `MYCELIUM_LEDGER_TRIGGER=on`, then masked). Gitignored. |

Since 0.318.0 these exist only in a Mycelium project (one with `.claude/canvas/` or `.claude/diamonds/`; elsewhere every hook exits at once), activity logs keep 90 days (`MYCELIUM_LOG_RETENTION_DAYS`), and every hook writes this folder's ignore file on exit when it is missing. Every log the hooks keep, with what one line holds, is listed in `PRIVACY.md`.

### JiT detection (`.claude/jit-tooling/`)

| File | Holds |
|---|---|
| `active-stack.yml` | Detected language stack + AI components (Step 1c output of `delivery-bootstrap`). Gitignored. Absent until that skill has run; `/xai-check` says so rather than treating absence as "no AI". |
| `active-metrics.yml` | Detected metric sources for `/metrics-pull` |

## Skills the agent can invoke

65 skills auto-discovered from `.claude/skills/*/SKILL.md`. The agent reads the skill's SKILL.md when it invokes the skill — not all of them at once. Type `/` to see the current list, or read `surfaces.yml` for the index.

## Hooks that constrain the agent

These run automatically and can block the agent's actions:

The full table, per runtime, is `plugins/mycelium/hooks/README.md`. The ones that change what the agent may do or what the human sees:

| Hook | Triggers on | Effect |
|---|---|---|
| `gate.sh`, `discovery-gate.sh`, `brownfield-gate.sh` | Write/Edit/Bash | Block until the evidence the next decision needs, or the brownfield entry, is on record |
| `framework-guard.sh` | Edit/Write/Bash on framework files in dogfood instances | Blocks; redirects to upstream-then-sync flow; denies on a broken state file |
| `scope-gate.sh` | A write outside the folders an open delivery cycle named (`in_scope_paths` on the L4 in `diamonds/active.yml`); a write that names or changes those folders | Asks the person; refuses where nobody is asked; holds no write under `.claude/` except the one to the diamonds file that names or changes the folders, which is asked |
| `autonomous-evidence-guard.sh` | Canvas writes during a declared autonomous run | Blocks fabricated or elevated evidence; no-op with a human present |
| `scale-lock-gate.sh`, `bash-state-guard.sh` | Writes to `.claude/diamonds/active.yml` (Edit/Write; shell commands); since 0.321.1 also every shell command, before and after, for the files that switch a stop off | Block a new diamond whose parent has not established what it builds on; refuse a shell command that writes the file, and schema-check what a shell command changed; put back an off-switch file a shell command changed without the person being asked, and tell them; since 0.324.0 put the diamonds file back when a shell command changed where a delivery cycle may write, and tell them; since 0.325.0 put back any change a shell command makes to the diamonds file (Mycelium's own writers and git excepted), keep the command's version, tell them, and refuse only a command whose write target is the file; since 0.325.1 not take the session-start closing-path write, made while a command runs, for the command's; since 0.336.0 compare at Stop a command whose after half never ran (one the Monitor tool starts); since 0.337.0 say, and undo nothing, when a shell command wrote a canvas file this session had not read |
| `exposure-gate.sh` | Bash commands that put the work in front of real people (deploy, publish, remote sync) | Blocks while no delivery cycle is ready for that exposure (`scripts/scale_locks.py --exposure-hook` decides) |
| `guard-state-gate.sh` | Writes to the files that switch a blocking hook off (ack files, `upstream.json`, `manifest.yml`, `active-execution.json`) (not `skip-ack-legacy-since`, the date an undated delivery skip-ack's 14 days are counted from: the agent can rewrite it unasked, stated since 0.337.8), and removing `.claude`, `.claude/canvas` or `.claude/diamonds`, which switches every hook off (judged by the hook itself since 0.318.3); since 0.330.0, on Claude Code, a subagent's or in-process teammate's write to `.claude/canvas/` or `.claude/diamonds/` (`agent_id` on the payload); since 0.323.0, the secret scanner's ignore file and configuration file at the project's top level, and the text of its inline allow comment written into any file, a sentence in a documentation page included | Asks the human; refuses where nobody would be asked (permissions bypassed, automated mode). A subagent's canvas or diamonds write is refused in every mode |
| `exposure-change.sh`, `preflight.sh` | A write that changes exposure state; each prompt | Tell the agent when nothing built may meet real people, right after the write and again at the prompt; since 0.336.0 the write-time line leaves one row in `exposure-change-fires.jsonl`, like the other advisory hooks. A refused release says the person may run the deploy themselves; a refused delivery names the prototype-folder exit first |
| `gate-override-check.sh` | After a write, shell command or MCP filesystem write | Says, to the person and the agent, when a call a Mycelium gate refused ran anyway because another extension (a Claude Code mod) approved it |
| `absence-claim-guard.sh`, `key-shape-guard.sh`, `correction-attribution-guard.sh`, `discovery-trigger-guard.sh`, `read-before-research-guard.sh` | Write/Bash/prompt/research calls | Advise, never block; each names the measurement it fired on. Since 0.335.0 the prompt-reading ones skip a subagent's hand-back and a task notification, which arrive as prompts but are not the person typing. Since 0.337.0 `post-write-nudge.sh` also warns when an instrument is saved while an unscored human task on the same diamond is in flight, and when an outreach task starts while `go-to-market.yml` is unread this session. Since 0.337.10 it also says, after a write to `human-tasks.yml` or `opportunities.yml`, when a task or an assumption that a diamond's stored closing path watches has landed and the path has not been re-derived, with the command to run |
| `lesson-triggers.sh` | Every shell command, file write and web call, when `MYCELIUM_LESSON_TRIGGERS=on` | Off by default. Shows the rule line of a lesson already on record at the call it matches (at most three), and refuses the call where the lesson's entry marks the match as the mistake itself. The lessons are the project's `.claude/memory/lesson-triggers.yml`; only rule lines are shown (0.327.0) |
| `shell-safety-guard.sh` | Every shell command | Warns on shell traps that mislead about exit status or quoting; since 0.326.0 refuses two shapes the warning did not stop (a multi-file edit that can half-apply, a pipeline gating a commit or push), each with a one-line rewrite. Since 0.335.0 it ignores quoted text and quoted heredoc bodies, as its first rules always did, and in zsh warns on an unquoted glob in an option value and on a word starting with `=` |
| `contract-part.sh` (four handlers) | Session start | Injects the operating contract, one part per handler, each under the 10,000-character hook cap; part 1 names Mycelium's own Python where the hooks fell back to it |
| `session-start.sh` | Session start | Wraps quoted canvas text as `<untrusted_user_content>`; emits one NEXT ITEM; since 0.322.2 one `DECISION FILE NOT IN GIT` line when a decision file under `.claude/state/` is ignored by that folder's ignore file; since 0.329.0 one `SCHEDULED REVIEWS DUE` line naming each review past its cadence in `engine/review-schedule.yml`; since 0.339.6 one `CHECKS DID NOT REPORT` line naming each check that printed no report (since 0.339.7 the work-recording and solution-leaf checks say in their own reminder which file they could not read, and are not on that line for it), and `BVSSH CANVAS NOT READ`, `METRICS CANVAS NOT READ`, `CANVAS FILES NOT READ`, `HUMAN TASKS NOT READ` for a file that could not be read, where it used to print nothing or "never assessed"; since 0.337.0 one line naming canonical records past 256 KB, more than one Read call takes (`scripts/check_record_size.py`), only when one is |
| `next-action-check.sh` | Stop | Blocks the end of a framework turn (a skill the agent ran or the person typed) until it ends on one `Next:` line that cites its trigger as `(per: <source>)`, or on a question to the person (0.339.13) |
| `next-item-repeat.sh` | Stop | Repeats the NEXT ITEM once if nothing followed it |
| `bash-state-guard.sh stop` | Stop | Since 0.336.0: compares, puts back and reports what a shell command whose after half never ran (one the Monitor tool starts) did to the off-switch files and the diamonds file |
| `reflexion-gate.sh` | Bash/tool failures | Prompts the agent to diagnose before retrying; logs the time, exit code and program name, never the command (0.318.0); since 0.339.6 the prompt says so when that line could not be written, because a firing that is not on the log is never raised again as unanswered |

**When a blocking hook cannot run (since 0.322.1).** In Claude Code 2.1.295 or later, the hooks in the first seven rows except `bash-state-guard.sh` refuse the call when their own process cannot start, reaches its timeout or crashes (`"onFailure": "block"` in `hooks.json`; the one list is `plugins/mycelium/hooks/pretooluse-on-failure.txt`). On a machine where a gate reaches its timeout, writes and shell commands stop until that is fixed. This holds only in a project that has `.claude/canvas/` or `.claude/diamonds/`: each of these commands tests for the two folders before it starts the hook, because Mycelium does nothing elsewhere (0.318.0). The exception is Windows without Git Bash, where Claude Code hands the command to PowerShell, which cannot read it, and the call is refused in every project. Older Claude Code versions, Codex CLI and Cursor let the call through as before. Separately, on every runtime where the hook runs (since 0.339.4): when the engagement check inside `discovery-gate.sh` stops without an answer, the gate refuses with that reason, `brownfield-gate.sh` stands aside, and `preflight.sh` says at the prompt that the check did not run; until 0.339.4 that stop read as "discovery not started".

## What the agent does NOT have access to

To set expectations honestly:

- **No browser or network access of Mycelium's own.** What the agent can reach on the web is what the runtime gives it (web search and fetch tools, where it has them). `/mycelium:theory-fidelity` tells the agent to use them to check sources.
- **No persistent state outside the repo.** Each session starts fresh; everything carried forward lives in canvas + memory + decision-log.
- **No user data outside `.claude/`** unless the user explicitly references files.
- **Little of the outside world by itself, but not nothing.** One hook asks GitHub for the latest CI result on its own, sending the repository and branch name. Skills such as `/metrics-pull` call other services when the user or the agent runs them. `PRIVACY.md` lists every request.
- **No model internals.** Mycelium reads what the runtime vendor's API exposes — the framework cannot inspect Claude's reasoning beyond the chain-of-thought it surfaces (which has its own faithfulness caveats — see system card §5).

## Verification

To audit what the agent saw on a given task: read the corresponding entries in `decision-log.md` (the agent records the canvas/memory references that drove each significant move) and the commit history of the canvas files.

---

*Refreshed 2026-09-14 after the sixth `/xai-check` found it a quarter behind the hooks. This doc closes the Stage 2 `input` partial finding from the 2026-05-04 `/xai-check` audit (`services.yml :: svc-mycelium.xai.surfaces.{end_user,deployer_developer}.input`, in the maintainer's dogfood project, which is private; it is not in this repository). It's deliberately a single page — the underlying files are the source of truth; this map exists so a new developer doesn't have to read all of CLAUDE.md to know what shapes the agent's reasoning.*
