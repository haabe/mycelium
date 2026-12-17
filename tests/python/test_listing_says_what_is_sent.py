"""The listing states what is sent and where Mycelium promotes itself (v0.338.7).

Anthropic's plugin directory refused v0.338.6 on both: no word in the description about what leaves
the machine, and a receipt skill that put promotion into the user's page without saying so.
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PLUGIN = ROOT / "plugins" / "mycelium"


def _descriptions():
    found = {p: json.loads((PLUGIN / p).read_text(encoding="utf-8"))["description"]
             for p in ("plugin.json", ".claude-plugin/plugin.json", ".codex-plugin/plugin.json")}
    market = json.loads((ROOT / ".claude-plugin" / "marketplace.json").read_text(encoding="utf-8"))
    found["marketplace.json"] = market["plugins"][0]["description"]
    return found


def test_every_description_names_what_is_sent_and_the_promotion():
    for where, text in _descriptions().items():
        for needed in ("asks GitHub", "contact other services", "company that runs its model",
                       "PRIVACY.md", "promotion", "receipt skill", "AGENTS.md"):
            assert needed in text, (where, needed)


def test_the_receipt_asks_before_it_adds_its_promotion():
    text = (PLUGIN / "skills" / "receipt-render" / "SKILL.md").read_text(encoding="utf-8")
    step = text.split("### Step 5")[1].split("## Rules")[0]
    assert step.index("Write them only on a yes") < step.index("**Origin line**")
    assert "`--no-origin`" in text.split("## Arguments")[1].split("## Workflow")[0]


def test_the_plugin_readme_says_where_mycelium_names_itself():
    text = (PLUGIN / "README.md").read_text(encoding="utf-8")
    section = text.split("## Where it names itself in your work")[1].split("\n## ")[0]
    assert "receipt-render" in section and "AGENTS.md" in section


def test_the_readme_the_directory_shows_says_first_what_is_sent_out():
    """v0.339.1: the README is the listing's text, and it said only the user starts the requests."""
    text = (PLUGIN / "README.md").read_text(encoding="utf-8")
    assert text.index("## What it sends out, and where") < text.index("## What it adds")
    section = " ".join(text.split("## What it sends out, and where")[1].split("\n## ")[0].split())
    for needed in ("sends data out of your machine", "company that runs your agent's model", "ci-signal.sh",
                   "your agent can start one too", "metrics-pull", "hn.algolia.com", "canvas-health",
                   "theory-fidelity", "canvas-sync", "PyPI", "migrate-from-legacy", "OLLAMA_HOST"):
        assert needed in section, needed


def test_no_page_says_only_the_user_starts_the_requests():
    for page in (PLUGIN / "README.md", ROOT / "PRIVACY.md", ROOT / "docs" / "ai-system-card.md"):
        text = " ".join(page.read_text(encoding="utf-8").split())
        assert "runs only when" not in text, page


def test_the_policy_says_the_hooks_add_to_what_the_vendor_receives():
    text = " ".join((ROOT / "PRIVACY.md").read_text(encoding="utf-8").split())
    assert "adds nothing to that channel" not in text
    assert "Mycelium adds to what is sent there" in text
    assert "the one place credentials are used" not in text


def test_every_description_says_where_data_goes():
    for where, text in _descriptions().items():
        for needed in ("It sends data out", "repository and branch name to GitHub", "PyPI", "Hacker News"):
            assert needed in text, (where, needed)
