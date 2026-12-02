"""Serve the model CPU in real time, over a pseudo terminal or TCP."""
import contextlib
import os
import select
import socket
import time
from collections import deque

from rup.report import printable

POLL_S = 0.01
ACCEPT_POLL_S = 0.5  # on Windows, Ctrl-C does not interrupt a blocking accept
CHUNK = 4096
MAX_UNSENT = 65536


class ExchangeLog:
    """Print what goes over the link: "<" to the CPU, ">" from it."""

    def __init__(self):
        self._start = time.monotonic()

    def __call__(self, direction, data):
        elapsed = time.monotonic() - self._start
        for part in data.splitlines(keepends=True):
            print(f"{elapsed:9.3f} {direction} {printable(part)}", flush=True)


def serve(cpu, fd, recv, send, *, delay_s=0, log=None, should_stop=lambda: False):
    """Connect `cpu` to `fd` until the peer leaves or `should_stop` says so.

    `fd` must be non-blocking, and `send` returns how many bytes it took. If the
    peer does not read, whole lines are lost, as on a UART; the CPU never waits.
    """
    delayed = deque()  # (when to send, bytes)
    unsent = bytearray()
    last = time.monotonic()
    while not should_stop():
        readable, writable, _ = select.select([fd], [fd] if unsent else [], [], POLL_S)
        now = time.monotonic()
        cpu.advance((now - last) * 1000)
        last = now
        if writable:
            del unsent[: send(bytes(unsent))]
        if readable:
            data = recv(CHUNK)
            if not data:
                return
            if log:
                log("<", data)
            cpu.rx(data)
        if cpu.out:
            if len(unsent) + sum(len(d) for _, d in delayed) < MAX_UNSENT:
                delayed.append((now + delay_s, b"".join(cpu.out)))
            cpu.out.clear()
        while delayed and delayed[0][0] <= now:
            data = delayed.popleft()[1]
            unsent += data
            if log:
                log(">", data)


def serve_pty(cpu, announce, delay_s=0, log=None):
    """Serve one CPU on a pseudo terminal; it lives on when a host disconnects."""
    import tty  # POSIX only

    master, slave = os.openpty()
    try:
        # Raw, so that the terminal layer neither echoes nor rewrites CR and LF.
        # Keeping `slave` open here keeps `master` usable between hosts.
        tty.setraw(slave)
        os.set_blocking(master, False)
        announce("sim_ready", port=os.ttyname(slave))
        serve(
            cpu,
            master,
            lambda size: os.read(master, size),
            lambda data: os.write(master, data),
            delay_s=delay_s,
            log=log,
        )
    finally:
        os.close(master)
        os.close(slave)


class PeerGone(Exception):
    """The connection failed; other OSErrors, such as a closed stdout, are not this."""


def peer_call(call):
    def wrapped(argument):
        try:
            return call(argument)
        except OSError as e:
            raise PeerGone from e

    return wrapped


def serve_tcp(new_cpu, address, announce, delay_s=0, log=None):
    """Serve one host at a time on TCP, each with a fresh CPU."""
    with socket.create_server(address) as server:
        server.settimeout(ACCEPT_POLL_S)
        host, port = server.getsockname()[:2]
        announce("sim_ready", port=f"socket://{host}:{port}")
        while True:
            try:
                conn, peer = server.accept()
            except TimeoutError:
                continue
            announce("connected", peer="{}:{}".format(*peer))
            with conn:
                conn.setblocking(False)
                with contextlib.suppress(PeerGone):
                    serve(
                        new_cpu(),
                        conn,
                        peer_call(conn.recv),
                        peer_call(conn.send),
                        delay_s=delay_s,
                        log=log,
                    )
            announce("disconnected")
