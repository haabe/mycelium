# Using Mycelium with OpenAI Codex CLI

**Audience**: developers using [Codex CLI](https://github.com/openai/codex) as their primary AI coding runtime who want Mycelium's product-thinking discipline and runtime enforcement.
**Time to read**: 4 min.
**Last updated**: 2026-09-29.
**Status**: Mycelium installs as a Codex plugin, its 65 skills load, and once you trust its hooks the session-start contract and the discovery routing work (measured on Codex CLI 0.158.0, 2026-09-29). Until you trust them, no hook runs and nothing says so; the entry skills now check and tell you. Gaps below.

## Why this fits cleanly

Codex CLI's hook system uses Claude Code's exact event vocabulary — `SessionStart`, `PreToolUse`, `PostToolUse`, `UserPromptSubmit`, `Stop`, `PreCompact`, `PostCompact`, `SubagentStart`, `SubagentStop`, plus `PermissionRequest`. The stdin payload field names (`tool_name`, `tool_input`, `cwd`, `tool_response`, `hook_event_name`) match Claude Code's byte-for-byte (verified against [developers.openai.com/codex/hooks](https://developers.openai.com/codex/hooks) 2026-05-26). Mycelium's hook scripts run unmodified.

The one surface difference: Codex has no native `PostToolUseFailure`. Failures still surface in `PostToolUse` with the error captured in `tool_response`. A small shim script (`codex-postfailure-shim.sh`) inspects `tool_response` and delegates to `reflexion-gate.sh` only on failure.

## What works on Codex today

| Capability | Status | Notes |
|---|---|---|
| Canvas YAML, memory, decision-log, corrections, patterns | ✅ Fully portable | Pure files. |
| `AGENTS.md` instructions | ✅ Read natively | Codex's primary; Mycelium ships it. |
| Skills (65 skills, frontmatter-driven discovery) | ✅ Load from the plugin | All 65 load as `mycelium:name` through `.codex-plugin/plugin.json` (measured 2026-09-29). `${CLAUDE_PLUGIN_ROOT}` paths inside a skill are not expanded; see "Honest gaps". |
| Validators (`validate_canvas.py`, `validate-template.sh`) | ✅ Run unchanged | Harness-agnostic. |
| MCP server integrations | ✅ Native | Both speak MCP. |
| Pre-task gate (preflight, scope, framework-guard) | ✅ Hook-enforced | `PreToolUse` identical event + payload. No Mycelium hook checks that a file was read before it is edited. |
| Post-write nudge / change-log / diamond-audit | ✅ Hook-enforced | `PostToolUse` identical. |
| Reflexion loop (auto-retry on tool failure) | ✅ Hook-enforced via shim | `codex-postfailure-shim.sh` filters `PostToolUse` for error in `tool_response`. |
| Autonomous-run evidence guard | ✅ Hook-enforced | `autonomous-evidence-guard.sh`, registered on this surface since v0.44.1. |
| Pre-task context injection (G-P-pre) | ✅ Hook-enforced | `UserPromptSubmit` identical. |
| Session-start preflight | ✅ Hook-enforced | `SessionStart` identical. |
| Stop check (Mycelium guardrails + feedback loops) | ✅ Hook-enforced | `Stop` identical. |

**Net**: with the hooks trusted, the same hook scripts run on Codex as on Claude Code, except `gate-override-check.sh`. It is not the same enforcement: where Claude Code would ask you, Codex refuses; a gate that cannot run lets the call through, because Codex has no setting for that; and a sub-agent's write to the canvas is not refused. See "Honest gaps" below.

## Setup as a plugin (recommended, v0.286.0)

```bash
codex plugin marketplace add haabe/mycelium
codex plugin add mycelium@haabe-mycelium
```

Then open `/hooks` inside Codex, review the Mycelium entries, trust them, and start a new session.
**Until you do, no Mycelium hook runs**: no gates, no operating contract at session start, and no
error. Measured 2026-09-29: the same prompt in a fresh project wrote a source file with the hooks
untrusted, and stopped to ask who the file was for with them trusted. The entry skills (`$start`,
`$setup`, `$adopt`, `$interview`, `$diamond-assess`) check a file the hooks write,
`.claude/state/hooks-alive`, and tell you when it is missing or over an hour old.

Codex reads `.codex-plugin/plugin.json`, which points at `hooks/hooks.codex-plugin.json`: the same
hooks as `hooks.codex.json`, generated from it, with the plugin root taken from
`CLAUDE_PLUGIN_ROOT`, which Codex sets for plugin hooks. Without that manifest Codex falls back to
the Claude Code file `hooks/hooks.json` and drops its four `async` hooks at load (change-log,
read-log, diamond-state-audit and the background session-start checks).

Since 0.332.0 the plugin folder also carries a root `plugin.json` in the Agent Plugins 1.0 format,
for Mistral Vibe. Codex reads a root manifest of that format first, and takes its hooks from the
manifest's `com.openai` extension or, when there is none, from `.codex-plugin/plugin.json`. The
root manifest has no such extension, so the hooks above are still the ones Codex runs (read in
Codex's source at 0.166.0; a test in `tests/python/test_vibe.py` fails if the extension is added).

Skills are invoked with `$name` on Codex (`$start`), not `/mycelium:start`; the skill text still
names the Claude Code form.

## Setup from a clone (hooks for one project, no plugin)

```bash
# 1. Install Codex CLI (see github.com/openai/codex for current method)
# 2. Install Mycelium in your project (or use the plugin install)
git clone https://github.com/haabe/mycelium
cd mycelium

# 3. Generate the Codex hook config.
#    Do NOT symlink or copy hooks.codex.json directly — it is a TEMPLATE whose
#    commands carry a __MYCELIUM_PLUGIN_ROOT__ placeholder, because a plugin
#    cannot know its own install path. This script self-locates, substitutes the
#    real path, and refuses to write unless every hook script it names exists.
bash plugins/mycelium/hooks/install-runtime-hooks.sh codex "$project_root"

#    Re-run it after every plugin upgrade — the resolved path carries the version.
#    Hooks of your own in that file are kept (since 0.339.10; before that a re-run removed them).

# 4. Codex does NOT auto-export CLAUDE_PROJECT_DIR. Set it once in your shell:
#    (add to ~/.zshrc or ~/.bashrc; or wrap each codex invocation)
export CLAUDE_PROJECT_DIR="$(pwd)"

# 5. Verify hook discovery
codex --help  # confirm CLI is installed

# 6. TRUST the hooks, or none of them run. Open /hooks inside Codex, review the
#    Mycelium entries, and trust them. See "A configured hook is not a running hook".
```

For user-level (cross-project) install, drop the same file at `~/.codex/hooks.json`. If you prefer TOML, the same definitions can be inlined under `[[hooks.PreToolUse]]` etc. in `~/.codex/config.toml`.

## A configured hook is not a running hook

On Codex, installing the hook config is not enough. Three conditions decide whether Mycelium's gates execute, and the plugin cannot see any of them from the inside: a skipped hook produces no error and no output.

1. **Hook trust.** Codex docs: "Before a non-managed hook can run, Codex requires you to review and trust the exact hook definition. Codex records trust against the hook's current hash, so new or changed hooks are marked for review and skipped until trusted." Trust the Mycelium hooks through `/hooks` after step 3. **Do it again after every plugin upgrade**: step 3 rewrites the resolved path into each command, which changes the hash, so every hook returns to *skipped* until you re-trust it.
2. **Project trust.** Project-level hooks load only when the project's `.codex/` layer is trusted, and since Codex CLI 0.150.0 "Untrusted projects no longer supply project-level `AGENTS.md` instructions". In an untrusted project you get neither the gates nor the operating contract.
3. **Managed-hooks-only organisations.** An administrator can set `allow_managed_hooks_only = true` in `requirements.toml`, which ignores user, project, session and plugin hooks. There you get Mycelium's method (skills, canvas, AGENTS.md once trusted) without its enforcement, unless your administrator adds the hooks to the managed set.

**How to tell.** Ask the agent to edit a source file in a fresh project before any discovery work. With the hooks running, the discovery gate answers. If the edit goes straight through, open `/hooks` and look for entries marked for review.

Read from the [Codex hooks docs](https://learn.chatgpt.com/docs/hooks) and the 0.150.0 release notes on 2026-09-17. Not dated: which release introduced hook trust. The 2026-08-18 end-to-end run below had the hooks firing, so either the hooks were trusted during that run or the gate arrived later.

## The PostToolUseFailure gap

Codex's hook events list does not include a dedicated failure event. Tool failures still produce a `PostToolUse` invocation; the `tool_response` field carries the error.

Mycelium ships [`codex-postfailure-shim.sh`](../../plugins/mycelium/hooks/codex-postfailure-shim.sh) which:
1. Receives Codex's `PostToolUse` JSON on stdin.
2. Inspects `tool_response` for any of: `success: false`, non-empty `error`, non-zero `exit_code`, `is_error: true`.
3. On success, exits 0 immediately (no-op).
4. On failure, pipes the original stdin through to `reflexion-gate.sh` for the standard project-relevance filter and reflexion prompt.

This is mechanically equivalent to a native `PostToolUseFailure` for Mycelium's purposes. The shim is ~25 lines; the only risk is false-negatives if Codex emits a failure shape the shim doesn't recognize. If that happens, extend the field list at the top of the shim.

## Event-name mapping

No mapping needed — Codex uses PascalCase event names identical to Claude Code.

| Claude Code | Codex | Notes |
|---|---|---|
| `PreToolUse` | `PreToolUse` | Identical. |
| `PostToolUse` | `PostToolUse` | Identical. |
| `PostToolUseFailure` | — | Emulated via `PostToolUse` + shim. |
| `SessionStart` | `SessionStart` | Identical. |
| `Stop` | `Stop` | Identical. |
| `UserPromptSubmit` | `UserPromptSubmit` | Identical. |
| `PreCompact` / `PostCompact` | `PreCompact` / `PostCompact` | Codex adds `PostCompact`; Mycelium doesn't use it yet. |
| (n/a) | `PermissionRequest` | Codex-only; out of scope for Mycelium today. |

## Honest gaps

- **No native `PostToolUseFailure`** — covered by the shim above. If/when Codex adds the event, drop the shim and point the hook at `reflexion-gate.sh` directly.
- **Skill invocation** — all 65 skills load from the plugin as `mycelium:name` (measured 2026-09-29), mentioned on Codex as `$mycelium:name`. Since 0.286.3 the next item prints that form on Codex and the operating contract gives the agent the mapping; the skills' own text still says `/mycelium:name`. References to `${CLAUDE_PLUGIN_ROOT}/...` inside a skill are not expanded for skills (openai/codex#35702); the agent has to find the file under the plugin's skill root.
- **No `ask` from a hook** — Codex parses `permissionDecision: "ask"`, marks the hook failed and lets the call through. The guard that protects Mycelium's off-switch files therefore refuses on Codex (the hook commands carry `MYCELIUM_RUNTIME=codex`) where on Claude Code it asks you. Write those files yourself, or set `MYCELIUM_GUARD_STATE_EDIT=1` in your own shell.
- **No Read tool** — Codex reads files through the shell, so the checks that key on a prior `Read` (read-before-research, and the re-read of `corrections.md` after it changes) see shell reads only through the `Bash` matcher. Not yet measured whether they block or pass there.
- **Measured 2026-09-29 (0.286.1)** — trusted PreToolUse shell hooks run on Codex. Codex writes files through its shell, and a `python3 -c 'Path("x").write_text(...)'` write passed the discovery gate until 0.286.1, which reads the literal path. Other interpreter forms with a computed path still pass as writes of unknown path.
- **Not yet measured** — behaviour on Windows, where `bash` in a hook can resolve to the WSL shim (openai/codex#38295).
- **Enforcement is opt-in and revocable** — hook trust, project trust and managed-hooks-only policy each switch the gates off silently. See "A configured hook is not a running hook" above.
- **`CLAUDE_PROJECT_DIR` not auto-exported** — set it in your shell. (Cursor exports this alias automatically; Codex doesn't.)

Verified primitives match against [Codex hooks docs](https://developers.openai.com/codex/hooks) 2026-05-26. **End-to-end Mycelium-on-Codex run executed 2026-08-18** (dogfood A/B): with the manifest installed, the hooks fired, the operating contract held, and version-bump plus decision-log discipline ran unprompted; without it, the same model on the same prompt cut two agent-contract files by 81% and 85%. The manifest is the enforcement. Adopt and report friction back via PR on `docs/receipts/cases/`.

## Related receipts

- [Cursor integration](cursor.md) — sibling adapter; calibration on "trivial port"
- [opencode integration](opencode.md) — calibration on "harder port" (deferred behind 3 upstream issues)
