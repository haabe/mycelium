"""Everything in the plugin reads YAML through `_yaml_load.safe_load` (v0.339.4, widened v0.339.5).

WHAT WAS WRONG, FIRST. `yaml.safe_load` uses PyYAML's Python parser. Every script session start
runs loaded the canvas with it, several times each, so the wait grew with the record: on a
project with 7.6 MB of canvas, the part of session start the person waits on took 9.7 s and the
background part 42 s. With the C parser the same documents load in 1.8 s and 9.7 s, and the
hooks print the same text. 0.339.4 moved the scripts a hook runs and held only those.

WHAT WAS WRONG, SECOND. That left three ways to read YAML: 31 scripts on the helper, 22 scripts
with 30 calls of `yaml.safe_load`, and in two shell hooks 11 inline copies of a third form
(`yaml.load(f, Loader=getattr(yaml, 'CSafeLoader', yaml.SafeLoader))`), which had no second parse
on an error, and one direct call. Nothing held the three together. Since 0.339.5 there is one: every script and every
inline block calls the helper, and this file holds all of them, not only the hook paths.

THE TRAP THE HELPER HAS. Hooks run with `PYTHONSAFEPATH=1`, so a script's own folder is not on the
import path until the script puts it there. `import _yaml_load` above that line fails, and inside
a `try: ... except ImportError` it fails without a word: during 0.339.4 that opened the build gate
twice. The import test below loads every script that names the helper the way a hook does.
"""

from __future__ import annotations

import ast
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
PLUGIN = ROOT / "plugins" / "mycelium"
SCRIPTS = PLUGIN / "scripts"
SHELL = sorted([*PLUGIN.glob("hooks/*.sh"), *SCRIPTS.glob("*.sh")])
PYTHON = sorted(SCRIPTS.glob("*.py"))

#: A direct call of PyYAML's loader, in either form the tree has carried.
DIRECT = re.compile(r"(?<![\w.])yaml\.(?:safe_load|load)\(|CSafeLoader")
USES_HELPER = re.compile(r"^\s*import _yaml_load\b", re.MULTILINE)

#: Where a direct call is meant to stay, and why. A name here is a claim; keep the reason true.
STAYS = {
    "_yaml_load": "the helper itself: the C parser, the fallback without one, and the second "
                  "parse that raises the error callers handle",
    "_hook_input": "`_safe_load` falls back to `yaml.safe_load` when the helper file does not "
                   "load, so a fault in the helper can never decide a gate",
}

#: Scripts that reach the helper some other way than a module-level import, and how.
NOT_IMPORTED_AT_LOAD = {
    "_hook_input": "fetches it with `_sibling` inside `_safe_load`, at the first read",
    "check_climatic_predictions": "imports it inside the function, where the missing-PyYAML "
                                  "answer is given",
    "_safe_c": "names it only to offer it to inline code",
}


def test_the_pattern_sees_each_direct_form_and_not_the_helper():
    assert DIRECT.search("doc = yaml.safe_load(text)")
    assert DIRECT.search("doc = yaml.load(f, Loader=yaml.SafeLoader)")
    assert DIRECT.search("getattr(yaml, 'CSafeLoader', None)")
    assert not DIRECT.search("doc = _yaml_load.safe_load(text)")
    assert not DIRECT.search("docs = yaml.safe_load_all(text)")


def test_the_tree_is_wide_enough_for_an_empty_result_to_mean_something():
    assert len(PYTHON) > 100
    assert len(SHELL) > 30
    assert sum(1 for p in PYTHON if USES_HELPER.search(p.read_text(encoding="utf-8"))) >= 50


