"""Tests that the vectors cannot express, because what to send depends on the CPU."""
import random
import re

from rup.reversi import INITIAL, legal, play
from rup.session import Fail, Message

MANDATORY = ("PI", "VE", "CA", "SB", "SW", "MO", "PA", "EB", "EW", "ED")
BLACK, WHITE = "1", "2"
MOVE_TIMEOUT_S = 30
REPLY_TIMEOUT_S = 1
EXTRA_LINE_S = 0.05  # how long to look for a second move before the host replies
SEED = 1  # the same host moves every time, as long as the CPU repeats its own


def query_ca(session):
    """Return the mnemonics listed in +CA; empty if there is no usable answer."""
    session.send(b"CA\r\n")
    line = session.next_line(REPLY_TIMEOUT_S)
    if line is None or not line.startswith("+CA "):
        return frozenset()
    return frozenset(token.split(":")[0] for token in line[4:].split())


def check_required_commands(session):
    missing = set(MANDATORY) - query_ca(session)
    if missing:
        raise Fail("ca_missing", missing=" ".join(sorted(missing)))
    return []


def play_full_game(session, cpu):
    """Play random legal moves against the CPU, which has the colour `cpu`."""
    rng = random.Random(SEED)
    notes = []
    board, turn, passes = INITIAL, BLACK, 0
    session.send(b"SB\r\n" if cpu == BLACK else b"SW\r\n")
    # Two passes in a row with moves left: a CPU that always passes. Stop there.
    while passes < 2 and (legal(board, BLACK) or legal(board, WHITE)):
        moves = legal(board, turn)
        if turn == cpu:
            move = _cpu_move(session, moves)
            if move == "EN":
                return [*notes, Message("resigned")]
            if move == "PA" and moves and not notes:
                notes = [Message("needless_pass", {"legal": " ".join(moves)})]
        else:
            session.expect_silence(EXTRA_LINE_S)
            move = rng.choice(moves) if moves else "PA"
            session.send(b"PA\r\n" if move == "PA" else f"MO{move}\r\n".encode())
        if move == "PA":
            passes += 1
        else:
            board, passes = play(board, move, turn), 0
        turn = WHITE if turn == BLACK else BLACK
    _finish(session, board)
    return notes


def _cpu_move(session, moves):
    line = session.next_line(MOVE_TIMEOUT_S)
    if line is None:
        raise Fail("no_move", seconds=MOVE_TIMEOUT_S)
    if line in ("PA", "EN"):
        return line
    if not re.fullmatch("MO[a-h][1-8]", line):
        raise Fail("not_a_move", got=line)
    if line[2:] not in moves:
        raise Fail("illegal_move", got=line, legal=" ".join(moves) or "-")
    return line[2:]


def _finish(session, board):
    """Announce the result, and check that the CPU still answers."""
    black, white = board.count(BLACK), board.count(WHITE)
    result = b"EB" if black > white else b"EW" if white > black else b"ED"
    session.send(result + b"\r\n")
    session.send(b"PI\r\n")
    # The CPU may have passed before it saw the result, or may answer it with -06.
    line = session.next_line(REPLY_TIMEOUT_S, ["^PA$", "^-(06|00)( [ -~]{0,64})?$"])
    if line != "+PI":
        raise Fail("dead_after_game", got=line)


CODE_CASES = (
    {
        "id": "ca-required-commands",
        "ref": "7.2 #11",
        "level": "required",
        "title": {
            "en": "+CA lists every mandatory command",
            "ja": "+CA に必須のコマンドがそろっている",
        },
        "run": check_required_commands,
    },
    {
        "id": "full-game-black",
        "ref": "7.2 #1",
        "level": "required",
        "title": {
            "en": "Every move in a full game is legal (CPU plays black)",
            "ja": "1 局を通して、着手がすべて合法手（CPU が黒）",
        },
        "run": lambda session: play_full_game(session, BLACK),
    },
    {
        "id": "full-game-white",
        "ref": "7.2 #1",
        "level": "required",
        "title": {
            "en": "Every move in a full game is legal (CPU plays white)",
            "ja": "1 局を通して、着手がすべて合法手（CPU が白）",
        },
        "run": lambda session: play_full_game(session, WHITE),
    },
)
