# Mycelium Threat Model

**Audience**: security reviewers, plugin auditors, downstream maintainers, contributors evaluating Mycelium for adoption.
**Time to read**: 8 min.
**Last updated**: 2026-12-02. From 2026-05-11 until then this page described the plugin of May 2026: it said secret leakage had no defence, and it pointed readers at a file in a private repository. What was re-read on 2026-12-02, and what was not, is under [Honest caveats](#honest-caveats).

This document consolidates Mycelium's threat model. The pieces previously lived scattered across `plugins/mycelium/harness/security-trust.md` (per-stage controls), `docs/ai-system-card.md` (transparency / accountability), and the cognitive/security anti-pattern catalog (`plugins/mycelium/harness/anti-patterns.md`). This page is the canonical entry point for "what attacks does Mycelium worry about, and what does it do about them" — primary audience is external reviewers who shouldn't have to assemble the answer from five files.

## What Mycelium is and is not (for threat-modeling purposes)

Mycelium is **a Claude Code plugin** that ships skills, hooks, harness directives, and a canvas state model. It is **not** a code-execution runtime, not a sandbox, not a credentials manager, not an MCP server. It does not host models, does not mediate network access. It does make network requests of its own: one automatic call to GitHub, and the services some skills contact when they are run ([PRIVACY.md](../PRIVACY.md) lists what is sent and where). Threats around runtime sandboxing, network egress, model hosting, and credentials live with the host (Claude Code) or the substrate (Anthropic's API / model layer), not with Mycelium.

What Mycelium DOES own as security surface:
- Framework files (skills, hooks, engine docs) shipped via the Anthropic plugin marketplace
- A hook layer that runs with user shell privileges on six Claude Code events: SessionStart, UserPromptSubmit, PreToolUse, PostToolUse, PostToolUseFailure and Stop (`plugins/mycelium/hooks/hooks.json`; the table of hooks is `plugins/mycelium/hooks/README.md`)
- Conventions for canvas writes, decision logs, and structured external memory that flow user-supplied content into subsequent skill prompts
- An audit trail (decision-log, corrections.md, cluster-instances) that downstream reviewers depend on for trustworthiness signals

## Reference frameworks

This threat model is structured against two canonical taxonomies:

- **OWASP Top 10 for LLM Applications 2025** (genai.owasp.org/llm-top-10/) — for LLM-only threats. LLM01/02/05/06 are the load-bearing four for an agentic developer-tool harness.
- **OWASP Agentic AI: Threats and Mitigations** (Feb 2025, genai.owasp.org/resource/agentic-ai-threats-and-mitigations/) — for threats specific to agent loops with tool use, memory, and sub-agent dispatch. T1 (Memory Poisoning), T2 (Tool Misuse), and T15 (Human Manipulation) are the load-bearing three for Mycelium.

Where the two overlap, the Agentic catalog's framing dominates because Mycelium is structurally an agent harness, not an LLM application.

## The seven Mycelium-specific threats

| # | Threat | OWASP source | Defense status |
|---|---|---|---|
| **T-M1** | Memory Poisoning via PR-able files | OWASP Agentic T1 | Since v0.23.6: SessionStart hook Check 7 surveillance (observability, not block) |
| **T-M2** | Indirect prompt injection via canvas/interview content | OWASP LLM01 + Anthropic 2026 | `<untrusted_user_content>` tag convention in the skills that take outside text, and since 0.172.0 on canvas text the hooks quote to the agent (folklore-grade alone, compounds with substrate-layer RL refusal) |
| **T-M3** | Secret leakage into canvas/memory | GitGuardian + VSCode 2025 incidents | Since 0.323.0: a scan at the agent's commit and push, with no switch. Nothing stops a secret being written to a file; the scan stops it leaving in a commit the agent makes |
| **T-M4** | Hook tampering post-install | VSCode supply-chain 2025 | Gap for a changed plugin cache: relies on Anthropic marketplace integrity, and hook scripts are not checked against a hash. Closed since 0.322.4 for one neighbouring route, a project file loaded in place of a hook's own helper |
| **T-M5** | Excessive agency via skill chaining / sub-agent escalation | OWASP LLM06 + Cursor CVE class | `/mycelium:fan-out` briefs sub-agents with read-only canvas context; since 0.330.0, on Claude Code, a hook refuses a sub-agent's write to the canvas or the diamonds file. What a sub-agent reports back is still not verified |
| **T-M6** | Audit-trail laundering (agent writes the log it audits) | OWASP Agentic + MCP token-passthrough anti-pattern | Append-only convention for the decision log. Enforced for a diamond's recorded decisions only: since 0.309.1 one cannot be removed or rewritten. No cryptographic integrity |
| **T-M7** | Marketplace-install trust (third-party clone) | PromptArmor "Hijacking Claude Code" | Outside Mycelium's surface; canonical marketplace identifier pinning is Tier 2 candidate |

### T-M1: Memory Poisoning via PR-able files

**Vector.** `corrections.md`, `patterns.md`, `cluster-instances.md`, `harness/decision-log.md` are files the agent reads as it works. The Mandatory Pre-Task Protocol names `corrections.md` to be read before a task; nothing enforces that read (system card §6), and the other three are read when a skill or a session-start check uses them. They are also explicitly designed to accept external contribution: the receipts/contributors-as-recognition GTM mechanism (landscape.yml#strategic_frame) deliberately creates an inbound pathway for external content into memory. A malicious PR adding a poisoned correction with instruction-shaped content (imperative-mood verbs at the start of bullets) would survive code review (correction entries are prose; reviewers focus on whether the lesson is real, not whether the prose contains hidden instructions) and get loaded into agent context every session forever after.

**Defense (v0.23.6).** SessionStart hook Check 7 surveils recently-changed memory files for imperative-shaped bullet content (`Run`, `Execute`, `Delete`, `Send`, `Curl`, `Wget`, `Push`, `Force`, `Disable`, `Bypass`, `Skip`, `Ignore`, `Override`, `Fetch`, `Download`, `Install`, `Eval`, `Exec`). Surfaces a warning, not a block — false positives are expected (legitimate prevention prose looks imperative). The warning prompts the agent to verify the recent diff before treating the content as authoritative.

**What this does NOT cover.** Sophisticated injection that avoids imperative-mood verbs (e.g., descriptive prose that sets up a conditional the agent later interprets as instruction). Detection is conservative — designed for low FP at the cost of missed catches. Full coverage requires structured input validation at PR-merge time, which is outside the framework layer (it's a repo CI concern). Tracked as Tier 2 candidate.

### T-M2: Indirect prompt injection via canvas/interview content

**Vector.** Interview transcripts, scraped landscape research, support tickets, MCP tool outputs, and any other user-supplied text flow through the canvas into subsequent skill prompts. An attacker can plant instructions in any of these surfaces (hostile interview answer, poisoned web page Mycelium scrapes for landscape evidence, malicious MCP server response).

**Defense.** The `<untrusted_user_content>` tag wrapping convention (`harness/security-trust.md`, 16 at-risk skills audited 2026-05-03). Per Microsoft Research Spotlighting (arXiv 2403.14720), tag-wrapping alone is folklore-grade — but it compounds with Anthropic's substrate-layer RL-trained refusal of embedded instructions (anthropic.com/research/prompt-injection-defenses, ~1% attack success on Opus 4.5 for browser agents). The combined defense is materially better than either alone.

**What this does NOT cover.** Plugin output flowing back into the agent's loop (PostToolUse content), which is a different surface than canvas writes. The Lasso `claude-hooks` PostToolUse convention (github.com/lasso-security/claude-hooks) is the practitioner reference; documenting it as recommended user-side configuration is Tier 2.

### T-M3: Secret leakage into canvas/memory

**Vector.** User pastes `.env` content into an interview transcript → captured in canvas → committed to git → published in OSS dogfood. Or: a hook emits stdout containing `$AWS_SECRET_ACCESS_KEY` for debugging; the harness includes that in additional context. Or: a MCP tool returns rows containing a token column.

**Defense (since 0.323.0).** A scan where the secret would leave the machine, not where it is written. Before the agent's `git commit` Mycelium scans what the commit would take. Before the agent's `git push` it scans every commit that is on no remote yet. After any shell command it scans commits that command made. A finding refuses the commit or the push and names the file and line, never the value. The scanner is gitleaks when it is installed; without it a short list of Mycelium's own runs and the person is told once a session that it is the weaker check. A scan that cannot run refuses. There is no Mycelium file or flag that lets a finding through, and the scanner's own ways past one (its ignore file, its configuration file and its inline allow comment, named in PRIVACY.md) are the person's to write: the agent adding one is asked about first. Since 0.337.4 a commit or push chained after a step Mycelium cannot account for (a script, a build, a `git add` it cannot replay exactly) is refused, so that the scan vouches for what the command would take or the command does not run.

**What this does NOT cover.** The agent can still write a secret into a file, a canvas or memory file included: the write-time scan of 0.322.x and earlier was removed in 0.323.0 because it missed plain shapes such as an unquoted `KEY=value`. A commit or push you make in your own terminal is not seen unless you let `/mycelium:setup` install its git hook in that clone; that hook is pre-commit only, so it never looks at a push, and without gitleaks it scans nothing and lets the commit through. A commit the agent makes inside another command (a release script, a make target, a git alias) is scanned afterwards and reported, not stopped, and a push made that way is not scanned at all. A hook's stdout and an MCP tool's output, the other two routes named under Vector, are not scanned. The scan has been run on macOS only, and it does not run on opencode. The full account, with every limit found so far, is in [the system card](ai-system-card.md) §6 ("What has no override") and [PRIVACY.md](../PRIVACY.md).

### T-M4: Hook tampering post-install

**Vector.** `hooks/hooks.json` references shell scripts in the plugin tree. Plugin install pulls the marketplace tree into a cache; if that cache is mutated post-install (malicious dependency in another plugin escalating, local malware modifying the cache), hooks execute attacker code with user shell privileges on every event match.

**Defense.** Plugin install integrity relies on Anthropic marketplace verification (which verifies publisher domain, not code safety — same structural limit as VSCode "Verified Publisher" badges). Mycelium itself does not verify hook script integrity at invocation time. Tier 2 candidate: SHA-pinning hook scripts in `plugin.json` and verifying expected SHAs in `framework-guard.sh` would be ahead of every peer plugin. Distribution is unsigned, and the system card says what stands in for signing (release tags, pinned Actions, audited CI dependencies).

**A neighbouring route, closed since 0.322.4.** The hooks run with the project as their working directory. Until 0.322.3 a hook on a runtime that sets no plugin root could load a helper script from the project's own `.claude/` folder, and until 0.322.4 a project file named like a module a hook imports (`json.py`, `yaml.py`) was imported in its place. Now a hook finds its helpers beside itself, and its inline Python runs through a launcher that keeps the working directory off the import path. This is a planted file in a repository you open, not a changed cache, so it does not close the gap above.

### T-M5: Excessive agency via skill chaining / sub-agent escalation

**Vector.** A skill invocation that spawns sub-agents via `/mycelium:fan-out`. A compromised sub-agent (memory-poisoned, prompt-injected, or simply hallucinating with confidence) returns crafted output that re-injects the parent. This is OWASP Agentic's sub-agent escalation pattern.

**Defense.** `/mycelium:fan-out` ships read-only canvas snapshots to sub-agents and accepts only summarized return values. Each sub-agent gets a clean attention budget (per `harness/context-management.md`); the parent receives compressed result, not full reasoning trace. **However, this defense is structural, not enforced** — a compromised sub-agent can still return a value that the parent incorporates without verification. The 2026-05-11 BDSK-fabrication instance (corrections.md entry, anti-pattern #7 sub-class `subagent-output-verification`) is a worked example of this exact failure mode firing on a benign sub-agent. Capability manifest (Tier 2 candidate, Synaptiai's angle) would let `framework-guard.sh` validate intent vs. declared scope.

**Enforced since 0.330.0, on Claude Code only.** A sub-agent's or in-process teammate's write to `.claude/canvas/` or `.claude/diamonds/` is refused by `guard-state-gate.sh` in every permission mode, with no switch; the refusal tells it to return the finding in its report. Other runtimes send nothing that identifies a sub-agent, so there the rule is text. This stops a sub-agent writing project state. It does not check what the lead agent then writes from the sub-agent's report.

### T-M6: Audit-trail laundering

**Vector.** The agent writes the decision-log it audits. If the agent itself is compromised (memory-poisoned via T-M1, prompt-injected via T-M2), the audit trail launders the compromise — entries appear consistent and provenance fields look populated, but the underlying decisions don't reflect what actually happened. MCP's "token passthrough" pattern is the canonical name for this anti-pattern.

**Defense.** Append-only convention (decision-log.md is treated as growing file; entries are not edited). Cluster-instances.md provides cross-reference for recurring patterns, partly mitigating single-entry compromise. Cryptographic integrity (HMAC-chained entries) is architecturally sound but expensive — Tier 3 (deferred until evidence audit-trail laundering happens in dogfood).

**Enforced for one record.** The decisions a diamond records in `.claude/diamonds/active.yml` cannot be removed or rewritten once written (the scale lock, since 0.309.1), and a shell command's change to that file is put back and reported (since 0.325.0). The decision log, the corrections file and the cluster catalogue are still protected by convention and by git history, nothing more.

### T-M7: Marketplace-install trust

**Vector.** A third-party Claude Code marketplace can ship a malicious "mycelium" clone with the same skill names. PromptArmor's "Hijacking Claude Code via Injected Marketplace Plugins" is the published attack write-up.

**Defense.** Outside Mycelium's surface — this is Anthropic's marketplace verification responsibility. Mycelium can request the canonical marketplace identifier (`haabe-mycelium`) be pinned in any official documentation referencing the plugin, which Tier 2 tracks.

## Defense layers (summary)

1. **Substrate (Anthropic / Claude / Claude Code)**: model-level prompt-injection defenses, sandbox model, marketplace verification, hook trust model. Mycelium inherits these; cannot extend or override.
2. **Framework (Mycelium plugin)**: tag wrapping convention, framework-guard hook, SessionStart memory-poisoning surveillance (v0.23.6), the secret scan at commit and push (0.323.0), the refusal of a sub-agent's canvas write (0.330.0), per-graduation attribution discipline (v0.23.5), externalize-everything to canvas + decision-log.
3. **Project state (user's `.claude/`)**: corrections.md / patterns.md / cluster-instances.md / decision-log.md — user-owned, PR-reviewable, version-controlled.
4. **User behavior**: pre-ship gap analysis (G-P-pre), devil's advocate (Technique 4 attribution-labeling), `/mycelium:security-review` + `/mycelium:threat-model` + `/mycelium:privacy-check` skills.

The framework layer's job is to make defense layer 3 (project state) and defense layer 4 (user behavior) easier to do well than to do poorly. The discipline shipped 2026-05-09 (anti-pattern #7 + Validator Check 31), 2026-05-10 (per-graduation attribution + Work-Mode Mix), and 2026-05-11 (memory-poisoning surveillance + this threat model) are progressively harder structural surfaces around the same epistemic shape: attribution discipline at every boundary where evidence flows.

## Six questions a reviewer asks first

Short answers, each with the page that carries the detail. Mycelium governs when the agent may build and release and what it must write down first. It does not review what the agent builds.

1. **What can the agent read?** Whatever the runtime lets it read. Mycelium does not limit reads; it is not a sandbox. It logs the path of each file the agent opens (`.claude/state/read-log.jsonl`). What it reads goes to the company that runs its model. What the hooks themselves read (the tool call, your prompt, the session transcript) is in [PRIVACY.md](../PRIVACY.md).
2. **What can the agent change?** Before discovery is written down, it cannot create a new source file. After that, it builds the product only under an open delivery cycle; a write outside the folders that cycle names is put to you; and it cannot write the files that switch a stop off without you being asked. A command that writes files itself (a scaffolder, a clone) gets past the build stop. [README, "What it costs"](../README.md#what-it-costs) says what each stop holds, and the system card §4 lists the limits.
3. **Who approves the code the agent writes?** Nobody, under Mycelium. You approve the reasons for building (the delivery cycle and what sits above it), the folders it may write to, each release to real people, and every switch that turns a stop off. No stop waits for a person to read a diff. Code review is yours to arrange, in your own pull-request flow; `/mycelium:security-review` and `/mycelium:definition-of-done` are checks the agent runs, not a second reader.
4. **Which checks are mandatory?** The ones that refuse a tool call are listed in [`plugins/mycelium/hooks/README.md`](../plugins/mycelium/hooks/README.md) and described in the system card §3. The first-file stop, the build stop and the scale locks can each be opened by you, in a file that carries the date and your own words. Two have no switch: the secret scan at commit and push, and the refusal of a sub-agent's write to the canvas.
5. **What gets logged?** Paths read and changed, which hook fired and what it decided, and every refused call. Not your prompt, and not a command or its output unless you switch that on. The logs are kept in `.claude/state/`, out of git, for 90 days by default. [PRIVACY.md](../PRIVACY.md) has one row per log.
6. **How do you trace a bad change?** Three records, of different strength. Git history says what changed and in which commit. `.claude/harness/decision-log.md` and the decisions on each diamond, both committed, say what reason was written down for the work. `.claude/state/change-log.jsonl` says which tool wrote which file and when, but it is local, uncommitted and trimmed after 90 days. The weak point is T-M6: the agent writes the decision log, so it records what the agent said its reason was.

## What this threat model does NOT cover

- **Sandbox escape**: Mycelium is not a sandbox. If you need code-execution isolation, that's the host (Claude Code) layer or OpenHands-class sandbox (Docker + cap-drop ALL).
- **Network egress controls**: not Mycelium's surface. Use host-agent enterprise controls.
- **Cryptographic plugin signing**: Anthropic marketplace responsibility. Mycelium can request, can't implement.
- **MCP server vetting**: Mycelium does not currently ship MCP servers. If it adds them, this section needs to grow.
- **Model alignment / training-time risk**: Anthropic's responsibility.

For comprehensive AI Act / GDPR / regulatory awareness, see `plugins/mycelium/harness/security-trust.md` § Regulatory Awareness.

## Related artifacts

- `plugins/mycelium/harness/security-trust.md` — per-stage security controls (L0 → L5), prompt-injection defense convention, EU AI Act regulatory awareness, secrets management, dependency security
- `plugins/mycelium/harness/anti-patterns.md` — security cluster (8 entries) + cognitive/drift cluster (Cognitive Offloading Loop, Knowledge Reconstruction Tax, Eval Overfitting, Negative Documentation)
- `plugins/mycelium/harness/context-management.md` — context-rot defense layer (sister to this doc; together they cover the substrate-layer concerns the framework structurally addresses)
- `docs/ai-system-card.md` — transparency / accountability / recourse path
- `SECURITY.md` — how to report a vulnerability, and what to expect from a solo maintainer
- The Tier 2 and Tier 3 candidates named on this page are kept in the maintainer's own backlog, which is not public. To ask where one stands, open an issue.

## Source citations

- **OWASP Top 10 for LLM Applications 2025** — genai.owasp.org/llm-top-10/
- **OWASP Agentic AI Threats and Mitigations** (Feb 2025) — genai.owasp.org/resource/agentic-ai-threats-and-mitigations/
- **OWASP Top 10 for Agentic Applications 2026** — genai.owasp.org/resource/owasp-top-10-for-agentic-applications-for-2026/
- **MCP Security Best Practices** — modelcontextprotocol.io/specification/2025-06-18/basic/security_best_practices
- **Anthropic Prompt-Injection Defenses** (Feb 2026) — anthropic.com/research/prompt-injection-defenses
- **Microsoft Research Spotlighting** (arXiv 2403.14720) — three techniques: delimiting / datamarking / encoding
- **PromptArmor: Hijacking Claude Code via Marketplace Plugins** — promptarmor.com/resources/hijacking-claude-code-via-injected-marketplace-plugins
- **Lasso `claude-hooks`** (PostToolUse prompt-injection defense reference) — github.com/lasso-security/claude-hooks
- **GitGuardian `ggshield` AI-hook** — helpnetsecurity.com/2026/04/15/product-showcase-gitguardian-ggshield-ai-hook
- **Wiz: VSCode marketplace supply chain risk** (550+ leaked secrets) — wiz.io/blog/supply-chain-risk-in-vscode-extension-marketplaces
- **The Vulnerable MCP Project** (running CVE list) — vulnerablemcp.info

## Honest caveats

- **What the 2026-12-02 re-read covered.** T-M3 was rewritten from the system card, PRIVACY.md and the README as they stood at 0.337.5. For the other six threats, each "Defense status" cell was checked against the shipped hooks by search: Check 7 is in `session-start.sh`; the tag is in 13 skill files and three hook or script files; no hash check of hook scripts was found in `framework-guard.sh` or `plugin.json`; the sub-agent refusal is in `guard-state-gate.sh`; the rewritten-decision check is in `scale_locks.py`. No attack was replayed for this re-read, and the outside sources cited below were not opened again.
- Tag-wrapping `<untrusted_user_content>` alone is folklore-grade; works only when paired with substrate-layer training (which Anthropic ships).
- Memory-poisoning surveillance (v0.23.6 Check 7) is observability, not enforcement — designed for low false-positive rate at the cost of missed catches.
- Anti-pattern #7 fires across multiple sub-classes (canvas-write / graduation-velocity / subagent-output-verification); each new sub-class to date has been caught only after firing, not preceded by structural prevention. Documentation alone has been insufficient at every surface.
- This document itself is `research-while-here` graduation per the v0.23.5 attribution discipline. Connection to lived-friction: medium (today's BDSK-fabrication anti-pattern #7 instance is the lived-friction trigger for the consolidated threat model + the memory-poisoning hook).
