"""Coverage for check_citations.py — the do-not-cite register scan.

WHY IT EXISTS. On 2026-09-01 an auto-memory do-not-cite register failed twice in one session, in
both directions: a ruled-on citation was written into two canvas files without the register being
read, and hours later a NARROW entry was paraphrased into a broad one and acted on, rewriting four
surfaces that were already correct. The rule existed, was right, and was not consulted at the
moment of use.

THE DESIGN CONSTRAINT THAT MATTERS. This must not become another lexical guard. Its sibling
`absence_claim_guard.py` matches a prose signature and was consumer-measured at 29 lifetime fires,
16 in one day, zero of that day's four confirmed errors caught. This check matches a CURATED list,
so its precision is the register's precision — it cannot fire on a claim nobody ruled on.
"""
import importlib.util
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "plugins/mycelium/scripts/check_citations.py"


def _mod():
    spec = importlib.util.spec_from_file_location("_cc", SCRIPT)
    m = importlib.util.module_from_spec(spec)
    sys.modules["_cc"] = m
    spec.loader.exec_module(m)
    return m


REGISTER = """schema_version: 1
entries:
  - id: bogus-stat
    match: ["42% of teams"]
    verdict: do-not-cite
    verbatim: >-
      No primary source; terminal reference is a vendor blog.
"""


def _project(tmp_path, canvas_text, register=REGISTER):
    (tmp_path / ".claude" / "harness").mkdir(parents=True)
    (tmp_path / ".claude" / "canvas").mkdir(parents=True)
    if register is not None:
        (tmp_path / ".claude/harness/do-not-cite.yml").write_text(register)
    (tmp_path / ".claude/canvas/landscape.yml").write_text(canvas_text)
    return tmp_path


def test_an_unannotated_ruled_on_claim_is_reported(tmp_path):
    p = _project(tmp_path, "notes: |\n  Research shows 42% of teams ship faster.\n")
    findings, scanned, entries = _mod().scan(p)
    assert entries == 1 and scanned == 1
    assert len(findings) == 1
    assert findings[0][3] == "42% of teams"


def test_the_same_claim_inside_a_correction_is_not_reported(tmp_path):
    """The occurrence in a correction is the record of the rule being APPLIED, not broken."""
    p = _project(tmp_path, "notes: |\n  CORRECTED 2026-09-01: 42% of teams has no primary.\n")
    findings, _, _ = _mod().scan(p)
    assert findings == []


def test_annotation_is_detected_at_block_level_not_line_level(tmp_path):
    """MEASURED 2026-09-01: line-level matching gave 3 false positives out of 6 findings, every one
    inside a correction block whose marker sat 1-5 lines above. YAML folds prose across lines, so
    the unit is the block. The false positives named the missing convention."""
    canvas = ("notes: >-\n"
              "  MISATTRIBUTION CORRECTED 2026-09-01. The figure is real but the\n"
              "  institutions are wrong, and the claim that 42% of teams ship faster\n"
              "  traces only to a vendor blog.\n")
    findings, _, _ = _mod().scan(_project(tmp_path, canvas))
    assert findings == [], f"marker was 2 lines up and should have suppressed: {findings}"


def test_a_blank_line_ends_the_block_so_suppression_does_not_leak(tmp_path):
    """An annotation must not silence an unrelated claim further down the file."""
    canvas = ("a: >-\n  CORRECTED 2026-09-01: something unrelated.\n"
              "\n"
              "b: >-\n  Research shows 42% of teams ship faster.\n")
    findings, _, _ = _mod().scan(_project(tmp_path, canvas))
    assert len(findings) == 1, "suppression leaked past a blank line"


def test_an_absent_register_refuses_rather_than_passing(tmp_path):
    """Empty input must refuse. A clean result over nothing is the false green this repo removes."""
    p = _project(tmp_path, "notes: 42% of teams\n", register=None)
    findings, _, entries = _mod().scan(p)
    assert entries == 0 and findings == []


def test_an_empty_entries_list_also_refuses(tmp_path):
    p = _project(tmp_path, "notes: 42% of teams\n", register="schema_version: 1\nentries: []\n")
    findings, _, entries = _mod().scan(p)
    assert entries == 0 and findings == []


def test_a_malformed_register_does_not_raise(tmp_path):
    """It must not crash — reporting is handled by the test below."""
    p = _project(tmp_path, "notes: 42% of teams\n", register="entries: [unclosed\n")
    _mod().scan(p)


def test_it_reports_findings_without_gating(tmp_path):
    """Findings do not fail the run — a citation that looks wrong is sometimes right, which is
    exactly what the second failure of 2026-09-01 established."""
    p = _project(tmp_path, "notes: |\n  Research shows 42% of teams ship faster.\n")
    sys.argv = ["check_citations.py", "--project-dir", str(p)]
    assert _mod().main() == 0


