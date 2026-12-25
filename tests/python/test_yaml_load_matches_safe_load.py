"""`_yaml_load.safe_load` returns what `yaml.safe_load` returns, and fails as it fails (v0.339.4).

The helper exists to make session start faster on a project whose record has grown. It is only
allowed to do that if nothing a caller sees changes: the same document, the same refusal of
unsafe tags, the same error with the same text, and plain `yaml.safe_load` where PyYAML has no
C parser.
"""

from __future__ import annotations

import importlib
import io
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / "plugins" / "mycelium" / "scripts"
sys.path.insert(0, str(SCRIPTS))
_yaml_load = importlib.import_module("_yaml_load")

SHIPPED = sorted(p for p in (ROOT / "plugins" / "mycelium").rglob("*.yml") if p.is_file())

SHAPES = [
    "",
    "# only a comment\n",
    "a: 1\nb: [x, y]\nc: {d: null}\n",
    "date: 2026-12-25\nat: 2026-12-25T05:31:43Z\nquoted: '2026-12-25'\n",
    "yes_word: yes\nno_word: No\noctal: 010\nfloat: 1e3\nversion: 0.10\n",
    "text: |\n  two\n  lines\nfolded: >\n  one\n  line\n",
    "base: &b {k: v}\ncopy: *b\nmerged:\n  <<: *b\n  extra: 1\n",
    'unicode: "bl\\u00e5b\\u00e6r"\nraw: blåbær\n',
    "- 1\n- two\n- [3, {four: 4}]\n",
]

BROKEN = [
    "a: [1, 2\n",
    "a: 1\n b: 2\n",
    "<<<<<<< HEAD\na: 1\n=======\na: 2\n>>>>>>> other\n",
    "key: 'unclosed\n",
    "a: !!python/object/apply:os.system ['true']\n",
]


@pytest.mark.skipif(not hasattr(yaml, "CSafeLoader"), reason="this PyYAML has no C parser")
def test_the_c_parser_is_the_one_in_use():
    """Without this, every test below would compare `yaml.safe_load` with itself."""
    assert _yaml_load._FAST is yaml.CSafeLoader


def test_there_are_shipped_files_to_compare():
    assert len(SHIPPED) >= 5, "the comparison below would pass on an empty list"


@pytest.mark.parametrize("path", SHIPPED, ids=lambda p: str(p.relative_to(ROOT)))
def test_every_shipped_yaml_file_loads_to_the_same_document(path):
    text = path.read_text(encoding="utf-8")
    try:
        want = yaml.safe_load(text)
    except yaml.YAMLError as exc:
        with pytest.raises(type(exc)) as got:
            _yaml_load.safe_load(text)
        assert str(got.value) == str(exc)
        return
    assert _yaml_load.safe_load(text) == want


@pytest.mark.parametrize("text", SHAPES)
def test_the_shapes_where_parsers_could_differ_load_the_same(text):
    want = yaml.safe_load(text)
    got = _yaml_load.safe_load(text)
    assert got == want
    assert repr(got) == repr(want), "equal values of different types (1 and 1.0, a date and a string)"


@pytest.mark.parametrize("text", BROKEN)
def test_a_document_that_does_not_load_raises_the_error_safe_load_raises(text):
    with pytest.raises(yaml.YAMLError) as want:
        yaml.safe_load(text)
    with pytest.raises(yaml.YAMLError) as got:
        _yaml_load.safe_load(text)
    assert type(got.value) is type(want.value)
    assert str(got.value) == str(want.value), "callers print the first line of this text"


def test_an_unsafe_tag_builds_nothing(tmp_path):
    marker = tmp_path / "ran"
    text = f"a: !!python/object/apply:pathlib.Path.touch [{str(marker)!r}]\n"
    with pytest.raises(yaml.YAMLError):
        _yaml_load.safe_load(text)
    assert not marker.exists()


def test_an_open_file_and_bytes_load_as_they_do_with_safe_load(tmp_path):
    path = tmp_path / "a.yml"
    path.write_text("a: blåbær\n", encoding="utf-8")
    with path.open(encoding="utf-8") as fh:
        assert _yaml_load.safe_load(fh) == {"a": "blåbær"}
    assert _yaml_load.safe_load(path.read_bytes()) == {"a": "blåbær"}
    assert _yaml_load.safe_load(io.StringIO("a: 1\n")) == {"a": 1}


def test_without_a_c_parser_it_is_safe_load(monkeypatch):
    monkeypatch.setattr(_yaml_load, "_FAST", None)
    assert _yaml_load.safe_load("a: 2026-12-25\n") == yaml.safe_load("a: 2026-12-25\n")
    with pytest.raises(yaml.YAMLError):
        _yaml_load.safe_load("a: [1\n")
