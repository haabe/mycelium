#!/usr/bin/env bash
#
# Mycelium → opencode skill provisioner (project-local vendoring).
#
# WHY: opencode discovers skills natively (reads .claude/skills/) but does NO
# ${...} interpolation of skill content, and its read tool treats a literal
# ${CLAUDE_PLUGIN_ROOT}/... path as project-relative → fails. 38 of 58 skills
# reference ${CLAUDE_PLUGIN_ROOT}/engine/… + /harness/… in load-bearing steps.
# (Verified against opencode 1.17.7, 2026-06-15: setting the env var does NOT fix
# this — resolution would depend on the model cat-ing via a shell, i.e. model-luck.)
#
# WHAT: copy the Mycelium skills + the framework folders they name (step 2) INTO the project's .claude/, and rewrite ${CLAUDE_PLUGIN_ROOT}/
# references to project-relative paths the opencode read tool resolves deterministically.
#
# SCOPE: opencode-only / opt-in. Invoked by /mycelium:setup Step 5 when opencode is
# the runtime. Claude Code users never run this (they read skills from the plugin cache).
#
# STALENESS: the vendored copies are a SNAPSHOT, not a live link — they go stale when
# the framework updates. Re-run this (or /mycelium:setup) after a framework upgrade to
# refresh. The script is idempotent: it copies fresh each run, then rewrites, so re-runs
# are safe and produce the same result.
#
# DUAL-AGENT CAVEAT: on a project used with BOTH Claude Code and opencode, the vendored
# .claude/skills/ copies may duplicate the plugin-cache skills Claude Code already loads.
# Provision only on opencode-primary projects.
#
# Usage: provision-skills.sh [PROJECT_ROOT]   (defaults to $PWD)

set -euo pipefail

# Resolve the plugin root in priority order so this works whether invoked by
# /mycelium:setup (CLAUDE_PLUGIN_ROOT set) OR run by hand from a git clone
# (CLAUDE_PLUGIN_ROOT unset — the common opencode case). The script lives at
# <plugin_root>/integrations/opencode/provision-skills.sh, so its own location
# resolves the plugin root for a clone without the user setting anything.
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]:-$0}")" && pwd)"
if [ -n "${CLAUDE_PLUGIN_ROOT:-}" ] && [ -d "${CLAUDE_PLUGIN_ROOT}/skills" ]; then
  PLUGIN_ROOT="${CLAUDE_PLUGIN_ROOT}"                       # Claude Code / explicit
elif [ -d "$SCRIPT_DIR/../../skills" ]; then
  PLUGIN_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"            # running from a git clone
else
  # NO GUESSED PATH, v0.88.0. This used to fall back to
  # $HOME/.claude/plugins/cache/mycelium-plugin/mycelium — a literal that never
  # resolved: the marketplace directory is `haabe-mycelium` and the cache is
  # versioned (.../mycelium/0.87.0/). Its only effect was to make the error
  # below name a directory that has never existed on any machine, sending the
  # reader to look for the wrong thing. A plugin cannot know where it is
  # installed; when the two real signals fail, say so instead of guessing.
  PLUGIN_ROOT=""
fi
PROJECT_ROOT="${1:-$PWD}"
DEST="$PROJECT_ROOT/.claude"
VENDOR="$DEST/mycelium"

if [ -z "$PLUGIN_ROOT" ] || [ ! -d "$PLUGIN_ROOT/skills" ]; then
  echo "ERROR: cannot find the Mycelium plugin (no skills/ dir at '${PLUGIN_ROOT:-<unresolved>}')." >&2
  echo "       Run this script from inside a Mycelium checkout, or set" >&2
  echo "       CLAUDE_PLUGIN_ROOT to the plugins/mycelium path and re-run." >&2
  exit 1
fi

