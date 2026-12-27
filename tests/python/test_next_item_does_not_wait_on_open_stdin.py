"""next_item.py must not wait for good on a stdin that stays open (v0.339.10).

Until v0.339.10 the script read stdin to end of file whenever stdin was not a terminal. A hook
pipes its text and closes the pipe, so that returned. Run by hand inside a Claude Code tool command
that contains a heredoc, stdin is a socket that never reaches end of file, and the script waited
until it was stopped (dogfood 2026-12-27: over two minutes). hooks/preflight.sh had the same wait
until 0.316.3.

The first two tests hold a pipe's write end open, which is the same condition, and require an
answer inside a bound. The third requires that text a hook does pipe in is still read whole.
"""

import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "plugins" / "mycelium" / "scripts" / "next_item.py"
BOUND = 20  # seconds; the script's own wait is 3, the rest is start-up on a slow runner


def _run_with_open_stdin(tmp_path, *flags):
    (tmp_path / ".claude").mkdir(exist_ok=True)
    read_end, write_end = os.pipe()
    try:
        started = time.monotonic()
        proc = subprocess.run(
            [sys.executable, str(SCRIPT), "--project-dir", str(tmp_path), *flags],
            stdin=read_end, capture_output=True, text=True, timeout=BOUND, check=False,
        )
        return proc, time.monotonic() - started
    finally:
        os.close(read_end)
        os.close(write_end)


def test_the_item_is_printed_when_stdin_stays_open(tmp_path):
    proc, took = _run_with_open_stdin(tmp_path)
    assert proc.returncode == 0, proc.stderr
    assert took < BOUND
    assert "standard input stayed open" in proc.stderr, (
        "the wait was cut short without saying so; a person who piped text in slowly could not tell"
    )


def test_the_prompt_line_is_printed_when_stdin_stays_open(tmp_path):
    proc, took = _run_with_open_stdin(tmp_path, "--prompt-line")
    assert proc.returncode == 0, proc.stderr
    assert took < BOUND


def test_text_piped_in_and_closed_is_read_whole():
    code = (
        "import sys; sys.path.insert(0, sys.argv[1]); import next_item; "
        "sys.stdout.write(next_item._read_stdin())"
    )
    text = "first line\n" + ("x" * 200_000) + "\nlast line\n"
    proc = subprocess.run(
        [sys.executable, "-c", code, str(SCRIPT.parent)],
        input=text, capture_output=True, text=True, timeout=BOUND, check=False,
    )
    assert proc.returncode == 0, proc.stderr
    assert proc.stdout == text
    assert proc.stderr == ""
