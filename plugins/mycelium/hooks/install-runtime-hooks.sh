#!/usr/bin/env bash
export MYCELIUM_PRELUDE_ANY_PROJECT=1  # a setup script run by the user, not a hook; read by _hook_prelude.sh
. "$(dirname "${BASH_SOURCE[0]}")/../scripts/_hook_prelude.sh" 2>/dev/null || true  # no-op outside a Mycelium project; state ignore file (v0.318.0)
# Generate a runtime's hook manifest with this plugin's REAL path baked in.
#
# WHY THIS EXISTS. A plugin cannot know where it is installed, so it must not
# ship a path. hooks.codex.json and hooks.cursor.json used to carry
# `${CLAUDE_PLUGIN_ROOT:-$HOME/.claude/plugins/cache/mycelium-plugin/mycelium}`
# — a hardcoded guess that was wrong twice over: the marketplace directory is
# `haabe-mycelium`, not `mycelium-plugin`, and the cache is VERSIONED
# (`.../mycelium/0.87.0/`), so no unversioned literal can ever resolve. Codex
# and Cursor do not set CLAUDE_PLUGIN_ROOT — Cursor exports CLAUDE_PROJECT_DIR
# instead — so the fallback branch was the LIVE path for every consumer of
# those manifests, and it resolved to a file that does not exist.
#
# The failure was silent and it failed OPEN. `bash /missing/path/gate.sh` exits
# 127. The hook contract blocks on exit 2. So every gate reported "not blocked"
# while never having run. Five more commands carried a bare
# `${CLAUDE_PLUGIN_ROOT}` with no fallback at all, expanding to an empty root.
#
# It also closes the gap hooks/README.md has recorded as open since v0.85.0:
# "whether anything copies it to a path Cursor reads is unknown from inside
# this repository. If nothing does, Cursor consumers get no Mycelium hooks at
# all." This is the thing that copies it.
#
# WHAT IT REFUSES TO DO. It never writes a manifest it cannot prove is wired:
# the placeholder must be gone AND every hook script named in the output must
# exist on disk. A generated file pointing at absent scripts would reproduce
# the exact defect this replaces, one layer down.
#
# Usage:
#   bash install-runtime-hooks.sh cursor [project-root]
#   bash install-runtime-hooks.sh codex  [project-root]
#
# Re-run after every plugin upgrade: the resolved path contains the version.

set -euo pipefail

PLACEHOLDER="__MYCELIUM_PLUGIN_ROOT__"

die() { echo "ERROR: $*" >&2; exit 1; }

RUNTIME="${1:-}"
case "$RUNTIME" in
  cursor) TARGET_DIR=".cursor" ;;
  codex)  TARGET_DIR=".codex" ;;
  "")     die "no runtime given. Usage: install-runtime-hooks.sh <cursor|codex> [project-root]" ;;
  *)      die "unknown runtime '$RUNTIME'. Expected 'cursor' or 'codex'." ;;
esac

# Resolve the plugin root. Env first (Claude Code, or an explicit override),
# then self-location — this script lives at <plugin_root>/hooks/, so its own
# path is authoritative for a git clone or any other layout. There is
# deliberately NO third branch: a guessed path is what this script replaces.
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]:-$0}")" && pwd)"
if [ -n "${CLAUDE_PLUGIN_ROOT:-}" ] && [ -d "${CLAUDE_PLUGIN_ROOT}/hooks" ]; then
  PLUGIN_ROOT="$(cd "$CLAUDE_PLUGIN_ROOT" && pwd)"
elif [ -d "$SCRIPT_DIR/../hooks" ]; then
  PLUGIN_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
else
  die "cannot locate the Mycelium plugin root. Run this script from its
  installed location (<plugin_root>/hooks/install-runtime-hooks.sh), or export
  CLAUDE_PLUGIN_ROOT to the directory containing hooks/."
fi

SOURCE="$PLUGIN_ROOT/hooks/hooks.$RUNTIME.json"
[ -f "$SOURCE" ] || die "no manifest at $SOURCE"

PROJECT_ROOT="${2:-$PWD}"
[ -d "$PROJECT_ROOT" ] || die "project root '$PROJECT_ROOT' is not a directory"
TARGET="$PROJECT_ROOT/$TARGET_DIR/hooks.json"

