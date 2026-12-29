"""The hosts the manifest declares are the hosts PRIVACY.md names (v0.339.12).

`.claude-plugin/plugin.json` lists, under `network.hosts`, the hosts with a fixed name that the
hooks and skills reach. PRIVACY.md has a table of the same hosts with the request each belongs
to. Two lists of one fact drift: a host added to one and not the other makes one of them wrong
about what the plugin sends, on the page a person reads to decide whether to install it.

These tests read our own two files. Not shown: that the lists are complete. Nothing here finds
a request in the code that neither list names.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MANIFEST = json.loads(
    (ROOT / "plugins" / "mycelium" / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
PRIVACY = (ROOT / "PRIVACY.md").read_text(encoding="utf-8")

HOST = re.compile(r"`([a-z0-9-]+(?:\.[a-z0-9-]+)+)`")


def _table_hosts(text: str) -> set[str]:
    section = text.split("**The hosts, by name")[1].split("\nFour kinds of request", maxsplit=1)[0]
    rows = [ln for ln in section.splitlines() if ln.startswith("| `")]
    return {h for ln in rows for h in HOST.findall(ln.split("|")[1])}


def test_the_manifest_declares_hosts():
    hosts = MANIFEST["network"]["hosts"]
    assert hosts and len(hosts) == len(set(hosts))
    for h in hosts:
        assert re.fullmatch(r"[a-z0-9-]+(\.[a-z0-9-]+)+", h), f"not a bare host name: {h}"


def test_every_declared_host_is_in_the_privacy_table_and_the_reverse():
    assert set(MANIFEST["network"]["hosts"]) == _table_hosts(PRIVACY)


def test_privacy_says_which_requests_cannot_be_listed():
    after = PRIVACY.split("**The hosts, by name")[1]
    assert "no fixed host" in after.split("\nTwo scripts are run")[0]


def test_control_a_host_in_one_list_only_is_seen():
    extra = PRIVACY.replace("| `hn.algolia.com` |", "| `hn.algolia.com`, `example.org` |")
    assert extra != PRIVACY
    assert _table_hosts(extra) != set(MANIFEST["network"]["hosts"])
