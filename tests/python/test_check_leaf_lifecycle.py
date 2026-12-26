"""Coverage tests for check_leaf_lifecycle.py — the leaf-side half of Check 38.

The defect (dogfood 2026-08-06, opp-036): Check 38 requires non-zero ICE on a
product-leaf CYCLE RECORD; nothing required it on the LEAF. So a leaf could ship
with the selection gate bypassed and nothing noticed, because in a tree whose
opportunities all roll up to the framework no product-leaf cycle could open to
trip Check 38 anyway. Seven shipped leaves in the dogfood canvas carried no ICE.

The placement test matters as much as the logic. This was FIRST written as a
`validate-template.sh` check, which runs in the FRAMEWORK repo — whose canvas has
no shipped leaves. It would have reported "nothing to audit" forever and read
green, which is the built-not-wired class committed inside the fix for a wiring
failure. `test_na_is_not_a_pass` locks in the distinction that caught it.
"""
import json
import sys

import pytest


def _import(scripts_path):
    sys.path.insert(0, str(scripts_path))
    import check_leaf_lifecycle

    return check_leaf_lifecycle


def _canvas(project, body):
    p = project / ".claude" / "canvas" / "opportunities.yml"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(body)
    return p


def _run(mod, *argv):
    old = sys.argv
    sys.argv = ["check_leaf_lifecycle", *argv]
    try:
        return mod.main()
    finally:
        sys.argv = old


SHIPPED_NO_ICE = """
opportunities:
  - id: opp-001
    solutions:
      - id: sol-001a
        status: shipped
"""

# CARRIES four_risks SINCE 2026-08-24, and the reason is recorded rather than silent:
# this fixture means "a properly recorded shipped leaf", and after the four-risks half
# shipped, a leaf with ICE and no risk block is a violation by the founder's ruling. The
# tests below still isolate the ICE dimension — the risk block is here so they are not
# accidentally asserting the ABSENCE of the new check.
SHIPPED_WITH_ICE = """
opportunities:
  - id: opp-001
    solutions:
      - id: sol-001a
        status: shipped
        ice_score: {i: 8, c: 6, e: 7, total: 336}
        four_risks: {value: v, usability: u, feasibility: f, viability: vi}
"""


# --- the defect this shipped for -------------------------------------------

def test_shipped_without_ice_fails(scripts_path, tmp_path, capsys):
    mod = _import(scripts_path)
    _canvas(tmp_path, SHIPPED_NO_ICE)
    assert _run(mod, "--project-dir", str(tmp_path)) == 1
    out = capsys.readouterr().out
    assert "FAIL" in out
    assert "sol-001a" in out
    assert "ice_exempt" in out           # the escape hatch is offered


def test_shipped_with_ice_passes(scripts_path, tmp_path):
    mod = _import(scripts_path)
    _canvas(tmp_path, SHIPPED_WITH_ICE)
    assert _run(mod, "--project-dir", str(tmp_path)) == 0


def test_zero_total_counts_as_unscored(scripts_path, tmp_path):
    """{i:0,c:0,e:0,total:0} is the meta-dogfood shape, not a real score."""
    mod = _import(scripts_path)
    _canvas(tmp_path, """
opportunities:
  - id: opp-001
    solutions:
      - id: sol-001a
        status: shipped
        ice_score: {i: 0, c: 0, e: 0, total: 0}
""")
    assert _run(mod, "--project-dir", str(tmp_path)) == 1


def test_a_total_under_one_is_a_score(scripts_path, tmp_path):
    """0.319.0. ICE is Impact x Confidence x Ease with Gilad's Confidence Meter, whose values
    are small: 3 x 0.1 x 2 = 0.6. Until 0.318.x the total was truncated to an integer, so this
    leaf read as carrying no ICE at all."""
    mod = _import(scripts_path)
    _canvas(tmp_path, """
opportunities:
  - id: opp-001
    solutions:
      - id: sol-001a
        status: shipped
        four_risks: {value: "assessed"}
        ice_score: {i: 3, c: 0.1, e: 2, total: 0.6}
""")
    assert _run(mod, "--project-dir", str(tmp_path)) == 0


@pytest.mark.parametrize("block", [
    "{i: 0, c: 3.5, e: 6, total: 0}",
    "{impact: 0, confidence: 3.5, ease: 6, total: 0}",
])
def test_a_zero_total_with_recorded_factors_is_a_score(scripts_path, tmp_path, block):
    """0 is a legal Impact in Gilad's 0-10 range, and the product is then 0. The factors are
    what tell it apart from the nothing-was-scored shape in the test above."""
    mod = _import(scripts_path)
    _canvas(tmp_path, f"""
opportunities:
  - id: opp-001
    solutions:
      - id: sol-001a
        status: shipped
        four_risks: {{value: "assessed"}}
        ice_score: {block}
""")
    assert _run(mod, "--project-dir", str(tmp_path)) == 0