# ---------------------------------------------------------------------------
# GUARD 1 (fail-closed): the project root must be a git root.
#
# WHY THIS IS FAIL-CLOSED AND NOT A WARNING. opencode resolves its "project
# directory" by walking UP from the working directory until it finds a marker.
# From a directory with no .git, it escapes upward and adopts an ancestor repo
# as the project — so canvas writes, vendored skills, and CLAUDE.md edits land
# in the WRONG repository. A user with a dotfiles repo in $HOME (common) who
# does `mkdir ~/myidea && cd ~/myidea && opencode` gets writes into ~/. That is
# data loss, not friction, so this refuses rather than warns.
#
# `git init` is the fix and it is cheap, so the failure mode of this guard
# (someone has to type one command) is far cheaper than the failure it prevents.
# Recorded as opp-009 in the dogfood project; the anchor fix previously existed
# only in a dogfood-local runner and never shipped to consumers.
#
# ESCAPE HATCH: MYCELIUM_ALLOW_NONGIT_ROOT=1 for the deliberate case (a project
# tracked by another VCS, or a sandbox the user genuinely wants). It is opt-in
# and named, so bypassing is a decision rather than an accident.
#
# A `.git` FILE IS A GIT ROOT TOO (0.319.1). In a git worktree, and in a
# submodule, `.git` is a one-line file naming the real directory, and it is the
# same marker opencode stops at. Until 0.319.1 this tested `-d`, so a worktree
# was refused as "not a git root" with the advice to run `git init` in it, and
# pointing this script at a worktree of the Mycelium checkout tripped this guard
# before GUARD 2 could say what it actually was.
# ---------------------------------------------------------------------------
if [ ! -e "$PROJECT_ROOT/.git" ] && [ "${MYCELIUM_ALLOW_NONGIT_ROOT:-0}" != "1" ]; then
  echo "ERROR: '$PROJECT_ROOT' is not a git root (no .git there)." >&2
  echo "" >&2
  echo "  opencode finds its project directory by walking UP from the working" >&2
  echo "  directory. Without a marker here, it adopts an ancestor repository" >&2
  echo "  instead, and Mycelium's writes land in the wrong repo." >&2
  echo "" >&2
  echo "  Fix (one command):   git init" >&2
  echo "" >&2
  echo "  Deliberate exception: MYCELIUM_ALLOW_NONGIT_ROOT=1 $0 $PROJECT_ROOT" >&2
  exit 1
fi

# ---------------------------------------------------------------------------
# GUARD 2 (fail-closed): refuse to vendor into the Mycelium checkout itself.
#
# The documented manual setup path said `git clone … && cd mycelium` and then
# `provision-skills.sh .` with the comment "'.' = your project root" — but after
# the cd, '.' IS the clone. Following the docs literally vendored Mycelium into
# Mycelium: 58 skills copied over themselves and their ${CLAUDE_PLUGIN_ROOT}
# references rewritten in place, corrupting the checkout. The doc is fixed, and
# this catches anyone following an older copy of it.
# ---------------------------------------------------------------------------
if [ "$(cd "$PROJECT_ROOT" && pwd -P)" = "$(cd "$PLUGIN_ROOT/../.." && pwd -P 2>/dev/null || echo /nonexistent)" ] \
   || [ -f "$PROJECT_ROOT/plugins/mycelium/manifest.yml" ]; then
  echo "ERROR: '$PROJECT_ROOT' looks like the Mycelium checkout itself, not your project." >&2
  echo "" >&2
  echo "  Provisioning here would vendor Mycelium into Mycelium and rewrite the" >&2
  echo "  checkout's own skill references in place." >&2
  echo "" >&2
  echo "  Pass YOUR project root explicitly:" >&2
  echo "    bash $0 /path/to/your-project" >&2
  exit 1
fi

echo "Mycelium → opencode provisioning"
echo "  plugin:  $PLUGIN_ROOT"
echo "  project: $PROJECT_ROOT"

