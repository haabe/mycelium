#!/usr/bin/env python3
"""Run one named part of a hook: `python3 "<plugin>/scripts/part.py" <part> [arguments]` (v0.339.8).

The parts are in tool_hook_parts.py (the hooks that run on a tool call, a prompt or a turn end)
and hook_parts.py (session start and the turn-end check). No part has the same name in both
(tests/python/test_tool_hook_parts.py).

WHY THE HOOKS CALL THIS FILE AND NOT THOSE TWO. Python compiles the file it is started with on
every run and keeps nothing; a file it imports is compiled once and read back from `__pycache__`
after that. The two files of parts are 700 and 1,000 lines, and a single Write runs about six
parts. Started directly, a part took about 3.7 ms longer than the inline block it replaced;
through this file the difference is about 0.6 ms (measured 2026-12-26, macOS, Python 3.15,
median of 60 runs). Where the plugin folder cannot be written the cache is not kept, and the
cost is the 3.7 ms again; nothing else changes.

Keep this file short: it is the one that is compiled on every call.
"""
import os
import sys

# Hooks run with PYTHONSAFEPATH=1, which keeps this folder off the import path.
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    import tool_hook_parts  # noqa: PLC0415 - first: these parts run on every tool call
    if argv and argv[0] in tool_hook_parts.PARTS:
        return tool_hook_parts.main(argv)
    import hook_parts  # noqa: PLC0415
    if argv and argv[0] in hook_parts.PARTS:
        return hook_parts.main(argv)
    sys.stderr.write("part.py: unknown part {!r}; the parts are in tool_hook_parts.py and "
                     "hook_parts.py\n".format(argv[0] if argv else ""))
    return 2


if __name__ == "__main__":
    sys.exit(main())
