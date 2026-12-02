"""Behaviour of the model CPU that `rup sim` exposes: thinking, RE, RS."""
from rup.model_cpu import Cpu
from rup.reversi import INITIAL, play


def talk(cpu, *lines):
    """Send lines; return what came back, without the optional ST, NC, BS and acks."""
    cpu.rx("".join(line + "\r\n" for line in lines).encode())
    got = b"".join(cpu.out).decode().split("\r\n")[:-1]
    cpu.out.clear()
    return [g for g in got if g[:2] not in ("ST", "NC", "BS") and g[0] != "+"]


def test_full_cpu_reports_its_board_after_a_move():
    cpu = Cpu("full")

    cpu.rx(b"SB\r\n")

    assert b"BS" + play(INITIAL, "c4", "1").encode() + b"\r\n" in cpu.out


def test_thinking_takes_time_and_queries_are_answered_meanwhile():
    cpu = Cpu("full", think_ms=500)

    assert talk(cpu, "SB") == []
    cpu.advance(499)
    cpu.rx(b"PI\r\n")
    assert cpu.out[-1] == b"+PI\r\n"
    assert talk(cpu) == []
    cpu.advance(1)
    assert talk(cpu) == ["MOc4"]


def test_the_end_of_the_game_cancels_thinking():
    cpu = Cpu("full", think_ms=500)

    talk(cpu, "SB", "ED")
    cpu.advance(1000)

    assert talk(cpu) == []


def test_reset_forgets_the_game_and_sends_re_once():
    cpu = Cpu("full", reset_at=2)

    assert talk(cpu, "SB") == ["MOc4"]
    assert talk(cpu, "MOc3") == ["RE"]
    # In IDLE now, so a move alone means nothing (12)
    assert talk(cpu, "MOc3") == ["-06 bad state"]
    # The position, the colour, and the last move restore the game
    before = play(INITIAL, "c4", "1")
    assert talk(cpu, "BO" + INITIAL, "SB") == ["MOc4"]
    assert talk(cpu, "ED", "BO" + before, "SB")[0].startswith("MO")


def test_desync_asks_for_a_resync_until_the_board_arrives():
    cpu = Cpu("full", desync_at=1)

    assert talk(cpu, "SW", "MOf5") == ["RS"]
    assert talk(cpu, "MOf5") == ["RS"]
    assert talk(cpu, "BO" + INITIAL, "MOf5") == ["MOd6"]


def test_resync_accepts_the_position_after_the_move_too():
    # "The current position" (13.1) can be read either way.
    cpu = Cpu("full", desync_at=1)

    talk(cpu, "SW", "MOf5")

    assert talk(cpu, "BO" + play(INITIAL, "f5", "1"), "MOf5") == ["MOd6"]


def test_a_new_game_clears_a_pending_resync():
    cpu = Cpu("full", desync_at=1)

    talk(cpu, "SW", "MOf5")

    assert talk(cpu, "ED", "SW", "MOf5") == ["MOd6"]


def test_inter_character_timeout_can_be_turned_off_for_networks():
    cpu = Cpu("full", is_uart=False)

    cpu.rx(b"P")
    cpu.advance(1000)
    cpu.rx(b"I\r\n")

    assert cpu.out == [b"+PI\r\n"]


def test_the_end_of_a_game_clears_a_pending_resync():
    cpu = Cpu("full", desync_at=1)
    only_g2 = "0" * 12 + "12" + "0" * 50

    talk(cpu, "SW", "MOf5", "EB")

    assert talk(cpu, "BO" + only_g2, "SB") == ["MOg2"]


def test_an_endless_line_is_refused_once_and_not_stored():
    cpu = Cpu("full", is_uart=False)

    cpu.rx(b"A" * 100_000)

    assert len(cpu.out) == 1 and cpu.out[0].startswith(b"-00")
    assert len(cpu.buf) == 0
    cpu.out.clear()
    assert talk(cpu, "", "pi") == ["-02 lowercase"]
