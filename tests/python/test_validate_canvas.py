"""Coverage proofs for validate_canvas.py.

Per G-V12 (corrections.md 2026-05-04 — graduated from "validator passes on
incomplete checks" recurring pattern): every validator ships with a test that
fails on a known-bad input.
"""
import importlib.util
import json
import sys
import textwrap
from pathlib import Path

import jsonschema
import pytest


def _import_validator(scripts_path):
    sys.path.insert(0, str(scripts_path))
    import validate_canvas
    return validate_canvas


def _real_schema_dir():
    """Path to the shipped canvas schema dir (has _common.schema.json + real schemas)."""
    here = Path(__file__).resolve()
    repo_root = here.parent.parent.parent
    return repo_root / "plugins" / "mycelium" / "schemas" / "canvas"


def _point_at_real_schemas(validator, monkeypatch):
    """Repoint the validator's module-level schema globals at the shipped schemas.

    The script resolves SCHEMA_DIR / COMMON_SCHEMA once at import time; functions
    read those module globals directly, so tests that exercise schema validation
    must repoint them. diamonds schemas live at SCHEMA_DIR.parent/diamonds.
    """
    schema_dir = _real_schema_dir()
    monkeypatch.setattr(validator, "SCHEMA_DIR", schema_dir)
    monkeypatch.setattr(validator, "COMMON_SCHEMA", schema_dir / "_common.schema.json")
    return schema_dir


# ---------------------------------------------------------------------------
# build_registry — both branches
# ---------------------------------------------------------------------------

def test_build_registry_returns_empty_when_no_common_schema(tmp_path, scripts_path, monkeypatch):
    """No _common.schema.json on disk → bare Registry (the early-return branch)."""
    validator = _import_validator(scripts_path)
    monkeypatch.setattr(validator, "SCHEMA_DIR", tmp_path)
    monkeypatch.setattr(validator, "COMMON_SCHEMA", tmp_path / "_common.schema.json")

    registry = validator.build_registry()
    assert registry is not None


def test_build_registry_loads_common_schema(scripts_path, monkeypatch):
    """_common.schema.json present → registers it under multiple URIs."""
    validator = _import_validator(scripts_path)
    _point_at_real_schemas(validator, monkeypatch)

    registry = validator.build_registry()
    # The common schema is registered under its $id at minimum.
    assert registry is not None


# ---------------------------------------------------------------------------
# validate_canvas_against_schema
# ---------------------------------------------------------------------------

def test_validate_canvas_against_schema_no_schema_silently_passes(tmp_path, scripts_path, monkeypatch):
    """A canvas file with no matching schema → silently passes (returns [])."""
    validator = _import_validator(scripts_path)
    monkeypatch.setattr(validator, "SCHEMA_DIR", tmp_path)  # empty dir → no schema
    monkeypatch.setattr(validator, "COMMON_SCHEMA", tmp_path / "_common.schema.json")

    canvas = tmp_path / "no-such-schema.yml"
    canvas.write_text("anything: goes\n")

    errors = validator.validate_canvas_against_schema(canvas, validator.build_registry())
    assert errors == []


def test_validate_canvas_against_schema_valid_file_passes(tmp_path, scripts_path, monkeypatch):
    """A landscape.yml satisfying its schema → no errors."""
    validator = _import_validator(scripts_path)
    _point_at_real_schemas(validator, monkeypatch)

    canvas = tmp_path / "landscape.yml"
    canvas.write_text(textwrap.dedent("""\
        components:
          - id: comp-001
            name: Some Component
            provenance:
              evidence_type: anecdotal
              evidence_sources:
                - "https://example.com/note"
    """))

    errors = validator.validate_canvas_against_schema(canvas, validator.build_registry())
    assert errors == [], f"Valid landscape.yml should pass: {errors}"


def test_validate_canvas_against_schema_violation_reported(tmp_path, scripts_path, monkeypatch):
    """A landscape component missing required 'provenance' → schema error reported."""
    validator = _import_validator(scripts_path)
    _point_at_real_schemas(validator, monkeypatch)

    canvas = tmp_path / "landscape.yml"
    canvas.write_text(textwrap.dedent("""\
        components:
          - id: comp-001
            name: Missing Provenance
    """))

    errors = validator.validate_canvas_against_schema(canvas, validator.build_registry())
    assert errors, "Expected a schema violation for missing provenance"
    assert any("landscape.yml" in e for e in errors)
    assert any("provenance" in e for e in errors)


def test_validate_canvas_against_schema_empty_file_passes(tmp_path, scripts_path, monkeypatch):
    """An empty YAML file (parses to None) is allowed even when a schema exists."""
    validator = _import_validator(scripts_path)
    _point_at_real_schemas(validator, monkeypatch)

    canvas = tmp_path / "landscape.yml"
    canvas.write_text("")

    errors = validator.validate_canvas_against_schema(canvas, validator.build_registry())
    assert errors == []


def test_validate_canvas_against_schema_malformed_yaml_reported(tmp_path, scripts_path, monkeypatch):
    """Malformed YAML in a file that HAS a schema → YAML parse error reported."""
    validator = _import_validator(scripts_path)
    _point_at_real_schemas(validator, monkeypatch)

    canvas = tmp_path / "landscape.yml"
    canvas.write_text("components: [unclosed\n  - id: x\n")

    errors = validator.validate_canvas_against_schema(canvas, validator.build_registry())
    assert errors, "Expected a YAML parse error"
    assert any("YAML parse error" in e for e in errors)


# ---------------------------------------------------------------------------
# validate_all_yaml_parses
# ---------------------------------------------------------------------------

def test_validate_all_yaml_parses_clean_dir(tmp_path, scripts_path):
    """All files parse → no errors."""
    validator = _import_validator(scripts_path)
    canvas_dir = tmp_path / "canvas"
    canvas_dir.mkdir()
    (canvas_dir / "a.yml").write_text("key: value\n")
    (canvas_dir / "b.yml").write_text("list:\n  - 1\n  - 2\n")

    assert validator.validate_all_yaml_parses(canvas_dir) == []


def test_validate_all_yaml_parses_flags_malformed(tmp_path, scripts_path):
    """A malformed YAML file is reported by name."""
    validator = _import_validator(scripts_path)
    canvas_dir = tmp_path / "canvas"
    canvas_dir.mkdir()
    (canvas_dir / "good.yml").write_text("ok: yes\n")
    (canvas_dir / "bad.yml").write_text("broken: [1, 2\n  nested: oops\n")

    errors = validator.validate_all_yaml_parses(canvas_dir)
    assert any("bad.yml" in e and "YAML parse error" in e for e in errors)


# ---------------------------------------------------------------------------
# schemaless_canvas_warnings
# ---------------------------------------------------------------------------

def test_schemaless_canvas_warnings_names_schemaless_files(tmp_path, scripts_path, monkeypatch):
    """Files with no schema are named; files with a schema are not."""
    validator = _import_validator(scripts_path)
    _point_at_real_schemas(validator, monkeypatch)

    canvas_dir = tmp_path / "canvas"
    canvas_dir.mkdir()
    (canvas_dir / "landscape.yml").write_text("components: []\n")  # has schema
    (canvas_dir / "freeform.yml").write_text("anything: goes\n")  # no schema

    warnings = validator.schemaless_canvas_warnings(canvas_dir)
    assert any("freeform.yml" in w for w in warnings)
    assert not any("landscape.yml" in w for w in warnings)


# ---------------------------------------------------------------------------
# validate_diamonds
# ---------------------------------------------------------------------------

def test_validate_diamonds_no_dir_returns_empty(tmp_path, scripts_path):
    """No diamonds/ sibling dir → no errors (the early return)."""
    validator = _import_validator(scripts_path)
    canvas_dir = tmp_path / ".claude" / "canvas"
    canvas_dir.mkdir(parents=True)
    assert validator.validate_diamonds(canvas_dir, validator.build_registry()) == []


def test_validate_diamonds_malformed_yaml_reported(tmp_path, scripts_path, monkeypatch):
    """Unparseable diamonds/active.yml → fail-loud parse error."""
    validator = _import_validator(scripts_path)
    _point_at_real_schemas(validator, monkeypatch)
    canvas_dir = tmp_path / ".claude" / "canvas"
    canvas_dir.mkdir(parents=True)
    diamonds_dir = tmp_path / ".claude" / "diamonds"
    diamonds_dir.mkdir(parents=True)
    (diamonds_dir / "active.yml").write_text('notes: "unescaped "interior" quotes"\n')

    errors = validator.validate_diamonds(canvas_dir, validator.build_registry())
    assert any("active.yml" in e and "YAML parse error" in e for e in errors)


def test_validate_diamonds_schema_violation_reported(tmp_path, scripts_path, monkeypatch):
    """active.yml violating active.schema.json (bad product_type enum) → reported."""
    validator = _import_validator(scripts_path)
    _point_at_real_schemas(validator, monkeypatch)
    canvas_dir = tmp_path / ".claude" / "canvas"
    canvas_dir.mkdir(parents=True)
    diamonds_dir = tmp_path / ".claude" / "diamonds"
    diamonds_dir.mkdir(parents=True)
    (diamonds_dir / "active.yml").write_text("product_type: not-a-valid-type\n")

    errors = validator.validate_diamonds(canvas_dir, validator.build_registry())
    assert any("active.yml" in e for e in errors), f"Expected schema error, got {errors}"


def test_validate_diamonds_source_class_in_evidence_type_reported(tmp_path, scripts_path, monkeypatch):
    """A diamond record carrying a source_class value in evidence_type is rejected.

    Regression guard for the 2026-07-19 gap: the diamond schema typed
    evidence_type as {"type": "string"} instead of $ref-ing the enum, so
    'internal_stakeholder' (a source_class value, disjoint from the evidence_type
    enum) survived ~3 weeks of PASSes. Caught only by a human canvas-health grep.
    """
    validator = _import_validator(scripts_path)
    _point_at_real_schemas(validator, monkeypatch)
    canvas_dir = tmp_path / ".claude" / "canvas"
    canvas_dir.mkdir(parents=True)
    diamonds_dir = tmp_path / ".claude" / "diamonds"
    diamonds_dir.mkdir(parents=True)
    (diamonds_dir / "active.yml").write_text(
        "active_diamonds:\n"
        "  - id: l0-purpose\n"
        "    scale: L0\n"
        "    phase: deliver\n"
        "    evidence_type: internal_stakeholder\n"
    )
    errors = validator.validate_diamonds(canvas_dir, validator.build_registry())
    assert any("evidence_type" in e or "internal_stakeholder" in e for e in errors), (
        f"Expected an evidence_type enum error, got {errors}"
    )


def test_validate_diamonds_valid_evidence_type_passes(tmp_path, scripts_path, monkeypatch):
    """A valid evidence_type enum value on a diamond passes (no regression)."""
    validator = _import_validator(scripts_path)
    _point_at_real_schemas(validator, monkeypatch)
    canvas_dir = tmp_path / ".claude" / "canvas"
    canvas_dir.mkdir(parents=True)
    diamonds_dir = tmp_path / ".claude" / "diamonds"
    diamonds_dir.mkdir(parents=True)
    (diamonds_dir / "active.yml").write_text(
        "active_diamonds:\n"
        "  - id: l0-purpose\n"
        "    scale: L0\n"
        "    phase: deliver\n"
        "    confidence: 0.7\n"  # required as of v0.92.0; this fixture is about evidence_type
        "    evidence_type: data-supported\n"
    )
    errors = validator.validate_diamonds(canvas_dir, validator.build_registry())
    assert errors == [], f"Valid evidence_type should pass: {errors}"


def test_validate_diamonds_missing_confidence_fails(tmp_path, monkeypatch, scripts_path):
    """A diamond without `confidence` is REJECTED (v0.92.0).

    diamond-rules.md spawns L3 from L2 only when "opportunities have sufficient
    evidence" and L4 from L3 only when "solutions pass confidence threshold" — so a
    spawn gate consults this field. It cannot be optional at the point the gate reads
    it. Before this, absent was indistinguishable from recorded: one downstream
    consumer defaulted it to 0.5, which reads as a deliberate mid position and passed
    checks a real 0.5 would have passed. Absent is not low confidence, it is no
    position.
    """
    validator = _import_validator(scripts_path)
    _point_at_real_schemas(validator, monkeypatch)
    canvas_dir = tmp_path / ".claude" / "canvas"
    canvas_dir.mkdir(parents=True)
    diamonds_dir = tmp_path / ".claude" / "diamonds"
    diamonds_dir.mkdir(parents=True)
    (diamonds_dir / "active.yml").write_text(
        "active_diamonds:\n"
        "  - id: l0-purpose\n"
        "    scale: L0\n"
        "    phase: discover\n"
    )
    errors = validator.validate_diamonds(canvas_dir, validator.build_registry())
    assert any("confidence" in e for e in errors), (
        f"Diamond without confidence must be rejected, got: {errors}"
    )


def test_validate_diamonds_progression_ruling_enum_enforced(tmp_path, monkeypatch, scripts_path):
    """`progression_ruling` accepts only the three rulings, and rejects prose.

    Written by /mycelium:diamond-progress on every assessment as of v0.92.0. It is
    enumerated on purpose: the field's only prior consumer fell back to grepping
    decision-log prose for "block"/"gate"/"insufficient", which any paragraph
    EXPLAINING the gates satisfies without a gate having fired. A free-text ruling
    would reproduce that ambiguity inside the structured field that exists to end it.
    """
    validator = _import_validator(scripts_path)
    _point_at_real_schemas(validator, monkeypatch)
    canvas_dir = tmp_path / ".claude" / "canvas"
    canvas_dir.mkdir(parents=True)
    diamonds_dir = tmp_path / ".claude" / "diamonds"
    diamonds_dir.mkdir(parents=True)
    base = (
        "active_diamonds:\n"
        "  - id: l0-purpose\n"
        "    scale: L0\n"
        "    phase: discover\n"
        "    confidence: 0.2\n"
    )
    registry = validator.build_registry()

    (diamonds_dir / "active.yml").write_text(base + "    progression_ruling: blocked\n")
    assert validator.validate_diamonds(canvas_dir, registry) == []

    (diamonds_dir / "active.yml").write_text(
        base + '    progression_ruling: "blocked on insufficient evidence"\n'
    )
    errors = validator.validate_diamonds(canvas_dir, registry)
    assert any("progression_ruling" in e for e in errors), (
        f"Prose ruling must be rejected, got: {errors}"
    )


def test_validate_diamonds_valid_passes(tmp_path, scripts_path, monkeypatch):
    """A diamonds file with no matching schema parses and is skipped cleanly."""
    validator = _import_validator(scripts_path)
    _point_at_real_schemas(validator, monkeypatch)
    canvas_dir = tmp_path / ".claude" / "canvas"
    canvas_dir.mkdir(parents=True)
    diamonds_dir = tmp_path / ".claude" / "diamonds"
    diamonds_dir.mkdir(parents=True)
    # 'history.yml' has no schema in schemas/diamonds → parses, skipped
    (diamonds_dir / "history.yml").write_text("entries: []\n")

    errors = validator.validate_diamonds(canvas_dir, validator.build_registry())
    assert errors == [], f"Schemaless diamonds file should pass: {errors}"


# ---------------------------------------------------------------------------
# collect_trace_graph — resolving cross-file references + dir-missing branch
# ---------------------------------------------------------------------------

def test_collect_trace_graph_missing_dir_returns_empty(tmp_path, scripts_path):
    """Nonexistent canvas dir → empty graph, no crash (the not-exists branch)."""
    validator = _import_validator(scripts_path)
    missing = tmp_path / "does-not-exist"
    graph, all_ids, errors = validator.collect_trace_graph(missing)
    assert graph == {} or len(graph) == 0
    assert all_ids == set()
    assert errors == []


def test_resolve_trace_references_resolves_valid_cross_file(tmp_path, scripts_path, monkeypatch):
    """A trace.upstream target_id that resolves to a real entry in another file → no error."""
    validator = _import_validator(scripts_path)
    canvas_dir = tmp_path / ".claude" / "canvas"
    canvas_dir.mkdir(parents=True)
    (canvas_dir / "opportunities.yml").write_text(
        "opportunities:\n"
        "  - id: opp-001\n"
        "    trace:\n"
        "      upstream:\n"
        "        - target_id: 'user-needs#need-real'\n",
    )
    (canvas_dir / "user-needs.yml").write_text(
        "user_needs:\n"
        "  - id: need-real\n",
    )
    monkeypatch.setattr(validator, "CANVAS_DIR", canvas_dir)

    graph, all_ids, _errors = validator.collect_trace_graph(canvas_dir)
    ref_errors = validator.resolve_trace_references(graph, all_ids)
    assert ref_errors == [], f"Valid cross-file reference should resolve: {ref_errors}"


def test_collect_trace_graph_skips_malformed_yaml(tmp_path, scripts_path):
    """A malformed file during the trace walk is warned-and-skipped (no crash)."""
    validator = _import_validator(scripts_path)
    canvas_dir = tmp_path / "canvas"
    canvas_dir.mkdir()
    (canvas_dir / "good.yml").write_text("opportunities:\n  - id: opp-001\n")
    (canvas_dir / "bad.yml").write_text("broken: [1, 2\n  x: y\n")

    graph, all_ids, errors = validator.collect_trace_graph(canvas_dir)
    # 'good' contributes; 'bad' is skipped without raising.
    assert "good" in all_ids


def test_collect_trace_graph_skips_non_dict_top_level(tmp_path, scripts_path):
    """A canvas file whose top level is a list (not dict) is skipped."""
    validator = _import_validator(scripts_path)
    canvas_dir = tmp_path / "canvas"
    canvas_dir.mkdir()
    (canvas_dir / "listy.yml").write_text("- a\n- b\n")

    graph, all_ids, errors = validator.collect_trace_graph(canvas_dir)
    # File stem is not added when top level isn't a dict.
    assert "listy" not in all_ids


