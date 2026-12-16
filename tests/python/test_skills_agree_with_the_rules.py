"""The skills say what the schemas, the locks and the scripts accept (v0.338.6).

Found 2026-12-16 by reading all 65 skills against the engine files, the schemas and the scripts. Most
of what was wrong was prose that had gone stale; these are the parts a check can hold.
"""

import json
import re
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
PLUGIN = ROOT / "plugins" / "mycelium"
SKILLS = PLUGIN / "skills"
SCRIPTS = PLUGIN / "scripts"
sys.path.insert(0, str(SCRIPTS))

import scale_locks  # noqa: E402
import validate_mermaid  # noqa: E402

PROSE = sorted([*SKILLS.rglob("*.md"), *(PLUGIN / "engine").rglob("*.md"),
                *(PLUGIN / "jit-tooling").rglob("*.md"), *(PLUGIN / "orchestration").rglob("*.md")])


def _read(rel):
    return (PLUGIN / rel).read_text(encoding="utf-8")


def test_the_retrospective_template_is_a_record_the_schema_accepts():
    jsonschema = pytest.importorskip("jsonschema")
    block = re.search(r"```yaml\n(- cycle_id: cycle-NNN.*?)```", _read("skills/retrospective/SKILL.md"), re.DOTALL)
    # `a | b | c` offers a choice: take the first. An `X` in the score stands for a number.
    text = re.sub(r"(:\s*)(\w[\w-]*)(?:\s*\|\s*[\w-]+)+", r"\1\2", block.group(1))
    text = re.sub(r"\{i: X, c: X.XX, e: X, total: X\}", "{i: 5, c: 3.0, e: 4, total: 60}", text)
    cycle = yaml.safe_load(text)[0]
    cycle["started_at"], cycle["completed_at"] = "2026-12-01T10:00:00Z", "2026-12-02T10:00:00Z"
    schema = json.loads((PLUGIN / "schemas/canvas/cycle-history.schema.json").read_text())
    item = schema["$defs"]["cycle"]
    assert set(item["required"]) <= set(cycle)
    # The schema leaves both blocks open; the names their readers use are in cycle-learning.md.
    shape = re.search(r"```yaml\n(- cycle_id: cycle-001.*?)```", _read("engine/cycle-learning.md"), re.DOTALL)
    for part in ("predicted", "actual"):
        known = re.search(rf"^  {part}:\n((?:    .*\n)+)", shape.group(1), re.MULTILINE).group(1)
        assert set(cycle[part]) <= set(re.findall(r"^    (\w+):", known, re.MULTILINE)), part
    assert set(cycle) <= set(item["properties"])
    for key in ("terminal_state", "cycle_class"):
        jsonschema.validate(cycle[key], item["properties"][key])
    jsonschema.validate(cycle["actual"]["outcome"], item["properties"]["actual"]["properties"]["outcome"])


def test_the_tree_palette_passes_the_contrast_check_the_skill_runs():
    diagram = re.search(r"```mermaid\n(.*?)```", _read("skills/ost-render/SKILL.md"), re.DOTALL).group(1)
    fails, passes = validate_mermaid.check_contrast(diagram)
    assert not fails, fails
    assert passes >= 8
    palette = re.findall(r"^(\w+\d): '(#\w{6})'\s*; (\w+\d): '(#\w{6})'",
                         _read("engine/render-conventions.md"), re.MULTILINE)
    assert len(palette) >= 7
    for _, fill, label, text in palette:
        assert validate_mermaid.contrast_ratio(text, fill) >= 4.5, label


def test_a_template_that_names_sources_names_their_classes():
    missing = []
    for path in SKILLS.rglob("*.md"):
        for block in re.findall(r"```yaml\n(.*?)```", path.read_text(encoding="utf-8"), re.DOTALL):
            if "evidence_sources:" in block and "source_class" not in block:
                missing.append(str(path.relative_to(SKILLS)))
    assert not missing, missing


def _slugs(path):
    out = set()
    for title in re.findall(r"^#{1,6} (.+)$", path.read_text(encoding="utf-8"), re.MULTILINE):
        out.add(re.sub(r"[^\w\- ]", "", title.strip().lower()).replace(" ", "-"))
    return out


