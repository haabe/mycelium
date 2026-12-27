#!/usr/bin/env python3
"""merge_runtime_hooks.py — put Mycelium's hooks into a hooks.json and keep everyone else's.

WHY (dogfood 2026-12-17, reproduced again 2026-12-27). `install-runtime-hooks.sh` refuses a
`.cursor/hooks.json` or `.codex/hooks.json` with no "mycelium" in it and tells the person to merge
by hand. Once they have merged, the file holds the word, and until 0.339.10 the next run replaced
the whole file: a person's own hook in the same file was gone, with exit 0 and no warning. The
guides tell people to run the installer again after every upgrade, so that next run always comes.

WHAT IT DOES. Reads the file that is there and the manifest Mycelium wants to install (already
resolved to a real plugin root). Takes out the entries that are Mycelium's, keeps every other
entry and every other top-level key as it stood, puts Mycelium's new entries first under each
event, and prints the result. It writes nothing: the installer writes.

WHICH ENTRIES ARE MYCELIUM'S. An entry whose command names a `.sh` file in a hooks folder that is
one of:
  1. the plugin root being installed now;
  2. a folder still on disk that holds `gate.sh` and a `hooks.cursor.json` (another version);
  3. a folder that is gone, whose path has `mycelium` in it, when the script's name is one the
     new manifest also installs (an older version the cache has since removed).
An entry that the new manifest also holds word for word is Mycelium's too.
Anything else is someone else's and is kept. A wrong "theirs" leaves a stale Mycelium entry in
the file; a wrong "ours" deletes a person's hook, so the rules lean towards "theirs". KNOWN
LIMIT: a copy of the plugin that was cloned into a folder with no `mycelium` in its path and
has since been deleted is read as someone else's, and its entries stay until removed by hand.
Nothing is written into the file to mark Mycelium's entries, because whether Cursor and Codex
accept a key they do not know was not checked.

EXIT. 0 with the merged JSON on stdout and one line on stderr saying how many entries were kept;
2 when the file there is not JSON or not the shape of a hooks file, with the reason on stderr and
nothing on stdout: the installer then refuses, and the file is left as it was.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

_SCRIPT = re.compile(r"""([^\s"']+/hooks/([A-Za-z0-9_.-]+\.sh))""")


class ShapeError(Exception):
    """The file there is not a hooks file this script can merge into."""


def _commands(entry) -> list[str]:
    """Every command string an entry carries: its own, and those of a nested `hooks` list."""
    out = []
    if isinstance(entry, dict):
        cmd = entry.get("command")
        if isinstance(cmd, str):
            out.append(cmd)
        nested = entry.get("hooks")
        if isinstance(nested, list):
            for child in nested:
                out.extend(_commands(child))
    return out


def _script_names(manifest: dict) -> set[str]:
    names = set()
    for entries in (manifest.get("hooks") or {}).values():
        for entry in entries if isinstance(entries, list) else []:
            for cmd in _commands(entry):
                names.update(m.group(2) for m in _SCRIPT.finditer(cmd))
    return names


def is_ours(command: str, roots: set[str], names: set[str]) -> bool:
    for m in _SCRIPT.finditer(command):
        script, name = Path(m.group(1)), m.group(2)
        hooks_dir = script.parent
        if str(hooks_dir.parent) in roots:
            return True
        if hooks_dir.is_dir():
            if (hooks_dir / "gate.sh").is_file() and (hooks_dir / "hooks.cursor.json").is_file():
                return True
        elif "mycelium" in str(hooks_dir).lower() and name in names:
            return True
    return False


def _strip(entry, roots: set[str], names: set[str]):
    """The entry without Mycelium's commands, or None when nothing of it is left."""
    if not isinstance(entry, dict):
        return entry
    cmd = entry.get("command")
    if isinstance(cmd, str) and is_ours(cmd, roots, names):
        return None
    nested = entry.get("hooks")
    if isinstance(nested, list):
        kept = [c for c in (_strip(child, roots, names) for child in nested) if c is not None]
        if len(kept) == len(nested):
            return entry
        if not kept and not isinstance(cmd, str):
            return None
        return {**entry, "hooks": kept}
    return entry


def merge(existing: dict, manifest: dict, plugin_root: str) -> tuple[dict, int]:
    """(the merged file, how many entries that are not Mycelium's were kept)."""
    if not isinstance(existing, dict):
        raise ShapeError("its top level is not an object")
    old_hooks = existing.get("hooks", {})
    if not isinstance(old_hooks, dict):
        raise ShapeError("its `hooks` is not an object of event names")
    roots = {plugin_root.rstrip("/")}
    names = _script_names(manifest)
    # An entry the new manifest also holds, word for word, is Mycelium's whatever it names: the
    # Cursor manifest carries entries with an empty `hooks` list, which no rule above would know.
    shipped = [e for entries in (manifest.get("hooks") or {}).values()
               for e in (entries if isinstance(entries, list) else [])]

    kept_by_event: dict[str, list] = {}
    kept = 0
    for event, entries in old_hooks.items():
        if not isinstance(entries, list):
            raise ShapeError(f"`hooks.{event}` is not a list")
        theirs = [e for e in (_strip(entry, roots, names) for entry in entries
                              if entry not in shipped) if e is not None]
        if theirs:
            kept_by_event[event] = theirs
            kept += len(theirs)

    new_hooks = manifest.get("hooks") or {}
    hooks: dict[str, list] = {}
    for event, entries in new_hooks.items():
        hooks[event] = list(entries) + kept_by_event.pop(event, [])
    hooks.update(kept_by_event)

    out = dict(manifest) if not kept else {**manifest, **{
        k: v for k, v in existing.items()
        if k not in ("hooks", "_description", "description")}}
    out["hooks"] = hooks
    return out, kept


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    ap.add_argument("--existing", type=Path, required=True, help="the hooks.json that is there")
    ap.add_argument("--manifest", type=Path, required=True,
                    help="Mycelium's manifest with the plugin root already filled in")
    ap.add_argument("--plugin-root", required=True)
    args = ap.parse_args(argv)
    try:
        manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        print(f"merge_runtime_hooks: Mycelium's own manifest could not be read "
              f"({type(exc).__name__}: {exc})", file=sys.stderr)
        return 2
    try:
        existing = json.loads(args.existing.read_text(encoding="utf-8"))
        merged, kept = merge(existing, manifest, args.plugin_root)
    except (OSError, ValueError, ShapeError) as exc:
        print(f"merge_runtime_hooks: {args.existing} could not be merged into "
              f"({type(exc).__name__}: {exc})", file=sys.stderr)
        return 2
    print(json.dumps(merged, indent=2, ensure_ascii=False))
    print(f"kept {kept} hook entr{'y' if kept == 1 else 'ies'} that are not Mycelium's",
          file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
