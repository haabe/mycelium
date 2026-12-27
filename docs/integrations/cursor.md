# Using Mycelium with Cursor (1.7+)

**Audience**: developers using [Cursor](https://cursor.com) as their primary AI coding runtime who want Mycelium's product-thinking discipline and runtime enforcement on top.
**Time to read**: 4 min.
**Last updated**: 2026-05-26.
**Status**: Mycelium's hooks are registered for Cursor 1.7+ and matched against Cursor's hook documentation. Registered, not observed running: nothing here has been watched executing in Cursor (`plugins/mycelium/hooks/README.md` says the same). Where a hook asks you a question, Cursor's documentation says the ask is accepted and not enforced.

## Why this fits cleanly

Cursor 1.7 (released 2025-Q4) added a hook system that closely mirrors Claude Code's, including the native `postToolUseFailure` event that opencode still lacks. Cursor explicitly exports `CLAUDE_PROJECT_DIR` as an environment alias to signal that Claude Code hook scripts are intended to run unmodified. Mycelium's hook scripts use that env var plus stdin JSON fields (`tool_name`, `tool_input`, `file_path`, `cwd`, `command`) that match Cursor's payload field names byte-for-byte (verified against [cursor.com/docs/agent/hooks](https://cursor.com/docs/agent/hooks) 2026-05-26).

The only translation needed is event-name casing (Claude Code `PreToolUse` → Cursor `preToolUse`) and Claude Code's `UserPromptSubmit` → Cursor's `beforeSubmitPrompt`. Ship as a parallel `hooks.cursor.json`; the scripts themselves are reused verbatim.

## What works on Cursor today

| Capability | Status | Notes |
|---|---|---|
| Canvas YAML, memory, decision-log, corrections, patterns | ✅ Fully portable | Pure files. |
| `AGENTS.md` instructions | ✅ Read | Cursor reads `.cursorrules` and `AGENTS.md`. `/mycelium:setup` offers an `AGENTS.md`. Mycelium ships no `.cursorrules` and puts no `CLAUDE.md` in your project. |
| Skills (65 skills, frontmatter-driven discovery) | ✅ Native | Cursor honors skill discovery from `.claude/skills/` when configured. |
| Validators (`validate_canvas.py`, `validate-template.sh`) | ✅ Run unchanged | Harness-agnostic. |
| MCP server integrations | ✅ Native | Both speak MCP. |
| Pre-task gate (preflight, framework-guard) | ✅ Hook-enforced | `preToolUse` ≡ Claude `PreToolUse`. No Mycelium hook checks that a file was read before it is edited. |
| Scope hold (`scope-gate.sh`) | ⚠️ Registered, not shown to hold | It answers a write outside the named folders with an ask. Cursor's hooks page, read 2026-12-08, says an ask from `preToolUse` is accepted and not enforced today, and it names the shell tool `Shell` where the manifest matches `shell`. Nobody has run the hold on Cursor, so it may stop nothing there. |
| Post-write nudge / change-log / diamond-audit | ✅ Hook-enforced | `postToolUse` ≡ Claude `PostToolUse`. |
| Reflexion loop (auto-retry on tool failure) | ✅ Hook-enforced | `postToolUseFailure` fires natively. |
| Autonomous-run evidence guard | ✅ Hook-enforced | `autonomous-evidence-guard.sh`, registered on this surface since v0.44.1. |
| Pre-task context injection (G-P-pre) | ✅ Hook-enforced | `beforeSubmitPrompt` ≡ Claude `UserPromptSubmit`. |
| Session-start preflight | ✅ Hook-enforced | `sessionStart` ≡ Claude `SessionStart`. |
| Stop check (Mycelium guardrails + feedback loops) | ✅ Hook-enforced | `stop` ≡ Claude `Stop`. |

**Net**: "Hook-enforced" in this table means the hook is registered in `hooks.cursor.json` against Cursor's documented events. None of it has been observed running in Cursor. Known differences from Claude Code are under "Differences from Claude Code" and "Honest gaps" below.

## Setup

```bash
# 1. Install Cursor 1.7 or later from https://cursor.com
# 2. Install Mycelium in your project (or use the plugin install)
git clone https://github.com/haabe/mycelium
cd mycelium

# 3. Generate the Cursor hook config.
#    Do NOT symlink or copy hooks.cursor.json directly — it is a TEMPLATE. Its
#    commands carry a __MYCELIUM_PLUGIN_ROOT__ placeholder, because a plugin
#    cannot know where it is installed. This script self-locates and writes a
#    manifest with the real absolute path baked in, then verifies every hook
#    script it names actually exists before writing anything.
bash plugins/mycelium/hooks/install-runtime-hooks.sh cursor "$project_root"

#    Re-run it after every plugin upgrade — the resolved path carries the version.
#    Hooks of your own in that file are kept (since 0.339.10; before that a re-run removed them).

# 4. Confirm CLAUDE_PROJECT_DIR is exported (Cursor 1.7 sets this automatically;
#    fall back to a shell-level export if you run hooks from a non-Cursor terminal)
echo "$CLAUDE_PROJECT_DIR"

# 5. Restart Cursor. Hooks fire on first tool call.
```

For user-level (cross-project) install, run the same script with `$HOME` as the
project root — it writes `~/.cursor/hooks.json`. Do not hand-copy the template
there; an unsubstituted `__MYCELIUM_PLUGIN_ROOT__` makes every hook exit 127,
which the hook contract reads as "did not block" rather than as an error.

## Event-name mapping

| Claude Code (PascalCase) | Cursor (camelCase) |
|---|---|
| `PreToolUse` | `preToolUse` |
| `PostToolUse` | `postToolUse` |
| `PostToolUseFailure` | `postToolUseFailure` |
| `SessionStart` | `sessionStart` |
| `Stop` | `stop` |
| `UserPromptSubmit` | `beforeSubmitPrompt` |
| `PreCompact` | `preCompact` |

Stdin payload fields (`tool_name`, `tool_input`, `file_path`, `cwd`, `command`, `tool_response`) align. Cursor adds `workspace_roots`, `conversation_id`, `generation_id`, `cursor_version` — Mycelium scripts don't read those today.

## Differences from Claude Code

- `failClosed: true` is Cursor's explicit fail-closed switch: without it a hook that crashes or times out lets the action through. The shipped `hooks.cursor.json` sets it on `gate.sh` only. The scope hold and the framework guard do not carry it; add it to their entries there if you want them to fail closed on Cursor.
- Cursor's `beforeShellExecution` / `beforeReadFile` / `afterFileEdit` are *more granular* than Claude Code's tool-level hooks. Mycelium doesn't currently use them; future tightening (e.g., per-file pre-edit Read-state checks) could land here without re-architecting.
- Tab-completion hooks (`beforeTabFileRead`, `afterTabFileEdit`) are Cursor-only and out of scope for Mycelium today.

## Honest gaps

- **Not observed running.** The registration was checked against Cursor's documentation, not against a Cursor session.
- **An ask is not enforced.** Several of Mycelium's stops answer with a question to you: the scope hold, a write to a file that switches a stop off, an L5 launch. Cursor's hooks page, read 2026-12-08, says an ask from `preToolUse` is accepted and not enforced today, and Mycelium does not turn those asks into refusals on Cursor as it does on Codex and Vibe. So those stops may stop nothing there.
- **`gate-override-check.sh` is not registered on Cursor**, and a sub-agent's write to the canvas is not refused, because Cursor sends nothing that identifies a sub-agent.

If Cursor changes its event vocabulary or payload field names in a future release, the `hooks.cursor.json` mapping will need a touch-up but the scripts won't.

The framework-side gaps (substrate naming bias toward `.claude/`, skill namespacing) are tracked in the [substrate-neutralization audit](../receipts/cases/2026-05-16-phase0-substrate-audit.md) and apply equally across runtimes.

## Related receipts

- [opencode integration](opencode.md) — calibration baseline for "what a harder port looks like"
- [Phase 0 substrate-neutralization audit](../receipts/cases/2026-05-16-phase0-substrate-audit.md)