def test_no_script_calls_pyyamls_loader_directly():
    found = {}
    for path in PYTHON:
        if path.stem in STAYS:
            continue
        code = "\n".join(line for line in path.read_text(encoding="utf-8").splitlines()
                         if not line.lstrip().startswith("#"))
        if n := len(DIRECT.findall(code)):
            found[path.name] = n
    assert found == {}, (
        f"{found}: these call PyYAML's loader directly. Put the script's own folder on sys.path, "
        "`import _yaml_load` below that line, and call `_yaml_load.safe_load`: it returns the "
        "same document and raises the same error.")


def test_every_name_allowed_to_stay_still_needs_to():
    for name in STAYS:
        text = (SCRIPTS / f"{name}.py").read_text(encoding="utf-8")
        assert DIRECT.search(text), f"{name} no longer calls PyYAML directly: take it out of STAYS"


def test_no_shell_file_carries_its_own_copy_of_the_loader():
    found = {p.name: n for p in SHELL
             if (n := len(DIRECT.findall(p.read_text(encoding="utf-8", errors="replace"))))}
    assert found == {}, (
        f"{found}: inline Python in a hook reads YAML with `import _yaml_load` and "
        "`_yaml_load.safe_load(f)`. scripts/_safe_c.py, which runs every inline block, offers "
        "that one module by name.")


@pytest.mark.skipif(sys.version_info < (3, 11), reason="PYTHONSAFEPATH needs Python 3.11")
def test_every_script_that_imports_the_helper_gets_it_the_way_a_hook_runs_it(tmp_path):
    """Loaded by path, from another folder, with the script's folder off the import path."""
    names = [p.stem for p in PYTHON if USES_HELPER.search(p.read_text(encoding="utf-8"))
             and p.stem not in NOT_IMPORTED_AT_LOAD]
    at_load = [n for n in names if _imports_helper_at_load(SCRIPTS / f"{n}.py")]
    assert len(names) >= 45
    assert len(at_load) >= 40
    probe = (
        "import importlib.util, sys\n"
        "bad = []\n"
        "at_load = set(sys.argv[2].split(','))\n"
        "for name in sys.argv[3:]:\n"
        "    for loaded in [m for m in sys.modules if m.startswith('_') and m.endswith('_load')]:\n"
        "        del sys.modules[loaded]\n"
        "    before = list(sys.path)\n"
        "    spec = importlib.util.spec_from_file_location('probe_' + name,\n"
        "                                                  f'{sys.argv[1]}/{name}.py')\n"
        "    module = importlib.util.module_from_spec(spec)\n"
        "    sys.modules[spec.name] = module  # dataclasses look their module up by name\n"
        "    try:\n"
        "        spec.loader.exec_module(module)\n"
        "    except BaseException as exc:\n"
        "        bad.append(f'{name}: {type(exc).__name__}: {exc}')\n"
        "    else:\n"
        "        if name in at_load and getattr(module, '_yaml_load', None) is None:\n"
        "            bad.append(f'{name}: loaded without the helper')\n"
        "    sys.path[:] = before\n"
        "print(chr(10).join(bad))\n")
    env = {**os.environ, "PYTHONSAFEPATH": "1"}
    env.pop("PYTHONPATH", None)
    out = subprocess.run([sys.executable, "-c", probe, str(SCRIPTS), ",".join(at_load), *names],
                         cwd=tmp_path,
                         env=env, capture_output=True, text=True, timeout=120, check=False)
    assert out.returncode == 0, out.stderr
    assert out.stdout.strip() == "", (
        f"{out.stdout}\nA hook runs these with the script's folder off the import path. The "
        "`sys.path.insert` line has to come before `import _yaml_load`.")