def test_a_block_without_a_total_is_read_as_before(scripts_path, tmp_path):
    """The 0.319.0 change is about zero and near-zero totals. Factors with no `total` key were
    unscored before it and still are; widening that is a separate decision."""
    mod = _import(scripts_path)
    _canvas(tmp_path, """
opportunities:
  - id: opp-001
    solutions:
      - id: sol-001a
        status: shipped
        four_risks: {value: "assessed"}
        ice_score: {i: 8, c: 3.5, e: 7}
""")
    assert _run(mod, "--project-dir", str(tmp_path)) == 1


# --- the status variants seen in the real canvas ---------------------------

def test_shipped_variants_are_all_caught(scripts_path, tmp_path, capsys):
    """Substring match on purpose — an exact-match list misses the next variant."""
    mod = _import(scripts_path)
    _canvas(tmp_path, """
opportunities:
  - id: opp-001
    solutions:
      - id: sol-a
        status: partially_shipped
      - id: sol-b
        status: SHIPPED-BEFORE-SCORING
      - id: sol-c
        status: shipped-in-a-different-form
""")
    assert _run(mod, "--project-dir", str(tmp_path)) == 1
    out = capsys.readouterr().out
    for lid in ("sol-a", "sol-b", "sol-c"):
        assert lid in out


def test_unshipped_leaves_are_ignored(scripts_path, tmp_path):
    mod = _import(scripts_path)
    _canvas(tmp_path, """
opportunities:
  - id: opp-001
    solutions:
      - id: sol-001a
        status: candidate
      - id: sol-001b
        status: open
""")
    assert _run(mod, "--project-dir", str(tmp_path)) == 0


# --- the escape hatch ------------------------------------------------------

def test_ice_exempt_satisfies_the_check(scripts_path, tmp_path, capsys):
    """A leaf may ship unscored. It may not do so silently.

    Carries `four_risks` since 2026-08-24 so this isolates the ICE escape hatch rather
    than tripping the four-risks half — see the note on SHIPPED_WITH_ICE.
    """
    mod = _import(scripts_path)
    _canvas(tmp_path, """
opportunities:
  - id: opp-001
    solutions:
      - id: sol-001a
        status: shipped
        ice_exempt: "2026-08-06 — emergent from an audit finding, no tradeoff was scored"
        four_risks: {value: v, usability: u, feasibility: f, viability: vi}
""")
    assert _run(mod, "--project-dir", str(tmp_path)) == 0
    assert "1 exempted" in capsys.readouterr().out


# --- absent-input discipline, and the placement lesson ---------------------

def test_no_canvas_is_a_precondition_failure_not_a_pass(scripts_path, tmp_path, capsys):
    """Exit 0 here would be a pass over nothing.

    check_empty_input_honesty.py rejected the first version, which SKIPped at
    exit 0. opportunities.yml is a required canvas file: its absence means a
    broken tree, not a project that opted out of having an OST.
    """
    mod = _import(scripts_path)
    (tmp_path / ".claude" / "canvas").mkdir(parents=True)
    assert _run(mod, "--project-dir", str(tmp_path)) == 2
    assert "NOTHING WAS AUDITED" in capsys.readouterr().err


def test_na_is_not_a_pass(scripts_path, tmp_path, capsys):
    """The distinction that caught the misplacement.

    Written first as a validate-template.sh check, it ran in the framework repo
    whose canvas has no shipped leaves, and would have read green forever. "Nothing
    shipped yet" and "everything shipped is scored" must not print the same thing.
    """
    mod = _import(scripts_path)
    _canvas(tmp_path, """
opportunities:
  - id: opp-001
    solutions:
      - id: sol-001a
        status: candidate
""")
    assert _run(mod, "--project-dir", str(tmp_path)) == 0
    out = capsys.readouterr().out
    assert "no-decision-point-leaves" in out
    assert "not a pass over a population" in out
    assert "OK" not in out


def test_malformed_canvas_fails_loud(scripts_path, tmp_path, capsys):
    mod = _import(scripts_path)
    _canvas(tmp_path, "opportunities: [unclosed\n")
    assert _run(mod, "--project-dir", str(tmp_path)) == 2
    assert "ERROR" in capsys.readouterr().err


def test_opportunities_not_a_list_fails_loud(scripts_path, tmp_path, capsys):
    mod = _import(scripts_path)
    _canvas(tmp_path, "opportunities: not-a-list\n")
    assert _run(mod, "--project-dir", str(tmp_path)) == 2
    assert "not a list" in capsys.readouterr().err


