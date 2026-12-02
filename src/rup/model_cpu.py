"""In-memory model CPU that speaks RUP v0.2.

mode: "full" or "minimal" (every error is -00, no BO).
fault: None, or one of FAULTS (deliberate violations).
think_ms: time from the host's move to the CPU's own.
reset_at: instead of playing its Nth move, lose the game and send RE (once).
desync_at: on the host's Nth move, lose the board and send RS (once).
is_uart: False on a network, where the inter-character timeout does not apply (6).

Time only passes when `advance` is called.
"""
import re

from rup.reversi import INITIAL, flips, index, legal, play


MODES = ("full", "minimal")
FAULTS = ("echo", "accept-lf", "no-legality")
INTER_CHARACTER_MS = 100
MAX_LINE = 256  # far above the longest command (BO, 68 bytes)
EMPTY = "0" * 64


class Cpu:
    def __init__(
        self,
        mode,
        fault=None,
        *,
        think_ms=0,
        reset_at=None,
        desync_at=None,
        is_uart=True,
    ):
        self.full = mode == "full"
        self.fault = fault
        self.think_ms = think_ms
        self.moves_until_reset = reset_at
        self.moves_until_desync = desync_at
        self.has_char_timeout = self.full and is_uart
        self.gap_ms = 0        # since the last byte received
        self.think_left = 0    # while state is THINK
        self.wants_board = False  # sent RS, waiting for BO
        self.was_synced = False   # got that BO; the last move comes again
        self.out = []          # raw bytes sent
        self.buf = bytearray()
        self.prev_cr = False
        self.skip = False
        self.state = "IDLE"
        self.pending = None
        self.board = INITIAL
        self.me = "1"

    # -- output ---------------------------------------------------------
    def tx(self, s):
        self.out.append((s + "\r\n").encode("latin-1"))

    def error(self, code, reason):
        self.tx("-" + code + " " + reason if self.full else "-00")

    def ca(self):
        base = "PI VE CA SB SW MO PA EB EW ED"
        return base + (" BO XI" if self.full else "")

    # -- framing (5.2) ----------------------------------------------------
    def rx(self, data):
        self.gap_ms = 0
        for b in data:
            if self.fault == "echo":
                self.out.append(bytes([b]))
            if self.skip:
                if b == 0x0A:
                    self.reset()
                continue
            if self.fault == "accept-lf" and b == 0x0A and not self.prev_cr:
                self.dispatch()
                continue
            if self.prev_cr:
                if b == 0x0A:
                    self.dispatch()
                else:
                    self.violate("03", "bad eol", b)
                continue
            if b == 0x0D:
                self.prev_cr = True
            elif b == 0x0A:
                self.violate("03", "bad eol", b)
            elif not 0x20 <= b <= 0x7E:
                self.violate("07", "bad char", b)
            elif len(self.buf) == MAX_LINE:
                self.violate("00", "too long", b)
            else:
                self.buf.append(b)

    def violate(self, code, reason, b):
        self.error(code, reason)
        if b == 0x0A:
            self.reset()
        else:
            self.buf.clear()
            self.prev_cr = False
            self.skip = True

    def reset(self):
        self.buf.clear()
        self.prev_cr = False
        self.skip = False

    def advance(self, ms):
        """Let time pass: inter-character timeout, and thinking."""
        self.gap_ms += ms
        in_line = (self.buf or self.prev_cr) and not self.skip
        if self.has_char_timeout and in_line and self.gap_ms >= INTER_CHARACTER_MS:
            self.buf.clear()
            self.prev_cr = False
            self.skip = True
        if self.state == "THINK":
            self.think_left -= ms
            if self.think_left <= 0:
                self.move()

    # -- commands -------------------------------------------------------
    def dispatch(self):
        line = self.buf.decode("latin-1")
        self.reset()
        if not line:
            return
        head = line[:2]
        if any(c.islower() for c in head):
            return self.error("02", "lowercase")
        if len(line) < 2 or not re.fullmatch("[A-Z]{2}", head):
            return self.error("01", "unknown")
        if head == "PI":
            return self.tx("+PI")
        if head == "VE":
            return self.tx("+VE02model" if self.full else "+VE02")
        if head == "CA":
            return self.tx("+CA " + self.ca())
        if head[0] == "X":
            if head == "XI" and self.full:
                self.tx("+XI pf=model")
            return
        if head not in ("SB", "SW", "MO", "PA", "BO", "EB", "EW", "ED"):
            return self.error("01", "unknown")
        if head == "BO" and not self.full:
            return
        handler = getattr(self, "on_" + head.lower(), None) or self.on_end
        handler(line)

    def bad_state(self):
        if self.full:
            self.error("06", "bad state")

    def ack(self, head):
        if self.full:
            self.tx("+" + head)

    def start(self, me):
        self.board = self.pending or INITIAL
        self.pending = None
        self.me = me
        self.wants_board = self.was_synced = False

    def on_sb(self, line):
        if self.state != "IDLE":
            return self.bad_state()
        self.ack("SB")
        self.start("1")
        self.think()

    def on_sw(self, line):
        if self.state != "IDLE":
            return self.bad_state()
        self.ack("SW")
        self.start("2")
        self.state = "WAIT"

    def on_bo(self, line):
        # In a game, BO is only accepted in answer to RS (11)
        if self.state != "IDLE" and not self.wants_board:
            return self.bad_state()
        if not re.fullmatch("BO[012]{64}", line):
            return self.error("00", "bad board")
        if self.wants_board:
            self.board = line[2:]
            self.wants_board, self.was_synced = False, True
        else:
            self.pending = line[2:]
        self.ack("BO")

    def on_mo(self, line):
        if self.state != "WAIT":
            return self.bad_state()
        if not re.fullmatch("MO[a-h][1-8]", line):
            return self.error("04", "bad coord")
        if self.lost_the_board():
            return self.tx("RS")
        opp = "2" if self.me == "1" else "1"
        was_synced, self.was_synced = self.was_synced, False
        if was_synced and self.board[index(line[2:])] == opp:
            return self.think()  # the BO after RS already included this move
        if self.fault != "no-legality" and not flips(self.board, index(line[2:]), opp):
            return self.error("05", "illegal move")
        if flips(self.board, index(line[2:]), opp):
            self.board = play(self.board, line[2:], opp)
        self.think()

    def lost_the_board(self):
        """Count a move of the host; True while the board is unknown (13.1)."""
        if self.moves_until_desync:
            self.moves_until_desync -= 1
            if self.moves_until_desync == 0:
                self.board = EMPTY
                self.wants_board = True
        return self.wants_board

    def on_pa(self, line):
        if self.state != "WAIT":
            return self.bad_state()
        if self.wants_board:
            return self.tx("RS")
        self.was_synced = False
        self.think()

    def on_end(self, line):
        if self.state == "IDLE":
            return self.bad_state()
        self.state = "IDLE"
        self.wants_board = self.was_synced = False

    def think(self):
        if self.full:
            self.tx("ST d=1")
        self.state = "THINK"
        self.think_left = self.think_ms
        if self.think_ms == 0:
            self.move()

    def restart(self):
        """Lose everything, as on a power cut, and report for duty (13)."""
        self.reset()
        self.state = "IDLE"
        self.board, self.pending = INITIAL, None
        self.wants_board = self.was_synced = False
        self.tx("RE")

    def move(self):
        if self.moves_until_reset:
            self.moves_until_reset -= 1
            if self.moves_until_reset == 0:
                return self.restart()
        moves = legal(self.board, self.me)
        if moves:
            self.board = play(self.board, moves[0], self.me)
            self.tx("MO" + moves[0])
        else:
            self.tx("PA")
        if self.full:
            self.tx("NC1,1")
            self.tx("BS" + self.board)
        self.state = "WAIT"