def _imports_helper_at_load(path: Path) -> bool:
    """True when the import runs as the file loads: at the top level, or in a `try` there."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    top = list(tree.body)
    for node in tree.body:
        if isinstance(node, ast.Try):
            top += node.body
    return any(isinstance(n, ast.Import) and any(a.name == "_yaml_load" for a in n.names)
               for n in top)


def _inline(code: str, *args: str, cwd: Path) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(SCRIPTS / "_safe_c.py"), code, *args], cwd=cwd,
                          env={**os.environ, "PYTHONSAFEPATH": "1"}, capture_output=True,
                          text=True, timeout=60, check=False)


def test_inline_code_gets_the_helper_by_name_and_nothing_else_from_the_folder(tmp_path):
    doc = tmp_path / "a.yml"
    doc.write_text("a: 1\nb: [x, y]\nwhen: 2026-12-25\n", encoding="utf-8")
    out = _inline("import sys, _yaml_load\n"
                  "print(repr(_yaml_load.safe_load(open(sys.argv[1]))))\n"
                  "try:\n    import scale_locks\n    print('FOLDER ON PATH')\n"
                  "except ImportError:\n    print('folder off path')\n", str(doc), cwd=tmp_path)
    assert out.returncode == 0, out.stderr
    assert out.stdout.splitlines() == [repr(yaml.safe_load(doc.read_text(encoding="utf-8"))),
                                       "folder off path"]


def test_inline_code_that_reads_no_yaml_does_not_load_pyyaml(tmp_path):
    out = _inline("import sys, _yaml_load\nprint('yaml' in sys.modules)\n", cwd=tmp_path)
    assert out.returncode == 0, out.stderr
    assert out.stdout.strip() == "False"


def test_a_broken_document_raises_the_error_inline_code_already_handles(tmp_path):
    """session-start.sh prints this message for a diamonds file that does not parse."""
    doc = tmp_path / "broken.yml"
    doc.write_text('a: "unclosed\nb: 2\n', encoding="utf-8")
    with pytest.raises(yaml.YAMLError) as want:
        yaml.safe_load(doc.read_text(encoding="utf-8"))
    out = _inline("import sys, yaml, _yaml_load\n"
                  "try:\n    _yaml_load.safe_load(open(sys.argv[1]))\n"
                  "except yaml.YAMLError as e:\n    print(str(e).split(chr(10))[0])\n",
                  str(doc), cwd=tmp_path)
    assert out.returncode == 0, out.stderr
    assert out.stdout.strip() == str(want.value).split("\n")[0]


PRODUCT_TYPES = {
    "content_course": ("content-metrics.yml", "Content delivery metrics"),
    "content_publication": ("content-metrics.yml", "Content delivery metrics"),
    "content_media": ("content-metrics.yml", "Content delivery metrics"),
    "ai_tool": ("ai-tool-metrics.yml", "AI tool metrics"),
    "service_offering": ("service-metrics.yml", "Service delivery metrics"),
    "software": ("dora-metrics.yml", "DORA metrics"),
    "something_new": ("dora-metrics.yml", "DORA metrics"),
}


def _metrics_canvas(project: Path) -> list[str]:
    script = (f'. "{SCRIPTS}/_hook_prelude.sh"\nmycelium_metrics_canvas "$CLAUDE_PROJECT_DIR"\n'
              'printf "%s\\n%s\\n" "$_MYCELIUM_METRICS_CANVAS" "$_MYCELIUM_METRICS_LABEL"\n')
    out = subprocess.run(["bash", "-c", script], cwd=project, capture_output=True, text=True,
                         env={**os.environ, "CLAUDE_PROJECT_DIR": str(project)}, timeout=60,
                         check=False, stdin=subprocess.DEVNULL)
    assert out.returncode == 0, out.stderr
    return out.stdout.splitlines()


@pytest.mark.parametrize("product_type", sorted(PRODUCT_TYPES))
def test_the_metrics_canvas_follows_the_product_type(tmp_path, product_type):
    (tmp_path / ".claude" / "canvas").mkdir(parents=True)
    (tmp_path / ".claude" / "diamonds").mkdir()
    (tmp_path / ".claude" / "diamonds" / "active.yml").write_text(
        f"active_diamonds:\n- id: l0\n- id: l4\n  product_type: {product_type}\n",
        encoding="utf-8")
    name, label = PRODUCT_TYPES[product_type]
    assert _metrics_canvas(tmp_path) == [str(tmp_path / ".claude" / "canvas" / name), label]


def test_the_metrics_canvas_reads_the_top_level_type_and_defaults_to_software(tmp_path):
    (tmp_path / ".claude" / "canvas").mkdir(parents=True)
    diamonds = tmp_path / ".claude" / "diamonds"
    diamonds.mkdir()
    assert _metrics_canvas(tmp_path)[1] == "DORA metrics"  # no diamonds file
    (diamonds / "active.yml").write_text("product_type: ai_tool\nactive_diamonds: []\n",
                                         encoding="utf-8")
    assert _metrics_canvas(tmp_path)[1] == "AI tool metrics"
    (diamonds / "active.yml").write_text('a: "unclosed\n', encoding="utf-8")
    assert _metrics_canvas(tmp_path)[1] == "DORA metrics"  # does not parse


def test_the_product_type_table_lives_in_one_shell_file():
    arm = "content_course|content_publication|content_media)"
    holders = [p.name for p in SHELL if arm in p.read_text(encoding="utf-8", errors="replace")]
    assert holders == ["_hook_prelude.sh"], (
        f"{holders}: the product-type-to-canvas table is `mycelium_metrics_canvas` in "
        "scripts/_hook_prelude.sh. Call it; do not copy it into a hook.")


# -- the runner itself, in this process, so the coverage floor measures it --------------------

def _runner(monkeypatch):
    """`_safe_c.py` loaded by path, with this process's path and module table put back after."""
    import importlib.util
    monkeypatch.setattr(sys, "path", list(sys.path))
    monkeypatch.setattr(sys, "argv", list(sys.argv))
    for name in ("_yaml_load", "_safe_c_under_test"):
        # setitem records what was there (or that nothing was), so whatever a test leaves
        # under the name is undone afterwards; the pop then gives the test a clean start.
        monkeypatch.setitem(sys.modules, name, None)
        sys.modules.pop(name)
    spec = importlib.util.spec_from_file_location("_safe_c_under_test", SCRIPTS / "_safe_c.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_offered_helper_loads_the_real_one_at_the_first_read(monkeypatch):
    runner = _runner(monkeypatch)
    runner._offer_yaml_loader()
    offered = sys.modules["_yaml_load"]
    assert not hasattr(offered, "__file__")  # the stand-in, not the file
    first = offered.safe_load
    assert offered.safe_load("a: [1, 2]\n") == {"a": [1, 2]}
    assert offered.safe_load is not first  # replaced by the real function
    assert offered.safe_load("b: 3\n") == {"b": 3}
    with pytest.raises(yaml.YAMLError):
        offered.safe_load('a: "unclosed\n')


def test_a_helper_already_loaded_is_left_alone(monkeypatch):
    runner = _runner(monkeypatch)
    marker = object()
    monkeypatch.setitem(sys.modules, "_yaml_load", marker)
    runner._offer_yaml_loader()
    assert sys.modules["_yaml_load"] is marker


def test_the_runner_runs_the_code_with_the_helper_and_the_arguments(monkeypatch, tmp_path, capsys):
    runner = _runner(monkeypatch)
    doc = tmp_path / "d.yml"
    doc.write_text("k: v\n", encoding="utf-8")
    code = "import sys, _yaml_load\nprint(sys.argv[0], _yaml_load.safe_load(open(sys.argv[1])))\n"
    monkeypatch.setattr(sys, "argv", ["_safe_c.py", code, str(doc)])
    runner.main()
    assert capsys.readouterr().out.strip() == "-c {'k': 'v'}"


def test_the_runner_refuses_when_no_code_is_given(monkeypatch):
    runner = _runner(monkeypatch)
    monkeypatch.setattr(sys, "argv", ["_safe_c.py"])
    with pytest.raises(SystemExit) as stop:
        runner.main()
    assert stop.value.code == 2