# ---------------------------------------------------------------------------
# main() — CLI / entrypoint, pass + fail + error branches
# ---------------------------------------------------------------------------

def _setup_main_env(validator, monkeypatch, canvas_dir, schema_dir):
    monkeypatch.setattr(validator, "CANVAS_DIR", canvas_dir)
    monkeypatch.setattr(validator, "SCHEMA_DIR", schema_dir)
    monkeypatch.setattr(validator, "COMMON_SCHEMA", schema_dir / "_common.schema.json")
    monkeypatch.setattr(sys, "argv", ["validate_canvas.py"])


def test_main_pass(tmp_path, scripts_path, monkeypatch):
    """A clean canvas dir → exit code 0."""
    validator = _import_validator(scripts_path)
    schema_dir = _real_schema_dir()
    canvas_dir = tmp_path / ".claude" / "canvas"
    canvas_dir.mkdir(parents=True)
    (canvas_dir / "landscape.yml").write_text(textwrap.dedent("""\
        components:
          - id: comp-001
            name: Clean Component
            provenance:
              evidence_type: anecdotal
              evidence_sources:
                - "https://example.com"
    """))
    _setup_main_env(validator, monkeypatch, canvas_dir, schema_dir)

    with __import__("pytest").raises(SystemExit) as exc:
        validator.main()
    assert exc.value.code == 0


def test_main_fail_on_schema_violation(tmp_path, scripts_path, monkeypatch):
    """A schema-violating canvas → exit code 1."""
    validator = _import_validator(scripts_path)
    schema_dir = _real_schema_dir()
    canvas_dir = tmp_path / ".claude" / "canvas"
    canvas_dir.mkdir(parents=True)
    (canvas_dir / "landscape.yml").write_text(textwrap.dedent("""\
        components:
          - id: comp-001
            name: No Provenance Here
    """))
    _setup_main_env(validator, monkeypatch, canvas_dir, schema_dir)

    with __import__("pytest").raises(SystemExit) as exc:
        validator.main()
    assert exc.value.code == 1


def test_main_fail_on_cycle(tmp_path, scripts_path, monkeypatch):
    """A trace cycle across files → exit code 1."""
    validator = _import_validator(scripts_path)
    schema_dir = _real_schema_dir()
    canvas_dir = tmp_path / ".claude" / "canvas"
    canvas_dir.mkdir(parents=True)
    # Two schemaless files forming opp-a -> opp-b -> opp-a
    (canvas_dir / "alpha.yml").write_text(
        "items:\n"
        "  - id: a\n"
        "    trace:\n"
        "      upstream:\n"
        "        - target_id: b\n",
    )
    (canvas_dir / "beta.yml").write_text(
        "items:\n"
        "  - id: b\n"
        "    trace:\n"
        "      upstream:\n"
        "        - target_id: a\n",
    )
    _setup_main_env(validator, monkeypatch, canvas_dir, schema_dir)

    with __import__("pytest").raises(SystemExit) as exc:
        validator.main()
    assert exc.value.code == 1


def test_main_canvas_dir_missing_exits_zero(tmp_path, scripts_path, monkeypatch):
    """Module-level CANVAS_DIR doesn't exist → exit 0 with message."""
    validator = _import_validator(scripts_path)
    schema_dir = _real_schema_dir()
    missing = tmp_path / "nope" / "canvas"
    _setup_main_env(validator, monkeypatch, missing, schema_dir)

    with __import__("pytest").raises(SystemExit) as exc:
        validator.main()
    assert exc.value.code == 0


def test_main_schema_dir_missing_over_populated_canvas_exits_one(
    tmp_path, scripts_path, monkeypatch, capsys
):
    """SCHEMA_DIR missing while the canvas HAS files → exit 1, not a silent pass.

    THIS TEST ASSERTED exit 0 UNTIL 2026-08-03, and that is finding 11. The
    script printed "(no schemas to validate against — silently passing)" and
    exited 0 over a populated canvas — reachable in normal use whenever
    CLAUDE_PLUGIN_ROOT points at a stale plugin-cache path. It also made
    check_empty_input_honesty's exemption for this script false: the exemption
    asserted "there is no state where it verifies nothing AND claims a pass",
    and this was exactly that state, sitting in the file the whole time.

    A missing schema directory over real canvas files is a broken installation,
    not an early project — the fresh-setup and absent-canvas cases return N/A
    before this point, so reaching here means there was something to validate
    and nothing to validate it with.
    """
    validator = _import_validator(scripts_path)
    canvas_dir = tmp_path / ".claude" / "canvas"
    canvas_dir.mkdir(parents=True)
    (canvas_dir / "x.yml").write_text("a: b\n")
    missing_schema = tmp_path / "no-schemas"
    _setup_main_env(validator, monkeypatch, canvas_dir, missing_schema)

    with __import__("pytest").raises(SystemExit) as exc:
        validator.main()
    assert exc.value.code == 1
    out = capsys.readouterr()
    assert "Refusing to report a pass" in (out.out + out.err)


def test_main_argv_override_nonexistent_exits_two(tmp_path, scripts_path, monkeypatch):
    """Positional argv pointing at a nonexistent dir → exit 2."""
    validator = _import_validator(scripts_path)
    schema_dir = _real_schema_dir()
    canvas_dir = tmp_path / ".claude" / "canvas"
    canvas_dir.mkdir(parents=True)
    monkeypatch.setattr(validator, "CANVAS_DIR", canvas_dir)
    monkeypatch.setattr(validator, "SCHEMA_DIR", schema_dir)
    monkeypatch.setattr(validator, "COMMON_SCHEMA", schema_dir / "_common.schema.json")
    monkeypatch.setattr(sys, "argv", ["validate_canvas.py", str(tmp_path / "missing-dir")])

    with __import__("pytest").raises(SystemExit) as exc:
        validator.main()
    assert exc.value.code == 2


def test_main_argv_override_existing_dir_pass(tmp_path, scripts_path, monkeypatch):
    """Positional argv pointing at a valid dir is honored → exit 0."""
    validator = _import_validator(scripts_path)
    schema_dir = _real_schema_dir()
    other_dir = tmp_path / "elsewhere"
    other_dir.mkdir()
    (other_dir / "freeform.yml").write_text("anything: goes\n")  # schemaless → warn, pass
    monkeypatch.setattr(validator, "CANVAS_DIR", tmp_path / "default-canvas")
    monkeypatch.setattr(validator, "SCHEMA_DIR", schema_dir)
    monkeypatch.setattr(validator, "COMMON_SCHEMA", schema_dir / "_common.schema.json")
    monkeypatch.setattr(sys, "argv", ["validate_canvas.py", str(other_dir)])

    with __import__("pytest").raises(SystemExit) as exc:
        validator.main()
    assert exc.value.code == 0


def test_main_fail_on_malformed_yaml(tmp_path, scripts_path, monkeypatch):
    """Malformed YAML anywhere in the canvas dir → exit 1 (fail-loud parse check)."""
    validator = _import_validator(scripts_path)
    schema_dir = _real_schema_dir()
    canvas_dir = tmp_path / ".claude" / "canvas"
    canvas_dir.mkdir(parents=True)
    (canvas_dir / "broken.yml").write_text("bad: [1, 2\n  oops: x\n")
    _setup_main_env(validator, monkeypatch, canvas_dir, schema_dir)

    with __import__("pytest").raises(SystemExit) as exc:
        validator.main()
    assert exc.value.code == 1


def test_collect_trace_graph_flags_duplicate_ids_within_file(tmp_path, scripts_path, monkeypatch):
    """Known-bad input: two entries with id 'comp-007' in the same file → duplicate error."""
    canvas_dir = tmp_path / ".claude" / "canvas"
    canvas_dir.mkdir(parents=True)
    (canvas_dir / "landscape.yml").write_text(textwrap.dedent("""\
        components:
          - id: comp-007
            name: First
          - id: comp-007
            name: Second (collision — known-bad)
    """))

    validator = _import_validator(scripts_path)
    monkeypatch.setattr(validator, "CANVAS_DIR", canvas_dir)

    _graph, _ids, errors = validator.collect_trace_graph()

    assert any("duplicate id 'comp-007'" in e for e in errors), (
        f"Validator did not catch the planted duplicate. errors={errors}"
    )
    assert any("landscape.yml" in e for e in errors)


def test_collect_trace_graph_passes_when_ids_unique(tmp_path, scripts_path, monkeypatch):
    """Negative control: unique ids → no duplicate errors raised."""
    canvas_dir = tmp_path / ".claude" / "canvas"
    canvas_dir.mkdir(parents=True)
    (canvas_dir / "landscape.yml").write_text(textwrap.dedent("""\
        components:
          - id: comp-001
            name: First
          - id: comp-002
            name: Second
    """))

    validator = _import_validator(scripts_path)
    monkeypatch.setattr(validator, "CANVAS_DIR", canvas_dir)

    _graph, _ids, errors = validator.collect_trace_graph()

    duplicate_errors = [e for e in errors if "duplicate id" in e]
    assert duplicate_errors == [], f"False positive on unique IDs: {duplicate_errors}"


def test_a_pointer_to_an_id_in_another_file_is_not_a_duplicate(tmp_path, scripts_path, monkeypatch):
    """v0.318.1, dogfood 2026-10-09: one task listed as a closing input of two diamonds failed
    validation as "duplicate id 'ht-130'"; each entry only points at human-tasks.yml. A real
    duplicate, and a pointer whose id differs from its target, still count."""
    canvas_dir = tmp_path / ".claude" / "canvas"
    canvas_dir.mkdir(parents=True)
    (canvas_dir / "active.yml").write_text(textwrap.dedent("""\
        active_diamonds:
          - id: l1
            closes_on:
              inputs:
                - {kind: task, id: ht-130, ref: "human-tasks.yml#ht-130"}
          - id: l5
            closes_on:
              inputs:
                - {kind: task, id: ht-130, ref: "human-tasks.yml#ht-130"}
          - id: l5
          - id: a-1
            ref: "opportunities.yml#opp-1.sol-1a"
          - id: a-1
            ref: "opportunities.yml#opp-1.sol-1b"
    """))
    validator = _import_validator(scripts_path)
    monkeypatch.setattr(validator, "CANVAS_DIR", canvas_dir)
    _graph, _ids, errors = validator.collect_trace_graph()
    dups = sorted(e.split("'")[1] for e in errors if "duplicate id" in e)
    assert dups == ["a-1", "l5"], errors


def test_an_assumption_on_two_closing_paths_is_not_a_duplicate(tmp_path, scripts_path, monkeypatch):
    """v0.325.3, dogfood 2026-10-15: linking an L2 to its outcome put seven of an L4's assumption
    inputs on the L2's closing path too, and validation failed on all seven. An assumption input
    points at its solution, not at itself, so the v0.318.1 exemption missed it. Nothing inside
    `closes_on` defines an id; a real duplicate outside it still counts (the control)."""
    canvas_dir = tmp_path / ".claude" / "canvas"
    canvas_dir.mkdir(parents=True)
    (canvas_dir / "active.yml").write_text(textwrap.dedent("""\
        active_diamonds:
          - id: l2-adoption
            closes_on:
              inputs:
                - {kind: assumption, id: a-006a-2, ref: "opportunities.yml#opp-006.sol-006a"}
              fired:
                - {id: ht-127, kind: task, landed_as: status completed}
          - id: l4-delivery
            closes_on:
              inputs:
                - {kind: assumption, id: a-006a-2, ref: "opportunities.yml#opp-006.sol-006a"}
              fired:
                - {id: ht-127, kind: task, landed_as: status completed}
          - id: l4-delivery
    """))
    validator = _import_validator(scripts_path)
    monkeypatch.setattr(validator, "CANVAS_DIR", canvas_dir)
    _graph, _ids, errors = validator.collect_trace_graph()
    dups = sorted(e.split("'")[1] for e in errors if "duplicate id" in e)
    assert dups == ["l4-delivery"], errors


def test_an_assumption_on_an_archived_and_an_active_closing_path_is_not_misfiled(tmp_path,
                                                                                scripts_path):
    """v0.325.3, same dogfood run: the prefix check read `a-030a-NNN` as defined under
    active_diamonds and archived_diamonds, from two closing paths that only point at it. A prefix
    really defined under two sections still warns (the control)."""
    canvas_dir = tmp_path / ".claude" / "canvas"
    canvas_dir.mkdir(parents=True)
    (canvas_dir / "active.yml").write_text(textwrap.dedent("""\
        active_diamonds:
          - id: l2-adoption
            closes_on:
              inputs:
                - {kind: assumption, id: a-030a-0, ref: "opportunities.yml#opp-030.sol-030a"}
          - id: comp-001
        archived_diamonds:
          - id: l4-old
            closes_on:
              inputs:
                - {kind: assumption, id: a-030a-0, ref: "opportunities.yml#opp-030.sol-030a"}
          - id: comp-002
    """))
    validator = _import_validator(scripts_path)
    warns = validator.id_prefix_section_warnings(canvas_dir)
    assert len(warns) == 1 and "'comp-NNN'" in warns[0], warns


def test_resolve_trace_references_flags_missing_target(tmp_path, scripts_path, monkeypatch):
    """Known-bad: trace edge points to a target_id that doesn't exist in any canvas."""
    canvas_dir = tmp_path / ".claude" / "canvas"
    canvas_dir.mkdir(parents=True)
    (canvas_dir / "opportunities.yml").write_text(
        "opportunities:\n"
        "  - id: opp-001\n"
        "    trace:\n"
        "      upstream:\n"
        "        - target_id: 'user-needs#need-DOES-NOT-EXIST'\n",
    )
    (canvas_dir / "user-needs.yml").write_text(
        "user_needs:\n"
        "  - id: need-real\n",
    )
    validator = _import_validator(scripts_path)
    monkeypatch.setattr(validator, "CANVAS_DIR", canvas_dir)

    graph, all_ids, _errors = validator.collect_trace_graph()
    ref_errors = validator.resolve_trace_references(graph, all_ids)
    assert any("does not resolve" in e for e in ref_errors)
    assert any("need-DOES-NOT-EXIST" in e for e in ref_errors)


def test_resolve_trace_references_passes_for_external_namespaces(tmp_path, scripts_path, monkeypatch):
    """Negative control: 'decision-log#...' / 'external#...' / 'memory#...' assumed valid."""
    canvas_dir = tmp_path / ".claude" / "canvas"
    canvas_dir.mkdir(parents=True)
    (canvas_dir / "opportunities.yml").write_text(
        "opportunities:\n"
        "  - id: opp-001\n"
        "    trace:\n"
        "      upstream:\n"
        "        - target_id: 'decision-log#2026-04-09-pivot'\n"
        "        - target_id: 'external#some-doc'\n"
        "        - target_id: 'memory#corrections-2026-05-04'\n",
    )
    validator = _import_validator(scripts_path)
    monkeypatch.setattr(validator, "CANVAS_DIR", canvas_dir)

    graph, all_ids, _errors = validator.collect_trace_graph()
    ref_errors = validator.resolve_trace_references(graph, all_ids)
    assert ref_errors == [], f"External namespace refs should pass: {ref_errors}"


def test_resolve_trace_references_flags_unknown_canvas_basename(tmp_path, scripts_path, monkeypatch):
    """Known-bad: target with no '#' but referencing a non-existent canvas basename."""
    canvas_dir = tmp_path / ".claude" / "canvas"
    canvas_dir.mkdir(parents=True)
    (canvas_dir / "opportunities.yml").write_text(
        "opportunities:\n"
        "  - id: opp-001\n"
        "    trace:\n"
        "      upstream:\n"
        "        - target_id: 'nonexistent-canvas'\n",
    )
    validator = _import_validator(scripts_path)
    monkeypatch.setattr(validator, "CANVAS_DIR", canvas_dir)

    graph, all_ids, _errors = validator.collect_trace_graph()
    ref_errors = validator.resolve_trace_references(graph, all_ids)
    assert any("nonexistent-canvas" in e for e in ref_errors)
    assert any("does not resolve to any canvas file" in e for e in ref_errors)


def test_detect_cycles_flags_simple_cycle(scripts_path):
    """Known-bad: A → B → A is a cycle."""
    validator = _import_validator(scripts_path)
    graph = {"A": {"B"}, "B": {"A"}}
    errors = validator.detect_cycles(graph)
    assert len(errors) == 1
    assert "cycle" in errors[0].lower()


def test_detect_cycles_dag_passes(scripts_path):
    """Negative control: a clean DAG returns no errors."""
    validator = _import_validator(scripts_path)
    graph = {"A": {"B", "C"}, "B": {"D"}, "C": {"D"}, "D": set()}
    errors = validator.detect_cycles(graph)
    assert errors == []


def test_detect_cycles_self_loop(scripts_path):
    """Known-bad: A → A (self-loop) is a cycle."""
    validator = _import_validator(scripts_path)
    graph = {"A": {"A"}}
    errors = validator.detect_cycles(graph)
    assert len(errors) == 1


def test_detect_cycles_three_node_cycle(scripts_path):
    """Known-bad: A → B → C → A is a cycle, all three named in error."""
    validator = _import_validator(scripts_path)
    graph = {"A": {"B"}, "B": {"C"}, "C": {"A"}}
    errors = validator.detect_cycles(graph)
    assert len(errors) == 1
    msg = errors[0]
    assert "A" in msg and "B" in msg and "C" in msg


def test_detect_cycles_empty_graph_passes(scripts_path):
    validator = _import_validator(scripts_path)
    assert validator.detect_cycles({}) == []