def test_it_refuses_over_an_absent_register(tmp_path):
    """Empty-input honesty: exit 1, not a green pass over nothing.

    This is ALSO why it is not in the blocking pre-push gate set — that hook treats any non-zero
    as failure, so gating on it would block every push from a project that never wrote a register.
    Its automatic reader is validate_canvas, which reports it as a WARN and never fails.
    """
    p = _project(tmp_path, "notes: 42% of teams\n", register=None)
    sys.argv = ["check_citations.py", "--project-dir", str(p)]
    assert _mod().main() == 1


def test_the_dogfood_canvas_is_clean(scripts_path):
    """Zero unannotated occurrences after the three real findings this check surfaced were fixed."""
    live = Path("/Users/bartnes/Repos/mycelium-roadmap")
    if not (live / ".claude/harness/do-not-cite.yml").is_file():
        pytest.skip("dogfood register not present in this checkout")
    findings, _, entries = _mod().scan(live)
    assert entries > 0
    assert findings == [], findings


def test_a_malformed_register_is_reported_not_silently_treated_as_absent(tmp_path):
    """A typo must not silently disable every rule while the check reads green.

    This was a NEW fail-open site flagged by check_fail_open on first run: the original handler
    returned the same "no register" value for a parse error as for a missing file. Absent is a
    not-configured state; malformed is someone believing rules are live when none are.
    """
    p = _project(tmp_path, "notes: 42% of teams\n", register="entries: [unclosed\n")
    findings, _, entries = _mod().scan(p)
    assert entries == -1, "malformed must be distinguishable from absent"
    assert "unreadable" in findings[0][2]["verbatim"]
    sys.argv = ["check_citations.py", "--project-dir", str(p)]
    assert _mod().main() == 1


def test_a_line_that_already_caveats_the_claim_is_not_flagged(tmp_path):
    """MEASURED 2026-09-01: the first extension of the register produced a 6-of-6 FALSE POSITIVE
    run, and one cause was an annotation vocabulary too narrow. A live canvas line read
    "Standish CHAOS cause-ranking (... DISPUTED — use ranking only) [anecdotal/contested]" and was
    reported anyway. Flagging a line that already discloses its own weakness teaches authors that
    disclosure is punished, which is the opposite of the behaviour wanted.
    """
    reg = ('schema_version: 1\nentries:\n  - id: x\n    match: ["42% of teams"]\n'
           '    verdict: do-not-cite\n    verbatim: no primary\n')
    for caveat in ("DISPUTED", "contested", "unverified", "unsourced", "not established"):
        p = _project(tmp_path / caveat,
                     f"notes: |\n  {caveat}: 42% of teams ship faster.\n", register=reg)
        assert _mod().scan(p)[0] == [], caveat


def test_a_retraction_beside_a_registered_claim_is_not_reported(tmp_path):
    """DL-1341 (dogfood 2026-09-19): a field opening "RETRACTED 2026-09-19, SAME DAY IT WAS
    WRITTEN" was reported as an unannotated occurrence one minute after its author registered the
    claim. CORRECTED and WITHDRAWN were recognised; RETRACTED, the most explicit disclosure word
    available, was not. Its siblings RETRACTION, RECANTED and MISQUOTED are covered too."""
    reg = ('schema_version: 1\nentries:\n  - id: x\n    match: ["42% of teams"]\n'
           '    verdict: misattributed\n    verbatim: no primary\n')
    for word in ("RETRACTED 2026-09-19, SAME DAY IT WAS WRITTEN", "Retraction",
                 "RECANTED", "MISQUOTED"):
        p = _project(tmp_path / word.split()[0].strip(","),
                     f"notes: |\n  {word}: 42% of teams ship faster.\n", register=reg)
        assert _mod().scan(p)[0] == [], word


def test_a_retraction_also_covers_the_rest_of_its_block(tmp_path):
    """Block-level, like every other annotation: the word opens the field and the claim sits on a
    later line of the same prose block."""
    p = _project(tmp_path, "notes: >-\n  RETRACTED 2026-09-19, SAME DAY IT WAS WRITTEN.\n"
                           "  The field said 42% of teams ship faster; the source is a paraphrase.\n")
    assert _mod().scan(p)[0] == []


def test_detection_survives_the_widened_suppression(tmp_path):
    """The risk of widening the annotation vocabulary is going blind. An UNcaveated claim must
    still be reported."""
    reg = ('schema_version: 1\nentries:\n  - id: x\n    match: ["42% of teams"]\n'
           '    verdict: do-not-cite\n    verbatim: no primary\n')
    p = _project(tmp_path, "notes: |\n  Research shows 42% of teams ship faster.\n", register=reg)
    assert len(_mod().scan(p)[0]) == 1


