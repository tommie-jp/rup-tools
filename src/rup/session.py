"""Exchange RUP lines over a link: framing (5.2), waiting, and a transcript."""
import re
from collections import deque
from dataclasses import dataclass, field

CR, LF = 0x0D, 0x0A
# Extra time for a line that began before the deadline to reach its CR+LF.
# Enough for the longest line (256 bytes, +CA) at 9600 bps.
LINE_GRACE_S = 0.3
DRAIN_LIMIT_S = 3
TRACE_LENGTH = 20


@dataclass(frozen=True)
class Message:
    """Something to tell the user; `rup.report` holds the text for each key."""

    key: str
    params: dict = field(default_factory=dict)


class Fail(Exception):
    """The CPU did not do what the test requires."""

    def __init__(self, key, **params):
        super().__init__(key, params)
        self.message = Message(key, params)


class Session:
    def __init__(self, link, ignore=()):
        self._link = link
        self._ignore = [re.compile(p) for p in ignore]
        self._buf = bytearray()
        self._trace = deque(maxlen=TRACE_LENGTH)

    @property
    def trace(self):
        """The latest (direction, bytes) pairs: "<" to the CPU, ">" from it."""
        return list(self._trace)

    def send(self, data):
        self._trace.append(("<", data))
        self._link.write(data)

    def pause(self, seconds):
        self._link.sleep(seconds)

    def drain(self, quiet_s):
        """Discard input until nothing has arrived for `quiet_s`.

        Never fails: a CPU may send BS at any time. If it does not go quiet, stop
        at a line boundary, so that the next line is read from its start.
        """
        start = last = self._link.now()
        while self._link.now() - last < quiet_s:
            if self._receive():
                last = self._link.now()
            if last - start > DRAIN_LIMIT_S:
                del self._buf[: self._buf.rfind(b"\n") + 1]
                return
        self._buf.clear()

    def next_line(self, timeout_s, ignore=()):
        """Return the next line that is not ignored, or None on timeout."""
        patterns = [*self._ignore, *(re.compile(p) for p in ignore)]
        deadline = self._link.now() + timeout_s
        while True:
            line = self._pop_line()
            now = self._link.now()
            if line is not None:
                if not any(p.search(line) for p in patterns):
                    return line
                if now < deadline:
                    continue
                return None
            if now >= deadline:
                if not self._buf:
                    return None
                if now >= deadline + LINE_GRACE_S:
                    raise Fail("unterminated", got=bytes(self._buf))
            self._receive()

    def expect_silence(self, seconds, ignore=()):
        line = self.next_line(seconds, ignore)
        if line is not None:
            raise Fail("not_silent", got=line)

    def _receive(self):
        data = self._link.read()
        if not data:
            return False
        self._buf += data
        joined = b""
        if self._trace and self._trace[-1][0] == ">":
            joined = self._trace.pop()[1]
        self._trace.append((">", joined + data))
        return True

    def _pop_line(self):
        """Take one complete line off the buffer, without its CR+LF."""
        previous = None
        for i, byte in enumerate(self._buf):
            if (previous == CR) != (byte == LF):
                raise Fail("bad_eol", got=bytes(self._buf[: i + 1]))
            if byte == LF:
                line = self._buf[: i - 1].decode("ascii")
                del self._buf[: i + 1]
                return line
            if byte != CR and not 0x20 <= byte <= 0x7E:
                raise Fail("bad_byte", got=bytes(self._buf[: i + 1]), byte=byte)
            previous = byte
        return None