def test_bad_project_dir_is_an_input_error(scripts_path, tmp_path, capsys):
    mod = _import(scripts_path)
    assert _run(mod, "--project-dir", str(tmp_path / "nope")) == 2
    assert "not a directory" in capsys.readouterr().err


def test_json_output(scripts_path, tmp_path, capsys):
    mod = _import(scripts_path)
    _canvas(tmp_path, SHIPPED_NO_ICE)
    assert _run(mod, "--project-dir", str(tmp_path), "--json") == 1
    payload = json.loads(capsys.readouterr().out)
    assert payload["status"] == "violations"
    assert payload["violations"][0]["id"] == "sol-001a"
    assert payload["shipped_leaves"] == 1


# --- the four-risks half (2026-08-24) --------------------------------------
# The 2026-08-23 census counted 19 of 54 leaves carrying `four_risks` and read it as a
# sprawling backlog. Recounted by status it is three different things: 24 still
# `candidate` (pre-decision, rule says SHOULD, a filled block there is the filler trap),
# 4 closed (nothing to assess), and 7 that passed a decision with no risk evaluation.
# These tests pin the split, because counting the population is what hid the 7.

FR_VALIDATED_NO_RISKS = """
opportunities:
  - id: opp-001
    solutions:
      - id: sol-001a
        status: validated
        ice_score: {i: 8, c: 6, e: 7, total: 336}
"""

FR_CANDIDATE_NO_RISKS = """
opportunities:
  - id: opp-001
    solutions:
      - id: sol-001a
        status: candidate
"""

FR_DISCARDED_NO_RISKS = """
opportunities:
  - id: opp-001
    solutions:
      - id: sol-001a
        status: discarded
"""

FR_SHIPPED_WITH_RISKS = """
opportunities:
  - id: opp-001
    solutions:
      - id: sol-001a
        status: shipped
        ice_score: {i: 8, c: 6, e: 7, total: 336}
        four_risks:
          value: "founder-requested directly"
          usability: "a prompt interrupts at a moment nobody chose"
          feasibility: "one CI step and one gate-set line"
          viability: "framework surface"
"""

FR_SHIPPED_EMPTY_RISKS = """
opportunities:
  - id: opp-001
    solutions:
      - id: sol-001a
        status: shipped
        ice_score: {i: 8, c: 6, e: 7, total: 336}
        four_risks:
          value: ""
          usability: ""
"""


def test_validated_without_four_risks_fails(scripts_path, tmp_path, capsys):
    """`validated` is a decision point even though it never shipped. Founder ruling."""
    mod = _import(scripts_path)
    _canvas(tmp_path, FR_VALIDATED_NO_RISKS)
    assert _run(mod, "--project-dir", str(tmp_path)) == 1
    out = capsys.readouterr().out
    assert "four_risks" in out and "sol-001a" in out


def test_candidate_without_four_risks_is_not_flagged(scripts_path, tmp_path):
    """The 24 the census counted. Pre-decision; the rule says SHOULD, not MUST."""
    mod = _import(scripts_path)
    _canvas(tmp_path, FR_CANDIDATE_NO_RISKS)
    assert _run(mod, "--project-dir", str(tmp_path)) == 0


def test_discarded_without_four_risks_is_not_flagged(scripts_path, tmp_path):
    """Nothing was invested, so there is nothing a risk assessment would have protected."""
    mod = _import(scripts_path)
    _canvas(tmp_path, FR_DISCARDED_NO_RISKS)
    assert _run(mod, "--project-dir", str(tmp_path)) == 0


def test_shipped_with_four_risks_passes(scripts_path, tmp_path):
    mod = _import(scripts_path)
    _canvas(tmp_path, FR_SHIPPED_WITH_RISKS)
    assert _run(mod, "--project-dir", str(tmp_path)) == 0


def test_empty_four_risks_block_is_unassessed(scripts_path, tmp_path):
    """A key with nothing under it is the filler trap, not a pass.

    If this ever returns 0 the check certifies the exact shape it was written to find.
    """
    mod = _import(scripts_path)
    _canvas(tmp_path, FR_SHIPPED_EMPTY_RISKS)
    assert _run(mod, "--project-dir", str(tmp_path)) == 1


def test_four_risks_exempt_with_a_reason_satisfies(scripts_path, tmp_path):
    mod = _import(scripts_path)
    _canvas(tmp_path, FR_VALIDATED_NO_RISKS.replace(
        "status: validated",
        "status: validated\n        four_risks_exempt: 'emergent fix, no selection decision'"))
    assert _run(mod, "--project-dir", str(tmp_path)) == 0


