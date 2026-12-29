import asyncio
import json
import sys

import pytest

from gridmatch import __main__ as cli


def test_scripted_match_and_cli_limits(monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["gridmatch", "match", "0", "3", "1", "6", "4", "9", "5"])
    assert cli.main() == 0
    result = json.loads(capsys.readouterr().out)
    assert result["winner"] == "Amber" and result["board"] == "AA.JAAJ..J......"
    for invalid in [["3", "3"], ["1"] * 17, ["-1"]]:
        monkeypatch.setattr(sys, "argv", ["gridmatch", "match", *invalid])
        with pytest.raises(SystemExit) as exit_info:
            cli.main()
        assert exit_info.value.code == 2


def test_shared_terminal_loop_through_real_clients(monkeypatch, capsys):
    replies = iter(["bad", "0", "0", "2", "q"])

    async def scripted_input():
        return next(replies)

    monkeypatch.setattr(cli, "read_cell", scripted_input)
    state = asyncio.run(cli.local(None))
    assert state["board"] == "A.J" + "." * 13
    transcript = capsys.readouterr().out
    assert "Jade choose" in transcript and transcript.count("Choose an empty") == 2


def test_real_posix_terminal_quit():
    import os
    import pty
    import subprocess

    master, slave = pty.openpty()
    try:
        with subprocess.Popen(
            [sys.executable, "-m", "gridmatch", "play"],
            stdin=slave,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
        ) as child:
            try:
                os.write(master, b"q\n")
                output, _ = child.communicate(timeout=10)
            finally:
                if child.poll() is None:
                    child.kill()
                    child.wait(timeout=3)
            assert child.returncode == 0
            assert "Amber choose" in output and '"revision": 2' in output
    finally:
        os.close(slave)
        os.close(master)
