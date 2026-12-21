# Receipts index

**Audience**: anyone looking a case up by date, by the mechanism it produced, or by who surfaced it.
**Time to read**: 3 min.
**Last updated**: 2026-10-02.

One index in three views. Until 0.310.3 these were three pages (by date, by mechanism, by contributor); they were merged under the docs north star. The patterns view is the [receipts README](README.md).

## By date

| Date | Case | Contributor |
|---|---|---|
| 2026-08-16 | [l1-population-read](cases/2026-08-16-l1-population-read.md) | internal-dogfood (founder, hand-read population sweep) |
| 2026-06-23 | [dagfinn-minilisp-vibe-mistral](cases/2026-06-23-dagfinn-minilisp-vibe-mistral.md) | Dagfinn Dybvig |
| 2026-06-19 | [cowork-runtime-gap](cases/2026-06-19-cowork-runtime-gap.md) | Håvard Bartnes (founder self-dogfood) |
| 2026-06-18 | [legacy-path-rot-guard](cases/2026-06-18-legacy-path-rot-guard.md) | Håvard Bartnes (founder, dogfood-session sweep) |
| 2026-06-11 | [fable5-autonomous-run](cases/2026-06-11-fable5-autonomous-run.md) | Håvard Bartnes (founder, Q3 bet-on-being-wrong test) |
| 2026-06-07 | [render-fleet-foundation](cases/2026-06-07-render-fleet-foundation.md) | Håvard Bartnes (founder, dogfood-session catch) |
| 2026-06-07 | [framework-health-temporal-independence](cases/2026-06-07-framework-health-temporal-independence.md) | Håvard Bartnes (founder, dogfood-session catch) |
| 2026-06-07 | [faros-whiplash-integration](cases/2026-06-07-faros-whiplash-integration.md) | Håvard Bartnes (founder self-dogfood + external report integration) |
| 2026-06-01 | [architecture-discovery-narrowed](cases/2026-06-01-architecture-discovery-narrowed.md) | Håvard Bartnes (founder self-dogfood) |
| 2026-05-30 | [alex-cohort-sessions-2-3](cases/2026-05-30-alex-cohort-sessions-2-3.md) | Alex |
| 2026-05-28 | [canvas-drift-reconciliation](cases/2026-05-28-canvas-drift-reconciliation.md) | Mycelium (dogfood self-correction) |
| 2026-05-26 | [alex-cohort-first-run](cases/2026-05-26-alex-cohort-first-run.md) | Alex |
| 2026-05-20 | [edith-mari-book-project](cases/2026-05-20-edith-mari-book-project.md) | Edith-Mari Pedersen Bartnes |
| 2026-05-16 | [phase0-substrate-audit](cases/2026-05-16-phase0-substrate-audit.md) | Håvard Bartnes (founder) |
| 2026-05-16 | [opencode-port-feasibility](cases/2026-05-16-opencode-port-feasibility.md) | Håvard Bartnes (founder) |
| 2026-05-16 | [opencode-phase1-runtime](cases/2026-05-16-opencode-phase1-runtime.md) | Håvard Bartnes (founder) |
| 2026-05-10 | [frida-first-run](cases/2026-05-10-frida-first-run.md) | Frida |
| 2026-05-09 | [stale-state-read-graduation](cases/2026-05-09-stale-state-read-graduation.md) | Håvard Bartnes (founder dogfood) |
| 2026-05-09 | [plugin-form-dogfood](cases/2026-05-09-plugin-form-dogfood.md) | Håvard Bartnes (founder self-dogfood) |
| 2026-05-09 | [consistency-as-evidence-graduation](cases/2026-05-09-consistency-as-evidence-graduation.md) | Håvard Bartnes (founder dogfood) |
| 2026-05-09 | [bias-cluster-graduation](cases/2026-05-09-bias-cluster-graduation.md) | Håvard Bartnes (founder dogfood) |
| 2026-05-08 | [bentes-install-model](cases/2026-05-08-bentes-install-model.md) | Daniel Bentes |
| 2026-05-01 | [framework-self-correction](cases/2026-05-01-framework-self-correction.md) | internal-dogfood |
| 2026-04-30 | [drew-hoskins-takehome](cases/2026-04-30-drew-hoskins-takehome.md) | Drew Hoskins |
| 2026-04 | [tic-tac-toe](cases/2026-04-tic-tac-toe.md) | internal-dogfood |
| 2026-04 | [macos-fileviewer](cases/2026-04-macos-fileviewer.md) | internal-dogfood |
| 2026-04 | [macos-can-i-open](cases/2026-04-macos-can-i-open.md) | internal-dogfood |

