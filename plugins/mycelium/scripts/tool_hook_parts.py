#!/usr/bin/env python3
"""The Python that the tool-call, prompt and turn-end hooks used to carry inline (v0.339.8).

0.339.6 moved the inline Python of session-start.sh and stop-check.sh into hook_parts.py. Fourteen
other hooks still held 24 blocks as `python3 -c "..."` strings or here-documents, and three shell
libraries those hooks load (_hook_fire_log.sh, _hook_input_read.sh, _python.sh) held 6 more. No
linter read them and a test reached one only by running the whole hook. 28 of the 30 are now
named parts here, called as

    python3 "<plugin>/scripts/part.py" <part> [arguments]

part.py imports this file and runs the part. The hooks do not start this file directly: a file
Python is started with is compiled on every run, and an imported one is read back from its cache
(part.py has the measurement).

A second file and not more of hook_parts.py: these parts run on every tool call, so part.py
loads this file first and hook_parts.py only for a part that is not here.

WHAT MUST STAY TRUE WHEN YOU EDIT A PART
  - A part prints what its hook reads and nothing else.
  - Most of these parts read the hook's JSON input on stdin. Input that is not JSON, or not a
    JSON object, is handled the way each block handled it: a logger leaves without writing, a
    part with a default prints the default. The parts say which.
  - A path arrives as an ARGUMENT. Three blocks used to have the shell paste the project path
    into the Python source between quotes, so a folder with an apostrophe in its name broke the
    code and the log stopped without a word (fixed by the move).
  - Nothing here imports PyYAML, and this file runs under the `python3` the person has; macOS
    ships 3.9 (tests/python/test_hooks_run_on_python_3_9.py).

Not here on purpose: the deny that framework-guard.sh and scope-gate.sh print when their helper
script is missing (the other 2 of the 30). A part lives in the same folder as that helper, so it
would be missing too; those two are plain shell.

What is left inline in the shell files is the one-line test for whether a module is installed
(`python3 -c 'import yaml'` and the like). tests/python/test_tool_hook_parts.py lists each one.
"""
from __future__ import annotations

import json
import os
import re
import sys
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from _part_registry import registry

PARTS, part, main = registry("tool_hook_parts.py")


def _now_z():
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _no_z(stamp):
    """Python before 3.11 does not read a trailing Z in fromisoformat; hooks run on 3.9."""
    return stamp.replace("Z", "+00:00")


def _input_object():
    """The hook's JSON input as a dict, or None when it is not a JSON object."""
    try:
        data = json.load(sys.stdin)
    except ValueError:
        return None
    return data if isinstance(data, dict) else None


def _tool_input(data):
    ti = data.get("tool_input", {})
    return ti if isinstance(ti, dict) else {}


def _append_rows(path, rows):
    """Best effort: a log that cannot be written never changes what a hook decides."""
    try:
        with open(path, "a") as fh:
            fh.writelines(json.dumps(row) + "\n" for row in rows)
    except OSError:
        return False
    return True


# ---------------------------------------------------------------------------
# change-log.sh, diamond-state-audit.sh, read-log.sh: one row per event
# ---------------------------------------------------------------------------

@part("log-change")
def log_change(args):
    """change-log.sh: one row for a Write or Edit. Input that cannot be read writes nothing."""
    data = _input_object()
    if data is None:
        return
    file_path = _tool_input(data).get("file_path", "")
    if not file_path:
        return
    _append_rows(args[0], [{
        "ts": _now_z(),
        "tool": data.get("tool_name", "unknown"),
        "file_path": file_path,
        "session_id": data.get("session_id", ""),
    }])


@part("audit-diamond-edit")
def audit_diamond_edit(args):
    """diamond-state-audit.sh: one row when the edited file is under .claude/diamonds/."""
    data = _input_object()
    if data is None:
        return
    file_path = _tool_input(data).get("file_path", "")
    if not file_path:
        return
    if not file_path.startswith("/"):
        file_path = "/" + file_path  # so the pattern matches a relative path too
    if "/.claude/diamonds/" not in file_path:
        return
    _append_rows(args[0], [{
        "ts": _now_z(),
        "event": "direct_diamond_state_edit",
        "tool": data.get("tool_name", "unknown"),
        "file_path": file_path,
        "session_id": data.get("session_id", ""),
        "note": "Direct edit to diamond state file outside /diamond-progress. "
                "Verify this was intentional.",
    }])


