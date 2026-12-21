# Install variants, migration, and upgrading

**Audience**: operators choosing an install path, migrating between forms, or upgrading an existing project.
**Time to read**: 10 min.
**Last updated**: 2026-06-05.

Mycelium runs as a Claude Code plugin (post-v0.20.0) and as a legacy npx-degit install (pre-v0.20.0, deprecated). This page covers all install paths, the migration between them, upgrading, and self-hosted runtimes.

## Recommended: plugin install (any project, brownfield-safe)

Inside Claude Code:

```
/plugin marketplace add haabe/mycelium
/plugin install mycelium@haabe-mycelium
/mycelium:start
```

`/mycelium:start` is the recommended first-run command. It composes `/mycelium:setup` (project-state directories under `.claude/`) and `/mycelium:interview` (10-minute discovery on your idea) into one invocation, with a short welcome to bridge the install-to-value gap. Both sub-skills remain invocable directly if you prefer piecewise. None of the steps touch your project root files (CLAUDE.md, README, LICENSE). Idempotent: re-running on an initialized project routes to `/mycelium:diamond-assess` instead.

Skills are namespaced (`/mycelium:<name>`) per Anthropic's plugin convention. Use `/myc<Tab>` to expand the prefix, or invoke in prose ("run mycelium start", "have mycelium assess current state"). Claude Code routes either form.

For a step-by-step first-run walkthrough, see [get-started.md](get-started.md).

### In a Claude Code Project (cloud threads)

In a Claude Code Project, add the plugin under **Project settings > Plugins**. A cloud thread does not load a plugin that a repository enables in its `.claude/settings.json`, so a thread started there runs without Mycelium: no skills, locks, gates or guards, and nothing says so. Claude Code's Projects documentation (public beta, read on 2026-09-25) states this and gives the Project settings route. It also says that with several repositories in one Project, hooks and permission rules come from above the clones, where no repository's settings apply. That is all from Anthropic's documentation, not from running Mycelium in a Project: whether the plugin's hooks fire once it is added under Project settings has not been checked.

## Legacy install (deprecated as of v0.20.x)

The `npx degit haabe/mycelium` install path is **no longer supported** for new installs. As of v0.20.x, framework reference content (skills, hooks, engine, schemas, scripts) lives in the plugin cache, not in the user's project. A fresh `npx degit` would land an empty `.claude/` with no skills to invoke and no hooks to fire.

Existing legacy installs continue to work locally. To migrate to plugin form, see the migration section below. To recover from a broken legacy refresh, see [migration.md#recovering-from-a-broken-legacy-refresh](migration.md#recovering-from-a-broken-legacy-refresh).

Legacy removal was scheduled for v0.21.0 (target 2026-06-09). **That did not happen** — v0.21.0 shipped 2026-05-09 and `.claude/manifest.yml` and `upgrade.sh` are both still present as of 0.66.x. The legacy tree is unmaintained rather than removed; treat plugin form as the only supported install and `npx degit` as non-functional.

## Migrating from legacy to plugin form

If you already installed Mycelium via `npx degit` and want to switch to plugin form, your project state (canvas, diamonds, memory, decision log) is preserved. The agent-driven path:

```
/plugin marketplace add haabe/mycelium
/plugin install mycelium@haabe-mycelium
/mycelium:migrate-from-legacy
```

The skill walks through detection, plugin verification, the explicit "what will and will not change" preview, the migration script, and verification. Migration is reversible via git (`git reset --hard HEAD` before committing).

Or run the script directly: `bash .claude/scripts/upgrade.sh --migrate-to-plugin`. Use `--check-migration` to see which form your project is on without making changes. Both flags exist only in a `.claude/scripts/upgrade.sh` from v0.20.10 or later that the legacy install left in your project; the copy the plugin carries has neither. Full guide: [migration.md](migration.md).

> **Heads-up if your install is older than v0.20.10**: the `--migrate-to-plugin` flag was added in v0.20.10. If your local `.claude/scripts/upgrade.sh` predates it, the script will treat the flag as a version arg and fail with "Failed to pull upstream. Check version/tag exists: --migrate-to-plugin". Refreshing the script with `bash .claude/scripts/upgrade.sh` (no args) used to fix this and no longer does, because upstream stopped shipping the legacy files. Follow the manual steps instead: [migration.md, Path C](migration.md#path-c-manual). Surfaced during the maintainer's own self-migration on 2026-05-09.

## Upgrading

Mycelium is not a software library; it's instructions that reshape agent behavior. Upgrading replaces framework files while preserving your project state.

**Plugin form** (recommended, post-v0.20.0):

```
claude plugin update mycelium@haabe-mycelium
```

Run that in your shell, then `/reload-plugins` in a running session (or start a new one). In a
session you can also open `/plugin`, find Mycelium under **Installed**, and choose Update.

Auto-update is off by default for this marketplace: Claude Code turns it on only for Anthropic's own
marketplaces. To turn it on, open `/plugin`, go to **Marketplaces**, pick `haabe-mycelium` and
choose **Enable auto-update**. New versions then install in the background and ask you to run
`/reload-plugins`.

**Legacy form**:

```bash
bash .claude/scripts/upgrade.sh          # latest
bash .claude/scripts/upgrade.sh v0.12.0  # specific version
```

After upgrading, run `/mycelium:diamond-assess` (plugin form) or `/diamond-assess` (legacy) to see your work through the new version's lens.

## Self-hosted runtimes

Mycelium runs on [opencode](https://github.com/anomalyco/opencode) with local models (Ollama, LM Studio) for users who want to escape Claude Code's pricing model. The substrate ports verbatim; three runtime safety mechanisms degrade to model-following-instructions rather than structural enforcement. Honest support matrix and setup steps: [integrations/opencode.md](integrations/opencode.md).

Other integrations: [Codex](integrations/codex.md), [Cursor](integrations/cursor.md), [Mistral Vibe](integrations/vibe.md) (the gates run once one command declares them in the project; no session-start hook, and the page names the workaround for the contract).