def test_collect_trace_graph_handles_multiple_distinct_duplicates(tmp_path, scripts_path, monkeypatch):
    """Known-bad: two different IDs each appearing twice → both reported, sorted."""
    canvas_dir = tmp_path / ".claude" / "canvas"
    canvas_dir.mkdir(parents=True)
    (canvas_dir / "opportunities.yml").write_text(textwrap.dedent("""\
        opportunities:
          - id: opp-aaa
          - id: opp-bbb
          - id: opp-aaa
          - id: opp-bbb
    """))

    validator = _import_validator(scripts_path)
    monkeypatch.setattr(validator, "CANVAS_DIR", canvas_dir)

    _graph, _ids, errors = validator.collect_trace_graph()

    duplicate_errors = [e for e in errors if "duplicate id" in e]
    assert len(duplicate_errors) == 2
    assert any("'opp-aaa'" in e for e in duplicate_errors)
    assert any("'opp-bbb'" in e for e in duplicate_errors)


# ---------------------------------------------------------------------------
# enum_consistency_errors (evidence_type / source_class values in their enum
# EVERYWHERE, including undeclared entry-level occurrences — 2026-07-19)
# ---------------------------------------------------------------------------

def test_enum_consistency_flags_source_class_value_in_evidence_type(tmp_path, scripts_path, monkeypatch):
    """A source_class value in a canvas entry's evidence_type field is a swap → flagged.
    (evidence_type is polymorphic, but source_class values are never valid there.)"""
    validator = _import_validator(scripts_path)
    _point_at_real_schemas(validator, monkeypatch)
    canvas_dir = tmp_path / ".claude" / "canvas"
    canvas_dir.mkdir(parents=True)
    (canvas_dir / "landscape.yml").write_text(
        "components:\n  - id: src-research-005\n    name: x\n    evidence_type: internal_stakeholder\n"
    )
    errors = validator.enum_consistency_errors(canvas_dir)
    assert any("internal_stakeholder" in e and "source_class" in e for e in errors), errors


def test_enum_consistency_flags_source_class_swap_in_diamond(tmp_path, scripts_path, monkeypatch):
    """A source_class value (external_human) in a diamond's evidence_type field → flagged
    (the i-productified / roadmap dogfood bug)."""
    validator = _import_validator(scripts_path)
    _point_at_real_schemas(validator, monkeypatch)
    canvas_dir = tmp_path / ".claude" / "canvas"
    canvas_dir.mkdir(parents=True)
    diamonds_dir = tmp_path / ".claude" / "diamonds"
    diamonds_dir.mkdir(parents=True)
    (diamonds_dir / "active.yml").write_text(
        "active_diamonds:\n  - id: l0\n    scale: L0\n    phase: deliver\n    evidence_type: external_human\n"
    )
    errors = validator.enum_consistency_errors(canvas_dir)
    assert any("external_human" in e and "source_class" in e for e in errors), errors


def test_enum_consistency_flags_reverse_swap(tmp_path, scripts_path, monkeypatch):
    """A Gilad evidence_type value sitting in a source_class field → flagged."""
    validator = _import_validator(scripts_path)
    _point_at_real_schemas(validator, monkeypatch)
    canvas_dir = tmp_path / ".claude" / "canvas"
    canvas_dir.mkdir(parents=True)
    (canvas_dir / "landscape.yml").write_text(
        "components:\n  - id: c1\n    name: x\n    provenance:\n      source_class: data-supported\n"
    )
    errors = validator.enum_consistency_errors(canvas_dir)
    assert any("data-supported" in e and "evidence_type" in e for e in errors), errors


def test_enum_consistency_ignores_polymorphic_evidence_type(tmp_path, scripts_path, monkeypatch):
    """Regression guard for the v0.57.4 over-fire: legitimate polymorphic evidence_type
    values (gathering-method in _meta, signal-type, intentional extensions) must NOT be
    flagged. Only source_class-value swaps are errors."""
    validator = _import_validator(scripts_path)
    _point_at_real_schemas(validator, monkeypatch)
    canvas_dir = tmp_path / ".claude" / "canvas"
    canvas_dir.mkdir(parents=True)
    (canvas_dir / "landscape.yml").write_text(
        "_meta:\n"
        "  evidence_type: interview\n"          # gathering-method vocabulary (canvas-guidance.yml)
        "components:\n"
        "  - id: c1\n"
        "    name: x\n"
        "    evidence_type: market_signal\n"     # signal-type vocabulary
        "  - id: c2\n"
        "    name: y\n"
        "    evidence_type: llm_positioning_mirror\n"  # intentional extension
    )
    assert validator.enum_consistency_errors(canvas_dir) == []


def test_enum_consistency_passes_valid_values(tmp_path, scripts_path, monkeypatch):
    """Valid evidence_type + source_class values produce no errors (no false positive)."""
    validator = _import_validator(scripts_path)
    _point_at_real_schemas(validator, monkeypatch)
    canvas_dir = tmp_path / ".claude" / "canvas"
    canvas_dir.mkdir(parents=True)
    (canvas_dir / "opportunities.yml").write_text(
        "opportunities:\n  - id: opp-1\n    evidence_type: data-supported\n    source_class: external_human\n"
    )
    assert validator.enum_consistency_errors(canvas_dir) == []


# ---------------------------------------------------------------------------
# Multi-root OST (v0.93.0). An OST rooted on a metric the project does not steer
# by will faithfully optimise the wrong thing. These pin the enforcement that
# makes a second root usable without breaking the ID references pointing into
# the canvas, or creating a second file nothing reads.
# ---------------------------------------------------------------------------


def _opps(tmp_path, body: str):
    canvas_dir = tmp_path / ".claude" / "canvas"
    canvas_dir.mkdir(parents=True, exist_ok=True)
    (canvas_dir / "opportunities.yml").write_text(body)
    return canvas_dir


TWO_ROOTS = """
desired_outcomes:
  - id: framework
    metric: framework_correctness
    north_star_input_ref: off_north_star
  - id: adoption
    metric: products_shipped_using_mycelium
    north_star_input_ref: products_shipped
opportunities:
"""


def test_single_root_file_needs_no_rolls_up_to(tmp_path, scripts_path):
    validator = _import_validator(scripts_path)
    canvas_dir = _opps(
        tmp_path,
        "desired_outcome:\n  metric: framework_correctness\n"
        "opportunities:\n  - name: a\n    provenance: {}\n",
    )
    assert validator.ost_root_errors(canvas_dir) == []


def test_rolls_up_to_without_declared_roots_is_an_error(tmp_path, scripts_path):
    """The reference points at nothing. Silent here would be the built-not-wired
    shape: a field written, read by no root, changing nothing."""
    validator = _import_validator(scripts_path)
    canvas_dir = _opps(
        tmp_path,
        "desired_outcome:\n  metric: framework_correctness\n"
        "opportunities:\n  - name: a\n    provenance: {}\n    rolls_up_to: adoption\n",
    )
    errors = validator.ost_root_errors(canvas_dir)
    assert any("points at nothing" in e for e in errors), errors


def test_declaring_both_root_forms_is_an_error(tmp_path, scripts_path):
    validator = _import_validator(scripts_path)
    canvas_dir = _opps(
        tmp_path,
        "desired_outcome:\n  metric: one\n" + TWO_ROOTS + "  - name: a\n    provenance: {}\n",
    )
    assert any("BOTH" in e for e in validator.ost_root_errors(canvas_dir))


def test_untagged_opportunity_in_multi_root_file_is_an_error(tmp_path, scripts_path):
    """NOT default-to-first. Defaulting is how an opportunity ends up under a
    root nobody chose for it -- the original problem, one layer down."""
    validator = _import_validator(scripts_path)
    canvas_dir = _opps(tmp_path, TWO_ROOTS + "  - name: a\n    provenance: {}\n")
    errors = validator.ost_root_errors(canvas_dir)
    assert any("no defined parent" in e for e in errors), errors


def test_rolls_up_to_must_resolve_to_a_declared_root(tmp_path, scripts_path):
    validator = _import_validator(scripts_path)
    canvas_dir = _opps(
        tmp_path,
        TWO_ROOTS + "  - name: a\n    provenance: {}\n    rolls_up_to: typo-root\n",
    )
    errors = validator.ost_root_errors(canvas_dir)
    assert any("not a declared root" in e for e in errors), errors


def test_duplicate_root_ids_rejected(tmp_path, scripts_path):
    validator = _import_validator(scripts_path)
    canvas_dir = _opps(
        tmp_path,
        TWO_ROOTS.replace("id: adoption", "id: framework")
        + "  - name: a\n    provenance: {}\n    rolls_up_to: framework\n",
    )
    assert any("duplicate root id" in e for e in validator.ost_root_errors(canvas_dir))


def test_well_formed_multi_root_file_passes(tmp_path, scripts_path):
    validator = _import_validator(scripts_path)
    canvas_dir = _opps(
        tmp_path,
        TWO_ROOTS
        + "  - name: a\n    provenance: {}\n    rolls_up_to: framework\n"
        + "  - name: b\n    provenance: {}\n    rolls_up_to: adoption\n",
    )
    assert validator.ost_root_errors(canvas_dir) == []


# ---------------------------------------------------------------------------
# task_list_findings (v0.130.0) — a closed task read as an open commitment
#
# THE DEFECT: of 94 entries under `pending_tasks` in the dogfood project, nine were
# pending. The founder caught it, not the framework. Nothing flagged it because
# `pending_tasks.items.status` shares the full six-value enum, so a completed task in
# the pending list is schema-VALID. These tests pin the failure direction first.
# ---------------------------------------------------------------------------

def _tasks(tmp_path, doc):
    import yaml
    canvas = tmp_path / "canvas"
    canvas.mkdir(parents=True, exist_ok=True)
    (canvas / "human-tasks.yml").write_text(yaml.safe_dump(doc, sort_keys=False))
    return canvas


def test_completed_task_in_pending_list_is_flagged(tmp_path, scripts_path):
    """The failure direction. This is the exact shape the founder caught by memory."""
    v = _import_validator(scripts_path)
    canvas = _tasks(tmp_path, {"pending_tasks": [
        {"id": "ht-081", "status": "completed"},
        {"id": "ht-091", "status": "pending"},
    ], "completed_tasks": []})
    out = " ".join(v.task_list_findings(canvas))
    assert "ht-081" in out
    assert "completed_tasks" in out
    assert "ht-091" not in out


def test_abandoned_and_cancelled_are_routed_to_the_third_list(tmp_path, scripts_path):
    v = _import_validator(scripts_path)
    canvas = _tasks(tmp_path, {"pending_tasks": [
        {"id": "ht-005", "status": "abandoned"},
        {"id": "ht-048", "status": "cancelled"},
    ], "completed_tasks": []})
    out = " ".join(v.task_list_findings(canvas))
    assert out.count("closed_without_evidence") == 2
    assert "completed_tasks" not in out


def test_in_progress_is_at_home_in_pending_tasks(tmp_path, scripts_path):
    """`pending_tasks` holds OPEN work. Flagging in_progress would make the check noise
    on 16 live tasks and teach the reader to scroll past it."""
    v = _import_validator(scripts_path)
    canvas = _tasks(tmp_path, {"pending_tasks": [{"id": "ht-083", "status": "in_progress"}]})
    assert v.task_list_findings(canvas) == []


def test_waiting_and_watching_are_open_states_not_misfiles(tmp_path, scripts_path):
    """v0.132.0. Flagging these would fire on the MAJORITY of a real project's open
    work — measured 2026-08-24, 13 of 16 in_progress tasks were sent-and-awaiting and
    3 of 9 pending were watches. A check that noisy gets scrolled past, which is how
    the probe-specificity advisory went unread for six days."""
    v = _import_validator(scripts_path)
    canvas = _tasks(tmp_path, {"pending_tasks": [
        {"id": "ht-083", "status": "waiting"},
        {"id": "ht-075", "status": "watching"},
    ]})
    assert v.task_list_findings(canvas) == []


def test_a_correctly_filed_canvas_is_silent(tmp_path, scripts_path):
    v = _import_validator(scripts_path)
    canvas = _tasks(tmp_path, {
        "pending_tasks": [{"id": "ht-091", "status": "pending"}],
        "completed_tasks": [{"id": "ht-081", "status": "completed"}],
        "closed_without_evidence": [{"id": "ht-048", "status": "cancelled",
                                     "closure_reason": "superseded"}],
    })
    assert v.task_list_findings(canvas) == []


def test_missing_completed_tasks_list_is_named_as_the_cause(tmp_path, scripts_path):
    """The root cause, not a symptom: /log-evidence writes to a list that does not exist,
    so the instruction silently does nothing."""
    v = _import_validator(scripts_path)
    canvas = _tasks(tmp_path, {"pending_tasks": [{"id": "ht-081", "status": "completed"}]})
    out = " ".join(v.task_list_findings(canvas))
    assert "no `completed_tasks:` list" in out


def test_the_finding_names_a_count_and_caps_the_ids(tmp_path, scripts_path):
    """A bare count is unactionable; sixty ids is scrollable-past, which mutes a warning."""
    v = _import_validator(scripts_path)
    canvas = _tasks(tmp_path, {"pending_tasks": [
        {"id": f"ht-{i:03d}", "status": "completed"} for i in range(1, 11)
    ], "completed_tasks": []})
    out = v.task_list_findings(canvas)[0]
    assert "10 task(s)" in out
    assert "+6 more" in out


def test_absent_file_and_unparseable_file_are_silent(tmp_path, scripts_path):
    """A broken advisory check must never take the whole canvas validation down."""
    v = _import_validator(scripts_path)
    canvas = tmp_path / "empty"
    canvas.mkdir()
    assert v.task_list_findings(canvas) == []
    (canvas / "human-tasks.yml").write_text("pending_tasks: [oops\n")
    assert v.task_list_findings(canvas) == []


def test_entries_without_a_status_are_not_guessed_at(tmp_path, scripts_path):
    """An absent status is unknown, not 'completed'. Inferring it would put a task in a
    list on the validator's guess."""
    v = _import_validator(scripts_path)
    canvas = _tasks(tmp_path, {"pending_tasks": [{"id": "ht-999"}]})
    assert v.task_list_findings(canvas) == []


# --- purpose.yml carries a `why` at all ---------------------------------------
# THE GAP (dogfood 2026-08-31). interview/SKILL.md promises a user who cannot yet name the
# change "proceeds, flagged for the deeper Phase-1 purpose questions". Nothing did the
# flagging: no script read purpose["why"] to test presence, and no hook did either. So
# "permissive at entry" was indistinguishable from "permanently empty, and nobody will say
# so" — the same silent-green this release fixes one level down.


def _purpose_canvas(tmp_path, body):
    canvas = tmp_path / "canvas"
    canvas.mkdir(parents=True, exist_ok=True)
    (canvas / "purpose.yml").write_text(body)
    return canvas


def test_absent_why_is_flagged_at_entry(tmp_path, scripts_path):
    v = _import_validator(scripts_path)
    out = v.purpose_why_findings(_purpose_canvas(tmp_path, "what:\n  - a microblog\n"))
    assert out and "no `why`" in out[0]


def test_empty_string_why_is_flagged_because_the_template_ships_one(tmp_path, scripts_path):
    """THE CASE THAT DEFEATED THE FIRST VERSION OF THIS CHECK.

    An `is not None` test passes `why: ""` — the shape the LEGACY (pre-plugin, v0.1.x) canvas
    template wrote, still sitting in the framework repo's own v0.1.0 scaffold on 2026-08-31.
    A key that is present and empty satisfies both a naive presence test and a bare
    JSON-Schema `required`. Current /mycelium:setup writes no purpose.yml at all.
    """
    v = _import_validator(scripts_path)
    assert v.purpose_why_findings(_purpose_canvas(tmp_path, 'why: ""\nhow: []\n'))


def test_whitespace_only_why_is_flagged(tmp_path, scripts_path):
    v = _import_validator(scripts_path)
    assert v.purpose_why_findings(_purpose_canvas(tmp_path, 'why: "   "\n'))


def test_a_real_why_is_not_flagged(tmp_path, scripts_path):
    v = _import_validator(scripts_path)
    assert v.purpose_why_findings(
        _purpose_canvas(tmp_path, "why: know what is worth building\n")) == []


def test_no_purpose_file_is_a_different_state_and_is_not_flagged(tmp_path, scripts_path):
    """Absent canvas is 'never started', not 'started without a why'. Flagging it would fire
    on every project that has not run /mycelium:setup."""
    v = _import_validator(scripts_path)
    canvas = tmp_path / "canvas"
    canvas.mkdir(parents=True, exist_ok=True)
    assert v.purpose_why_findings(canvas) == []


def test_the_flag_never_fails_a_build(tmp_path, scripts_path):
    """Entry-tier only. The hard requirement lives in the schema, gated on
    purpose_properties — see test_deriving_properties_from_an_empty_why_fails_validation."""
    v = _import_validator(scripts_path)
    canvas = _purpose_canvas(tmp_path, 'why: ""\n')
    assert v.purpose_why_findings(canvas)          # it is reported
    v.print_advisory_warnings(canvas)              # and printing it raises nothing


# --- the derived case is a HARD requirement, not an advisory ------------------


def _purpose_main(tmp_path, validator, monkeypatch, body):
    canvas_dir = tmp_path / ".claude" / "canvas"
    canvas_dir.mkdir(parents=True)
    (canvas_dir / "purpose.yml").write_text(body)
    _setup_main_env(validator, monkeypatch, canvas_dir, _real_schema_dir())
    with __import__("pytest").raises(SystemExit) as exc:
        validator.main()
    return exc.value.code


