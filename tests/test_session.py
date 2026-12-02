"""Line framing and waiting, with scripted input and simulated time."""
import pytest

from rup.session import Fail, Session


class ScriptLink:
    """Delivers (time, bytes) pairs at the given simulated times."""

    is_network = False

    def __init__(self, *events):
        self.events = list(events)
        self.time = 0.0

    def now(self):
        return self.time

    def sleep(self, seconds):
        self.time += seconds

    def write(self, data):
        pass

    def read(self):
        if self.events and self.events[0][0] <= self.time:
            return self.events.pop(0)[1]
        self.time += 0.01
        return b""


def session(*events, ignore=()):
    return Session(ScriptLink(*events), ignore)


def test_a_line_split_across_reads_is_joined():
    assert session((0, b"+P"), (0.1, b"I\r"), (0.2, b"\n")).next_line(1) == "+PI"


def test_two_lines_in_one_read_come_out_in_order():
    s = session((0, b"+PI\r\n+VE02\r\n"))

    assert [s.next_line(1), s.next_line(1), s.next_line(1)] == ["+PI", "+VE02", None]


@pytest.mark.parametrize(
    ("raw", "key"),
    [
        (b"+PI\n", "bad_eol"),
        (b"+PI\r+VE02\r\n", "bad_eol"),
        (b"+PI\r\r\n", "bad_eol"),
        (b"\n", "bad_eol"),
        (b"+P\x80I\r\n", "bad_byte"),
        (b"+P\tI\r\n", "bad_byte"),
        (b"+PI", "unterminated"),
        (b"+PI\r", "unterminated"),
    ],
)
def test_bad_framing_fails(raw, key):
    with pytest.raises(Fail) as e:
        session((0, raw)).next_line(1)

    assert e.value.message.key == key


def test_ignored_lines_count_as_silence():
    session((0.1, b"ST d=1\r\n"), ignore=["^ST"]).expect_silence(0.3)


def test_a_constant_stream_of_ignored_lines_does_not_hang_or_fail():
    events = [(i * 0.01, b"T a\r\nS") for i in range(1000)]

    session((0, b"S"), *events, ignore=["^ST"]).expect_silence(0.3)


def test_a_line_that_starts_within_the_silence_is_caught():
    with pytest.raises(Fail) as e:
        session((0.29, b"M"), (0.35, b"Od3\r\n")).expect_silence(0.3)

    assert e.value.message.key == "not_silent"


def test_drain_waits_for_quiet_and_drops_partial_input():
    s = session((0, b"gar\xffbage"), (0.2, b"more"), (1, b"+PI\r\n"))

    s.drain(0.3)

    assert s.next_line(1) == "+PI"


def test_drain_gives_up_at_a_line_boundary_without_failing():
    # Draining never decides pass or fail, and BS may be sent at any time.
    events = [(i * 0.1, b"S a\r\nB") for i in range(1000)]
    s = session((0, b"B"), *events, ignore=["^BS"])

    s.drain(0.3)

    s.expect_silence(0.3)
