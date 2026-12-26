"""check_fail_open must BITE: an unreviewed silent-default site exits 1.

The guard's whole claim is that it can tell "checked, and fine" from "could not
look". A guard that only ever reports and never refuses proves nothing — which
is the rule check_negative_control.py enforces on every shipped guard, and the
reason this file exists rather than a passing-path smoke test.
"""
import sys


def _import(scripts_path):
    sys.path.insert(0, str(scripts_path))
    import check_fail_open

    return check_fail_open


SILENT = """
def read_thing(p):
    try:
        return open(p).read()
    except OSError:
        return ""
"""

SPEAKS = """
def read_thing(p):
    try:
        return open(p).read()
    except OSError:
        print("WARNING: could not read", p)
        return ""
"""


def test_silent_fail_open_is_flagged_and_strict_exits_1(scripts_path, tmp_path, capsys):
    mod = _import(scripts_path)
    (tmp_path / "mod.py").write_text(SILENT)
    rc = mod.main(["--roots", str(tmp_path), "--reviewed", str(tmp_path / "none.yml"), "--strict"])
    out = capsys.readouterr().out
    assert rc == 1
    assert "SILENT" in out


HANDLER_OVER_MORE_CODE = """
def count(paths):
    n = 0
    for p in paths:
        try:
            n += len(open(p).read())
        except OSError:
            pass
        n += 1
    return n
"""


def test_a_bare_pass_with_code_under_it_is_found(scripts_path, tmp_path):
    """RED BEFORE 0.339.6: the `pass` alternative was compiled without re.MULTILINE, so it matched
    only when `pass` was the whole five-line window. On the 0.339.5 files that hid 24 of 174
    handlers, among them a canvas file that does not parse being counted as holding nothing."""
    mod = _import(scripts_path)
    (tmp_path / "mod.py").write_text(HANDLER_OVER_MORE_CODE)
    found = mod.sites([str(tmp_path)])
    assert [(s["line"], s["speaks"]) for s in found] == [(7, False)]


def test_control_a_handler_that_re_raises_is_not_a_site(scripts_path, tmp_path):
    mod = _import(scripts_path)
    (tmp_path / "mod.py").write_text(HANDLER_OVER_MORE_CODE.replace("pass", "raise"))
    assert mod.sites([str(tmp_path)]) == []


def test_a_handler_that_speaks_is_reported_as_speaking(scripts_path, tmp_path, capsys):
    """The point is not 'no except clauses'. It is 'the last layer that could speak, spoke'."""
    mod = _import(scripts_path)
    (tmp_path / "mod.py").write_text(SPEAKS)
    mod.main(["--roots", str(tmp_path), "--reviewed", str(tmp_path / "none.yml")])
    assert "appears to speak" in capsys.readouterr().out


def test_unreadable_registry_refuses_rather_than_guessing(scripts_path, tmp_path):
    """An unreadable registry must not make every known site look new."""
    mod = _import(scripts_path)
    bad = tmp_path / "reviewed.yml"
    bad.write_text("reviewed: [oops\n")
    assert mod.main(["--roots", str(tmp_path), "--reviewed", str(bad)]) == 2


def test_an_entry_whose_handler_is_gone_is_named_and_does_not_fail_the_scan(
        scripts_path, tmp_path, capsys):
    """Found 2026-12-26: nine entries judged handlers that earlier releases had removed."""
    mod = _import(scripts_path)
    (tmp_path / "mod.py").write_text(SILENT)
    site = mod.sites([str(tmp_path)])[0]["id"]
    reviewed = tmp_path / "reviewed.yml"
    reviewed.write_text(
        "reviewed:\n"
        f"- {{id: '{site}', verdict: accepted, reason: r}}\n"
        "- {id: 'mod.py@0000000000', verdict: accepted, reason: r}\n")
    rc = mod.main(["--roots", str(tmp_path), "--reviewed", str(reviewed), "--strict"])
    out = capsys.readouterr().out
    assert rc == 0
    assert "1 reviewed entry judges a handler that is not in the scanned files any more" in out
    assert "    mod.py@0000000000\n" in out
    assert f"    {site}\n" not in out


def test_control_a_register_that_matches_the_handlers_names_no_gone_entry(
        scripts_path, tmp_path, capsys):
    mod = _import(scripts_path)
    (tmp_path / "mod.py").write_text(SILENT)
    site = mod.sites([str(tmp_path)])[0]["id"]
    reviewed = tmp_path / "reviewed.yml"
    reviewed.write_text(f"reviewed:\n- {{id: '{site}', verdict: accepted, reason: r}}\n")
    assert mod.main(["--roots", str(tmp_path), "--reviewed", str(reviewed), "--strict"]) == 0
    assert "not in the scanned files any more" not in capsys.readouterr().out