def test_deriving_properties_from_an_empty_why_fails_validation(tmp_path, scripts_path, monkeypatch):
    """`required: [why]` alone would PASS this: the key is present. minLength is what bites."""
    v = _import_validator(scripts_path)
    code = _purpose_main(tmp_path, v, monkeypatch,
                         'why: ""\npurpose_properties:\n  properties: []\n')
    assert code == 1


def test_deriving_properties_from_an_absent_why_fails_validation(tmp_path, scripts_path, monkeypatch):
    v = _import_validator(scripts_path)
    code = _purpose_main(tmp_path, v, monkeypatch,
                         "what: []\npurpose_properties:\n  properties: []\n")
    assert code == 1


def test_an_empty_why_without_derived_properties_still_passes(tmp_path, scripts_path, monkeypatch):
    """The onboarding path stays open. This is the line the whole design turns on: entry is
    permissive because Sinek's diagnosis is that people start from what they are building;
    derivation is not, because properties taken from an absent purpose are taken from nothing."""
    v = _import_validator(scripts_path)
    code = _purpose_main(tmp_path, v, monkeypatch, 'why: ""\nhow: []\nwhat: []\n')
    assert code == 0


def test_a_real_why_with_derived_properties_passes(tmp_path, scripts_path, monkeypatch):
    v = _import_validator(scripts_path)
    code = _purpose_main(tmp_path, v, monkeypatch,
                         "why: know what is worth building\npurpose_properties:\n  properties: []\n")
    assert code == 0


# --- bvssh-health schema: the field a hook depends on ------------------------
# Consumer finding 2026-08-31 (F9): validate_canvas reported bvssh-health.yml as
# "parse-checked only" while hooks/session-start.sh reads `last_assessed` from it every
# session. That hook passes the value to datetime.fromisoformat and falls back to an age of
# 999 days on ANY failure — so a malformed or wrongly-typed value is indistinguishable from
# a genuinely stale assessment. The schema is strict on that field and permissive elsewhere.


def _bvssh_schema():
    import json
    with open(_real_schema_dir() / "bvssh-health.schema.json") as fh:
        return json.load(fh)


def _bvssh_errors(doc):
    import jsonschema
    return list(jsonschema.Draft202012Validator(_bvssh_schema()).iter_errors(doc))


def test_bvssh_schema_exists_so_the_canvas_is_not_parse_checked_only():
    assert (_real_schema_dir() / "bvssh-health.schema.json").exists()


def test_bvssh_rejects_a_last_assessed_the_hook_could_not_parse():
    """The whole point of the schema. A dict here reads to session-start as 999 days overdue."""
    assert _bvssh_errors({"last_assessed": {"date": "2026-08-31"}})
    assert _bvssh_errors({"last_assessed": "August 31st"})


def test_bvssh_allows_null_last_assessed_because_never_assessed_is_an_honest_state():
    """The shipped stub carries null, and the hook reports it as 'never assessed'. Rejecting
    it would fail every project that has not yet run /mycelium:bvssh-check."""
    assert _bvssh_errors({"last_assessed": None}) == []


def test_bvssh_stays_permissive_on_the_dimension_blocks():
    """Metric sets are product-type specific. A consumer running Mycelium on a non-software
    object legitimately carries different metrics, and the schema must not fail them."""
    doc = {"last_assessed": "2026-08-31",
           "happier": {"description": "n=1: colleagues axis is the builder",
                       "metrics": {"anything": ["at", "all"]}, "trend": None,
                       "SOME_LOUD_CONSUMER_ANNOTATION": "kept"}}
    assert _bvssh_errors(doc) == []


# --- purpose_properties: weight + conditional unlock (consumer finding F5) ----
# A builder rejected the boolean frame: "I have problem seeing them as booleans. They have a
# value (say 1-10), and then can be weighed against each other." Both are needed: a pure
# weighted score permits compensatory trade-offs, so a high total can outvote a violated must.


def _purpose_schema_errors(doc):
    import json

    import jsonschema
    with open(_real_schema_dir() / "purpose.schema.json") as fh:
        s = json.load(fh)
    return list(jsonschema.Draft202012Validator(s).iter_errors(doc))


def _pp(**kw):
    item = dict(id="pp-001", property="anonymous", source="how", **kw)
    return {"why": "x", "purpose_properties": {"properties": [item]}}


def test_a_weighted_non_binding_property_is_allowed():
    assert _purpose_schema_errors(_pp(binding=False, weight=7)) == []


def test_weight_is_pinned_to_the_stated_one_to_ten_range():
    assert _purpose_schema_errors(_pp(binding=False, weight=44))
    assert _purpose_schema_errors(_pp(binding=False, weight=0))


def test_an_unlock_needs_a_named_state_because_a_soft_unlock_launders_erosion():
    """'when things get bad enough' fires exactly when judgement is worst, so an empty or
    missing state must not validate."""
    assert _purpose_schema_errors(_pp(binding=True, unlock={"state": ""}))
    assert _purpose_schema_errors(_pp(binding=True, unlock={}))
    assert _purpose_schema_errors(
        _pp(binding=True, unlock={"state": "a family conversation held and logged"})) == []


def test_an_unlock_on_a_non_binding_property_is_rejected():
    """Nothing was constraining, so there is nothing to unlock."""
    assert _purpose_schema_errors(_pp(binding=False, unlock={"state": "something happened"}))


def test_the_existing_boolean_shape_still_validates_unchanged():
    """Every project predating this release must keep passing."""
    assert _purpose_schema_errors(_pp(binding=True, contradicted_by=["sign-in first"])) == []


# --- technical_capabilities_required: the OUTER object, read for its meaning --
# Founder, 2026-08-31: "shouldn't the outer field be the one being wired? that's the data
# object being used?" Traversing generic `derived_from` links inside an object is not the
# same as anything reading the object for what it means.


def _caps(tmp_path, caps):
    import yaml
    canvas = tmp_path / "canvas"
    canvas.mkdir(parents=True, exist_ok=True)
    (canvas / "purpose.yml").write_text(
        yaml.safe_dump({"technical_capabilities_required": caps}, sort_keys=False))
    return canvas


def test_a_capability_with_no_fallback_is_a_silent_dependency(tmp_path, scripts_path):
    v = _import_validator(scripts_path)
    out = v.technical_capability_findings(
        _caps(tmp_path, [{"id": "tcr-001", "substrate_status": {"a": 1}}]))
    assert any("fallback_if_absent" in f for f in out)


def test_a_row_missing_a_column_its_siblings_record_is_flagged(tmp_path, scripts_path):
    """The matrix is only useful if every row covers the same columns."""
    v = _import_validator(scripts_path)
    out = v.technical_capability_findings(_caps(tmp_path, [
        {"id": "tcr-001", "fallback_if_absent": "x", "substrate_status": {"a": 1, "b": 2}},
        {"id": "tcr-002", "fallback_if_absent": "y", "substrate_status": {"a": 1}},
    ]))
    assert any("omits b" in f and "tcr-002" in f for f in out)


def test_a_complete_matrix_is_silent(tmp_path, scripts_path):
    v = _import_validator(scripts_path)
    out = v.technical_capability_findings(_caps(tmp_path, [
        {"id": "tcr-001", "fallback_if_absent": "x", "substrate_status": {"a": 1, "b": 2}},
        {"id": "tcr-002", "fallback_if_absent": "y", "substrate_status": {"a": 1, "b": 2}},
    ]))
    assert out == []


def test_absent_capabilities_block_is_not_an_error(tmp_path, scripts_path):
    """Most projects will never write this block; firing on them is how a check gets muted."""
    v = _import_validator(scripts_path)
    canvas = tmp_path / "canvas"
    canvas.mkdir(parents=True, exist_ok=True)
    (canvas / "purpose.yml").write_text("why: something\n")
    assert v.technical_capability_findings(canvas) == []


# --- source_class_target: intent recorded, outcome unrecorded -----------------
# 20 tasks declared the KIND of evidence they intended to produce. Nothing read it.
# check_source_class_fidelity already reads `source_class`; the target was one hop away
# and unwired only by omission.


def _tasks_doc(tmp_path, completed=None, pending=None):
    import yaml
    canvas = tmp_path / "canvas"
    canvas.mkdir(parents=True, exist_ok=True)
    (canvas / "human-tasks.yml").write_text(yaml.safe_dump(
        {"completed_tasks": completed or [], "pending_tasks": pending or []}, sort_keys=False))
    return canvas


def test_a_completed_task_that_never_said_where_its_evidence_landed_is_flagged(tmp_path, scripts_path):
    v = _import_validator(scripts_path)
    out = v.source_class_target_findings(_tasks_doc(
        tmp_path, completed=[{"id": "ht-001", "source_class_target": "external_human"}]))
    assert len(out) == 1
    assert "evidence_logged_to" in out[0]


def test_a_pointer_at_top_level_satisfies_it(tmp_path, scripts_path):
    v = _import_validator(scripts_path)
    out = v.source_class_target_findings(_tasks_doc(tmp_path, completed=[
        {"id": "ht-001", "source_class_target": "external_human",
         "evidence_logged_to": "opportunities.yml#opp-001"}]))
    assert out == []


def test_a_pointer_inside_the_touch_log_also_satisfies_it(tmp_path, scripts_path):
    """Real entries record it per-touch, not only at the top level."""
    v = _import_validator(scripts_path)
    out = v.source_class_target_findings(_tasks_doc(tmp_path, completed=[
        {"id": "ht-001", "source_class_target": "external_human",
         "touch_log": [{"date": "2026-08-01",
                        "evidence_logged_to": "landscape.yml#comp-001"}]}]))
    assert out == []


def test_a_pending_task_is_not_flagged(tmp_path, scripts_path):
    """A task still running has not produced its evidence yet. Warning about it would fire
    on every open task from the day it is created, which is how a check gets muted."""
    v = _import_validator(scripts_path)
    out = v.source_class_target_findings(_tasks_doc(
        tmp_path, pending=[{"id": "ht-001", "source_class_target": "external_human"}]))
    assert out == []


def test_a_task_without_the_field_is_not_flagged(tmp_path, scripts_path):
    v = _import_validator(scripts_path)
    out = v.source_class_target_findings(_tasks_doc(
        tmp_path, completed=[{"id": "ht-001"}]))
    assert out == []


# --- archived-solutions schema (added 2026-09-01) ----------------------------
# This canvas was one of seven reported as "parse-checked only" — and it had just acquired a
# DEPENDENT: check_log_reconcile (v0.155.0) reads `archived[].leaf_id` to reconcile kills
# against cycle-history, and nothing guaranteed the field existed.


def _archived_errors(doc):
    import json

    import jsonschema
    with open(_real_schema_dir() / "archived-solutions.schema.json") as fh:
        return list(jsonschema.Draft202012Validator(json.load(fh)).iter_errors(doc))


def test_an_archived_entry_must_carry_the_field_its_consumer_reads(tmp_path):
    """`leaf_id` is required because check_log_reconcile keys on it. An entry without one is
    invisible to the reconciliation and reads as though the kill never happened."""
    assert _archived_errors({"archived": [{"opportunity_id": "opp-001"}]})
    assert _archived_errors({"archived": [{"leaf_id": "sol-047a"}]}) == []


def test_the_reason_enum_comes_from_the_documented_contract(tmp_path):
    """The enum is engine/leaf-lifecycle.md's, not this project's sample. `low-ice-score`
    appears there parenthesised and is included, so a real kill for that reason is not forced
    to mislabel itself."""
    for good in ("failed-assumption", "feasibility-block", "superseded", "low-ice-score"):
        assert _archived_errors({"archived": [{"leaf_id": "x", "reason": good}]}) == [], good
    assert _archived_errors({"archived": [{"leaf_id": "x", "reason": "because-i-said-so"}]})


def test_both_recorded_ice_key_shapes_are_accepted(tmp_path):
    """A RECORDED COMPROMISE, not an oversight. engine/leaf-lifecycle.md documents
    `{i, c, e, total}`; the live entries use `{impact, confidence, ease, total}`; and
    opportunities.yml uses `{impact, confidence, ease, score}`. Pinning one would invalidate
    real records written in good faith against another. Converging them is a migration."""
    for shape in ({"i": 3, "c": 4, "e": 2, "total": 24},
                  {"impact": 8, "confidence": 4, "ease": 5, "total": 160},
                  {"impact": 8, "confidence": 4, "ease": 5, "score": 160}):
        assert _archived_errors(
            {"archived": [{"leaf_id": "x", "ice_score_at_archive": shape}]}) == [], shape


def test_the_live_dogfood_canvas_validates(tmp_path):
    """The schema must describe the file that exists, or it is a rule nobody follows."""
    import yaml
    live = Path("/Users/bartnes/Repos/mycelium-roadmap/.claude/canvas/archived-solutions.yml")
    if not live.is_file():
        import pytest
        pytest.skip("dogfood canvas not present in this checkout")
    assert _archived_errors(yaml.safe_load(live.read_text())) == []


# --- cycle-history schema: what counts as a recorded ICE on a product-leaf cycle (0.319.0) ----
# The conditional has required a total above zero since it was added. With ICE as Gilad's product
# (Impact 0-10, 0 legal) a scored leaf can total 0, so a zero total is accepted when the factors
# show it was scored. The all-zero block stays the "nothing was scored" shape.


def _cycle_errors(ice_score, **extra):
    """Errors from the product-leaf ICE conditional alone (the first `allOf` of a cycle), so a
    fixture need not carry every other field a full cycle record requires."""
    import json

    import jsonschema
    with open(_real_schema_dir() / "cycle-history.schema.json") as fh:
        conditional = json.load(fh)["$defs"]["cycle"]["allOf"][0]
    assert "ice_score" in json.dumps(conditional), "the ICE conditional moved; re-aim this helper"
    cycle = {"cycle_id": "cycle-001", "cycle_class": "product-leaf",
             "predicted": {"ice_score": ice_score}, **extra}
    return list(jsonschema.Draft202012Validator(conditional).iter_errors(cycle))


def test_a_product_leaf_cycle_with_the_all_zero_block_is_still_rejected(tmp_path):
    """The negative control for the two tests below: the gate must keep biting on the shape it
    was built for."""
    assert _cycle_errors({"i": 0, "c": 0, "e": 0, "total": 0})
    assert _cycle_errors({"total": 0})
    assert _cycle_errors({"total": -3})


def test_a_product_leaf_cycle_scored_at_zero_impact_is_a_recorded_score(tmp_path):
    for block in ({"i": 0, "c": 3.5, "e": 6, "total": 0},
                  {"impact": 0, "confidence": 3.5, "ease": 6, "total": 0}):
        assert _cycle_errors(block) == [], block


def test_a_product_leaf_cycle_with_a_total_under_one_is_a_recorded_score(tmp_path):
    """Meter values are small, so 3 x 0.1 x 2 = 0.6 is an ordinary early score."""
    assert _cycle_errors({"i": 3, "c": 0.1, "e": 2, "total": 0.6}) == []
    assert _cycle_errors({"i": 8, "c": 3.5, "e": 7, "total": 196}) == []


def test_a_reconstructed_product_leaf_cycle_is_still_exempt(tmp_path):
    assert _cycle_errors({"i": 0, "c": 0, "e": 0, "total": 0},
                         reconstructed_post_hoc=True) == []


# --- thresholds schema (added 2026-09-01) ------------------------------------
# Second of the seven "parse-checked only" canvases. Field set from
# engine/adaptive-thresholds.md's Threshold Registry, not from the entries present.


def _thresholds_errors(doc):
    import json

    import jsonschema
    with open(_real_schema_dir() / "thresholds.schema.json") as fh:
        return list(jsonschema.Draft202012Validator(json.load(fh)).iter_errors(doc))


def test_an_uncalibrated_threshold_is_valid_because_null_is_an_honest_state(tmp_path):
    """Every `calibrated` on the dogfood canvas is null with based_on_n 0. That is correct
    until the sample reaches minimum_n, and a schema that rejected it would push people to
    invent a number — the exact failure calibration exists to avoid."""
    assert _thresholds_errors({"thresholds": {"confidence_calibration": {
        "default": 1.0, "calibrated": None, "calibrated_at": None,
        "based_on_n": 0, "minimum_n": 10}}}) == []


def test_a_negative_sample_size_is_rejected(tmp_path):
    assert _thresholds_errors({"thresholds": {"confidence_calibration": {"based_on_n": -1}}})


def test_a_calibrated_at_that_is_not_a_date_is_rejected(tmp_path):
    """`last_calibrated` and `calibrated_at` answer "when", and prose there cannot be compared
    against anything."""
    assert _thresholds_errors(
        {"thresholds": {"confidence_calibration": {"calibrated_at": "soon"}}})
    assert _thresholds_errors({"last_calibrated": "recently"})


def test_a_retired_ice_advance_still_validates_whatever_it_holds(tmp_path):
    """0.319.0 retired `ice_advance` (a number on the ICE total, which no source has). A project's
    existing thresholds.yml may still carry it, and the upgrade must not turn that file red: the
    key is accepted in any shape, because nothing reads it and a retired record is not policed.
    The shapes below are what 0.318.x wrote, and one it would have rejected."""
    for entry in (
        {"default": 100, "calibrated": None, "calibrated_at": None, "based_on_n": 0,
         "minimum_n": 10, "bounds": {"min": 50, "max": 300}},
        {"default": 100, "calibrated": 120, "calibrated_at": "2026-09-30", "based_on_n": 15},
        {"based_on_n": -1},
        None,
    ):
        assert _thresholds_errors({"thresholds": {"ice_advance": entry}}) == [], entry


def test_the_schema_says_ice_advance_is_retired(tmp_path):
    import json
    with open(_real_schema_dir() / "thresholds.schema.json") as fh:
        prop = json.load(fh)["properties"]["thresholds"]["properties"]["ice_advance"]
    assert prop.get("deprecated") is True
    assert "RETIRED in 0.319.0" in prop["description"]