# 1. Skills → .claude/skills/ (opencode discovers these natively).
#
#    A SKILL FOLDER THAT IS NOT OURS IS LEFT ALONE (v0.322.3; maintainer's ruling 2026-10-12, "Never
#    overwrite, never unasked"). Until 0.322.3 this was one `cp -R` over the whole folder, followed
#    by a path rewrite of EVERY markdown and YAML file under `.claude/skills/`, the person's own
#    skills included. Mycelium's skill folders are not namespaced here (opencode needs the plain
#    name), so a person's own `interview` or `setup` skill was overwritten, and their other skills
#    had text edited in place (blind read round 2, all three readers).
#    Now each folder this script copies carries a marker file. A folder with the marker is ours and
#    a re-run replaces it. A folder without it is the person's: skipped, and named in the report.
#    A copy made before 0.322.3 has no marker, so it is skipped too; the report says how to
#    refresh it. Only folders copied in this run have their paths rewritten.
MARK=".mycelium-vendored"
mkdir -p "$DEST/skills"
COPIED=()
SKIPPED=()
for src in "$PLUGIN_ROOT"/skills/*; do
  name="$(basename "$src")"
  dst="$DEST/skills/$name"
  if [ ! -d "$src" ]; then
    [ -e "$dst" ] || cp "$src" "$dst"     # a loose file beside the skills: only if not there yet
    continue
  fi
  if [ -e "$dst" ] && [ ! -f "$dst/$MARK" ]; then
    SKIPPED+=("$name")
    continue
  fi
  rm -rf "${dst:?}"
  mkdir -p "$dst"
  cp -R "$src/." "$dst/"
  printf 'Copied here by Mycelium (integrations/opencode/provision-skills.sh). A re-run replaces this whole folder.\nTo keep your own version of this skill, delete this file: the folder is then left alone.\n' > "$dst/$MARK"
  COPIED+=("$dst")
done

# 2. Referenced framework dirs → .claude/mycelium/<dir>/. Copy fresh.
#    EVERY FOLDER THE SKILLS NAME (v0.338.1). Until then only engine, harness, jit-tooling and
#    domains were copied, while step 3 rewrote every plugin path: 50 scripts, and the schemas,
#    templates and orchestration pages, were named at paths that did not exist, and the check in
#    step 4 passed because it looked for unrewritten variables only. `hooks` is not copied: the
#    skills mention it and run nothing from it, and opencode fires none of them.
VENDOR_DIRS="engine harness jit-tooling domains scripts schemas templates orchestration"
mkdir -p "$VENDOR"
for d in $VENDOR_DIRS; do
  if [ -d "$PLUGIN_ROOT/$d" ]; then
    rm -rf "${VENDOR:?}/$d"
    mkdir -p "$VENDOR/$d"
    cp -R "$PLUGIN_ROOT/$d/." "$VENDOR/$d/"
    find "$VENDOR/$d" -type d -name __pycache__ -prune -exec rm -rf {} +
  fi
done

# 3. Rewrite ${CLAUDE_PLUGIN_ROOT}/ references to project-relative paths.
#    Order matters: the more-specific skills/ rewrite first, then the general one.
#    Handles both ${CLAUDE_PLUGIN_ROOT} and $CLAUDE_PLUGIN_ROOT forms.
#    Portable in-place sed (BSD + GNU): -i.bak then remove the backup.
rewrite() {
  local target="$1"
  find "$target" -type f \( -name '*.md' -o -name '*.yml' -o -name '*.yaml' \) -print0 \
    | while IFS= read -r -d '' f; do
        sed -i.bak -E \
          -e 's#\$\{?CLAUDE_PLUGIN_ROOT\}?/skills/#.claude/skills/#g' \
          -e 's#\$\{?CLAUDE_PLUGIN_ROOT\}?/#.claude/mycelium/#g' \
          "$f"
        rm -f "$f.bak"
      done
}
# Only what this run copied (see step 1). `${A[@]+...}`: an empty array is "unset" to bash 3.2
# under `set -u`, which is the bash macOS ships.
for copied in ${COPIED[@]+"${COPIED[@]}"}; do
  rewrite "$copied"
done
rewrite "$VENDOR"

# 4. Report. Only flag PATH-shaped residuals (a `/` after the var) — those are genuine
#    unrewritten references. Bare prose mentions of the variable name (e.g. setup/SKILL.md's
#    "do NOT expand $CLAUDE_PLUGIN_ROOT", or version-discipline.md's leaky-abstraction
#    discussion) are intentional and must NOT trip the warning (don't cry wolf).
RESIDUAL_RE='\$\{?CLAUDE_PLUGIN_ROOT\}?/'
SKILL_N=$(find "$DEST/skills" -name 'SKILL.md' | wc -l | tr -d ' ')
# NOTE the `|| true`. grep exits 1 when it finds NOTHING, which here is the
# SUCCESS case (every reference rewritten). Under `set -euo pipefail` that exit
# propagated through the pipeline into the assignment and killed the script — so
# a perfectly clean provisioning run aborted at exit 1 with no message, while a
# run that left residuals behind completed and printed "Done." The success path
# was the failure path, and /mycelium:setup Step 5 invokes this, so setup
# reported failure on a flawless run. Shipped broken; found 2026-07-25 by the
# first test that ever ran this script against a clean project root.
# Only the file types step 3 rewrites (v0.338.1): a script that names the variable resolves it, or
# describes it, itself, and nothing here was meant to change it.
TEXT_ONLY=(--include='*.md' --include='*.yml' --include='*.yaml')
RESIDUAL=$( { grep -rlE "${TEXT_ONLY[@]}" "$RESIDUAL_RE" "$DEST/skills" "$VENDOR" 2>/dev/null || true; } | wc -l | tr -d ' ')
echo "  vendored: $SKILL_N skills + ${VENDOR_DIRS// //} → .claude/mycelium/"
echo "  rewrote \${CLAUDE_PLUGIN_ROOT} → .claude/mycelium (and /skills/ → .claude/skills/)"
if [ "$RESIDUAL" != "0" ]; then
  echo "  WARNING: $RESIDUAL file(s) still contain an unrewritten \${CLAUDE_PLUGIN_ROOT}/… path — inspect:" >&2
  grep -rlE "${TEXT_ONLY[@]}" "$RESIDUAL_RE" "$DEST/skills" "$VENDOR" 2>/dev/null | sed 's/^/    /' >&2
fi
# A rewritten path must also EXIST (v0.338.1). Only names with a file ending are judged, so a
# placeholder or a folder mentioned in prose is not read as a missing file.
MISSING=$( { grep -rhoE '\.claude/mycelium/(engine|harness|jit-tooling|domains|scripts|schemas|templates|orchestration)/[A-Za-z0-9_./-]+\.(md|yml|yaml|py|sh|json)' \
  ${COPIED[@]+"${COPIED[@]}"} "$VENDOR" 2>/dev/null || true; } | sort -u | while IFS= read -r p; do
    [ -e "$PROJECT_ROOT/$p" ] || printf '    %s\n' "$p"
  done )
if [ -n "$MISSING" ]; then
  echo "  WARNING: these files are named in what was copied and are not there:" >&2
  printf '%s\n' "$MISSING" >&2
fi
if [ "${#SKIPPED[@]}" -gt 0 ]; then
  echo "  LEFT ALONE: ${#SKIPPED[@]} skill folder(s) in .claude/skills/ already existed and were not made by this script, so they were not replaced and nothing in them was edited:" >&2
  printf '    %s\n' "${SKIPPED[@]}" >&2
  echo "  Mycelium's own skill of the same name is therefore NOT installed for opencode. If one of these is an older copy Mycelium made (before 0.322.3 it left no marker), delete that folder and re-run to refresh it." >&2
fi
echo "Done. Re-run after a framework upgrade to refresh the vendored snapshot."