## By mechanism

This index lists **mechanism-origin cases only** — cases that produced a named framework mechanism. Evidence-only cases (first-run observations, feasibility research, audits that queued rather than shipped) are deliberately absent; [By date](#by-date), above, is the complete index. Verified 2026-07-30: of 13 cases previously absent, 5 had shipped a mechanism and were missing — those are now listed; the other 8 are evidence-only and stay out.

| Mechanism | Origin case |
|---|---|
| `/mycelium:scaffold-cost-check` + APEX-extended `/dora-check` (3 mandatory AI fields) | [faros-whiplash-integration](cases/2026-06-07-faros-whiplash-integration.md) |
| Guardrail **G-D7** (OST-routing ritual, `harness/guardrails-discovery.md`, NUDGE tier) | [alex-cohort-sessions-2-3](cases/2026-05-30-alex-cohort-sessions-2-3.md) |
| Post-build-silence nudge + BLUF/Footnote output convention (`G-C1`) | [alex-cohort-first-run](cases/2026-05-26-alex-cohort-first-run.md) |
| Hook-leak fix (`0 corrections`/`0 skills` now distinguish not-initialized from empty) + AGENTS.md say-yes-or-skip framing | [frida-first-run](cases/2026-05-10-frida-first-run.md) |
| Cowork runtime-gap partial fix (v0.49.21) + platform gap escalated upstream | [cowork-runtime-gap](cases/2026-06-19-cowork-runtime-gap.md) |
| Pre-push delivery gate (Layer 3) + `check_coverage_floor.py` + `check_legacy_paths.py` (test-on-add / rot guards) | [legacy-path-rot-guard](cases/2026-06-18-legacy-path-rot-guard.md) |
| `engine/autonomous-mode.md` (autonomous-mode declaration + substitution ladder) | [fable5-autonomous-run](cases/2026-06-11-fable5-autonomous-run.md) |
| Render fleet: `/mycelium:{diamond,ost,cycle}-render` + `/mycelium:render` dispatcher + Check 43 | [render-fleet-foundation](cases/2026-06-07-render-fleet-foundation.md) |
| `/mycelium:framework-health` temporal-independence rule (4e/4b/4d) | [framework-health-temporal-independence](cases/2026-06-07-framework-health-temporal-independence.md) |
| Canvas-vs-reality drift detection (human-task reconciliation in `/canvas-health` + hooks) | [canvas-drift-reconciliation](cases/2026-05-28-canvas-drift-reconciliation.md) |
| Plugin-form install model + single-plugin marketplace | [bentes-install-model](cases/2026-05-08-bentes-install-model.md) |
| `/mycelium:setup` skill (idempotent first-run project init) | [bentes-install-model](cases/2026-05-08-bentes-install-model.md) |
| Skill namespacing convention (`/mycelium:<name>`) | [bentes-install-model](cases/2026-05-08-bentes-install-model.md) |
| AGENTS.md as canonical cross-agent instructions surface | [bentes-install-model](cases/2026-05-08-bentes-install-model.md) |
| `/mycelium:start` welcome + universal-flow brief (closes install→value void) | [plugin-form-dogfood](cases/2026-05-09-plugin-form-dogfood.md) |
| `/mycelium:migrate-from-legacy` + `--migrate-to-plugin` flag | [plugin-form-dogfood](cases/2026-05-09-plugin-form-dogfood.md) |
| Validator Check 27 (skills-tree parity) + manifest-file watching in Check 26 | [plugin-form-dogfood](cases/2026-05-09-plugin-form-dogfood.md) |
| Hard-gate ordering pattern in skill SKILL.md (detection-then-route) | [plugin-form-dogfood](cases/2026-05-09-plugin-form-dogfood.md) |
| Anti-pattern #7 *Consistency-as-Evidence* | [consistency-as-evidence-graduation](cases/2026-05-09-consistency-as-evidence-graduation.md) |
| Anti-pattern #8 *Stale State Read* | [stale-state-read-graduation](cases/2026-05-09-stale-state-read-graduation.md) |
| `/devils-advocate` Technique 4 (attribution-vs-consistency) | [bias-cluster-graduation](cases/2026-05-09-bias-cluster-graduation.md) + [consistency-as-evidence-graduation](cases/2026-05-09-consistency-as-evidence-graduation.md) |
| `/devils-advocate` Technique 5 (ambient assertion-shape triggering) | [bias-cluster-graduation](cases/2026-05-09-bias-cluster-graduation.md) |
| `/corrections-audit` Step 6d (consistency-as-evidence detection) | [consistency-as-evidence-graduation](cases/2026-05-09-consistency-as-evidence-graduation.md) |
| `/corrections-audit` Step 6e (stale-state-read detection) | [stale-state-read-graduation](cases/2026-05-09-stale-state-read-graduation.md) |
| Validator Check 29 (stale-state-read pattern scan) | [stale-state-read-graduation](cases/2026-05-09-stale-state-read-graduation.md) |
| `CLAUDE.md` G-P-pre item 9 (attribution check on causal claims) | [consistency-as-evidence-graduation](cases/2026-05-09-consistency-as-evidence-graduation.md) |
| `/mocked-persona-interview` | [macos-fileviewer](cases/2026-04-macos-fileviewer.md) |
| `/feedback-review` | [macos-fileviewer](cases/2026-04-macos-fileviewer.md) |
| `/framework-health` | [macos-fileviewer](cases/2026-04-macos-fileviewer.md) |
| `/canvas-health` | [macos-fileviewer](cases/2026-04-macos-fileviewer.md) |
| `/diamond-progress pivot/park/kill` | [macos-fileviewer](cases/2026-04-macos-fileviewer.md) |
| `meta_dogfood` project type | [macos-fileviewer](cases/2026-04-macos-fileviewer.md) |
| Memory boundary doc | [macos-fileviewer](cases/2026-04-macos-fileviewer.md) |
| Reflexion-hook scoping | [macos-fileviewer](cases/2026-04-macos-fileviewer.md) |
| `cycle-history.yml` + adaptive thresholds | [macos-fileviewer](cases/2026-04-macos-fileviewer.md) |
| `/interview` Phase 0 path selector | [hoskins-takehome](cases/2026-04-30-drew-hoskins-takehome.md) |
| Constraint-first preflight | [hoskins-takehome](cases/2026-04-30-drew-hoskins-takehome.md) |
| "Eval Overfitting" anti-pattern | [hoskins-takehome](cases/2026-04-30-drew-hoskins-takehome.md) |
| "Negative Documentation" anti-pattern | [hoskins-takehome](cases/2026-04-30-drew-hoskins-takehome.md) |
| Guardrail G-V12 | [framework-self-correction](cases/2026-05-01-framework-self-correction.md) |
| Guardrail G-P-pre | [framework-self-correction](cases/2026-05-01-framework-self-correction.md) |
| `/xai-check` + Gate 13 + AI System Card | [framework-self-correction](cases/2026-05-01-framework-self-correction.md) |
| Check 26 | [framework-self-correction](cases/2026-05-01-framework-self-correction.md) |
| Warnings ingestor + handbook | [framework-self-correction](cases/2026-05-01-framework-self-correction.md) |
| `consistency-check-spec` (cluster spec) | [framework-self-correction](cases/2026-05-01-framework-self-correction.md) + 2026-05-08 spec graduation |

## By contributor

This page is the receipts-side cross-link to the canonical [CONTRIBUTORS.md](../../CONTRIBUTORS.md). Names + project credit live there; per-case detail lives here.

Generated from the canonical `contributor` field in each case's frontmatter; session context lives in `contributor_note`. Check 49 enforces the canonical form, so this table can be regenerated rather than hand-maintained.

| Contributor | Cases |
|---|---|
| [Alex](../../CONTRIBUTORS.md#v031x--cohort-first-run-friction-output-density--post-build-silence) | [alex-cohort-sessions-2-3](cases/2026-05-30-alex-cohort-sessions-2-3.md), [alex-cohort-first-run](cases/2026-05-26-alex-cohort-first-run.md) |
| Dagfinn Dybvig | [dagfinn-minilisp-vibe-mistral](cases/2026-06-23-dagfinn-minilisp-vibe-mistral.md) |
| [Daniel Bentes](../../CONTRIBUTORS.md#v090--computational-enforcement-layer) | [bentes-install-model](cases/2026-05-08-bentes-install-model.md) |
| [Drew Hoskins](../../CONTRIBUTORS.md#v0150--scenarios-as-first-class-primitive) | [drew-hoskins-takehome](cases/2026-04-30-drew-hoskins-takehome.md) |
| Edith-Mari Pedersen Bartnes | [edith-mari-book-project](cases/2026-05-20-edith-mari-book-project.md) |
| Frida | [frida-first-run](cases/2026-05-10-frida-first-run.md) |
| Håvard Bartnes | [cowork-runtime-gap](cases/2026-06-19-cowork-runtime-gap.md), [legacy-path-rot-guard](cases/2026-06-18-legacy-path-rot-guard.md), [fable5-autonomous-run](cases/2026-06-11-fable5-autonomous-run.md), [render-fleet-foundation](cases/2026-06-07-render-fleet-foundation.md), [framework-health-temporal-independence](cases/2026-06-07-framework-health-temporal-independence.md), [faros-whiplash-integration](cases/2026-06-07-faros-whiplash-integration.md), [architecture-discovery-narrowed](cases/2026-06-01-architecture-discovery-narrowed.md), [phase0-substrate-audit](cases/2026-05-16-phase0-substrate-audit.md), [opencode-port-feasibility](cases/2026-05-16-opencode-port-feasibility.md), [opencode-phase1-runtime](cases/2026-05-16-opencode-phase1-runtime.md), [stale-state-read-graduation](cases/2026-05-09-stale-state-read-graduation.md), [plugin-form-dogfood](cases/2026-05-09-plugin-form-dogfood.md), [consistency-as-evidence-graduation](cases/2026-05-09-consistency-as-evidence-graduation.md), [bias-cluster-graduation](cases/2026-05-09-bias-cluster-graduation.md) |
| internal-dogfood | [l1-population-read](cases/2026-08-16-l1-population-read.md), [canvas-drift-reconciliation](cases/2026-05-28-canvas-drift-reconciliation.md), [framework-self-correction](cases/2026-05-01-framework-self-correction.md), [tic-tac-toe](cases/2026-04-tic-tac-toe.md), [macos-fileviewer](cases/2026-04-macos-fileviewer.md), [macos-can-i-open](cases/2026-04-macos-can-i-open.md) |

### How to get listed

See [CONTRIBUTORS.md "How to get listed"](../../CONTRIBUTORS.md#how-to-get-listed). Surface friction, document it, watch the friction shape the framework — then your name lands on this page (and yours alone).
