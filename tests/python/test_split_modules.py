"""Three scripts were divided into parts in 0.339.9. What the division promised, held here.

scale_locks.py, validate_canvas.py and next_item.py each keep their name, their command line
and every name they had; their text lives in sibling modules. 78, 99 and 36 files name those
three scripts, so the promise that carries the change is: nothing that imported a name from
one of them has to know it moved.

  * every name a part defines is a name of the script it came from, and the same object
  * no part imports the script it came from, and the parts of one script import each other in
    one direction only
  * no other script or hook reaches a part directly
  * each script still runs from its own file, and each part can be imported on its own

That the text was moved and not rewritten was checked once, against the release before, when
the division was made (the changelog entry for 0.339.9 says how); nothing here repeats it.
"""
from __future__ import annotations

import ast
import importlib
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[2] / "plugins" / "mycelium" / "scripts"
sys.path.insert(0, str(SCRIPTS))

#: script -> its parts, in the order they may import each other (a part imports only earlier ones)
PARTS = {
    "scale_locks": ("scale_locks_rules", "scale_locks_state", "scale_locks_exposure",
                    "scale_locks_edits"),
    "validate_canvas": ("validate_canvas_io", "validate_canvas_structure",
                        "validate_canvas_evidence", "validate_canvas_opportunities",
                        "validate_canvas_records", "validate_canvas_references"),
    "next_item": ("next_item_ledger", "next_item_evidence", "next_item_delivery",
                  "next_item_doors"),
}
PAIRS = [(script, part) for script, parts in PARTS.items() for part in parts]


def _tree(name: str) -> ast.Module:
    return ast.parse((SCRIPTS / f"{name}.py").read_text(encoding="utf-8"))


def _defined(name: str) -> set[str]:
    """Names a module binds at its top level by def, class or assignment (not by import)."""
    out: set[str] = set()
    for node in _tree(name).body:
        if isinstance(node, (ast.FunctionDef, ast.ClassDef)):
            out.add(node.name)
        elif isinstance(node, ast.Assign):
            out |= {n.id for t in node.targets for n in ast.walk(t) if isinstance(n, ast.Name)}
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            out.add(node.target.id)
    return out


def _imports(name: str) -> set[str]:
    """Modules a file imports at any depth, by their first name."""
    out: set[str] = set()
    for node in ast.walk(_tree(name)):
        if isinstance(node, ast.Import):
            out |= {a.name.split(".")[0] for a in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module:
            out.add(node.module.split(".")[0])
    return out


def test_control_the_reader_of_defined_names_sees_defs_classes_and_assignments():
    names = _defined("scale_locks_rules")
    assert {"SCALES", "phase_of", "CannotCheckError", "_as_dict"} <= names
    assert "re" not in names and "yaml" not in names, "an import is not a definition"


@pytest.mark.parametrize(("script", "part"), PAIRS)
def test_every_name_a_part_defines_is_the_same_object_on_its_script(script, part):
    """A caller writes `scale_locks.phase_of`. A name added to a part and not to the script's
    imports would be missing there; a second definition would be a different object."""
    whole, piece = importlib.import_module(script), importlib.import_module(part)
    names = _defined(part)
    assert names, f"{part} defines nothing"
    missing = sorted(n for n in names if not hasattr(whole, n))
    assert not missing, f"{script} does not carry {missing} from {part}: add them to its imports"
    other = sorted(n for n in names if getattr(whole, n) is not getattr(piece, n))
    assert not other, f"{script} has its own {other}, not the one {part} defines"


@pytest.mark.parametrize(("script", "part"), PAIRS)
def test_no_part_imports_its_script_or_a_later_part(script, part):
    """One direction only. A part that imported its script would run before the script had
    finished importing it; two parts that imported each other could not be read apart."""
    parts = PARTS[script]
    later = set(parts[parts.index(part):]) - {part}
    used = _imports(part)
    assert script not in used, f"{part} imports {script}"
    assert not used & later, f"{part} imports {sorted(used & later)}, which come after it"
    other_scripts = {p for s, ps in PARTS.items() if s != script for p in ps}
    assert not used & other_scripts, f"{part} imports a part of another script"


def test_no_other_script_or_hook_reaches_a_part_directly():
    """A part is reached through its script. Verdicts in harness/fail-open-reviewed.yml rest on
    it: an advisory finding of validate_canvas may stay silent on a file that does not parse
    because the same run of validate_canvas.py reports the parse error. A second caller that
    imported the part would run the finding without that report."""
    plugin = SCRIPTS.parent
    all_parts = {p for parts in PARTS.values() for p in parts}
    family = {s: {s, *parts} for s, parts in PARTS.items()}
    found = []
    for path in sorted([*SCRIPTS.glob("*.py"), *SCRIPTS.glob("*.sh"), *(plugin / "hooks").glob("*.sh")]):
        text = path.read_text(encoding="utf-8")
        for part in sorted(all_parts):
            script = next(s for s, names in family.items() if part in names)
            if path.suffix == ".py" and path.stem in family[script]:
                continue
            if part in text:
                found.append(f"{path.name} names {part}")
    assert not found, found


def test_control_the_search_for_a_direct_caller_finds_one(tmp_path):
    """The search above reads file text for a part's name; shown here to find it."""
    text = "import validate_canvas_records\n"
    assert any(part in text for parts in PARTS.values() for part in parts)
    assert not any(part in "import validate_canvas\n" for parts in PARTS.values() for part in parts)


def test_a_script_defines_no_name_one_of_its_parts_defines():
    for script, parts in PARTS.items():
        own = _defined(script)
        for part in parts:
            twice = sorted(own & _defined(part))
            assert not twice, f"{script} and {part} both define {twice}"


#: script -> (argument, exit status, text it prints): the cheapest run that loads every part
RUNS = {
    "scale_locks": ("--help", 0, "usage: scale_locks.py"),
    "next_item": ("--help", 0, "usage: next_item.py"),
    "validate_canvas": ("/no-such-canvas-folder", 2, "Canvas directory not found"),
}


@pytest.mark.parametrize("script", sorted(PARTS))
def test_each_script_still_runs_from_its_own_file(script):
    arg, status, said = RUNS[script]
    done = subprocess.run([sys.executable, str(SCRIPTS / f"{script}.py"), arg],
                          capture_output=True, text=True, check=False, timeout=60)
    assert done.returncode == status and said in done.stdout + done.stderr, done.stderr[-400:]


@pytest.mark.parametrize(("script", "part"), PAIRS)
def test_a_part_can_be_imported_on_its_own(script, part):
    """Fresh interpreter, the part first: it must not lean on its script having run."""
    code = f"import sys; sys.path.insert(0, {str(SCRIPTS)!r}); import {part}"
    done = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True,
                          check=False, timeout=60)
    assert done.returncode == 0, done.stderr[-400:]
