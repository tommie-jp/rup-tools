"""Byte links to a CPU: a real port (pyserial), or the model CPU in memory.

A link has `write`, `read`, `sleep` and `now` (seconds). `read` returns whatever
has arrived, or b"" after a short wait, so callers loop until their own deadline.
"""
import time

import serial

POLL_S = 0.02
WRITE_TIMEOUT_S = 5


class LinkError(Exception):
    """The link cannot be opened, or it broke."""


class SerialLink:
    """A serial port, or any pyserial URL such as socket://host:port."""

    def __init__(self, port, baud):
        self.is_network = port.startswith(("socket://", "rfc2217://"))
        try:
            self._port = serial.serial_for_url(
                port, baudrate=baud, timeout=POLL_S, write_timeout=WRITE_TIMEOUT_S
            )
        except (OSError, ValueError) as e:
            raise LinkError(str(e)) from e

    def write(self, data):
        """Send `data` in one write, and wait until it has left."""
        try:
            self._port.write(data)
            self._port.flush()
        except Exception as e:  # flush raises termios.error, which is no OSError
            raise LinkError(str(e)) from e

    def read(self):
        try:
            return self._port.read(max(1, self._port.in_waiting))
        except Exception as e:  # pyserial lets several types through on unplugging
            raise LinkError(str(e)) from e

    def sleep(self, seconds):
        time.sleep(seconds)

    def now(self):
        return time.monotonic()

    def close(self):
        self._port.close()


class ModelLink:
    """The in-memory model CPU, with simulated time."""

    is_network = False

    def __init__(self, cpu):
        self._cpu = cpu
        self._now = 0.0
        self._last_rx = 0.0

    def write(self, data):
        self._cpu.rx(data)
        self._last_rx = self._now

    def read(self):
        if not self._cpu.out:
            self.sleep(POLL_S)
        data = b"".join(self._cpu.out)
        self._cpu.out.clear()
        return data

    def sleep(self, seconds):
        self._now += seconds
        self._cpu.idle((self._now - self._last_rx) * 1000)

    def now(self):
        return self._now
