"""The conformance runner against the in-memory model CPU (simulated time)."""
import pytest

from rup.link import ModelLink
from rup.model_cpu import Cpu
from rup.runner import Runner, load_vectors


def run(cpu, only=()):
    return {r.id: r for r in Runner(ModelLink(cpu), load_vectors(), only).run()}


def ids(results, status):
    return {r.id for r in results.values() if r.status == status}


def test_full_cpu_passes_everything_it_supports():
    results = run(Cpu("full"))

    assert ids(results, "fail") == set()
    assert ids(results, "skip") == {"x-xb"}
    assert all(not r.notes for r in results.values())


def test_minimal_cpu_misses_only_a_recommendation():
    results = run(Cpu("minimal"))

    assert ids(results, "fail") == {"timeout-inter-character"}
    assert results["timeout-inter-character"].level == "recommended"
    assert len(ids(results, "skip")) == 6


@pytest.mark.parametrize(
    ("fault", "caught_by"),
    [
        ("echo", "query-pi"),
        ("accept-lf", "eol-lf-only"),
        ("no-legality", "move-illegal"),
    ],
)
def test_faulty_cpu_is_caught(fault, caught_by):
    assert caught_by in ids(run(Cpu("full", fault)), "fail")


def test_a_failure_keeps_the_exchange_that_led_to_it():
    result = run(Cpu("full", "accept-lf"), ["eol-lf-only"])["eol-lf-only"]

    assert ("<", b"PI\n") in result.trace
    assert (">", b"+PI\r\n") in result.trace


def test_only_selects_cases_by_pattern():
    assert set(run(Cpu("full"), ["query-*", "full-game-black"])) == {
        "query-pi",
        "query-ve-format",
        "query-ca-format",
        "query-back-to-back",
        "full-game-black",
    }


def test_a_less_specific_error_code_is_only_a_note():
    class VagueCpu(Cpu):
        def error(self, code, reason):
            self.tx("-30 " + reason)

    result = run(VagueCpu("full"), ["cmd-unknown"])["cmd-unknown"]

    assert result.status == "pass"
    assert [n.key for n in result.notes] == ["error_code"]


def test_inter_character_timeout_is_skipped_on_network_links():
    link = ModelLink(Cpu("minimal"))
    link.is_network = True

    (result,) = Runner(link, load_vectors(), ["timeout-*"]).run()

    assert result.status == "skip"


# -- tests written as code -------------------------------------------------


def test_missing_mandatory_command_in_ca_is_caught():
    class Cpu2(Cpu):
        def ca(self):
            return "PI VE CA SB SW MO EB EW"

    result = run(Cpu2("full"), ["ca-*"])["ca-required-commands"]

    assert result.status == "fail"
    assert result.reason.params["missing"] == "ED PA"


def test_ca_metadata_after_a_colon_is_ignored():
    class Cpu2(Cpu):
        def ca(self):
            return "PI VE:2 CA SB SW MO PA EB EW ED"

    assert run(Cpu2("full"), ["ca-*"])["ca-required-commands"].status == "pass"


def moving(third_move):
    """A CPU whose third move in a game is replaced by the given line."""

    class OddCpu(Cpu):
        def start(self, me):
            super().start(me)
            self.count = 0

        def think(self):
            self.count += 1
            if self.count == 3:
                self.tx(third_move)
                self.state = "IDLE" if third_move == "EN" else "WAIT"
            else:
                super().think()

    return OddCpu("full")


@pytest.mark.parametrize("colour", ["black", "white"])
def test_illegal_move_in_a_full_game_is_caught(colour):
    name = "full-game-" + colour
    result = run(moving("MOd4"), [name])[name]

    assert result.status == "fail"
    assert result.reason.key == "illegal_move"


def test_resigning_ends_the_game_with_a_note():
    result = run(moving("EN"), ["full-game-black"])["full-game-black"]

    assert result.status == "pass"
    assert [n.key for n in result.notes] == ["resigned"]


def test_passing_with_legal_moves_is_only_a_note():
    # The specification leaves this open, so it must not be a violation.
    class PassingCpu(Cpu):
        def think(self):
            self.tx("PA")
            self.state = "WAIT"

    result = run(PassingCpu("full"), ["full-game-black"])["full-game-black"]

    assert result.status == "pass"
    assert {n.key for n in result.notes} == {"needless_pass"}


def test_a_second_move_in_a_row_is_caught_even_if_it_would_be_legal_later():
    class EagerCpu(Cpu):
        def think(self):
            super().think()
            self.tx("MOa1")

    result = run(EagerCpu("full"), ["full-game-black"])["full-game-black"]

    assert result.status == "fail"
    assert result.reason.key == "not_silent"


def test_a_cpu_that_reports_its_board_all_the_time_conforms():
    class ChattyCpu(Cpu):
        def advance(self, ms):
            super().advance(ms)
            self.tx("BS" + self.board)

    assert ids(run(ChattyCpu("full")), "fail") == set()
