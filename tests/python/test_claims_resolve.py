"""What one page says about another thing is checked against that thing (v0.339.3).

An audit on 2026-12-21 read all 65 skills and the documentation and found about 150 places where the
text said something that was not so. Each was correct when written, or never checked, and nothing
compared it with what it described afterwards. Four shapes were common enough to hold with a test:

1. A list of the skills that is not the folders (20 skills missing from one index, 2 from the other).
2. A name in backticks that resolves to nothing: a skill, or a `MYCELIUM_*` variable no code reads.
3. A sentence corrected in one file and left standing in another.
4. A skill that says another skill does something, where the other skill does not.

What this file cannot do, said first. It reads names and literal text. It cannot tell whether a
sentence is true, and it cannot tell a promise from a pointer: a person or an agent sorts each line
that names another skill (`tests/fixtures/claims/skill-mentions.yml`), and this file only refuses a
line nobody has sorted and a promise whose proof has gone. Calling a promise a pointer gets past it;
that is the part a scheduled read of the pointers has to cover.

To sort new lines, run this file as a script: it prints the entries that are missing.
"""

import hashlib
import re
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
PLUGIN = ROOT / "plugins" / "mycelium"
SKILLS = PLUGIN / "skills"
CLAIMS = ROOT / "tests" / "fixtures" / "claims"

SKILL_NAMES = sorted(p.parent.name for p in SKILLS.glob("*/SKILL.md"))


def _pages():
    """Every page a builder or an agent reads: the plugin, the docs, the two root pages. The
    changelog is a record of what was true on a date and is left out."""
    out = [*PLUGIN.rglob("*.md"), *(ROOT / "docs").rglob("*.md"), ROOT / "README.md", ROOT / "PRIVACY.md"]
    return sorted(p for p in out if p.name != "changelog.md" and "/evals/results/" not in p.as_posix())


def _rel(p):
    return p.relative_to(ROOT).as_posix()


# ---------------------------------------------------------------- 1. the skill indexes

def _index_rows(path):
    """The skills an index gives a table row to: a row's first cell holds `/name`."""
    rows = set()
    for line in path.read_text(encoding="utf-8").splitlines():
        m = re.match(r"\|\s*\[?`/(?:mycelium:)?([a-z0-9-]+)`", line)
        if m:
            rows.add(m.group(1))
    return rows


def test_the_plugin_skill_index_lists_every_skill_and_no_other():
    rows = _index_rows(SKILLS / "README.md")
    assert sorted(rows) == SKILL_NAMES, (
        f"missing from plugins/mycelium/skills/README.md: {sorted(set(SKILL_NAMES) - rows)}; "
        f"listed with no folder: {sorted(rows - set(SKILL_NAMES))}")


def test_the_docs_skill_index_lists_every_skill_and_no_other():
    rows = _index_rows(ROOT / "docs" / "skills" / "README.md")
    assert sorted(rows) == SKILL_NAMES, (
        f"missing from docs/skills/README.md: {sorted(set(SKILL_NAMES) - rows)}; "
        f"listed with no folder: {sorted(rows - set(SKILL_NAMES))}")


# ---------------------------------------------------------------- 2. names that resolve

def _names_register():
    return yaml.safe_load((CLAIMS / "names.yml").read_text(encoding="utf-8"))


def test_a_skill_named_on_a_page_is_a_skill():
    """`/mycelium:x` where no skill x exists sends the reader to nothing. A name that is a
    placeholder or names something not built is listed in names.yml with the reason."""
    known = {(e["page"], e["name"]) for e in _names_register()["not_skills"]}
    bad = []
    for page in _pages():
        for n, line in enumerate(page.read_text(encoding="utf-8", errors="ignore").splitlines(), 1):
            for m in re.finditer(r"/mycelium:([a-z0-9][a-z0-9-]*)", line):
                name = m.group(1).rstrip("-")
                if name not in SKILL_NAMES and (_rel(page), name) not in known:
                    bad.append(f"{_rel(page)}:{n} /mycelium:{name}")
    assert not bad, "pages name skills that do not exist:\n  " + "\n  ".join(bad)


def test_a_documented_variable_is_read_by_code():
    """A `MYCELIUM_*` name on a page is either read by a script, a hook or an integration, or listed in names.yml
    with what it is instead (a value a skill prints, a variable only an older install reads)."""
    code = "\n".join(p.read_text(encoding="utf-8", errors="ignore")
                     for d in ("scripts", "hooks", "integrations") for p in (PLUGIN / d).rglob("*")
                     if p.is_file() and p.suffix in (".py", ".sh", ".ts", ".json", ".toml", ".txt"))
    known = {e["name"] for e in _names_register()["not_read_by_code"]}
    bad = set()
    for page in _pages():
        for m in re.finditer(r"\bMYCELIUM_[A-Z0-9_]+\b", page.read_text(encoding="utf-8", errors="ignore")):
            name = m.group(0).rstrip("_")
            if name not in code and name not in known:
                bad.add(f"{_rel(page)}: {name}")
    assert not bad, "pages document variables no script or hook reads:\n  " + "\n  ".join(sorted(bad))


def test_the_names_register_holds_nothing_that_now_resolves():
    """An entry that has become a real skill, or a variable code now reads, is a stale exemption."""
    reg = _names_register()
    assert not [e for e in reg["not_skills"] if e["name"] in SKILL_NAMES]
    assert all(e.get("why") for e in reg["not_skills"] + reg["not_read_by_code"])


# ---------------------------------------------------------------- 3. corrected sentences stay corrected