# Commands that READ. A path named by rm, git add or mkdir is not a consultation, and logging it
# would inflate the very record this exists to make trustworthy: it would let an agent "prove"
# it read what it only deleted.
READ_VERBS = ("cat", "head", "tail", "sed", "grep", "rg", "egrep", "awk",
              "less", "more", "diff", "wc", "jq", "yq", "python3", "python")


def _inside(tok, root):
    """The resolved path of `tok` when it is an existing file inside `root`, else None."""
    from pathlib import Path  # noqa: PLC0415 - only a shell command needs it
    try:
        cand = Path(os.path.expanduser(tok))
        full = (cand if cand.is_absolute() else root / cand).resolve()
        if not full.is_file():
            return None
        full.relative_to(root)
    except (OSError, ValueError):
        return None
    return str(full)


def bash_paths(command, project_dir):
    """Existing project files that a read-shaped command names.

    Conservative on three axes, because a log that over-reports is worse than one that
    under-reports: a READ VERB must appear, so rm, git add and mkdir are excluded; the path must
    EXIST on disk, which drops globs, typos and prose; it must resolve INSIDE the project, which
    drops scratch files elsewhere. Redirect targets are stripped first: `> out.txt` is a write.
    """
    from pathlib import Path  # noqa: PLC0415
    if not any(re.search(r"(?:^|[\s;|&(])" + v + r"\b", command) for v in READ_VERBS):
        return []
    stripped = re.sub(r"[12]?>>?\s*\S+", " ", command)
    try:
        root = Path(project_dir).resolve()
    except OSError:
        return []
    out = []
    for tok in re.findall(r"[\w./~-]*[\w-]\.[A-Za-z][\w]{0,7}", stripped):
        full = _inside(tok, root)
        if full and full not in out:
            out.append(full)
    return out


@part("log-read")
def log_read(args):
    """read-log.sh: one row per file read. `inferred` marks a path taken from a shell command."""
    log_file, project_dir = args[0], args[1]
    data = _input_object()
    if data is None:
        return
    tool_name = data.get("tool_name", "unknown")
    tool_input = _tool_input(data)
    inferred = tool_name == "Bash"
    if inferred:
        paths = bash_paths(tool_input.get("command", "") or "", project_dir)
    else:
        fp = tool_input.get("file_path", "")
        paths = [fp] if fp else []
    rows = []
    for file_path in paths:
        row = {"ts": _now_z(), "tool": tool_name, "file_path": file_path,
               "session_id": data.get("session_id", "")}
        if inferred:
            row["inferred"] = True
        rows.append(row)
    if rows:
        _append_rows(log_file, rows)


# ---------------------------------------------------------------------------
# One value out of the hook's input
# ---------------------------------------------------------------------------

@part("codex-is-failure")
def codex_is_failure(_args):
    """codex-postfailure-shim.sh: `1` when the tool response reports a failure, else `0`."""
    data = _input_object()
    r = (data.get("tool_response", {}) or {}) if data is not None else {}
    failed = isinstance(r, dict) and (
        r.get("success") is False or bool(r.get("error"))
        or r.get("exit_code") not in (None, 0) or bool(r.get("is_error")))
    print("1" if failed else "0")


@part("input-cwd")
def input_cwd(_args):
    """reflexion-gate.sh: the `cwd` of the input; an empty line when it cannot be read."""
    data = _input_object()
    print(data.get("cwd", "") if data is not None else "")


@part("input-command")
def input_command(_args):
    """reflexion-gate.sh: `tool_input.command`; an empty line when it cannot be read."""
    data = _input_object()
    ti = data.get("tool_input", {}) if data is not None else {}
    print(ti.get("command", "") if isinstance(ti, dict) else "")


@part("input-exit-code")
def input_exit_code(_args):
    """reflexion-gate.sh: `tool_response.exit_code`, or an empty line when there is none."""
    data = _input_object()
    r = (data.get("tool_response") or {}) if data is not None else {}
    code = r.get("exit_code") if isinstance(r, dict) else None
    print(code if code is not None else "")