# Never clobber a hooks.json this script did not write. A user's own Cursor
# hooks are theirs; silently replacing them would be a worse failure than the
# one being fixed.
if [ -f "$TARGET" ] && ! grep -q "mycelium" "$TARGET" 2>/dev/null; then
  die "$TARGET already exists and does not look like a Mycelium manifest.
  Move it aside, or merge by hand — this script will not overwrite it."
fi

mkdir -p "$PROJECT_ROOT/$TARGET_DIR"
TMP="$(mktemp)"
trap 'rm -f "$TMP"; mycelium_state_ignore 2>/dev/null || true' EXIT  # keeps _state_ignore.sh's exit check

# The substitution. `|` as the sed delimiter because the path contains `/`.
sed "s|$PLACEHOLDER|$PLUGIN_ROOT|g" "$SOURCE" > "$TMP"

# PROOF, not assumption. Two checks, both of which the old hardcoded fallback
# would have failed.
if grep -q "$PLACEHOLDER" "$TMP"; then
  die "substitution did not take — $PLACEHOLDER still present in the output"
fi

missing=""
while IFS= read -r script; do
  [ -f "$script" ] || missing="$missing
  $script"
done < <(grep -o "$PLUGIN_ROOT/hooks/[A-Za-z0-9_-]*\.sh" "$TMP" | sort -u)

if [ -n "$missing" ]; then
  die "the generated manifest names hook scripts that do not exist:$missing
  This means the resolved plugin root ($PLUGIN_ROOT) is wrong. Refusing to
  write a manifest whose hooks would exit 127 and silently fail open."
fi

# A FILE THAT IS ALREADY THERE IS MERGED INTO, NEVER REPLACED (0.339.10). The refusal above only
# covers a file with no "mycelium" in it. A person who merged by hand, as that refusal tells them
# to, has a file with the word in it and their own hooks beside Mycelium's; until 0.339.10 the
# next run replaced that file whole and their hooks were gone, with exit 0 (dogfood 2026-12-17).
# merge_runtime_hooks.py takes out Mycelium's entries, keeps every other entry, and prints the
# result; if it cannot read the file as a hooks file, this script stops and the file stays as it was.
KEPT_NOTE=""
if [ -f "$TARGET" ]; then
  MERGED="$(mktemp)"; MERGE_ERR="$(mktemp)"
  trap 'rm -f "$TMP" "$MERGED" "$MERGE_ERR"; mycelium_state_ignore 2>/dev/null || true' EXIT
  if ! python3 "$PLUGIN_ROOT/scripts/merge_runtime_hooks.py" --existing "$TARGET" \
        --manifest "$TMP" --plugin-root "$PLUGIN_ROOT" > "$MERGED" 2> "$MERGE_ERR"; then
    die "$TARGET is already there and could not be merged into, so it was left as it is.
  $(cat "$MERGE_ERR")
  Move it aside and run this again, or add Mycelium's hooks to it by hand from $SOURCE."
  fi
  [ -s "$MERGED" ] || die "merging into $TARGET produced nothing; the file was left as it is."
  KEPT_NOTE="$(cat "$MERGE_ERR")"
  mv "$MERGED" "$TMP"
  rm -f "$MERGE_ERR"
fi

mv "$TMP" "$TARGET"
trap 'mycelium_state_ignore 2>/dev/null || true' EXIT

count="$(grep -c "$PLUGIN_ROOT/hooks/" "$TARGET" || true)"
echo "Wrote $TARGET"
echo "  plugin root: $PLUGIN_ROOT"
echo "  $count hook command(s), every referenced script verified present"
[ -z "$KEPT_NOTE" ] || echo "  $KEPT_NOTE"
echo
# FIRE RECORD, added v0.236.0. An installer is not an event hook, and "did it fire in the
# window" reads oddly for one -- but the question check_retirement_candidates.py actually
# asks is whether a mechanism still earns its place, and for a provisioner that is exactly
# a usage count. Logged after the manifest is written, so a run that died in validation
# above leaves no row claiming success.
. "${CLAUDE_PLUGIN_ROOT:-$(dirname "${BASH_SOURCE[0]}")/..}/scripts/_hook_fire_log.sh" 2>/dev/null || true
mycelium_log_fire ".claude/state/install-runtime-hooks-fires.jsonl" "fired" 2>/dev/null || true

echo "Re-run this after upgrading the plugin — the resolved path carries the version."
