"""`rup check` end to end, in real time."""
import os
import sys
import threading

import pytest
from helpers import serve, tcp_cpu

from rup import cli
from rup.model_cpu import Cpu


def check(cpu, *args):
    with tcp_cpu(cpu) as url:
        return cli.main(["check", url, *args])


def test_conforming_cpu_exits_0(capsys):
    assert check(Cpu("full"), "--only", "query-*", "--lang", "en") == 0

    out = capsys.readouterr().out
    assert "query-back-to-back" in out
    assert "0 violations" in out


def test_violation_exits_1_and_shows_the_exchange(capsys):
    args = ("--only", "eol-lf-only", "--lang", "ja")
    assert check(Cpu("full", "accept-lf"), *args) == 1

    out = capsys.readouterr().out
    assert "違反" in out
    assert "§5.2" in out
    assert r"< PI\n" in out
    assert r"> +PI\r\n" in out


def test_missing_recommendation_still_exits_0(capsys):
    args = ("--only", "move-illegal", "--lang", "en")
    assert check(Cpu("full", "no-legality"), *args) == 0

    assert "1 recommendation" in capsys.readouterr().out


def test_silent_cpu_exits_2(capsys):
    class DeadCpu(Cpu):
        def rx(self, data):
            pass

    assert check(DeadCpu("full"), "--lang", "en") == 2
    assert "no answer" in capsys.readouterr().err


def test_lost_connection_exits_2(capsys):
    class UnpluggedCpu(Cpu):
        def rx(self, data):
            raise ConnectionError("unplugged")

    assert check(UnpluggedCpu("full"), "--lang", "en") == 2
    assert "connection" in capsys.readouterr().err


@pytest.mark.parametrize("port", ["/dev/does-not-exist", "socket://", "nope://x"])
def test_port_that_cannot_be_opened_exits_2(port, capsys):
    assert cli.main(["check", port, "--lang", "en"]) == 2
    assert "cannot open" in capsys.readouterr().err


def test_pattern_that_matches_nothing_exits_2(capsys):
    assert cli.main(["check", "unused", "--only", "nope", "--lang", "en"]) == 2
    assert "nope" in capsys.readouterr().err


@pytest.mark.parametrize(
    ("env", "lang"),
    [({"LANG": "ja_JP.UTF-8"}, "ja"), ({"LC_ALL": "C", "LANG": "ja_JP.UTF-8"}, "en")],
)
def test_language_follows_the_environment(env, lang):
    assert cli.default_lang(env) == lang


@pytest.mark.skipif(sys.platform == "win32", reason="no pseudo terminals")
def test_serial_port_path(capsys):
    import tty

    master, slave = os.openpty()
    tty.setraw(slave)
    stop = threading.Event()
    thread = threading.Thread(
        target=serve,
        args=(
            Cpu("full"),
            master,
            lambda n: os.read(master, n),
            lambda data: os.write(master, data),
            stop,
        ),
        daemon=True,
    )
    thread.start()
    try:
        args = ["check", os.ttyname(slave), "--only", "timeout-*", "--only", "eol-*"]
        assert cli.main(args) == 0
    finally:
        stop.set()
        thread.join(5)
        os.close(master)
        os.close(slave)