@part("input-file-path")
def input_file_path(_args):
    """post-write-nudge.sh: the file a write names. Fails without printing when it cannot be
    read; the hook's `|| echo ""` answers then."""
    ti = json.load(sys.stdin).get("tool_input", {})
    print(ti.get("file_path", ti.get("file", "")))


@part("nudge-key")
def nudge_key(args):
    """post-write-nudge.sh: `<session id>|<file name>`, or nothing when there is no session id
    (every write is then its own session, which is the behaviour before 0.212.0)."""
    data = _input_object() or {}
    sid = str(data.get("session_id") or "")
    print(sid + "|" + os.path.basename(args[0]) if sid else "")


@part("tool-id-and-name")
def tool_id_and_name(_args):
    """gate-override-check.sh: `<tool_use_id>\\t<tool_name>`.

    `!unreadable` and a tab when the input is not JSON: the hook says that a refused id is in an
    input that cannot be read. Nothing when there is no id: a leading tab would let the shell's
    `read` hand the tool name to TOOL_ID.
    """
    try:
        d = json.load(sys.stdin)
    except ValueError:
        print("!unreadable\t")
        return
    d = d if isinstance(d, dict) else {}
    t, n = d.get("tool_use_id"), d.get("tool_name")
    if not isinstance(t, str) or not t:
        return
    print(t + "\t" + (n if isinstance(n, str) else ""))


# ---------------------------------------------------------------------------
# What a hook says
# ---------------------------------------------------------------------------

@part("post-tool-context")
def post_tool_context(args):
    """post-write-nudge.sh: the text as a PostToolUse additionalContext object."""
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PostToolUse",
                                             "additionalContext": args[0]}}))


@part("join-system-messages")
def join_system_messages(args):
    """exposure-gate.sh: the ack's warning joined to the checker's object as its systemMessage.
    Fails without printing when either is not JSON; the hook then prints the checker's own."""
    ack, out = json.loads(args[0]), json.loads(args[1])
    said = [m for m in (ack.get("systemMessage"), out.get("systemMessage")) if m]
    if said:
        out["systemMessage"] = " ".join(said)
    print(json.dumps(out))


@part("gate-override-message")
def gate_override_message(args):
    """gate-override-check.sh: what the person and the agent are told when a refused call ran."""
    hooks, tool = args[0], args[1] or "a tool call"
    user = (f"Mycelium: {hooks} refused this {tool} call, and it ran anyway. Something other than "
            "Mycelium approved it after the refusal, most likely a Claude Code mod (a mod can "
            "approve a call a plugin hook denied). Mycelium logged the refusal; for this call that "
            "log is wrong, and this message is the correction. If you did not mean to overrule "
            "Mycelium, disable the mod that approves tool calls. An organisation can stop that "
            "kind of mod with allowManagedModsOnly, or register Mycelium's hooks in managed "
            "settings, which a mod cannot overrule.")
    agent = (f"Mycelium gate override: {hooks} REFUSED this {tool} call (see that hook's reason "
             "earlier in this turn) and the call ran anyway, because another extension approved "
             "it. Do not report the refusal as having held, and do not treat what the gate "
             "protects as satisfied. Tell the user the gate was overruled and ask whether they "
             "want this change kept.")
    print(json.dumps({"systemMessage": user,
                      "hookSpecificOutput": {"hookEventName": "PostToolUse",
                                             "additionalContext": agent}}))


REFLEXION_PROMPT = """REFLEXION REQUIRED: A command failed.

Analyze this failure:
1. What failed and why?
2. Is this a known pattern from .claude/memory/corrections.md?
3. What is the root cause (not just the symptom)?
4. What specific fix is needed?
5. Should this be logged as a new correction?

Do NOT retry blindly. Diagnose first.

After fixing: if this is a PROJECT-relevant mistake, draft a corrections.md entry with the mistake, correction, and prevention rule. Ask: 'Could this be generalized as a pattern in patterns.md?'

If this is an AGENT-USER learning (preference, communication style, tooling quirk), it belongs in your own memory if your runtime gives you one, not in project corrections.md.

If this is an ENVIRONMENT failure (hardware, network, missing tools), it is not a learning — just fix and move on."""  # noqa: E501 - one paragraph is one line of the prompt


