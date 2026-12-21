"""A choice put to the person says what separates its options, in the person's words (0.339.2).

Kohler (NN/g): how hard a choice is depends on how alike the options look and on whether the person
has met the decision before, as well as on how many options there are; and whether a design
deceived someone is settled by what they believed would happen, not by a list of named patterns.
"""
import re
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[2] / "plugins" / "mycelium"


def _read(*parts):
    return PLUGIN.joinpath(*parts).read_text(encoding="utf-8")


def _flat(text):
    return re.sub(r"\s+", " ", text)


def _section(text, start, end):
    return _flat(text.split(start, 1)[1].split(end, 1)[0])


PRINCIPLES = _read("harness", "design-principles.md")
HARMS = _read("skills", "harms-check", "SKILL.md")
IMPORT = _read("skills", "import", "SKILL.md")


def test_the_general_rule_covers_telling_options_apart_and_not_only_their_number():
    rule = _section(PRINCIPLES, "**Under-exploited", "**Persuasion axioms are dual-use.**")
    assert rule.index("**Hick's Law**") < rule.index("**Options that cannot be told apart**")
    assert "say what separates them" in rule
    assert "carries its plain meaning beside it" in rule
    assert "a line a practised person can skip" in rule


def test_the_harms_check_asks_what_a_first_time_user_believes_and_what_happens_later():
    step = _section(HARMS, "### 1. Dark / deceptive patterns", "### 2. Consequence scanning")
    assert step.index("Any hit =") < step.index("A clean list is not a clean design")
    assert "first-time user believe" in step
    assert "happens **later**" in step
    out = _section(HARMS, "### Deceptive patterns", "### Consequences & foreseeable misuse")
    assert "Expectation gap at [step]" in out
    rows = [r for r in HARMS.split("### Deceptive patterns", 1)[1]
            .split("### Consequences", 1)[0].splitlines() if r.startswith("|")]
    assert len({r.count("|") for r in rows}) == 1, "the table's rows differ in columns"


def test_import_drafts_the_three_fields_and_does_not_ask_for_them_by_name():
    probes = _section(IMPORT, "### Planned probes", "## Step 7")
    assert "Ask the person for the three fields" not in probes
    assert "<ask the person" not in probes
    assert "Do not ask the person for them by name" in probes
    assert "what this probe cannot show" in probes


def test_four_prompts_no_longer_put_the_frameworks_own_terms_to_the_person():
    log = _flat(_read("skills", "log-evidence", "SKILL.md"))
    prompt = log.split('> "This conversation isn\'t on the list', 1)[1].split('Which fits?"', 1)[0]
    assert "8c(b)" not in prompt and "ht-XXX" not in prompt
    assert "Cancelling closes it with the reason" in log
    pull = _flat(_read("skills", "metrics-pull", "SKILL.md"))
    assert '"Inference X is consistency-only per Technique 4.' not in pull
    assert "fits the numbers, but nothing here rules out other causes" in pull
    assert "this is a Check 38 violation" not in _read("skills", "retrospective", "SKILL.md")


def test_a_muted_advisory_is_put_with_what_each_ruling_does():
    health = _flat(_read("skills", "canvas-health", "SKILL.md"))
    line = health.split("A muted advisory is a request for a ruling", 1)[1][:900]
    for word in ("**keep**", "**fix**", "**drop**"):
        assert word in line
    assert "Say which you would choose and why" in line


def test_the_template_audit_reads_for_it_so_the_rule_has_a_reader():
    audit = _section(_read("skills", "framework-health", "SKILL.md"),
                     "### 4e. Chat-UX Axiom Audit", "**Temporal independence required.**")
    assert "three axiom violations" in audit
    assert "**Options that cannot be told apart**" in audit