def test_a_retired_bakeoff_delta_still_validates_whatever_it_holds(tmp_path):
    """0.320.0 retired `bakeoff_delta` (the ICE gap that decided when leaves were compared and
    which one won; no source has it). A project's thresholds.yml may still carry it and must not
    turn red on upgrade, so the key is accepted in any shape, as `ice_advance` is. The first two
    shapes are what 0.319.x wrote and accepted; the last three it rejected, and they are here
    because a retired record is not policed."""
    for entry in (
        {"default": 0.20, "calibrated": None, "calibrated_at": None, "based_on_n": 0,
         "minimum_n": 5, "bounds": {"min": 0.10, "max": 0.40}},
        {"default": 0.20, "calibrated": 0.25, "calibrated_at": "2026-09-30", "based_on_n": 6},
        {"based_on_n": -1},
        {"calibrated_at": "soon"},
        0.2,
    ):
        assert _thresholds_errors({"thresholds": {"bakeoff_delta": entry}}) == [], entry


def test_the_schema_says_bakeoff_delta_is_retired(tmp_path):
    import json
    with open(_real_schema_dir() / "thresholds.schema.json") as fh:
        prop = json.load(fh)["properties"]["thresholds"]["properties"]["bakeoff_delta"]
    assert prop.get("deprecated") is True
    assert "RETIRED in 0.320.0" in prop["description"]
    assert "properties" not in prop and "type" not in prop, "a retired record has no shape"


def test_a_live_threshold_is_still_policed_after_the_retirements(tmp_path):
    """Control for the two tests above: retiring a key loosens that key only."""
    assert _thresholds_errors({"thresholds": {"confidence_calibration": {"based_on_n": -1}}})
    assert _thresholds_errors({"thresholds": {"confidence_calibration": 0.2}})


def test_the_live_thresholds_canvas_validates(tmp_path):
    import yaml
    live = Path("/Users/bartnes/Repos/mycelium-roadmap/.claude/canvas/thresholds.yml")
    if not live.is_file():
        import pytest
        pytest.skip("dogfood canvas not present in this checkout")
    assert _thresholds_errors(yaml.safe_load(live.read_text())) == []



# ---------------------------------------------------------------------------
# team-shape + bounded-contexts schemas (added 2026-09-01)
#
# Both canvases were "parse-checked only" until now. bounded-contexts holds ZERO real
# leaves, which is the argument FOR schema-ing it rather than against: an empty canvas is
# first populated later, by an agent, unobserved, and nothing else checks the shape at that
# moment. Its enums were already written in the template's YAML comments, where nothing
# could enforce them.
# ---------------------------------------------------------------------------

def _canvas_errors(stem, doc, tmp_path, scripts_path):
    """Validate `doc` as <stem>.yml THROUGH THE SHIPPED CODE PATH.

    An earlier version of this helper built a bare Draft202012Validator of its own, with no
    `referencing` registry — so it could not resolve a $ref into _common.schema.json, and a
    schema could pass this suite via a path production never takes. Same defect class this
    repo already documents: one rule, two implementations, only one of which runs.
    """
    import yaml
    validator = _import_validator(scripts_path)
    canvas = tmp_path / f"{stem}.yml"
    canvas.write_text(yaml.safe_dump(doc, sort_keys=False))
    return validator.validate_canvas_against_schema(canvas, validator.build_registry())


def _live(stem, scripts_path):
    """Errors for the real dogfood canvas, or None when this checkout has no roadmap repo."""
    import yaml
    live = Path("/Users/bartnes/Repos/mycelium-roadmap/.claude/canvas") / f"{stem}.yml"
    if not live.is_file():
        return None
    validator = _import_validator(scripts_path)
    yaml.safe_load(live.read_text())  # parse guard: a YAML error must not read as schema-valid
    return validator.validate_canvas_against_schema(live, validator.build_registry())


def test_the_four_skelton_team_types_are_accepted_and_others_are_not(tmp_path, scripts_path):
    """The enum is the four FUNDAMENTAL types, re-verified against teamtopologies.com on
    2026-09-01: the second edition (Sept 2025) and the 2026 AI material both still carry
    exactly four. Third parties propose AI-specific types; the authors do not."""
    for t in ("stream-aligned", "enabling", "complicated-subsystem", "platform"):
        assert _canvas_errors("team-shape", {"teams": [{"name": "x", "type": t}]}, tmp_path, scripts_path) == [], t
    assert _canvas_errors("team-shape", {"teams": [{"name": "x", "type": "devops"}]}, tmp_path, scripts_path)


def test_a_team_must_state_its_type_even_if_the_answer_is_unclassified(tmp_path, scripts_path):
    """`type` is required but nullable: an unclassified team is legal, an entry that never
    mentions classification is not. Making you answer is the assessment's whole job, and a
    silently absent field is how that gets skipped."""
    assert _canvas_errors("team-shape", {"teams": [{"type": "platform"}]}, tmp_path, scripts_path)
    assert _canvas_errors("team-shape", {"teams": [{"name": "x"}]}, tmp_path, scripts_path)
    assert _canvas_errors("team-shape", {"teams": [{"name": "x", "type": None}]}, tmp_path, scripts_path) == []


def test_team_size_accepts_both_a_number_and_a_string(tmp_path, scripts_path):
    """The live entry records the float 1.5 — one human plus a primary agent counted as 0.5.
    A string is accepted too: a team writing '1 + 2 agents' is saying something a number
    cannot, and this canvas is read by humans as often as by scripts."""
    assert _canvas_errors("team-shape", {"teams": [{"name": "x", "type": "stream-aligned", "size": 1.5}]}, tmp_path, scripts_path) == []
    assert _canvas_errors("team-shape", {"teams": [{"name": "x", "type": "stream-aligned", "size": "1 + 2 agents"}]}, tmp_path, scripts_path) == []


def test_interaction_modes_are_deliberately_not_enum_pinned(tmp_path, scripts_path):
    """Three modes exist (collaboration, x-as-a-service, facilitating) but the KEYS here are
    other teams' names, not mode names. Pinning was also checked against the live site, which
    renders the third mode 'Facilitation' while the book says 'facilitating' — an enum would
    have to pick a side of a naming drift the authors themselves have not resolved."""
    doc = {"teams": [{"name": "x", "type": "platform",
                      "interaction_modes": {"other-team": "x-as-a-service"}}]}
    assert _canvas_errors("team-shape", doc, tmp_path, scripts_path) == []


def test_team_shape_last_assessed_must_be_a_date(tmp_path, scripts_path):
    """Read against the 120-day technical-feasibility horizon; prose cannot be compared."""
    assert _canvas_errors("team-shape", {"last_assessed": "a while ago"}, tmp_path, scripts_path)
    assert _canvas_errors("team-shape", {"last_assessed": "2026-09-01"}, tmp_path, scripts_path) == []


def test_the_seven_ddd_context_map_relationships_are_accepted(tmp_path, scripts_path):
    """Verbatim from the bounded-contexts template's own comment block — the schema moves
    them from prose to enforcement, it does not invent them."""
    for r in ("partnership", "shared_kernel", "customer_supplier", "conformist",
              "anti_corruption_layer", "open_host_service", "published_language"):
        doc = {"context_map": [{"upstream": "a", "downstream": "b", "relationship": r}]}
        assert _canvas_errors("bounded-contexts", doc, tmp_path, scripts_path) == [], r
    bogus = {"context_map": [{"upstream": "a", "downstream": "b", "relationship": "friends"}]}
    assert _canvas_errors("bounded-contexts", bogus, tmp_path, scripts_path)


def test_bounded_context_type_is_evans_distillation_not_free_text(tmp_path, scripts_path):
    for t in ("core", "supporting", "generic"):
        assert _canvas_errors("bounded-contexts", {"contexts": [{"name": "x", "type": t}]}, tmp_path, scripts_path) == []
    assert _canvas_errors("bounded-contexts", {"contexts": [{"name": "x", "type": "important"}]}, tmp_path, scripts_path)


def test_bounded_context_evolution_stage_matches_the_wardley_axis(tmp_path, scripts_path):
    """Same four stages landscape.yml uses; a context and a component must not disagree."""
    for st in ("genesis", "custom", "product", "commodity"):
        assert _canvas_errors("bounded-contexts", {"contexts": [{"name": "x", "evolution_stage": st}]}, tmp_path, scripts_path) == []
    assert _canvas_errors("bounded-contexts", {"contexts": [{"name": "x", "evolution_stage": "mature"}]}, tmp_path, scripts_path)


def test_both_live_canvases_validate(scripts_path):
    for stem in ("team-shape", "bounded-contexts"):
        errs = _live(stem, scripts_path)
        if errs is None:
            import pytest
            pytest.skip("dogfood canvas not present in this checkout")
        assert errs == [], (stem, errs)


def test_every_canvas_schema_accepts_the_template_that_ships_beside_it(scripts_path):
    """A schema that rejects its own shipped template is broken on arrival.

    This is a RATCHET over every schema, not a test of one. It was written because
    bounded-contexts.schema.json shipped with `additionalProperties: false` and no
    declaration for `last_updated` — a field sitting in the shipped template itself. The
    failure surfaced only indirectly, through an unrelated test that happened to validate
    the whole canvas directory. Nothing was checking the direct question.

    Note this bites ONLY for schemas with additionalProperties:false. The older canvas
    schemas set it true and would pass this vacuously; that is the gap being closed, not a
    reason to weaken the check.
    """
    validator = _import_validator(scripts_path)
    repo_canvas = Path(scripts_path).parents[2] / ".claude" / "canvas"
    if not repo_canvas.is_dir():
        import pytest
        pytest.skip("no shipped canvas templates in this checkout")

    registry = validator.build_registry()
    checked, failures = 0, []
    for schema in sorted(_real_schema_dir().glob("*.schema.json")):
        if schema.name.startswith("_"):
            continue
        template = repo_canvas / f"{schema.stem.replace('.schema', '')}.yml"
        if not template.is_file():
            continue  # schema for a canvas this repo does not itself keep
        checked += 1
        errors = validator.validate_canvas_against_schema(template, registry)
        if errors:
            failures.append((template.name, errors))

    assert checked > 0, (
        "matched no templates at all — a green result here would mean nothing. "
        "Empty input must refuse, not pass."
    )
    assert not failures, failures


# ---------------------------------------------------------------------------
# privacy-assessment + trust-signals + value-stream (added 2026-09-01)
# The last three "parse-checked only" canvases. All three are dormant or near-empty,
# so these schemas exist to guard a FIRST population that happens unobserved.
# ---------------------------------------------------------------------------

CAVOUKIAN_SEVEN = (
    "proactive_not_reactive", "privacy_as_default", "privacy_embedded", "full_functionality",
    "end_to_end_security", "visibility_transparency", "respect_for_users",
)


def test_cavoukians_seven_principles_are_a_closed_set(tmp_path, scripts_path):
    """An eighth principle, or a renamed one, is a theory-fidelity break rather than a
    customisation — and this schema is the only place that can catch it. `privacy_by_default`
    is the plausible-looking rename that must still fail."""
    allseven = {"principles": {k: {"assessment": "pass"} for k in CAVOUKIAN_SEVEN}}
    assert _canvas_errors("privacy-assessment", allseven, tmp_path, scripts_path) == []
    assert _canvas_errors("privacy-assessment", {"principles": {"data_sovereignty": {}}}, tmp_path, scripts_path)
    assert _canvas_errors("privacy-assessment", {"principles": {"privacy_by_default": {}}}, tmp_path, scripts_path)


def test_a_negative_dpia_determination_must_show_its_reasoning(tmp_path, scripts_path):
    """SCHEMA-AUTHOR'S RULE, not project doctrine — engine/theory-gates.md requires a DPIA only
    for HIGH-RISK processing and says nothing about justifying a false. Basis is GDPR Art. 5(2)
    accountability plus the template pairing the two fields. Recorded here so it can be struck
    deliberately rather than discovered as folklore."""
    assert _canvas_errors("privacy-assessment", {"dpia_required": False}, tmp_path, scripts_path)
    assert _canvas_errors("privacy-assessment",
                          {"dpia_required": False, "dpia_rationale": "no user data leaves the repo"},
                          tmp_path, scripts_path) == []
    # A positive determination needs no rationale here: the DPIA document itself is the artefact.
    assert _canvas_errors("privacy-assessment", {"dpia_required": True}, tmp_path, scripts_path) == []


def test_privacy_enums_come_from_the_templates_own_comments(tmp_path, scripts_path):
    for good, bad, doc in (
        ("pass", "mostly", lambda v: {"principles": {"privacy_as_default": {"assessment": v}}}),
        ("both", "rot13", lambda v: {"data_inventory": [{"data_type": "x", "encryption": v}]}),
        ("explicit", "assumed", lambda v: {"consent_mechanisms": [{"data_type": "x", "consent_type": v}]}),
    ):
        assert _canvas_errors("privacy-assessment", doc(good), tmp_path, scripts_path) == [], good
        assert _canvas_errors("privacy-assessment", doc(bad), tmp_path, scripts_path), bad


def test_trust_signal_status_and_direction_enums(tmp_path, scripts_path):
    assert _canvas_errors("trust-signals", {"security_certifications": [{"name": "SOC2", "status": "achieved"}]}, tmp_path, scripts_path) == []
    assert _canvas_errors("trust-signals", {"security_certifications": [{"name": "SOC2", "status": "maybe"}]}, tmp_path, scripts_path)
    assert _canvas_errors("trust-signals", {"value_risk_validation": [{"source_leaf_id": "sol-1", "direction": "improved"}]}, tmp_path, scripts_path) == []
    assert _canvas_errors("trust-signals", {"value_risk_validation": [{"source_leaf_id": "sol-1", "direction": "up"}]}, tmp_path, scripts_path)


def test_value_stream_keeps_durations_as_written_and_rejects_impossible_counts(tmp_path, scripts_path):
    """'2 days' is not a bare number, and '' is the template's not-yet-filled marker. Both stay
    legal. A negative handoff count does not."""
    assert _canvas_errors("value-stream", {"total_lead_time": "12 days"}, tmp_path, scripts_path) == []
    assert _canvas_errors("value-stream", {"stages": [{"name": "Idea", "process_time": "", "handoffs": 0}]}, tmp_path, scripts_path) == []
    assert _canvas_errors("value-stream", {"stages": [{"name": "Idea", "handoffs": -1}]}, tmp_path, scripts_path)
    assert _canvas_errors("value-stream", {"improvement_actions": [{"stage": "Dev", "priority": "urgent"}]}, tmp_path, scripts_path)


def test_no_canvas_is_left_parse_checked_only(scripts_path):
    """THE POINT OF THE WHOLE SERIES, asserted as a ratchet rather than left as a claim in a
    changelog. Every canvas the plugin ships a template for now has a schema beside it. A new
    template added without one fails here, which is the only moment anyone would notice."""
    repo_canvas = Path(scripts_path).parents[2] / ".claude" / "canvas"
    if not repo_canvas.is_dir():
        import pytest
        pytest.skip("no shipped canvas templates in this checkout")
    schemas = {p.name[: -len(".schema.json")] for p in _real_schema_dir().glob("*.schema.json")}
    templates = {p.stem for p in repo_canvas.glob("*.yml")}
    assert templates, "matched no templates — empty input must refuse, not pass"
    assert not (templates - schemas), f"canvas templates with no schema: {sorted(templates - schemas)}"


def test_a_bare_dpia_true_is_reported_and_a_referenced_one_is_not(tmp_path, scripts_path):
    """The consumer that check_field_wiring demanded for `dpia_required`, exercised on BOTH
    sides. A consumer that can never fire would be the same defect one level up — a field
    declared wired to a check that does nothing.
    """
    validator = _import_validator(scripts_path)
    canvas = tmp_path / "privacy-assessment.yml"

    canvas.write_text("dpia_required: true\n")
    assert validator.dpia_determination_findings(tmp_path), "a bare true must be reported"

    canvas.write_text("dpia_required: true\ndpia_reference: docs/dpia-2026.md\n")
    assert validator.dpia_determination_findings(tmp_path) == []

    # false and absent belong to the schema's rationale rule, not to this check — enforcing one
    # rule in two places is the defect this repo keeps finding in itself.
    canvas.write_text("dpia_required: false\n")
    assert validator.dpia_determination_findings(tmp_path) == []
    canvas.write_text("principles: {}\n")
    assert validator.dpia_determination_findings(tmp_path) == []

    # No canvas at all is a different state, not a finding.
    assert validator.dpia_determination_findings(tmp_path / "nope") == []


# --- source_class_target: the two 2026-09-01 corrections --------------------

def _sct(tasks, tmp_path, scripts_path):
    import yaml
    validator = _import_validator(scripts_path)
    (tmp_path / "human-tasks.yml").write_text(
        yaml.safe_dump({"completed_tasks": tasks}, sort_keys=False))
    return validator.source_class_target_findings(tmp_path)


def test_an_evidence_pointer_counts_wherever_it_is_recorded(tmp_path, scripts_path):
    """FALSE-POSITIVE FIX. The first version looked only at top-level keys and `touch_log[]`.
    Three live tasks (ht-037, ht-038, ht-059) record the pointer in `partial_findings[]` and were
    reported as gaps their own data did not have. The false positives named the missing
    convention: the rule is "a pointer in the task record", not "in one of two blessed blocks".
    """
    base = {"id": "ht-x", "source_class_target": "external_human"}
    assert _sct([base], tmp_path, scripts_path), "no pointer anywhere must still warn"
    for block in (
        {"evidence_logged_to": "purpose.yml#x"},
        {"touch_log": [{"evidence_logged_to": "purpose.yml#x"}]},
        {"partial_findings": [{"evidence_logged_to": "purpose.yml#x"}]},        # the regression
        {"outcomes": {"nested": [{"deep": {"evidence_logged_to": "purpose.yml#x"}}]}},
    ):
        assert _sct([{**base, **block}], tmp_path, scripts_path) == [], block