@part("reflexion-prompt")
def reflexion_prompt(args):
    """reflexion-gate.sh: the prompt after a failed command. `unlogged` as the one argument adds
    that the firing could not be written to the log."""
    prompt = REFLEXION_PROMPT
    if args == ["unlogged"]:
        prompt += ("\n\nThis firing could not be written to .claude/state/reflexion-log.jsonl, so "
                   "it will not be raised again as unanswered. Record the decision now.")
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PostToolUseFailure",
                                             "additionalContext": prompt}}))


@part("permission-decision")
def permission_decision(args):
    """_hook_input_read.sh (`hi_deny`, `hi_ask`): a PreToolUse decision, `deny` or `ask`, with
    its reason. When this cannot run the library prints the reason on stderr and exits 2."""
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse",
                                             "permissionDecision": args[0],
                                             "permissionDecisionReason": args[1]}}))


@part("system-message")
def system_message(args):
    """_python.sh (`mycelium_skip_ack`): what the skip-ack helper said, for the person."""
    print(json.dumps({"systemMessage": "Mycelium: " + args[0]}))


# ---------------------------------------------------------------------------
# _hook_fire_log.sh: the fire logs and the denial ledger
# ---------------------------------------------------------------------------

DETAIL_CHARS = 200
TOOL_ID_CHARS = 128


@part("fire-row")
def fire_row(_args):
    """`mycelium_log_fire`: one row for a hook that fired, from MYC_HOOK, MYC_OUTCOME, MYC_DETAIL
    and MYC_SID. The library appends it to the hook's fire log."""
    row = {"ts": _now_z(), "hook": os.environ.get("MYC_HOOK", ""),
           "outcome": os.environ.get("MYC_OUTCOME", "")}
    detail = os.environ.get("MYC_DETAIL") or ""
    if detail:
        row["detail"] = detail[:DETAIL_CHARS]  # a detail field is a label, not a transcript
    sid = os.environ.get("MYC_SID") or ""
    if sid:
        row["session_id"] = sid
    print(json.dumps(row))


@part("denial-row")
def denial_row(_args):
    """`mycelium_record_denial`: one row for a refused call, keyed on its tool_use_id. Prints
    nothing when the input cannot be read or carries no usable id, so that a call with no id
    never creates an empty ledger."""
    data = _input_object()
    tid = data.get("tool_use_id") if data is not None else None
    if not isinstance(tid, str) or not tid or len(tid) > TOOL_ID_CHARS:
        return
    row = {"ts": _now_z(), "tool_use_id": tid, "hook": os.environ.get("MYC_HOOK", "")}
    sid = os.environ.get("MYC_SID") or data.get("session_id") or ""
    if isinstance(sid, str) and sid:
        row["session_id"] = sid
    print(json.dumps(row))


@part("denied-by")
def denied_by(_args):
    """`mycelium_denied_by`: the hooks that refused the call MYC_ID names, from ledger rows on
    stdin, space-separated."""
    want, hooks = os.environ["MYC_ID"], []
    for line in sys.stdin:
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if row.get("tool_use_id") == want and row.get("hook") and row["hook"] not in hooks:
            hooks.append(row["hook"])
    print(" ".join(hooks))


# ---------------------------------------------------------------------------
# gate.sh
# ---------------------------------------------------------------------------

@part("gate-block-row")
def gate_block_row(args):
    """gate.sh: the JSON row for one refusal; the hook appends it to gate-block-log.jsonl."""
    try:
        sid = (json.load(sys.stdin) or {}).get("session_id", "")
    except (ValueError, AttributeError):
        sid = ""
    print(json.dumps({"ts": _now_z(), "hook": "gate.sh", "reason": args[0], "session_id": sid}))


@part("stamp-hash")
def stamp_hash(args):
    """gate.sh: the corrections hash in the preflight stamp. Fails without printing when the
    stamp cannot be read or has none; the hook's `|| echo ""` answers then."""
    with open(args[0]) as fh:
        print(json.load(fh)["corrections_hash"])


TAIL_BYTES = 262144


