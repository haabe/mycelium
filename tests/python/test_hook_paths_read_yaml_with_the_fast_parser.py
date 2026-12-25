"""Code a hook runs reads YAML through `_yaml_load`, not `yaml.safe_load` (v0.339.4).

WHAT WAS WRONG. `yaml.safe_load` uses PyYAML's Python parser. Every script session start runs
loaded the canvas with it, several times each, so the wait grew with the record: on a project
with 7.6 MB of canvas, the part of session start the person waits on took 9.7 s and the
background part 42 s. With the C parser the same documents load in 1.8 s and 9.7 s, and the
hooks print the same text. Nothing failed while it was slow, so nothing but a rule keeps the
next script off the slow path. This is that rule.

REACH. A script counts when a hook or shell library names it, or when a script that counts
imports it. Scripts only a skill or a person runs are out of scope: they are not waited on at
every session start, turn end or tool call.
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PLUGIN = ROOT / "plugins" / "mycelium"
SCRIPTS = PLUGIN / "scripts"
SHELL = sorted([*PLUGIN.glob("hooks/*.sh"), *SCRIPTS.glob("*.sh")])

SLOW = re.compile(r"(?<![\w.])yaml\.safe_load\(")
NAMED = re.compile(r"([a-z_][a-z0-9_]*)\.py")
IMPORTED = re.compile(r'^\s*(?:import|from)\s+([a-z_][a-z0-9_]*)|_sibling\("([a-z_0-9]+)"\)'
                      r'|__import__\("([a-z_0-9]+)"\)', re.MULTILINE)

#: Where `yaml.safe_load` is meant to stay, and why. A name here is a claim; keep the reason true.
STAYS = {
    "_yaml_load": "the helper itself: the fallback without a C parser, and the second parse that "
                  "raises the error callers handle",
    "_hook_input": "`_safe_load` falls back to it when the helper file does not load, so a fault "
                   "in the helper can never decide a gate",
}

#: Inline Python in a hook that keeps `yaml.safe_load`, by file, with the count and the reason.
INLINE_STAYS = {
    "session-start.sh": (1, ("the broken-diamonds-file check prints the parser's own message, "
                             "so it keeps the parser whose message it prints")),
}


def reachable() -> set[str]:
    named = set()
    for path in SHELL:
        named |= set(NAMED.findall(path.read_text(encoding="utf-8", errors="replace")))
    seen = {n for n in named if (SCRIPTS / f"{n}.py").is_file()}
    stack = list(seen)
    while stack:
        text = (SCRIPTS / f"{stack.pop()}.py").read_text(encoding="utf-8")
        for groups in IMPORTED.findall(text):
            name = next(g for g in groups if g)
            if name not in seen and (SCRIPTS / f"{name}.py").is_file():
                seen.add(name)
                stack.append(name)
    return seen


def test_the_reach_includes_the_scripts_that_were_slow():
    """An empty or thin reach would pass everything. These five were the measured ones."""
    assert {"next_item", "scale_locks", "derive_closing_path", "check_evidence_landing",
            "validate_canvas"} <= reachable()


def test_the_pattern_sees_the_slow_call_and_not_the_helper():
    assert SLOW.search("doc = yaml.safe_load(text)")
    assert not SLOW.search("doc = _yaml_load.safe_load(text)")
    assert not SLOW.search("doc = my_yaml.safe_load(text)")


def test_no_script_a_hook_runs_loads_yaml_with_the_python_parser():
    slow = {name: len(SLOW.findall((SCRIPTS / f"{name}.py").read_text(encoding="utf-8")))
            for name in sorted(reachable() - set(STAYS))}
    slow = {name: n for name, n in slow.items() if n}
    assert slow == {}, (
        f"{slow}: these run from a hook and call yaml.safe_load. Import _yaml_load (after the "
        "script's own folder is on sys.path: hooks run with PYTHONSAFEPATH=1) and call "
        "_yaml_load.safe_load, which returns the same document and raises the same error.")


def test_every_name_allowed_to_stay_still_needs_to():
    for name in STAYS:
        text = (SCRIPTS / f"{name}.py").read_text(encoding="utf-8")
        assert SLOW.search(text), f"{name} no longer calls yaml.safe_load: take it out of STAYS"


def test_inline_python_in_hooks_uses_the_c_parser_where_it_loads_yaml():
    for path in SHELL:
        count = len(SLOW.findall(path.read_text(encoding="utf-8", errors="replace")))
        allowed = INLINE_STAYS.get(path.name, (0, ""))[0]
        assert count == allowed, (
            f"{path.name}: {count} inline yaml.safe_load call(s), {allowed} allowed. Inline code "
            "cannot import the helper; use yaml.load(f, Loader=getattr(yaml, 'CSafeLoader', "
            "yaml.SafeLoader)), or name the file in INLINE_STAYS with the reason.")