def test_a_fully_disciplined_closure_answers_the_question_with_a_null(tmp_path, scripts_path):
    """A task closed with reason + basis + reopen_trigger has recorded that nothing came of it,
    why, and what would make that wrong. Demanding an evidence pointer as well would ask it to
    point at evidence it is explicitly recording the absence of.

    ALL THREE ARE REQUIRED — a bare `closure_reason` is the un-disciplined case the schema
    already treats as incomplete, and accepting it would let silence pass as an answer.
    """
    base = {"id": "ht-y", "source_class_target": "external_human"}
    full = {"closure_reason": "unanswered", "closure_basis": "inferred",
            "reopen_trigger": "a cohort member answers"}
    assert _sct([{**base, **full}], tmp_path, scripts_path) == []
    for missing in ("closure_reason", "closure_basis", "reopen_trigger"):
        partial = {k: v for k, v in full.items() if k != missing}
        assert _sct([{**base, **partial}], tmp_path, scripts_path), f"missing {missing} must warn"
    # An empty string is not a stated reason.
    assert _sct([{**base, **full, "closure_reason": "   "}], tmp_path, scripts_path)


def test_pending_tasks_are_still_never_flagged(tmp_path, scripts_path):
    import yaml
    validator = _import_validator(scripts_path)
    (tmp_path / "human-tasks.yml").write_text(yaml.safe_dump(
        {"pending_tasks": [{"id": "ht-z", "source_class_target": "external_human"}],
         "completed_tasks": []}, sort_keys=False))
    assert validator.source_class_target_findings(tmp_path) == []


# --- stale instruction lists (v0.162.0) ------------------------------------
# Source: dogfood report 2026-09-01. An agent read a task's `next_moves`, named the wrong
# contact, and was corrected by the user. The task's own body said otherwise in a dated entry
# written 19 days AFTER the list. No shipped guard catches this: nothing was inferred, absent,
# or unsourced. Every other guard watches what an agent ASSERTS; this watches what it READS.

def _instr(record, tmp_path, scripts_path, filename="human-tasks.yml"):
    import yaml
    validator = _import_validator(scripts_path)
    (tmp_path / filename).write_text(yaml.safe_dump({"pending_tasks": [record]}, sort_keys=False))
    return validator.stale_instruction_list_findings(tmp_path)


def test_an_instruction_list_older_than_its_record_is_reported(tmp_path, scripts_path):
    rec = {"id": "ht-1", "next_moves_2026_08_13": ["reply to X"],
           "some_entry_2026_08_26": "the case moved elsewhere"}
    out = _instr(rec, tmp_path, scripts_path)
    assert out and "2026-08-13" in out[0] and "2026-08-26" in out[0]


def test_an_undated_instruction_list_is_reported_and_this_is_the_common_shape(tmp_path, scripts_path):
    """Measured on the reporting project: two lists carried a date, FIVE carried none. An undated
    instruction list cannot be compared to anything, which is exactly how it goes stale unseen —
    the same reasoning as "an empty list is a measurement; an absent field is not"."""
    rec = {"id": "ht-2", "next_moves": ["do a thing"], "entry_2026_08_26": "the record moved"}
    out = _instr(rec, tmp_path, scripts_path)
    assert out and "carries no date" in out[0]


def test_a_dated_list_newer_than_the_record_is_silent(tmp_path, scripts_path):
    rec = {"id": "ht-3", "next_moves_2026_08_30": ["x"], "entry_2026_08_26": "older"}
    assert _instr(rec, tmp_path, scripts_path) == []


def test_an_explicit_updated_field_dates_the_list(tmp_path, scripts_path):
    rec = {"id": "ht-4", "next_moves": ["x"], "next_moves_updated": "2026-08-30",
           "entry_2026_08_26": "older"}
    assert _instr(rec, tmp_path, scripts_path) == []


def test_a_list_whose_name_declares_it_retired_is_not_flagged(tmp_path, scripts_path):
    """FALSE POSITIVE FOUND BY MEASURING. The reporting project keeps its replaced list as
    `next_moves_SUPERSEDED_2026_08_13_LIST_KEPT_FOR_THE_RECORD`. Flagging a field whose NAME
    declares it dead would teach authors that recording what an instruction replaced is punished
    — the opposite of the behaviour wanted."""
    rec = {"id": "ht-5", "next_moves_SUPERSEDED_2026_08_13_LIST_KEPT_FOR_THE_RECORD": ["old"],
           "entry_2026_08_26": "newer"}
    assert _instr(rec, tmp_path, scripts_path) == []


def test_a_record_closed_with_discipline_is_not_flagged(tmp_path, scripts_path):
    """A reader acts on the closure, not on a leftover instruction list. Reuses the v0.160.0 rule
    rather than minting a second one. This removed the dogfood project's ONLY finding, which was
    its sole false positive; the failure this check exists for happened on a LIVE task."""
    rec = {"id": "ht-6", "next_moves": ["x"], "entry_2026_08_26": "newer",
           "closure_reason": "unanswered", "closure_basis": "observed",
           "reopen_trigger": "they reply"}
    assert _instr(rec, tmp_path, scripts_path) == []


def test_a_record_with_no_dated_entries_is_silent(tmp_path, scripts_path):
    """Nothing to compare against. Silence is correct — the alternative is alarming on evidence
    that cannot exist."""
    assert _instr({"id": "ht-7", "next_moves": ["x"]}, tmp_path, scripts_path) == []


def test_touch_log_and_partial_findings_dates_count_as_record_movement(tmp_path, scripts_path):
    for block in ("touch_log", "partial_findings"):
        rec = {"id": "ht-8", "next_moves_2026_08_01": ["x"], block: [{"date": "2026-08-26"}]}
        assert _instr(rec, tmp_path, scripts_path), block


def test_the_dogfood_canvas_produces_no_findings(scripts_path):
    """Zero false positives on a 25-file canvas, measured 2026-09-01 before shipping."""
    validator = _import_validator(scripts_path)
    live = Path("/Users/bartnes/Repos/mycelium-roadmap/.claude/canvas")
    if not live.is_dir():
        import pytest
        pytest.skip("dogfood canvas not present in this checkout")
    assert validator.stale_instruction_list_findings(live) == []


# --- provenance dating coverage (v0.163.0) ---------------------------------

def _prov(files, tmp_path, scripts_path):
    import yaml
    validator = _import_validator(scripts_path)
    for name, doc in files.items():
        (tmp_path / name).write_text(yaml.safe_dump(doc, sort_keys=False))
    return validator.provenance_dating_findings(tmp_path)


def test_full_dating_coverage_is_silent(tmp_path, scripts_path):
    doc = {"components": [{"id": "c1", "provenance": {"captured_at": "2026-08-01"}},
                          {"id": "c2", "provenance": {"validated_at": "2026-08-02"}}]}
    assert _prov({"landscape.yml": doc}, tmp_path, scripts_path) == []


def test_it_reports_a_ratio_and_not_one_line_per_entry(tmp_path, scripts_path):
    """MEASURED 2026-09-01: 98 of 346 blocks on a real canvas carry no date, 93 in one file. A
    per-entry warning would fire ninety-odd times and teach its reader to skip the class — the
    failure canvas-health already recorded when a rule fired on 80% of a corpus."""
    doc = {"entries": [{"id": f"e{i}", "provenance": {"evidence_type": "anecdotal"}}
                       for i in range(30)]}
    out = _prov({"purpose.yml": doc}, tmp_path, scripts_path)
    assert len(out) == 1, "must be a single coverage line regardless of how many are undated"
    assert "0 of 30" in out[0]
    assert "purpose.yml (30)" in out[0], "must name where the gap concentrates"


def test_a_nested_provenance_block_is_counted(tmp_path, scripts_path):
    """The dogfood canvas nests provenance well below the top level; counting only top-level
    entries would report a denominator far smaller than the real one."""
    doc = {"a": {"b": [{"c": {"provenance": {"evidence_type": "anecdotal"}}}]}}
    out = _prov({"purpose.yml": doc}, tmp_path, scripts_path)
    assert out and "0 of 1" in out[0]


def test_a_date_on_the_node_dates_the_provenance_block_beneath_it(tmp_path, scripts_path):
    """MEASURED ON THE DOGFOOD CANVAS 2026-09-03: 98 blocks reported undated, 95 of which carried
    a valid date one level up. `purpose.yml :: evidence.sources[]` writes `date:` on the source
    node and keeps a snapshot pointer in `provenance:` — the decay date was in plain sight and
    the check called it UNCHECKABLE. Worse than the noise: the ratio named `purpose.yml (93)` as
    most-affected, which is the one file with nothing wrong, while the three genuinely undated
    entries sat in `opportunities.yml` unnamed.
    """
    doc = {"evidence": {"sources": [
        {"type": "metrics", "date": "2026-04-16",
         "provenance": {"snapshot": "x.json", "adapter_version": 1}},
        {"type": "interview", "date": "2026-05-01",
         "provenance": {"evidence_type": "anecdotal", "evidence_sources": ["a"]}},
    ]}}
    assert _prov({"purpose.yml": doc}, tmp_path, scripts_path) == []


def test_a_block_undated_at_both_levels_is_still_reported(tmp_path, scripts_path):
    """The widening must not swallow the real ones. opp-072/073/017 carry an evidence-shaped
    provenance with no date on the block AND none on the node; those are the finding."""
    doc = {"opportunities": [
        {"id": "opp-072", "provenance": {"evidence_type": "anecdotal", "confidence": 0.4}},
        {"id": "opp-dated", "date": "2026-08-01",
         "provenance": {"evidence_type": "anecdotal", "confidence": 0.4}},
    ]}
    out = _prov({"opportunities.yml": doc}, tmp_path, scripts_path)
    assert out and "1 of 2" in out[0]
    assert "opportunities.yml (1)" in out[0]


def test_no_provenance_anywhere_is_silent_not_a_zero_finding(tmp_path, scripts_path):
    """Empty input must refuse to report, not report a perfect or a failing score."""
    assert _prov({"x.yml": {"stages": [{"name": "Idea"}]}}, tmp_path, scripts_path) == []


def test_provenance_accepts_the_field_the_decay_protocol_tells_you_to_write(tmp_path, scripts_path):
    """`_common.schema.json#/$defs/provenance` sets additionalProperties:false and, until
    2026-09-01, did not declare `validated_at` — while `engine/evidence-decay.md` instructs
    "update `validated_at` to the current date" after a refresh and canvas-health step 7 scans
    for it. **The framework told you to write a field its own validator rejected.** A consumer
    following the documented refresh protocol produced an invalid canvas, which is a plausible
    reason no entry in the dogfood project was ever refreshed: the decay loop could not close.

    This pins both halves — the field is accepted, and `captured_at` still is too, because a
    refresh must never overwrite when the evidence was first gathered.
    """
    import yaml
    validator = _import_validator(scripts_path)
    canvas = tmp_path / "landscape.yml"
    canvas.write_text(yaml.safe_dump({"components": [{
        "id": "comp-001", "name": "x",
        "provenance": {"evidence_type": "anecdotal",
                       "evidence_sources": ["landscape sweep 2026-09-01"],
                       "captured_at": "2026-05-09",
                       "validated_at": "2026-09-01",
                       "notes": "re-validated by survival; captured_at deliberately preserved"},
    }]}, sort_keys=False))
    assert validator.validate_canvas_against_schema(canvas, validator.build_registry()) == []


def test_a_non_date_validated_at_is_still_rejected(tmp_path, scripts_path):
    """Declaring the field must not make it a free-text hole — it is compared against a horizon."""
    import yaml
    validator = _import_validator(scripts_path)
    canvas = tmp_path / "landscape.yml"
    canvas.write_text(yaml.safe_dump({"components": [{
        "id": "comp-001", "name": "x",
        "provenance": {"evidence_type": "anecdotal", "evidence_sources": ["x"],
                       "validated_at": "recently"},
    }]}, sort_keys=False))
    assert validator.validate_canvas_against_schema(canvas, validator.build_registry())


# --- v0.203.0: the ladder enum reaches solution leaves and purpose sources ----------------


def test_off_ladder_evidence_type_on_a_solution_leaf_is_rejected(tmp_path, scripts_path, monkeypatch):
    """`evidence_type: research` passed on five leaves (dogfood 2026-09-10) because
    `solutions` was an untyped array."""
    validator = _import_validator(scripts_path)
    _point_at_real_schemas(validator, monkeypatch)
    canvas = tmp_path / "opportunities.yml"
    canvas.write_text(textwrap.dedent("""\
        opportunities:
          - id: opp-001
            name: x
            solutions:
              - id: sol-001a
                name: y
                provenance:
                  evidence_type: research
                  blind_review: extra keys stay allowed
    """))
    errors = validator.validate_canvas_against_schema(canvas, validator.build_registry())
    assert any("solutions.0.provenance.evidence_type" in e for e in errors), errors
    assert not any("Additional properties" in e for e in errors), errors


def test_off_ladder_evidence_type_on_a_purpose_source_is_rejected(tmp_path, scripts_path, monkeypatch):
    validator = _import_validator(scripts_path)
    _point_at_real_schemas(validator, monkeypatch)
    canvas = tmp_path / "purpose.yml"
    canvas.write_text(textwrap.dedent("""\
        evidence:
          sources:
            - type: market_signal
              date: "2026-09-10"
              summary: a metrics pull
              evidence_type: tracking
    """))
    errors = validator.validate_canvas_against_schema(canvas, validator.build_registry())
    assert any("sources.0.evidence_type" in e for e in errors), errors


# --- v0.207.0: sub_opportunities and affects_entries have readers ------------------------


def test_a_sub_opportunity_id_that_does_not_resolve_is_reported(tmp_path, scripts_path):
    validator = _import_validator(scripts_path)
    (tmp_path / "opportunities.yml").write_text(textwrap.dedent("""\
        opportunities:
          - id: opp-001
            name: parent
            sub_opportunities: ["opp-002", "opp-999", {id: opp-001-b1, name: inline sub-case}]
          - id: opp-002
            name: child
    """))
    out = validator.sub_opportunity_findings(tmp_path)
    assert len(out) == 1 and "opp-999" in out[0]


def _scenario_canvas(tmp_path, scenarios: str):
    (tmp_path / "opportunities.yml").write_text(textwrap.dedent("""\
        opportunities:
          - id: opp-001
            status: open
            solutions: [{id: sol-001a}]
          - id: opp-002
            status: open
            solutions: [{id: sol-002a}]
          - id: opp-003
            status: discarded
            solutions: [{id: sol-003a}]
          - id: opp-004
            status: open
    """))
    (tmp_path / "scenarios.yml").write_text(textwrap.dedent(scenarios))


def test_a_scenario_naming_a_missing_opportunity_is_reported(tmp_path, scripts_path):
    # v0.314.0: the scenario side carries the link; an id nothing can resolve links to nothing.
    validator = _import_validator(scripts_path)
    _scenario_canvas(tmp_path, """\
        scenarios:
          - id: scn-001
            addresses_opportunities: [opp-001, opp-999]
          - id: scn-002
            addresses_opportunities: [opp-002]
    """)
    out = validator.scenario_link_findings(tmp_path)
    assert len(out) == 1 and "opp-999" in out[0] and "scn-001" in out[0]


def test_an_open_opportunity_with_solutions_and_no_scenario_is_counted_once(tmp_path, scripts_path):
    # opp-002 is open with a solution and no scenario; opp-003 is discarded and opp-004 has no
    # solutions, so neither is counted.
    validator = _import_validator(scripts_path)
    _scenario_canvas(tmp_path, """\
        scenarios:
          - id: scn-001
            addresses_opportunities: [opp-001]
    """)
    out = validator.scenario_link_findings(tmp_path)
    assert len(out) == 1 and out[0].startswith("1 open opportunity has solutions")
    assert "opp-002" in out[0] and "opp-003" not in out[0] and "opp-004" not in out[0]


def test_an_unreadable_scenarios_file_is_reported_not_passed(tmp_path, scripts_path):
    # Fail-open guard (anti-pattern #9): a file that exists and cannot be parsed must speak.
    validator = _import_validator(scripts_path)
    _scenario_canvas(tmp_path, "scenarios: [unclosed\n")
    out = validator.scenario_link_findings(tmp_path)
    assert len(out) == 1 and "scenarios.yml could not be read" in out[0]


def test_a_project_without_scenarios_is_not_asked_for_coverage(tmp_path, scripts_path):
    validator = _import_validator(scripts_path)
    _scenario_canvas(tmp_path, "scenarios: []\n")
    assert validator.scenario_link_findings(tmp_path) == []


def test_affects_entries_resolve_and_a_bare_non_action_needs_a_note(tmp_path, scripts_path):
    validator = _import_validator(scripts_path)
    (tmp_path / "landscape.yml").write_text(textwrap.dedent("""\
        components:
          - id: comp-001
            name: a
            provenance: {evidence_type: speculation}
            affects_entries:
              - {id: comp-002, relation: sharpens, landed: true}
              - {id: comp-002, relation: contradicts, landed: false}
              - {id: comp-404, relation: supersedes}
          - id: comp-002
            name: b
            provenance: {evidence_type: speculation}
    """))
    out = validator.affects_entries_findings(tmp_path)
    assert len(out) == 2
    assert any("comp-404" in w for w in out)
    assert any("landed: false and no note" in w for w in out)


# --- v0.209.0: a new node names what would move it; a new source says if it was scanned ---