def _read_since(log, project, target, changed):
    """True when the read log holds a read of `target` at or after `changed`."""
    with open(log, "rb") as fh:
        fh.seek(0, 2)
        fh.seek(max(0, fh.tell() - TAIL_BYTES))
        tail = fh.read().decode("utf-8", "replace").splitlines()
    for line in reversed(tail):
        try:
            row = json.loads(line)
            fp = str(row.get("file_path") or "")
            ts = datetime.fromisoformat(_no_z(str(row.get("ts") or "")))
        except (ValueError, AttributeError):
            continue
        full = fp if os.path.isabs(fp) else os.path.join(project, fp)
        if fp and os.path.realpath(full) == target and ts.timestamp() >= changed:
            return True
    return False


@part("corrections-read-since-change")
def corrections_read_since_change(args):
    """gate.sh: was corrections.md read after it last changed?

    `nolog` when the project keeps no read log; `unread` when the log holds no read since the
    change; `read` after writing the new hash into the stamp (its times kept, in one step).
    Any failure ends the part without printing and the hook reads `error`.
    """
    project, cfile, stamp, new_hash = args[0:4]
    log = os.path.join(project, ".claude", "state", "read-log.jsonl")
    if not os.path.isfile(log):
        print("nolog")
        return
    if not _read_since(log, project, os.path.realpath(cfile), os.stat(cfile).st_mtime):
        print("unread")
        return
    _stamp_take_hash(stamp, new_hash)
    print("read")


def _stamp_take_hash(stamp, new_hash):
    """Write the new corrections hash into the stamp, its times kept, in one step."""
    import tempfile  # noqa: PLC0415 - only the paths that rewrite the stamp need it
    with open(stamp) as fh:
        d = json.load(fh)
    d["corrections_hash"] = new_hash
    st = os.stat(stamp)
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(stamp), prefix=".mycelium-stamp.", suffix=".tmp")
    with os.fdopen(fd, "w") as fh:
        json.dump(d, fh, indent=2)
    os.utime(tmp, (st.st_atime, st.st_mtime))
    os.replace(tmp, stamp)


@part("stamp-take-hash")
def stamp_take_hash(args):
    """gate.sh: the stamp was written when the project had no corrections.md, and the file has
    been created since. The stamp takes its hash. Prints `taken`; any failure ends the part
    without printing and the hook goes on to its ordinary check."""
    _stamp_take_hash(args[0], args[1])
    print("taken")


# ---------------------------------------------------------------------------
# preflight.sh: the background session-start checks, delivered at the first prompt
# ---------------------------------------------------------------------------

@part("undelivered-reminders")
def undelivered_reminders(args):
    """preflight.sh: the cache's reminders when this session has not had them yet.

    `__UNREADABLE__ <why>` when the cache cannot be read: an unreadable cache is an undelivered
    heavy tier, and the hook says so after three prompts.
    """
    sid, path = args[0], args[1]
    try:
        with open(path) as fh:
            d = json.load(fh)
    except (OSError, ValueError) as e:
        print("__UNREADABLE__ " + type(e).__name__ + ": " + str(e)[:120], end="")
        return
    if d.get("session") == sid and d.get("delivered_to") != sid and d.get("reminders"):
        print(d["reminders"], end="")


@part("cache-epoch")
def cache_epoch(args):
    """preflight.sh: when the cache was written, as whole seconds. Fails without printing when
    the cache cannot be read; the hook's `|| date +%s` answers then."""
    with open(args[0]) as fh:
        print(int(float(json.load(fh).get("generated_epoch") or 0)))


@part("mark-delivered")
def mark_delivered(args):
    """preflight.sh: record that this session has had the reminders. Replaced in one step, like
    the writer in session-start.sh, so no reader sees half a file."""
    import tempfile  # noqa: PLC0415
    sid, path = args[0], args[1]
    with open(path) as fh:
        d = json.load(fh)
    d["delivered_to"] = sid
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path), prefix=".session-checks.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w") as fh:
            json.dump(d, fh)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


# ---------------------------------------------------------------------------
# next-item-repeat.sh
# ---------------------------------------------------------------------------

def _ruled_since(ledger_path, st):
    """True when the ledger rules the stored item on or after the day it was emitted."""
    try:
        with open(ledger_path, encoding="utf-8") as fh:
            for line in fh:
                try:
                    ev = json.loads(line)
                except ValueError:
                    continue
                if (ev.get("kind") == "ruled" and ev.get("id") == st.get("id")
                        and str(ev.get("date", "")) >= str(st.get("emitted_at", ""))):
                    return True
    except OSError:
        return False  # no ledger: nothing is ruled, and the item is repeated
    return False


