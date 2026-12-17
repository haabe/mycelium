"""No page a person reads claims that Mycelium keeps everything on the machine (v0.338.5).

One call to GitHub is automatic, some skills contact services when run, and what the agent reads goes
to the company that runs the model. The interview and PRIVACY.md said otherwise, and Anthropic's
plugin directory refused v0.338.4 for it. It refused v0.338.7 for it again: SECURITY.md was not among
the pages read here, and sentences true of the author alone ("collects nothing") read as claims about
the whole. This pins the sentences that were there; it does not judge new wordings.
"""
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parents[2]
CLAIM = re.compile(
    r"nothing leaves your machine|none of it leaves your machine|runs entirely inside your own agent"
    r"|generated fully \*\*locally|shares no data with anyone|is a local plugin"
    r"|sends them nowhere|runs on your own machine|what runs on your machine|, on your machine"
    r"|on your own disk|no accounts and collects nothing|mycelium collects nothing|transmits nothing"
    r"|nothing is (?:sent|transmitted)|sends nothing (?:to its author|anywhere)|makes no network call"
    r"|no-telemetry|no automated communication",
    re.IGNORECASE,
)


def pages():
    plugin = ROOT / "plugins" / "mycelium"
    yield from plugin.rglob("*.md")
    yield from (p for p in (ROOT / "docs").rglob("*.md") if p.name != "changelog.md")
    yield ROOT / "README.md"
    yield ROOT / "PRIVACY.md"
    yield ROOT / "SECURITY.md"


def test_the_pattern_finds_the_old_sentences():
    old = ("~10 minutes. Nothing leaves your machine.", "It is generated fully **locally** here",
           "Mycelium shares no data with anyone.", "Mycelium is a local plugin for agents",
           "It has no servers, no accounts and collects nothing", "and Mycelium sends them nowhere;",
           "Mycelium sends nothing to its author", "All of this is read in memory, on your machine.",
           "**No automated communication with external services.**")
    assert all(CLAIM.search(s) for s in old)


def test_no_page_makes_the_claim():
    found = [f"{p.relative_to(ROOT)}: {m.group(0)}"
             for p in pages() for m in CLAIM.finditer(" ".join(p.read_text(encoding="utf-8").split()))]
    assert found == []


def test_the_first_paragraph_of_the_policy_says_data_goes_out():
    opening = (ROOT / "PRIVACY.md").read_text(encoding="utf-8").split("## ")[0]
    assert "GitHub" in opening
    assert "the company that runs your agent's model" in opening