def test_the_shipped_seed_register_is_valid_and_the_check_reads_it(tmp_path):
    """The seed must actually work as a register, not merely parse.

    It ships at plugins/mycelium/harness/do-not-cite.yml for `setup` to copy. A template that the
    check cannot consume would be a mechanism with no caller one level out — shipped, documented,
    and inert.
    """
    import shutil
    seed = SCRIPT.parents[1] / "harness" / "do-not-cite.yml"
    assert seed.is_file(), "the seed register must ship with the plugin"
    (tmp_path / ".claude" / "harness").mkdir(parents=True)
    (tmp_path / ".claude" / "canvas").mkdir(parents=True)
    shutil.copy(seed, tmp_path / ".claude/harness/do-not-cite.yml")
    (tmp_path / ".claude/canvas/landscape.yml").write_text(
        "notes: |\n  Studies show 64% of features are rarely or never used.\n")
    findings, _, entries = _mod().scan(tmp_path)
    assert entries == 4, f"seed should load 4 entries, got {entries}"
    assert len(findings) == 1 and findings[0][3] in ("64% of features", "rarely or never used")


def test_every_seed_entry_names_a_published_debunker(tmp_path):
    """The seed's stated constraint, asserted rather than trusted: it carries only claims someone
    corrected IN PRINT. Shipping this framework's own statistical judgements would make every
    consumer inherit any ruling that turns out wrong."""
    import yaml
    seed = SCRIPT.parents[1] / "harness" / "do-not-cite.yml"
    entries = yaml.safe_load(seed.read_text())["entries"]
    named = ("Bossavit", "Jorgensen", "Cohn", "Kohavi")
    for entry in entries:
        assert any(n in entry["verbatim"] for n in named), entry["id"]


# ------------------------------------------------------------------ mutation survivors (2026-09-10)

def test_a_clean_canvas_exits_zero_and_says_what_that_means(tmp_path, capsys, monkeypatch):
    p = _project(tmp_path, "notes: |\n  Nothing ruled-on here.\n")
    monkeypatch.setattr(sys, "argv", ["check_citations", "--project-dir", str(p)])
    assert _mod().main() == 0
    out = capsys.readouterr().out
    assert "No unannotated occurrence" in out and "0 unannotated" in out


def test_an_annotation_on_the_very_first_line_still_covers_the_block(tmp_path):
    """The walk-back must inspect index 0; `j < 0` is the stop, not `j <= 0`."""
    m = _mod()
    lines = ["  DISPUTED, do not cite:", "  Research shows 42% of teams ship faster."]
    assert m._annotated_block(lines, 1) is True


def test_the_lookback_reaches_exactly_lookback_lines(tmp_path):
    m = _mod()
    lines = ["  DISPUTED:"] + ["  filler"] * 11 + ["  42% of teams"]
    assert m._annotated_block(lines, 12, lookback=12) is True
    assert m._annotated_block(lines, 12, lookback=11) is False


# --- a ruling that follows the figure (v0.339.10) ---------------------------------------------

def test_a_ruling_on_the_line_after_the_figure_is_read(tmp_path):
    """Dogfood 2026-12-21: the caveat came straight after the figure, one folded line down, and
    the claim was reported and blocked a push. Until 0.339.10 only the lines before were read."""
    canvas = ("notes: >-\n"
              "  The vendor repeats the claim that 42% of teams ship faster, which\n"
              "  the do-not-cite register rules as having no primary source.\n")
    findings, _, _ = _mod().scan(_project(tmp_path, canvas))
    assert findings == [], f"the ruling one line down was not read: {findings}"


def test_a_caveat_word_far_down_the_block_does_not_excuse_a_bare_repeat(tmp_path):
    canvas = ("notes: >-\n"
              "  Research shows 42% of teams ship faster.\n"
              "  One line about something else.\n"
              "  A second line about something else.\n"
              "  A third thing, which is contested.\n")
    findings, _, _ = _mod().scan(_project(tmp_path, canvas))
    assert len(findings) == 1, "a caveat three lines down excused the claim"


def test_the_lookahead_reaches_exactly_lookahead_lines_and_stays_in_the_block(tmp_path):
    m = _mod()
    assert m.LOOKAHEAD == 2
    assert m._annotated_block(["  42% of teams", "  filler", "  DISPUTED"], 0) is True
    assert m._annotated_block(["  42% of teams", "  filler", "  filler", "  DISPUTED"], 0) is False
    assert m._annotated_block(["  42% of teams", "", "  DISPUTED"], 0) is False
    assert m._annotated_block(["  42% of teams", "next: >-", "  DISPUTED"], 0) is False
    assert m._annotated_block(["  - 42% of teams", "  - DISPUTED, another item"], 0) is False
    assert m._annotated_block(["  42% of teams"], 0) is False