def test_a_node_minted_after_the_rule_without_a_mover_is_reported(tmp_path, scripts_path):
    validator = _import_validator(scripts_path)
    (tmp_path / "opportunities.yml").write_text(textwrap.dedent("""\
        opportunities:
          - id: opp-001
            name: old node
            provenance: {captured_at: "2026-08-01"}
          - id: opp-002
            name: new node, no mover
            provenance: {captured_at: "2026-09-20"}
          - id: opp-003
            name: new node with mover
            provenance: {captured_at: "2026-09-20"}
            what_would_move_it: "ht-120 close, or a second verbatim voice"
    """))
    out = validator.opportunity_mover_findings(tmp_path)
    assert len(out) == 1 and "opp-002" in out[0]


def test_a_dated_long_source_without_scan_status_is_reported(tmp_path, scripts_path):
    validator = _import_validator(scripts_path)
    long = "x" * 3000
    (tmp_path / "landscape.yml").write_text(textwrap.dedent(f"""\
        components:
          - id: comp-001
            name: old
            provenance: {{captured_at: "2026-08-01"}}
            transcript: "{long}"
          - id: comp-002
            name: new unscanned
            provenance: {{captured_at: "2026-09-20"}}
            transcript: "{long}"
          - id: comp-003
            name: new scanned
            provenance: {{captured_at: "2026-09-20"}}
            transcript: "{long}"
            scan_status: "scanned 2026-09-21"
    """))
    out = validator.unscanned_source_findings(tmp_path)
    assert len(out) == 1 and "comp-002" in out[0]


# --- v0.210.0: a blocker that quotes a confidence the diamond no longer has ---------------


def test_a_blocker_quoting_an_old_confidence_is_reported(tmp_path, scripts_path):
    validator = _import_validator(scripts_path)
    canvas = tmp_path / ".claude" / "canvas"
    canvas.mkdir(parents=True)
    (tmp_path / ".claude" / "diamonds").mkdir()
    (tmp_path / ".claude" / "diamonds" / "active.yml").write_text(textwrap.dedent("""\
        active_diamonds:
          - id: l1-strategy
            confidence: 0.60
            progression_ruling: needs-evidence
            progression_ruled_at: "2026-09-01"
            confidence_derivation: {changed_at: "2026-09-04"}
            progression_blockers:
              - reason: "Confidence 0.48 against an effective threshold of 0.578"
          - id: l4-ok
            confidence: 0.85
            progression_ruling: progressed
            progression_blockers:
              - reason: "Confidence 0.85 is above threshold; blocked on a founder read instead"
    """))
    out = validator.stale_blocker_findings(canvas)
    assert len(out) == 2
    assert any("quoting confidence 0.48" in w and "0.6" in w for w in out)
    assert any("ruled needs-evidence on 2026-09-01" in w for w in out)


# --- v0.215.0: a `file.yml#key` anchor must name something in that file ----------------


def test_a_dangling_anchor_is_reported_and_a_typed_entry_resolves(tmp_path, scripts_path):
    validator = _import_validator(scripts_path)
    canvas = tmp_path / ".claude" / "canvas"
    canvas.mkdir(parents=True)
    (canvas / "purpose.yml").write_text(textwrap.dedent("""\
        evidence:
          - type: community_feedback
            note: "x"
        deep:
          nested_key: {inner: 1}
    """))
    (canvas / "human-tasks.yml").write_text(textwrap.dedent("""\
        tasks:
          - id: ht-001
            note: "see purpose.yml#community_feedback and purpose.yml#nested_key.inner"
          - id: ht-002
            note: "see purpose.yml#finding_9 and purpose.yml#L770 and other.yml#x"
          - id: ht-003
            note: "see human-tasks.yml#ht-001.note and human-tasks.yml#ht-001.gone"
    """))
    out = validator.cross_reference_findings(canvas)
    assert len(out) == 2
    assert any("`purpose.yml#finding_9`" in w for w in out)
    assert any("`human-tasks.yml#ht-001.gone`" in w and "on that path" in w for w in out)


def test_entries_a_restructure_moved_keep_their_old_address(tmp_path, scripts_path):
    """v0.287.0: 9 of 13 dangling pointers on the dogfood canvas named entries moved into a list,
    addressed there by `moved_from`, `former_key`, `leaf_id`, or `kind` plus `date` (the shape the
    key-shape guard tells agents to use); 2 were schema notation or a plugin engine file."""
    validator = _import_validator(scripts_path)
    canvas = tmp_path / ".claude" / "canvas"
    canvas.mkdir(parents=True)
    (canvas / "purpose.yml").write_text(textwrap.dedent("""\
        diamonds:
          - id: l1-strategy
            definition_of_done:
              kill_criterion: {live: 1}
              log:
                - moved_from: definition_of_done.kill_criterion.sweeps_completed
                  note: x
        notes:
          - date: '2026-09-09'
            kind: presentation_craft
            note: x
        tasks:
          - id: ht-083
            notes:
              - former_key: CLARIFIER_ANSWERED
                note: x
        archived:
          - leaf_id: sol-047c-half
    """))
    (canvas / "human-tasks.yml").write_text(textwrap.dedent("""\
        tasks:
          - id: ht-900
            note: >-
              purpose.yml#l1-strategy.definition_of_done.kill_criterion.sweeps_completed
              purpose.yml#l1-strategy.kill_criterion.sweeps_completed
              purpose.yml#presentation_craft_2026_09_09 purpose.yml#ht-083.CLARIFIER_ANSWERED
              purpose.yml#sol-047c-half purpose.yml#releases[].id
              purpose.yml#l1-strategy.definition_of_done.kill_criterion.never_existed
    """))
    out = validator.cross_reference_findings(canvas)
    assert len(out) == 1, out
    assert "kill_criterion.never_existed" in out[0], "control: a pointer to nothing still dangles"


def test_cross_reference_resolves_a_cycle_by_its_cycle_id(tmp_path, scripts_path):
    """cycle-history.yml rows are named by `cycle_id` (the schema's required identifier); until
    v0.328.5 a pointer to one was reported dangling while the row was there."""
    validator = _import_validator(scripts_path)
    canvas = tmp_path / ".claude" / "canvas"
    canvas.mkdir(parents=True)
    (canvas / "cycle-history.yml").write_text(textwrap.dedent("""\
        cycles:
        - cycle_id: cycle-081
          leaf_id: some-leaf
    """))
    (canvas / "human-tasks.yml").write_text(textwrap.dedent("""\
        tasks:
          - id: ht-900
            note: cycle-history.yml#cycle-081 cycle-history.yml#cycle-999
    """))
    out = validator.cross_reference_findings(canvas)
    assert len(out) == 1, out
    assert "cycle-999" in out[0], "control: a cycle that does not exist still dangles"


def test_cross_reference_resolves_a_folded_key_spelled_as_the_old_key(tmp_path, scripts_path):
    """v0.333.0, dogfood 2026-11-06: a key in capitals or with its date mid-name folds to a note
    whose kind is its stem, and the pointer written to the old key still resolves. A note of the
    same kind on another day does not answer for it."""
    validator = _import_validator(scripts_path)
    canvas = tmp_path / ".claude" / "canvas"
    canvas.mkdir(parents=True)
    (canvas / "go-to-market.yml").write_text(textwrap.dedent("""\
        channel_intelligence:
          notes:
          - date: '2026-09-13'
            kind: disclosure_posture_ruled
            note: naming is permitted
          - date: '2026-09-14'
            kind: positioning_ruled_the_guidance_path
            note: the guidance path
    """))
    (canvas / "human-tasks.yml").write_text(textwrap.dedent("""\
        tasks:
          - id: ht-900
            note: >-
              go-to-market.yml#disclosure_posture_RULED_2026_09_13
              go-to-market.yml#positioning_RULED_2026_09_14_the_guidance_path
              go-to-market.yml#disclosure_posture_RULED_2026_09_15
    """))
    out = validator.cross_reference_findings(canvas)
    assert len(out) == 1, out
    assert "2026_09_15" in out[0], "control: the same kind on a different date still dangles"


def test_opportunity_shape_summary_is_a_coverage_line(tmp_path, scripts_path):
    validator = _import_validator(scripts_path)
    canvas = tmp_path / ".claude" / "canvas"
    canvas.mkdir(parents=True)
    assert validator.opportunity_shape_summary(canvas) == ""
    (canvas / "opportunities.yml").write_text(textwrap.dedent("""\
        opportunities:
          - id: opp-1
            name: Refactor the validator
            rolls_up_to: framework
    """))
    line = validator.opportunity_shape_summary(canvas)
    assert line.startswith("framework: n=1 mean=0.00 <=1: 1")


# --- v0.216.0: calibration that became possible and did not happen; terminal leaf, no cycle