def test_every_pointer_to_a_heading_finds_it():
    broken = []
    for path in PROSE:
        for name, anchor in re.findall(r"([\w./${}-]+\.md)#([a-z0-9][\w-]*)", path.read_text(encoding="utf-8")):
            rel = name.replace("${CLAUDE_PLUGIN_ROOT}/", "")
            target = next((p for p in (PLUGIN / rel, PLUGIN / "engine" / rel, PLUGIN / "harness" / rel,
                                       ROOT / rel, path.parent / rel) if p.is_file()), None)
            if target and target.is_relative_to(PLUGIN) and anchor not in _slugs(target):
                broken.append(f"{path.relative_to(PLUGIN)}: {name}#{anchor}")
    assert not broken, "\n".join(sorted(set(broken)))


def test_a_gate_that_does_not_pass_is_recorded_with_a_word_the_schema_has():
    assert "Record `not-passed`" not in _read("engine/theory-gates.md")
    assert "Record `not-passed`" not in _read("skills/bias-check/SKILL.md")


def test_a_generated_adapter_is_saved_in_the_project():
    """The plugin's folder is shared between projects and wiped on update."""
    for rel in ("jit-tooling/metrics-detector.md", "jit-tooling/metrics-adapters/GENERATING.md",
                "jit-tooling/metrics-adapters/TEMPLATE.md", "skills/metrics-detect/SKILL.md"):
        text = _read(rel)
        assert ".claude/jit-tooling/metrics-adapters/<source>.md" in text, rel
        assert not re.search(r"(?:to|as|in|new) `\$\{CLAUDE_PLUGIN_ROOT\}/jit-tooling/metrics-adapters/<source>",
                             text), rel


def test_the_hash_a_fresh_derivation_records_is_the_one_the_check_accepts(tmp_path):
    canvas = tmp_path / "canvas"
    canvas.mkdir()
    purpose = {"why": "people lose receipts", "how": "keep them on the phone", "what": "a scanner",
               "purpose_properties": {"properties": [
                   {"id": "pp-001", "property": "works offline", "source": "how", "binding": False,
                    "aspiration_reason": "not decided"}]}}
    path = canvas / "purpose.yml"
    path.write_text(yaml.safe_dump(purpose))
    run = [sys.executable, str(SCRIPTS / "check_purpose_stance.py"), "--canvas-dir", str(canvas)]
    new = subprocess.run([*run, "--new-hash"], capture_output=True, text=True, stdin=subprocess.DEVNULL, check=False)
    assert new.returncode == 0 and re.fullmatch(r"[0-9a-f]{64}\n", new.stdout), new
    purpose["purpose_properties"].update(derived_from_hash=new.stdout.strip(), hash_algorithm="intent-v1")
    path.write_text(yaml.safe_dump(purpose))
    current = subprocess.run([*run, "--current-hash"], capture_output=True, text=True, stdin=subprocess.DEVNULL, check=False)
    assert current.returncode == 0 and new.stdout.strip() in current.stdout, current
    path.write_text("purpose_properties: {}\n")
    assert subprocess.run([*run, "--new-hash"], capture_output=True, stdin=subprocess.DEVNULL, check=False).returncode == 1


def test_the_builders_own_account_is_recorded_and_does_not_open_the_door():
    """Founder ruling 2026-12-16: one stakeholder's view, at the lowest weight."""
    text = _read("skills/interview/after-the-interview.md")
    assert "past instances count as anecdotal" not in text
    assert "`speculation` with `source_classes: [internal_stakeholder]`" in text
    opp = {"provenance": {"evidence_type": "speculation", "evidence_sources": ["the builder, 2026-12-16"]}}
    assert scale_locks.State._evidence_missing(opp, "opp-001")
    opp["provenance"] = {"evidence_type": "anecdotal", "evidence_sources": ["a conversation, 2026-12-17"]}
    assert not scale_locks.State._evidence_missing(opp, "opp-001")


def test_a_killed_diamond_stays_where_the_locks_read_it():
    text = _read("skills/diamond-progress/SKILL.md")
    assert "Move to `killed_diamonds`" not in text
    assert "set `state: killed`" in text
    assert "killed" in scale_locks.CLOSED


def test_a_fixture_a_skill_names_exists():
    gone = []
    for path in SKILLS.rglob("*.md"):
        for line in path.read_text(encoding="utf-8").splitlines():
            for name in re.findall(r"tests/bash/fixtures/[\w./-]+\.\w+", line):
                if not (ROOT / name).exists():
                    gone.append(f"{path.relative_to(SKILLS)}: {name}")
    assert not gone, gone
