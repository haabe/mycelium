"""The registry the hook-part files share (v0.339.8).

`hook_parts.py` (session start, the turn-end check) and `tool_hook_parts.py` (the hooks that run
on a tool call, a prompt or a turn end) each hold named parts, and the hooks run one with

    python3 "<plugin>/scripts/part.py" <part> [arguments]

Each file makes one registry with `registry(<its file name>)` and gets back the dict of parts,
the decorator that adds one, and the `main` that runs the part named in its arguments.

This file imports nothing but `sys`: it is loaded on every tool call.
"""
from __future__ import annotations

import sys


def registry(file_name):
    """(PARTS, part, main) for one file of parts."""
    parts = {}

    def part(name):
        def register(fn):
            parts[name] = fn
            return fn
        return register

    def main(argv=None):
        argv = sys.argv[1:] if argv is None else argv
        if not argv or argv[0] not in parts:
            sys.stderr.write("{}: unknown part {!r}; one of: {}\n".format(
                file_name, argv[0] if argv else "", ", ".join(sorted(parts))))
            return 2
        parts[argv[0]](argv[1:])
        return 0

    return parts, part, main
