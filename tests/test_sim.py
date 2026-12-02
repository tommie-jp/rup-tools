"""`rup sim` end to end, as a separate process, in real time."""
import os
import signal
import socket
import struct
import subprocess
import sys
import time
from contextlib import contextmanager, suppress

import pytest
import serial

from rup import cli

posix_only = pytest.mark.skipif(sys.platform == "win32", reason="POSIX only")


@contextmanager
def sim(*args):
    """Start `rup sim`; yield (process, port as printed on the first line)."""
    command = [sys.executable, "-m", "rup", "sim", "--lang", "en", *args]
    with subprocess.Popen(
        command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True
    ) as process:
        try:
            yield process, process.stdout.readline().split()[-1]
        finally:
            process.kill()


def exchange(port, data, until, timeout=3):
    with serial.serial_for_url(port, timeout=timeout) as s:
        s.write(data)
        return s.read_until(until)


def test_check_passes_over_tcp():
    with sim("--tcp", "0") as (_, port):
        assert port.startswith("socket://127.0.0.1:")
        assert cli.main(["check", port, "--only", "query-*"]) == 0


def test_a_second_client_gets_a_fresh_cpu():
    with sim("--tcp", "0") as (_, port):
        assert b"MOc4\r\n" in exchange(port, b"SB\r\n", b"MOc4\r\n")
        assert b"MOc4\r\n" in exchange(port, b"SB\r\n", b"MOc4\r\n")


@posix_only
def test_check_passes_over_a_pseudo_terminal():
    with sim() as (_, port):
        patterns = ["--only", "timeout-*", "--only", "full-game-black"]
        assert cli.main(["check", port, *patterns]) == 0


def test_check_catches_an_injected_fault():
    with sim("--tcp", "0", "--fault", "echo") as (_, port):
        assert cli.main(["check", port, "--only", "query-pi"]) == 1


def test_minimal_mode_answers_every_error_with_00():
    with sim("--tcp", "0", "--mode", "minimal") as (_, port):
        assert exchange(port, b"pi\r\n", b"\r\n") == b"-00\r\n"


def test_delay_holds_back_every_line():
    with sim("--tcp", "0", "--delay", "0.5") as (_, port):
        start = time.monotonic()
        assert exchange(port, b"PI\r\n", b"\r\n") == b"+PI\r\n"
        assert time.monotonic() - start >= 0.5


def test_reset_at_sends_re():
    with sim("--tcp", "0", "--reset-at", "1") as (_, port):
        assert exchange(port, b"SB\r\n", b"RE\r\n").endswith(b"RE\r\n")


@posix_only
def test_the_exchange_is_printed_and_ctrl_c_stops_it():
    with sim("--tcp", "0") as (process, port):
        exchange(port, b"PI\n", b"\r\n")
        process.send_signal(signal.SIGINT)
        out, err = process.communicate(timeout=5)

    assert r"< PI\n" in out
    assert r"> -03 bad eol\r\n" in out
    assert process.returncode == 0
    assert "Traceback" not in err


def test_quiet_hides_the_exchange():
    with sim("--tcp", "0", "--quiet") as (process, port):
        exchange(port, b"PI\r\n", b"\r\n")
        process.kill()
        assert "PI" not in process.stdout.read()


def flood(write):
    """Send many queries without reading any answer."""
    for _ in range(300):
        write(b"CA\r\n" * 1000)


def test_a_tcp_client_that_never_reads_does_not_stop_the_simulator():
    with sim("--tcp", "0", "--quiet") as (_, port):
        with serial.serial_for_url(port, write_timeout=10) as s:
            flood(s.write)
        assert exchange(port, b"PI\r\n", b"\r\n") == b"+PI\r\n"


@posix_only
def test_a_pty_host_that_never_reads_does_not_stop_the_simulator():
    with sim("--quiet") as (_, port):
        with serial.Serial(port, write_timeout=10) as s:
            flood(s.write)
        with serial.Serial(port, timeout=0.5) as s:
            while s.read(4096):
                pass
            s.write(b"PI\r\n")
            assert s.read_until(b"\r\n") == b"+PI\r\n"


@posix_only
def test_a_client_that_resets_the_connection_does_not_stop_the_simulator():
    with sim("--tcp", "0") as (_, port):
        host, number = port.removeprefix("socket://").split(":")
        with socket.create_connection((host, int(number))) as s:
            # Linger 0: close with RST
            s.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("ii", 1, 0))
            s.sendall(b"CA\r\n" * 100)
        assert exchange(port, b"PI\r\n", b"\r\n") == b"+PI\r\n"


@posix_only
def test_a_closed_stdout_ends_it_quietly():
    with sim("--tcp", "0") as (process, port):
        process.stdout.close()
        with suppress(serial.SerialException):  # it may stop before it answers
            exchange(port, b"PI\r\n", b"\r\n")
        assert process.wait(5) == 0
        assert process.stderr.read() == ""


@pytest.mark.parametrize(
    "args",
    [
        ["--tcp", "nonsense"],
        ["--tcp", "99999"],
        ["--think", "-1"],
        ["--delay", "nan"],
        ["--reset-at", "0"],
        ["--mode", "minimal", "--desync-at", "3"],  # BO is needed to recover
    ],
)
def test_bad_arguments_exit_2(args, capsys):
    with pytest.raises(SystemExit) as e:
        cli.main(["sim", *args])

    assert e.value.code == 2
    assert "error" in capsys.readouterr().err


def test_port_in_use_exits_2(capsys):
    with sim("--tcp", "0") as (_, port):
        number = port.rsplit(":", 1)[1]
        assert cli.main(["sim", "--tcp", number, "--lang", "en"]) == 2

    assert "cannot open" in capsys.readouterr().err


@posix_only
def test_pseudo_terminal_is_raw_so_line_endings_survive():
    with sim() as (_, port):
        fd = os.open(port, os.O_RDWR | os.O_NOCTTY)
        try:
            os.write(fd, b"PI\r\n")
            assert os.read(fd, 100) == b"+PI\r\n"
        finally:
            os.close(fd)