def test_ice_half_is_not_widened_to_validated(scripts_path, tmp_path):
    """The two halves use different populations ON PURPOSE.

    ICE keys on SHIPPED because it is the Check 38 precondition. Four-risks keys on
    shipped OR validated because the rule is about passing a decision. Widening the ICE
    half under cover of adding the new one would change a shipped mechanism's behaviour.
    This validated leaf has no ICE and must NOT be reported as an ICE violation.
    """
    mod = _import(scripts_path)
    _canvas(tmp_path, """
opportunities:
  - id: opp-001
    solutions:
      - id: sol-001a
        status: validated
        four_risks: {value: "v", usability: "u", feasibility: "f", viability: "vi"}
""")
    assert _run(mod, "--project-dir", str(tmp_path)) == 0


def test_json_keeps_the_ice_key_meaning_ice(scripts_path, tmp_path, capsys):
    """session-start.sh reads `violations` and prints an ICE sentence from its length.

    Repurposing that key would make a four-risks-only finding render as
    "0 shipped leaves carry no ICE". This locks the contract.
    """
    mod = _import(scripts_path)
    _canvas(tmp_path, FR_VALIDATED_NO_RISKS)
    assert _run(mod, "--project-dir", str(tmp_path), "--json") == 1
    d = json.loads(capsys.readouterr().out)
    assert d["status"] == "violations"
    assert d["violations"] == []                      # ICE half clean
    assert len(d["four_risks_violations"]) == 1       # the new half
    assert all(k in d for k in ("shipped_leaves", "exempted"))  # backward compat


# --- v0.210.0: candidate leaves against the framework tree ---------------------------------

_LEAVES = """\
opportunities:
  - id: opp-001
    solutions:
      - id: sol-001a
        status: candidate
        description: "ships as plugins/mycelium/scripts/thing.py"
        verify: {file: plugins/mycelium/scripts/thing.py, pattern: "def go", expect: present}
      - id: sol-001b
        status: candidate
        description: "a change to check_wiring.py that nobody probed"
      - id: sol-001c
        status: shipped
        ice_score: {total: 100}
        description: "already shipped, not a candidate"
"""


def _framework(tmp_path):
    root = tmp_path / "fw"
    (root / "plugins" / "mycelium" / "scripts").mkdir(parents=True)
    (root / "plugins" / "mycelium" / "scripts" / "thing.py").write_text("def go():\n    pass\n")
    return root


def test_a_candidate_leaf_whose_probe_finds_the_fix_is_landed(scripts_path, tmp_path):
    mod = _import(scripts_path)
    _canvas(tmp_path, _LEAVES)
    rep = mod.leaf_probe_report(tmp_path, str(_framework(tmp_path)))
    assert [lid for lid, _ in rep["landed"]] == ["sol-001a"]
    assert rep["no_probe"] == ["sol-001b"]
    assert rep["probed"] == 1


def test_no_framework_tree_is_said_not_passed(scripts_path, tmp_path, capsys, monkeypatch):
    mod = _import(scripts_path)
    monkeypatch.delenv("CLAUDE_PLUGIN_ROOT", raising=False)
    _canvas(tmp_path, _LEAVES)
    rep = mod.leaf_probe_report(tmp_path, str(tmp_path / "nowhere"))
    assert rep["root"] is None and rep["landed"] == [] and rep["probed"] == 0
    mod._report_leaf_probes(rep)
    out = capsys.readouterr().out
    assert "leaf probes NOT run" in out and "sol-001b" in out


# --- 0.339.7: a tree that cannot be read is a status, not an empty report ------

@pytest.mark.parametrize(("raw", "needle"), [
    (b'a: "unclosed\n', "line 1"),              # does not parse
    (b"opportunities: \xff\xfe\n", "could not read"),  # does not decode (a traceback until 0.339.7)
    (b"- just\n- a list\n", "mapping"),         # parses, wrong shape
])
def test_an_unreadable_tree_is_a_status_not_silence(scripts_path, tmp_path, capsys, raw, needle):
    """session-start reads --json with stderr discarded. Until 0.339.7 this branch
    printed nothing on stdout, so the hook knew only that the check 'did not report'."""
    mod = _import(scripts_path)
    _canvas(tmp_path, "").write_bytes(raw)

    assert _run(mod, "--project-dir", str(tmp_path), "--json") == 2
    captured = capsys.readouterr()
    payload = json.loads(captured.out)
    assert payload["status"] == "could-not-read"
    assert "opportunities.yml" in payload["detail"]
    assert needle in payload["detail"]
    assert "\n" not in payload["detail"]
    assert "ERROR" in captured.err


def test_a_readable_tree_does_not_report_could_not_read(scripts_path, tmp_path, capsys):
    """Control."""
    mod = _import(scripts_path)
    _canvas(tmp_path, SHIPPED_NO_ICE)
    _run(mod, "--project-dir", str(tmp_path), "--json")
    assert "could-not-read" not in capsys.readouterr().out
