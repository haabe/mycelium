"""yaml.safe_load, parsed by libyaml when PyYAML was built with it.

WHY THIS FILE EXISTS (v0.339.4). PyYAML ships two parsers behind the same safe constructor: one
in Python and one in C (libyaml). `yaml.safe_load` always takes the Python one. On a project
whose record has grown, parsing is where a session start spends its time: measured 2026-12-25 on
a project with 7.6 MB of canvas files and a 676 KB diamonds file, the 27 loads `next_item.py`
makes took 14.9 of its 14.9 profiled seconds, and loading the same 27 files took 2.77 s with the
Python parser against 0.19 s with the C one, with equal results. On a new project both are too
fast to tell apart.

WHAT IT PROMISES. The value returned is the one `yaml.safe_load` returns: both parsers feed
`SafeConstructor`, so nothing is built that the safe loader would not build. A document that
does not parse is parsed again by the Python parser, so the error raised, and its text, are the
ones callers and their tests have always seen. Where PyYAML has no C parser this is
`yaml.safe_load` and nothing more.

Callers keep their own handling of a missing PyYAML and of an unreadable file: this module
imports yaml at the top and decides nothing about failure.
"""
from __future__ import annotations

import yaml

_FAST = getattr(yaml, "CSafeLoader", None)


def safe_load(stream):
    """`yaml.safe_load(stream)`, by the C parser when there is one."""
    if _FAST is None:
        return yaml.safe_load(stream)
    # A tuple, not `str | bytes`: hooks run on Python 3.9.
    text = stream if isinstance(stream, (str, bytes)) else stream.read()
    try:
        return yaml.load(text, Loader=_FAST)  # noqa: S506 - CSafeLoader is the safe loader in C
    except yaml.YAMLError:
        # SPEAKS: the Python parser reads it again and raises the error callers already handle.
        return yaml.safe_load(text)
