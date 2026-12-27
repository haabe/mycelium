"""The tool names in Cursor's hook manifest, written once (v0.339.11).

plugins/mycelium/hooks/hooks.cursor.json says which tools each hook fires on with a `matcher`:
names joined by `|`. Until 0.339.11 every matcher was typed out by hand. On 2026-12-27 eight of
them named the shell tool `Bash|shell` where Cursor's own name is `Shell`, seven others already
said `Shell`, and putting that right was eight matchers edited by hand.

Here each KIND of tool has its spellings in one place (`FAMILIES`). A matcher that names any
spelling of a kind is written with all of them, in the order below. Changing a tool's name is
one line here and one command:

    python3 scripts/cursor_matchers.py --write     rewrite the manifest's matchers
    python3 scripts/cursor_matchers.py --check     exit 1 and list each matcher that differs

tests/python/test_cursor_manifest_shape.py runs the check, so a matcher typed by hand that
leaves a spelling out fails there. A name that belongs to no kind is kept as it is, after the
kinds, and the same test lists it so that a new tool is put in a kind on purpose.

A developer's tool: it is not shipped in the plugin, and nothing at run time reads it. It
changes only the text between the quotes of a `"matcher"` line; the rest of the file keeps its
layout. Not shown: any of this in Cursor itself. Why all three shell spellings: whether Cursor
compares a matcher by case was not established (hooks/README.md).
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

MANIFEST = (Path(__file__).resolve().parents[1] / "plugins" / "mycelium" / "hooks"
            / "hooks.cursor.json")

#: Each kind of tool and every spelling a matcher gives it: Claude Code's name first, since the
#: same hook scripts read both, then Cursor's.
FAMILIES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("write", ("Write", "Edit", "MultiEdit", "edit", "write")),
    ("notebook", ("NotebookEdit",)),
    ("shell", ("Bash", "shell", "Shell")),
    ("files_mcp", ("mcp__filesystem__(write_file|edit_file|move_file)",)),
    ("read", ("Read", "read")),
    ("web", ("WebSearch", "WebFetch", "mcp__brave-search__.*", "mcp__fetch__fetch",
             "web_search", "fetch")),
)


def split(matcher: str) -> list[str]:
    """The names in a matcher: split at each `|` that is not inside brackets."""
    names, depth, start = [], 0, 0
    for i, char in enumerate(matcher):
        if char == "(":
            depth += 1
        elif char == ")":
            depth -= 1
        elif char == "|" and depth == 0:
            names.append(matcher[start:i])
            start = i + 1
    names.append(matcher[start:])
    return names


def unknown(matcher: str) -> list[str]:
    """The names in a matcher that belong to no kind."""
    known = {name for _, names in FAMILIES for name in names}
    return [name for name in split(matcher) if name not in known]


def normalise(matcher: str) -> str:
    """The matcher with every kind it names written out in full, kinds in the order above."""
    have = set(split(matcher))
    out = [name for _, names in FAMILIES if have & set(names) for name in names]
    return "|".join(out + unknown(matcher))


def matchers(text: str) -> list[str]:
    """Every matcher in the manifest, in order, one per entry that has one."""
    return [entry["matcher"] for entries in json.loads(text)["hooks"].values()
            for entry in entries if "matcher" in entry]


def differences(text: str) -> list[tuple[str, str]]:
    """(as written, as it should be) for each distinct matcher that is not in full form."""
    return [(m, normalise(m)) for m in dict.fromkeys(matchers(text)) if m != normalise(m)]


def rewrite(text: str) -> str:
    """The manifest text with each matcher in full form and nothing else changed."""
    for was, should in differences(text):
        old, new = f'"matcher": {json.dumps(was)}', f'"matcher": {json.dumps(should)}'
        if old not in text:
            raise ValueError(f'the matcher {was!r} is not written as one `"matcher": ...` '
                             f"pair in the file, so it was not rewritten")
        text = text.replace(old, new)
    return text


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true")
    mode.add_argument("--write", action="store_true")
    parser.add_argument("--manifest", type=Path, default=MANIFEST)
    args = parser.parse_args(argv)
    try:
        text = args.manifest.read_text(encoding="utf-8")
        found = differences(text)
        if args.write and found:
            args.manifest.write_text(rewrite(text), encoding="utf-8")
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        print(f"{args.manifest}: could not be read as a Cursor hook manifest "
              f"({type(exc).__name__}: {exc}). Nothing was checked or changed.", file=sys.stderr)
        return 2
    for was, should in found:
        print(f"{'rewritten' if args.write else 'differs'}: {was}\n        -> {should}")
    if not found:
        print(f"{len(matchers(text))} matchers, each in full form.")
    return 1 if found and args.check else 0


if __name__ == "__main__":
    sys.exit(main())