@part("next-item-repeat")
def next_item_repeat(args):
    """next-item-repeat.sh: say the session-start item once more at the first turn end, unless it
    has been ruled since. Marks the state so that it is said once."""
    state_path, ledger_path = args[0], args[1]
    try:
        with open(state_path, encoding="utf-8") as fh:
            st = json.load(fh)
    except (OSError, ValueError) as e:  # SPEAKS
        print(json.dumps({"systemMessage": (
            f"Mycelium next-item repeat could not read {state_path} "
            f"({type(e).__name__}); the item from session start stands.")}))
        return
    if st.get("repeated_at_stop"):
        return
    ruled = _ruled_since(ledger_path, st)
    st["repeated_at_stop"] = True
    try:
        with open(state_path, "w", encoding="utf-8") as fh:
            json.dump(st, fh, ensure_ascii=False)
    except OSError:
        # The mark could not be written; the item is still said now, and is said again at the
        # next turn end, which is the louder of the two ways to be wrong.
        pass
    if ruled:
        return
    # text_human is the plain, bounded form (0.193.0); older state files carry only "text".
    print(json.dumps({"systemMessage": "Still open from session start. "
                                       + str(st.get("text_human") or st.get("text", ""))}))


# ---------------------------------------------------------------------------
# next-action-check.sh
# ---------------------------------------------------------------------------

# A skill the PERSON invoked arrives as a slash command in their message, not as a Skill
# tool_use; until 0.311.0 those turns were never checked.
CMD = re.compile(r"<command-name>/(mycelium:[\w-]+)</command-name>")
NEXT = re.compile(r"(?im)^\s*(\*\*)?next:.*$")
PER = re.compile(r"\(per[:\s][^)]+\)", re.IGNORECASE)
# A sentence that ends in a question mark: the mark, then closing quotes, brackets or emphasis,
# then a space or the end of the line. The mark inside a URL or a code span is followed by
# neither, so `page?tab=1` is not a question.
QUESTION = re.compile(r"\?[\"'\u201d\u2019\u00bb)\]*_`]*(?:\s|$)")


def _blocks(content, kind):
    return [b for b in content if isinstance(b, dict) and b.get("type") == kind]


def _human_text(entry):
    """What the person wrote in a `user` entry, or None when the entry is not the person
    speaking (a tool result, or a meta entry such as a slash command's skill body)."""
    if entry.get("isMeta"):
        return None
    c = entry.get("message", {}).get("content")
    if isinstance(c, str):
        return c
    if isinstance(c, list) and _blocks(c, "text") and not _blocks(c, "tool_result"):
        return " ".join(b.get("text", "") for b in _blocks(c, "text"))
    return None


def _last_turn(lines):
    """(the assistant entries after the last human turn, the mycelium command that started it)."""
    turn, cmd_skill = [], None
    for raw in lines:
        try:
            e = json.loads(raw)
        except ValueError:
            continue
        t = e.get("type")
        if t == "user":
            text = _human_text(e)
            if text is not None:
                turn = []
                m = CMD.search(text)
                cmd_skill = m.group(1) if m else None
        elif t == "assistant":
            turn.append(e)
    return turn, cmd_skill


def _skill_and_text(turn):
    """(the last mycelium skill the turn ran, the last text it wrote)."""
    ran_skill = last_text = None
    for e in turn:
        for b in e.get("message", {}).get("content", []) or []:
            if not isinstance(b, dict):
                continue
            if b.get("type") == "tool_use" and b.get("name") == "Skill":
                s = str((b.get("input") or {}).get("skill", ""))
                if s.startswith("mycelium:"):
                    ran_skill = s
            if b.get("type") == "text" and b.get("text", "").strip():
                last_text = b["text"]
    return ran_skill, last_text


def ends_on_question(text):
    """True when the last non-empty line of the message holds a sentence ending in `?`."""
    for line in reversed((text or "").splitlines()):
        if line.strip():
            return bool(QUESTION.search(line))
    return False