def test_a_sentence_corrected_once_is_not_standing_anywhere():
    """Each entry is the wording that was wrong, the release that corrected it and why. The words
    may not come back, on the page that was corrected or on any other."""
    retired = yaml.safe_load((CLAIMS / "retired-claims.yml").read_text(encoding="utf-8"))["retired"]
    assert all(e.get("text") and e.get("why") and e.get("retired_in") for e in retired)
    texts = {p: " ".join(p.read_text(encoding="utf-8", errors="ignore").split()) for p in _pages()}
    bad = []
    for e in retired:
        needle = " ".join(e["text"].split())
        for p, text in texts.items():
            if needle in text and _rel(p) not in (e.get("may_stand_in") or []):
                bad.append(f"{_rel(p)}: \"{needle[:80]}\" (retired in {e['retired_in']}: {e['why']})")
    assert not bad, "retired wording is standing:\n  " + "\n  ".join(bad)


# ---------------------------------------------------------------- 4. what one skill says of another

_MENTION = re.compile(r"(?<![\w/.-])/(?:mycelium:)?(" + "|".join(
    re.escape(n) for n in sorted(SKILL_NAMES, key=len, reverse=True)) + r")(?![\w-])")


def _skill_text(name):
    return "\n".join(p.read_text(encoding="utf-8") for p in sorted((SKILLS / name).rglob("*.md")))


def skill_mentions():
    """Every line in a skill's own files that names another skill: (from, to, key, line). The key
    is a hash of the line's words, so a line that is reworded has to be sorted again."""
    out = []
    for a in SKILL_NAMES:
        for line in _skill_text(a).splitlines():
            words = " ".join(line.split())
            for b in sorted({m.group(1) for m in _MENTION.finditer(line)} - {a}):
                key = hashlib.sha256(f"{a}|{b}|{words}".encode()).hexdigest()[:10]
                out.append((a, b, key, words))
    return out


def _mentions_register():
    doc = yaml.safe_load((CLAIMS / "skill-mentions.yml").read_text(encoding="utf-8"))
    return {e["key"]: e for e in doc["mentions"]}


def test_every_line_that_names_another_skill_has_been_sorted():
    reg = _mentions_register()
    unsorted = [m for m in skill_mentions() if m[2] not in reg]
    assert not unsorted, (
        f"{len(unsorted)} line(s) name another skill and are in no entry of "
        "tests/fixtures/claims/skill-mentions.yml. Does the line say the other skill DOES something "
        "(runs, reads, writes, ends with, consumes, blocks)? Then it is a promise and needs the "
        "words in the other skill that make it true. Otherwise it is a pointer. Print the entries "
        "to add with: python3 tests/python/test_claims_resolve.py\n  "
        + "\n  ".join(f"{a} -> {b}: {line[:110]}" for a, b, _, line in unsorted[:20]))


def test_the_register_holds_no_line_that_is_gone():
    live = {m[2] for m in skill_mentions()}
    gone = [e for k, e in _mentions_register().items() if k not in live]
    assert not gone, "entries for lines no longer in the skills (delete them):\n  " + "\n  ".join(
        f"{e['from']} -> {e['to']} {e['key']}" for e in gone[:20])


def test_every_entry_is_a_promise_a_pointer_or_an_open_promise():
    """`promise` carries `kept_by`: words found in the other skill's files. `open_promise` is a
    promise the other skill does not keep yet; it carries `owed`, what would keep it, and is
    counted below so the list can only shrink. `pointer` carries nothing."""
    for e in _mentions_register().values():
        assert e["kind"] in ("promise", "pointer", "open_promise"), e
        if e["kind"] == "promise":
            assert e.get("kept_by"), f"{e['from']} -> {e['to']} {e['key']}: a promise with no kept_by"
        if e["kind"] == "open_promise":
            assert e.get("owed"), f"{e['from']} -> {e['to']} {e['key']}: an open promise with no owed"


def test_a_promise_is_kept_by_words_in_the_other_skill():
    texts = {n: " ".join(_skill_text(n).split()) for n in SKILL_NAMES}
    broken = [f"{e['from']} says of {e['to']} ({e['key']}): kept_by \"{e['kept_by'][:70]}\" is not in {e['to']}"
              for e in _mentions_register().values()
              if e["kind"] == "promise" and " ".join(str(e["kept_by"]).split()) not in texts[e["to"]]]
    assert not broken, "a skill no longer does what another skill says it does:\n  " + "\n  ".join(broken)


def test_open_promises_do_not_grow():
    doc = yaml.safe_load((CLAIMS / "skill-mentions.yml").read_text(encoding="utf-8"))
    n = sum(1 for e in doc["mentions"] if e["kind"] == "open_promise")
    assert n <= doc["open_promises_at_most"], (
        f"{n} open promises, the register allows {doc['open_promises_at_most']}. A new promise the "
        "other skill does not keep is built in the other skill, or not written.")
    assert n == doc["open_promises_at_most"], (
        f"{n} open promises, the register says {doc['open_promises_at_most']}: lower the number.")


if __name__ == "__main__":
    known = _mentions_register() if (CLAIMS / "skill-mentions.yml").exists() else {}
    todo = [m for m in skill_mentions() if m[2] not in known]
    print(yaml.safe_dump([{"key": k, "from": a, "to": b, "line": line, "kind": "TODO"}
                          for a, b, k, line in todo], sort_keys=False, allow_unicode=True, width=10000))
    print(f"# {len(todo)} unsorted", file=sys.stderr)