def _ccr(scripts_path):
    import importlib.util
    spec = importlib.util.spec_from_file_location("_ccr_t", scripts_path / "check_cycle_recording.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def _cycle_canvas(tmp_path, cycles, thresholds=None, solutions=None):
    canvas = tmp_path / ".claude" / "canvas"
    canvas.mkdir(parents=True, exist_ok=True)
    import yaml as _y
    (canvas / "cycle-history.yml").write_text(_y.safe_dump({"cycles": cycles}, sort_keys=False))
    if thresholds is not None:
        (canvas / "thresholds.yml").write_text(_y.safe_dump({"thresholds": thresholds}))
    if solutions is not None:
        (canvas / "opportunities.yml").write_text(_y.safe_dump(
            {"opportunities": [{"id": "opp-1", "solutions": solutions}]}, sort_keys=False))
    return canvas


def test_calibration_due_fires_when_the_input_count_reaches_the_minimum(tmp_path, scripts_path):
    """Both ratchets, on the one threshold still calibrated from cycle data.

    Until 0.320.0 the "due" half of this test used `bakeoff_delta` (fed by `ice_accuracy`) and
    the "uncalibrated because" half used `confidence_calibration`, on one canvas. `bakeoff_delta`
    is retired, so both halves now read `confidence_calibration` (fed by `risk_accuracy`), on
    two canvases that differ only in which calibration field their cycles carry."""
    m = _ccr(scripts_path)

    def cycles_carrying(field):
        rows = [{"cycle_class": "product-leaf", "calibration": {field: 0.8}} for _ in range(3)]
        rows.append({"cycle_class": "product-leaf", "reconstructed_post_hoc": True,
                     "calibration": {field: 0.9}})
        rows += [{"cycle_class": "meta-dogfood", "calibration": {field: None,
                                                                  "effort_accuracy": "x"}}] * 5
        return rows

    thresholds = {
        "confidence_calibration": {"based_on_n": 0, "minimum_n": 3},
        "cycle_recording_arc": {"based_on_n": 2, "minimum_n": 5},
        "evidence_staleness": {"user_needs": {}},
    }
    # Three eligible cycles carry the input (the reconstructed row and the meta rows do not count).
    canvas = _cycle_canvas(tmp_path / "due", cycles_carrying("risk_accuracy"), thresholds=thresholds)
    counts = m.calibration_input_counts(canvas / "cycle-history.yml")
    assert counts == {"confidence_calibration": 3}, "one threshold is calibrated from cycles"
    out = m.calibration_due_findings(canvas)
    assert len(out) == 1
    assert "confidence_calibration: calibration is due" in out[0]
    assert "3 product-leaf cycles" in out[0]
    # The same nine cycles carrying a field nothing calibrates from: not due, and not "too few".
    # Since dogfood 2026-10-10 the WARN needs a note that blames the count (see the tests that follow).
    canvas = _cycle_canvas(tmp_path / "unfed", cycles_carrying("ice_accuracy"), thresholds=thresholds)
    _calibration_note(canvas, thresholds, "Uncalibrated: cycle-history below minimum_n.")
    out = m.calibration_due_findings(canvas)
    assert len(out) == 1
    assert "confidence_calibration: uncalibrated because 0 of 9" in out[0]
    assert "blames the count and is stale" in out[0]
    assert m.calibration_coverage(canvas) is None, "the WARN case is not repeated as coverage"


def _calibration_note(canvas, thresholds, note):
    import yaml as _y
    doc = {"thresholds": thresholds}
    if note is not None:
        doc["_meta"] = {"calibration_status": note}
    (canvas / "thresholds.yml").write_text(_y.safe_dump(doc))


def _unfed_canvas(tmp_path, note):
    """49 cycles, four reconstructed product-leaf rows: confidence_calibration has 0 eligible
    inputs against minimum_n 10, the dogfood state on 2026-10-10."""
    rows = [{"cycle_class": "meta-dogfood"}] * 45
    rows += [{"cycle_class": "product-leaf", "reconstructed_post_hoc": True,
              "calibration": {"risk_accuracy": None}}] * 4
    thresholds = {"confidence_calibration": {"based_on_n": 0, "minimum_n": 10}}
    canvas = _cycle_canvas(tmp_path, rows, thresholds=thresholds)
    _calibration_note(canvas, thresholds, note)
    return canvas


def test_a_corrected_calibration_note_ends_the_warn_and_leaves_one_coverage_line(
        tmp_path, scripts_path, capsys):
    """Dogfood 2026-10-10: the note was corrected on 2026-09-15 to the reason the check gives,
    and the "a calibration_status note blaming the count is stale" WARN still printed on every
    push. A note that names the cycle class is the corrected note: no WARN, one COVERAGE line."""
    m = _ccr(scripts_path)
    canvas = _unfed_canvas(tmp_path, (
        "The cycle count passed every minimum_n long ago. confidence_calibration is uncalibrated "
        "because 0 of 49 cycles are product-leaf cycles carrying a non-null risk_accuracy."))
    assert m.calibration_due_findings(canvas) == []
    line = m.calibration_coverage(canvas)
    assert line.startswith("1 threshold(s) uncalibrated, and the cycle count is not why: "
                           "confidence_calibration: 0 of 49 cycles are product-leaf cycles "
                           "carrying `calibration.risk_accuracy` (minimum_n 10)")
    assert "no edit to thresholds.yml does" in line
    # The validator's advisory pass carries it on the COVERAGE tier, not as a WARN.
    _import_validator(scripts_path).print_advisory_warnings(canvas)
    out = capsys.readouterr().out
    assert "COVERAGE (calibration): 1 threshold(s) uncalibrated" in out
    assert "uncalibrated because" not in out


def test_calibration_coverage_says_so_when_the_recording_check_cannot_run(
        tmp_path, scripts_path, monkeypatch):
    """When check_cycle_recording.py raises, the validator's line must say it did not look,
    not go silent (silence reads as "nothing to report"; fail-open review 2026-11-12)."""
    vc = _import_validator(scripts_path)
    canvas = _unfed_canvas(tmp_path, None)
    real = importlib.util.spec_from_file_location

    def broken(name, location, *a, **k):
        if name == "_ccr":
            raise RuntimeError("simulated load failure")
        return real(name, location, *a, **k)

    monkeypatch.setattr(importlib.util, "spec_from_file_location", broken)
    line = vc.calibration_coverage(canvas)
    assert line.startswith("not computed: check_cycle_recording.py could not run")
    assert "simulated load failure" in line
    # 0.339.9: the findings from the same script say so too. Until then they were an empty
    # list, which read as "the cycle record has nothing to report".
    (canvas / "cycle-history.yml").touch()
    assert vc.cycle_record_findings(canvas) == [
        ("not checked: check_cycle_recording.py could not run "
         "(RuntimeError: simulated load failure)")]


def test_purpose_stance_findings_say_so_when_the_check_cannot_run(
        tmp_path, scripts_path, monkeypatch):
    """RED BEFORE 0.339.9 (an empty list): a failure inside check_purpose_stance.py printed
    nothing and read as "no solution contradicts the purpose"."""
    vc = _import_validator(scripts_path)
    real = importlib.util.spec_from_file_location

    def broken(name, location, *a, **k):
        if name == "_cps":
            raise RuntimeError("simulated load failure")
        return real(name, location, *a, **k)

    monkeypatch.setattr(importlib.util, "spec_from_file_location", broken)
    assert vc.purpose_stance_findings(tmp_path) == [
        ("not checked: check_purpose_stance.py could not run "
         "(RuntimeError: simulated load failure)")]


def test_control_the_two_findings_are_lists_of_text_when_their_checks_run(tmp_path, scripts_path):
    """GREEN BEFORE 0.339.9 TOO: on an empty canvas folder both checks run and find nothing."""
    vc = _import_validator(scripts_path)
    assert vc.purpose_stance_findings(tmp_path) == []
    assert vc.cycle_record_findings(tmp_path) == []


def test_a_note_naming_only_the_field_or_no_note_is_not_called_stale(tmp_path, scripts_path):
    m = _ccr(scripts_path)
    for i, note in enumerate((None, "", "Below minimum_n: no cycle carries risk_accuracy yet.")):
        canvas = _unfed_canvas(tmp_path / str(i), note)
        assert m.calibration_due_findings(canvas) == [], note
        assert m.calibration_coverage(canvas).startswith("1 threshold(s) uncalibrated"), note


def test_a_calibration_note_blaming_the_count_still_gets_the_warn(tmp_path, scripts_path):
    m = _ccr(scripts_path)
    for i, note in enumerate(("Cycle-history below minimum_n (17 of 10 needed).",
                              "Too few cycles recorded to calibrate.")):
        canvas = _unfed_canvas(tmp_path / str(i), note)
        out = m.calibration_due_findings(canvas)
        assert len(out) == 1 and "uncalibrated because 0 of 49" in out[0], note
        assert m.calibration_coverage(canvas) is None


def test_calibration_coverage_is_silent_without_a_ledger_or_a_table(tmp_path, scripts_path):
    m = _ccr(scripts_path)
    assert m.calibration_coverage(tmp_path) is None
    canvas = _cycle_canvas(tmp_path / "x", [{"cycle_class": "meta-dogfood"}])
    assert m.calibration_coverage(canvas) is None


def test_a_retired_bakeoff_delta_is_named_in_one_line_and_never_due_for_calibration(
        tmp_path, scripts_path):
    """0.320.0. `bakeoff_delta` was the ICE gap that decided when leaves were compared and which
    one won, calibrated from `ice_accuracy`. Retired: three eligible cycles against minimum_n 3
    used to read "calibration is due", which asked a project to tune a gap no source has. Now
    the key gets ONE line saying it is retired and can be removed, and is counted for nothing,
    whether the eligible count is at the minimum or under it."""
    m = _ccr(scripts_path)
    cycles = [{"cycle_class": "product-leaf", "calibration": {"ice_accuracy": 0.8}}
              for _ in range(3)]
    for minimum in (3, 10):  # 3: was "calibration is due". 10 against 12 rows: was "uncalibrated".
        rows = cycles + [{"cycle_class": "meta-dogfood"}] * 9
        canvas = _cycle_canvas(tmp_path / f"min{minimum}", rows, thresholds={
            "bakeoff_delta": {"default": 0.20, "based_on_n": 0, "minimum_n": minimum,
                              "bounds": {"min": 0.10, "max": 0.40}}})
        assert "bakeoff_delta" not in m.calibration_input_counts(canvas / "cycle-history.yml")
        out = m.calibration_due_findings(canvas)
        assert len(out) == 1, out
        assert out[0].startswith("thresholds.yml#bakeoff_delta: retired in 0.320.0")
        assert "can be removed" in out[0]
        assert "assumption-test verdicts" in out[0], "the line says what decides instead"
        assert "calibration is due" not in out[0] and "uncalibrated because" not in out[0]


def test_a_retired_threshold_is_named_in_one_line_and_never_due_for_calibration(
        tmp_path, scripts_path):
    """0.319.0. `ice_advance` put a number on the ICE total and was calibrated from
    `ice_accuracy`. Retired: three eligible cycles against minimum_n 3 used to read "calibration
    is due", which asked a project to tune a cutoff no source has. Now the key gets ONE line
    saying it is retired and can be removed, and is counted for nothing."""
    m = _ccr(scripts_path)
    cycles = [{"cycle_class": "product-leaf", "calibration": {"ice_accuracy": 0.8}}
              for _ in range(3)]
    canvas = _cycle_canvas(tmp_path, cycles, thresholds={
        "ice_advance": {"default": 100, "based_on_n": 0, "minimum_n": 3,
                        "bounds": {"min": 50, "max": 300}}})
    assert "ice_advance" not in m.calibration_input_counts(canvas / "cycle-history.yml")
    out = m.calibration_due_findings(canvas)
    assert len(out) == 1
    assert out[0].startswith("thresholds.yml#ice_advance: retired in 0.319.0")
    assert "can be removed" in out[0]
    assert "calibration is due" not in out[0]


def test_a_retired_threshold_is_named_even_without_a_cycle_ledger(tmp_path, scripts_path):
    """The notice is about thresholds.yml alone, so it must not wait for a cycle-history.yml.

    0.320.0: a file carrying both retired keys gets one line for each, and none for a live key."""
    m = _ccr(scripts_path)
    canvas = tmp_path / ".claude" / "canvas"
    canvas.mkdir(parents=True)
    (canvas / "thresholds.yml").write_text(
        "thresholds:\n  ice_advance:\n    default: 100\n  bakeoff_delta:\n    default: 0.2\n"
        "  confidence_calibration:\n    default: 1.0\n")
    out = m.calibration_due_findings(canvas)
    assert len(out) == 2, out
    assert sum("ice_advance: retired in 0.319.0" in w for w in out) == 1
    assert sum("bakeoff_delta: retired in 0.320.0" in w for w in out) == 1


def test_a_project_without_the_retired_key_hears_nothing_about_it(tmp_path, scripts_path):
    m = _ccr(scripts_path)
    canvas = _cycle_canvas(tmp_path, [{"cycle_class": "meta-dogfood"}],
                           thresholds={"confidence_calibration": {"based_on_n": 0,
                                                                  "minimum_n": 10}})
    assert m.calibration_due_findings(canvas) == []


def test_calibration_due_is_silent_without_thresholds_or_below_every_minimum(tmp_path, scripts_path):
    m = _ccr(scripts_path)
    canvas = _cycle_canvas(tmp_path, [{"cycle_class": "meta-dogfood"}])
    assert m.calibration_due_findings(canvas) == []
    canvas = _cycle_canvas(tmp_path, [{"cycle_class": "meta-dogfood"}],
                           thresholds={"confidence_calibration": {"based_on_n": 0,
                                                                  "minimum_n": 10}})
    assert m.calibration_due_findings(canvas) == []


def test_the_release_arc_is_never_reported_as_due_for_calibration(tmp_path, scripts_path):
    """0.310.0. No calibration rule exists for cycle_recording_arc, so asking for one is noise.

    Dogfood DL-1375: 12 cycles with effort_accuracy against minimum_n 5 read "calibration is
    due", and engine/adaptive-thresholds.md had nothing to apply.
    """
    m = _ccr(scripts_path)
    cycles = [{"cycle_class": "meta-dogfood", "calibration": {"effort_accuracy": "x"}}] * 12
    canvas = _cycle_canvas(tmp_path, cycles, thresholds={
        "cycle_recording_arc": {"based_on_n": 0, "minimum_n": 5, "default": 5}})
    assert m.calibration_due_findings(canvas) == []


def test_calibration_due_names_a_thresholds_file_that_lost_its_table(tmp_path, scripts_path):
    """0.310.0. The file exists and the table does not: that is broken, not quiet.

    Dogfood 2026-09-15: a range edit deleted `thresholds:` and nested every entry under
    `_meta`; this returned [] for 17 days, the same answer as a project with nothing due.
    """
    m = _ccr(scripts_path)
    canvas = _cycle_canvas(tmp_path, [{"cycle_class": "meta-dogfood"}])
    (canvas / "thresholds.yml").write_text(
        "_meta:\n  version: 1\n  confidence_calibration:\n    based_on_n: 0\n    minimum_n: 1\n")
    out = m.calibration_due_findings(canvas)
    assert len(out) == 1 and "no `thresholds` table" in out[0]


def test_a_terminal_leaf_without_a_cycle_is_reported(tmp_path, scripts_path):
    m = _ccr(scripts_path)
    canvas = _cycle_canvas(tmp_path, [{"leaf_id": "sol-001", "cycle_class": "product-leaf"}],
                           solutions=[{"id": "sol-001", "status": "shipped"},
                                      {"id": "sol-002", "status": "ARCHIVED-2026-08-02"},
                                      {"id": "sol-003", "status": "candidate"},
                                      {"id": "not-a-leaf", "status": "shipped"}])
    out = m.terminal_leaf_without_cycle_findings(canvas)
    assert len(out) == 1 and "sol-002" in out[0] and "ARCHIVED-2026-08-02" in out[0]


def test_the_validator_carries_both_cycle_findings(tmp_path, scripts_path):
    validator = _import_validator(scripts_path)
    canvas = _cycle_canvas(tmp_path, [{"leaf_id": "x", "cycle_class": "product-leaf",
                                       "calibration": {"ice_accuracy": 0.5,
                                                       "risk_accuracy": 0.5}}],
                           thresholds={"confidence_calibration": {"based_on_n": 0,
                                                                  "minimum_n": 1},
                                       "bakeoff_delta": {"based_on_n": 0, "minimum_n": 1},
                                       "ice_advance": {"default": 100, "based_on_n": 0}},
                           solutions=[{"id": "sol-009", "status": "discarded"}])
    out = validator.cycle_record_findings(canvas)
    assert any("confidence_calibration: calibration is due" in w for w in out)
    assert any("sol-009" in w for w in out)
    # 0.319.0: the retired key reaches the validator's WARN tier as its one line.
    assert sum("ice_advance: retired in 0.319.0" in w for w in out) == 1
    # 0.320.0: so does `bakeoff_delta`, and it is no longer reported as due for calibration
    # (until then this canvas, one eligible cycle against minimum_n 1, read "calibration is due").
    assert sum("bakeoff_delta: retired in 0.320.0" in w for w in out) == 1
    assert not any("bakeoff_delta: calibration is due" in w for w in out)


# --- v0.217.0: an off-outcome root carries a review date and a condition --------------------


def test_an_off_north_star_root_without_a_review_date_is_reported(tmp_path, scripts_path):
    validator = _import_validator(scripts_path)
    canvas = tmp_path / ".claude" / "canvas"
    canvas.mkdir(parents=True)
    (canvas / "opportunities.yml").write_text(textwrap.dedent("""\
        desired_outcomes:
          - id: adoption
            metric: weekly users
            north_star_input_ref: activation
          - id: parking
            metric: none
            north_star_input_ref: off_north_star
          - id: dated
            metric: none
            north_star_input_ref: off_north_star
            review_by: "2026-10-01"
            review_condition: "re-homed under adoption or retired"
        opportunities:
          - id: opp-1
            name: x
            rolls_up_to: parking
          - id: opp-2
            name: y
            rolls_up_to: parking
    """))
    out = validator.off_north_star_root_findings(canvas)
    assert len(out) == 1
    assert "#parking" in out[0] and "2 opportunities" in out[0]
    assert "`review_by` or `review_condition`" in out[0]


# --- v0.219.0: a numeric north-star value carries a source_ref or a manual reason ----------


def test_hand_typed_metric_values_are_reported(tmp_path, scripts_path):
    validator = _import_validator(scripts_path)
    canvas = tmp_path / ".claude" / "canvas"
    canvas.mkdir(parents=True)
    (canvas / "north-star.yml").write_text(textwrap.dedent("""\
        metric:
          name: x
          current_value: 0
        input_metrics:
          - id: adoption
            current_value:
              stars_total: {source_ref: 'metrics/github#primary_counts.stars', value: 45}
              watchers_total: 1
              issues_ever_filed: {value: 0, manual: "needs a live API call"}
              nested: {deep: 2.5, flag: true}
    """))
    out = validator.hand_typed_metric_findings(canvas)
    assert len(out) == 3
    assert any("#metric.current_value = 0" in w for w in out)
    assert any("input_metrics[adoption].current_value.watchers_total = 1" in w for w in out)
    assert any("nested.deep = 2.5" in w for w in out)


def _gap_canvas(tmp_path):
    (tmp_path / "opportunities.yml").write_text(textwrap.dedent("""\
        opportunities:
          - id: opp-001
            status: open
            solutions: [{id: sol-001a}]
            scenario_gap: {date: '2026-11-06', missing: a builder's own account, would_supply: ht-1}
          - id: opp-002
            status: open
            solutions: [{id: sol-002a}]
          - id: opp-003
            status: open
            solutions: [{id: sol-003a}]
            scenario_gap: {date: '2026-11-06', missing: ''}
    """))
    (tmp_path / "scenarios.yml").write_text("scenarios:\n  - id: scn-001\n    addresses_opportunities: []\n")


def test_a_recorded_scenario_gap_moves_off_the_warn_onto_coverage(tmp_path, scripts_path):
    """v0.334.0, dogfood 2026-11-06: 16 opportunities with their gap written in prose warned on
    every run. A `scenario_gap` saying what is missing is a standing state, counted on COVERAGE;
    an empty one is not a record and still warns."""
    validator = _import_validator(scripts_path)
    _gap_canvas(tmp_path)
    warn = validator.scenario_link_findings(tmp_path)
    assert len(warn) == 1 and "2 open opportunities" in warn[0]
    assert "opp-001" not in warn[0] and "opp-002" in warn[0] and "opp-003" in warn[0]
    cov = validator.scenario_gap_coverage(tmp_path)
    assert cov.startswith("1 open opportunity waits") and "opp-001" in cov


def test_review_trigger_coverage_lists_every_section(tmp_path, scripts_path):
    """v0.334.0: components, movements and climatic predictions each carry review_trigger; the
    line names every one, and an empty trigger is not listed."""
    validator = _import_validator(scripts_path)
    (tmp_path / "landscape.yml").write_text(textwrap.dedent("""\
        components:
          - id: comp-001
            review_trigger: they open a public API
          - id: comp-002
            review_trigger: '  '
        movements:
          - component: comp-075
            review_trigger: >-
              PR #89 merges or
              closes
        climatic_predictions:
          - id: climpred-001
            review_trigger: a second vendor ships a judge
    """))
    cov = validator.review_trigger_coverage(tmp_path)
    assert cov.startswith("3 landscape item(s)")
    assert "comp-001: they open a public API" in cov
    assert "comp-075: PR #89 merges or closes" in cov and "climpred-001" in cov
    assert "comp-002" not in cov
    assert validator.review_trigger_coverage(tmp_path / "nowhere") is None


def test_the_new_fields_validate_against_their_schemas(tmp_path, scripts_path):
    """v0.334.0: scenario_gap, review_trigger, the movements section and killed_reason are
    declared, so a canvas using them passes, and a scenario_gap without `missing` does not."""
    validator = _import_validator(scripts_path)
    root = Path(scripts_path).parent / "schemas" / "canvas"
    opp = json.loads((root / "opportunities.schema.json").read_text())
    gap = opp["properties"]["opportunities"]["items"]["properties"]["scenario_gap"]
    jsonschema.validate({"date": "2026-11-06", "missing": "x"}, gap)
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate({"date": "2026-11-06"}, gap)
    land = json.loads((root / "landscape.schema.json").read_text())["properties"]
    assert "review_trigger" in land["movements"]["items"]["properties"]
    assert "review_trigger" in land["components"]["items"]["properties"]
    gist = json.loads((root / "gist.schema.json").read_text())
    assert "killed_reason" in gist["properties"]["ideas"]["items"]["properties"]
    assert validator is not None


_ACTING_ON_CANVAS = textwrap.dedent("""\
    opportunities:
      - id: opp-001
        name: Receptionists need double bookings caught before the patient arrives
        provenance:
          evidence_type: anecdotal
          evidence_sources: [interview-a, interview-b, interview-c]
        acting_on:
          - source: interview-a
            answer: under_way
            detail: the clinic had a project to replace the paper diary after a lost patient
          - source: interview-b
            answer: tried_options
            detail: tried a shared calendar, gave up when it did not sync
          - source: interview-c
            answer: lived_with
      - id: opp-002
        name: Receptionists need reminders to go out without phoning
        provenance:
          evidence_type: anecdotal
          evidence_sources: [interview-a]
        acting_on:
          - source: interview-a
            answer: lived_with
      - id: opp-003
        name: Nobody was asked about this one
        provenance:
          evidence_type: anecdotal
          evidence_sources: [interview-d]
      - id: opp-004
        name: Closed, so not compared
        status: addressed
        provenance:
          evidence_type: anecdotal
          evidence_sources: [interview-a]
        acting_on:
          - source: interview-a
            answer: under_way
""")


def _opps_file(tmp_path, body):
    path = tmp_path / "opportunities.yml"
    path.write_text(body)
    return path


def test_acting_on_validates_against_the_opportunities_schema(tmp_path, scripts_path, monkeypatch):
    """Founder ruling 2026-11-12 (l2-evidence-never-asks-whether-anyone-is-acting-on-the-need):
    the per-story `acting_on` answer is declared, so a canvas using it passes; an answer outside
    the three values, or an entry with no source, does not."""
    validator = _import_validator(scripts_path)
    _point_at_real_schemas(validator, monkeypatch)
    registry = validator.build_registry()
    canvas = _opps_file(tmp_path, _ACTING_ON_CANVAS)
    assert validator.validate_canvas_against_schema(canvas, registry) == []
    canvas = _opps_file(tmp_path, _ACTING_ON_CANVAS.replace(
        "answer: lived_with\n  - id: opp-002", "answer: complained\n  - id: opp-002"))
    errors = validator.validate_canvas_against_schema(canvas, registry)
    assert len(errors) == 1 and "acting_on" in errors[0] and "complained" in errors[0]
    canvas = _opps_file(tmp_path, _ACTING_ON_CANVAS.replace("      - source: interview-c\n", "      - "))
    errors = validator.validate_canvas_against_schema(canvas, registry)
    assert len(errors) == 1 and "'source' is a required property" in errors[0]


def test_acted_on_coverage_counts_acted_against_voiced_per_open_opportunity(tmp_path, scripts_path):
    """The reader: under_way and tried_options are acted on, lived_with is voiced only. An
    opportunity with no answers is not named (never asked is not "nobody acts"), and a closed one
    is not compared."""
    validator = _import_validator(scripts_path)
    _opps_file(tmp_path, _ACTING_ON_CANVAS)
    cov = validator.acted_on_coverage(tmp_path)
    assert cov.startswith("2 open opportunities record whether people were acting on the need")
    assert "opp-001: 2 acted on, 1 voiced only" in cov
    assert "opp-002: 0 acted on, 1 voiced only" in cov
    assert "opp-003" not in cov and "opp-004" not in cov
    assert validator.acted_on_counts({"acting_on": [{"answer": "x"}, "junk"]}) == (0, 0)
    assert validator.acted_on_coverage(tmp_path / "nowhere") is None


def test_acted_on_coverage_is_silent_without_answers_and_prints_on_the_coverage_tier(
        tmp_path, scripts_path, capsys):
    validator = _import_validator(scripts_path)
    _opps_file(tmp_path, "opportunities:\n  - id: opp-001\n    name: n\n    provenance: "
                         "{evidence_type: anecdotal, evidence_sources: [i]}\n")
    assert validator.acted_on_coverage(tmp_path) is None
    _opps_file(tmp_path, _ACTING_ON_CANVAS)
    validator.print_advisory_warnings(tmp_path)
    assert "  COVERAGE (acted on): 2 open opportunities" in capsys.readouterr().out
    _opps_file(tmp_path, "opportunities: [unclosed\n")
    assert validator.acted_on_coverage(tmp_path) is None