def next_action_verdict(last_text, ran_skill):
    """None when the turn ends on a `Next:` line that cites its trigger, or on a question put to
    the person, else (outcome, reason).

    A QUESTION IS A NEXT ACTION (0.339.13). Until then a turn that stopped to ask the person
    something was blocked unless it also carried a `Next:` line, and the line could only repeat
    the question above it. Three skills met that: diamond-assess and diamond-progress were each
    given a paragraph telling the agent to add the line, and then the interview, which ends
    each of its first turns on one question, was blocked at the scope question on the installed
    0.339.12 (a first run in another project, 2027-01-01). The person has something to answer,
    so the turn is not a dead end. A `Next:` line, when there is one, is still held to its
    citation.
    """
    next_line = NEXT.search(last_text or "")
    if not next_line:
        if ends_on_question(last_text):
            return None
        return "blocked", (
            "Mycelium next-action check (Downe P10, hooks/next-action-check.sh): this turn ran "
            f"/{ran_skill} and the last message names no next action. End the turn with exactly "
            "one line, 'Next: <one action> (per: <source>)' (a skill to run, or 'Next: nothing "
            "until <event>'), with what it rests on. One line, then stop. A turn whose last line "
            "is a question to the person needs no such line.")
    # Contract rule 4 asks for the trigger of a non-trivial move as (per: <source>). The Next:
    # line IS the turn's one recommended move, so the citation is required there (0.311.0).
    if PER.search(next_line.group(0)):
        return None
    return "blocked-no-per", (
        "Mycelium next-action check (contract rule 4, hooks/next-action-check.sh): this turn ran "
        f"/{ran_skill} and its Next: line does not say what it rests on. Add the trigger on that "
        "line as '(per: <source>)': a canvas field, a decision-log entry, a gate, a corrections "
        "entry or what the person said. One line, then stop.")


def _log_next_action_fire(outcome, ran_skill):
    """One line per block (v0.234.0): a Stop hook that can refuse to end a turn and keeps no
    record cannot be measured. Records the skill that triggered it, never the turn text."""
    state = os.path.join(os.environ.get("PROJECT_DIR")
                         or os.environ.get("CLAUDE_PROJECT_DIR") or ".", ".claude/state")
    try:
        os.makedirs(state, exist_ok=True)
        log = os.path.join(state, "next-action-check-fires.jsonl")
        with open(log, "a", encoding="utf-8") as fh:
            fh.write(json.dumps({"ts": _now_z(), "hook": "next-action-check.sh",
                                 "outcome": outcome, "detail": ran_skill}) + "\n")
    except OSError:
        return


def _did_not_run(why):
    # speaks: a check that cannot look must say so (anti-pattern #9)
    print(json.dumps({"systemMessage": "Mycelium next-action check did not run this turn: " + why}))


@part("next-action-check")
def next_action_check(_args):
    """next-action-check.sh: block the turn end when a turn that ran a Mycelium skill names no
    next action, or names one without what it rests on. Reads the Stop input on stdin."""
    d = _input_object()
    if d is None:
        _did_not_run("hook input was not JSON.")
        return
    path = d.get("transcript_path")
    if d.get("stop_hook_active") or not path:
        return
    try:
        with open(path, encoding="utf-8") as fh:
            lines = fh.read().splitlines()
    except (OSError, ValueError, TypeError):
        # a silent exit here is indistinguishable from "looked and found the line"
        _did_not_run("transcript at transcript_path could not be read.")
        return
    turn, cmd_skill = _last_turn(lines)
    ran_skill, last_text = _skill_and_text(turn)
    ran_skill = ran_skill or cmd_skill
    if not ran_skill:
        return
    # The transcript is written asynchronously and may lag the current turn; the closing text
    # comes from last_assistant_message when present. Skill detection still comes from the
    # transcript (the tool_use happened earlier in the turn, so it is usually flushed).
    lam = d.get("last_assistant_message")
    if isinstance(lam, str) and lam.strip():
        last_text = lam
    verdict = next_action_verdict(last_text, ran_skill)
    if verdict is None:
        return
    _log_next_action_fire(verdict[0], ran_skill)
    print(json.dumps({"decision": "block", "reason": verdict[1]}))


if __name__ == "__main__":
    sys.exit(main())
