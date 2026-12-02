"""In-memory model CPU that speaks RUP v0.2.

mode: "full" or "minimal" (every error is -00, no BO).
fault: None, "echo", "accept-lf" or "no-legality" (deliberate violations).
"""
import re

from rup.reversi import INITIAL, flips, index, legal, play


class Cpu:
    def __init__(self, mode, fault=None):
        self.full = mode == "full"
        self.fault = fault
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

    def idle(self, ms):
        """Time passes with no bytes (inter-character timeout, full mode only)."""
        if self.full and ms >= 100 and (self.buf or self.prev_cr) and not self.skip:
            self.buf.clear()
            self.prev_cr = False
            self.skip = True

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
        if self.state != "IDLE":
            return self.bad_state()
        if not re.fullmatch("BO[012]{64}", line):
            return self.error("00", "bad board")
        self.pending = line[2:]
        self.ack("BO")

    def on_mo(self, line):
        if self.state != "WAIT":
            return self.bad_state()
        if not re.fullmatch("MO[a-h][1-8]", line):
            return self.error("04", "bad coord")
        opp = "2" if self.me == "1" else "1"
        if self.fault != "no-legality" and not flips(self.board, index(line[2:]), opp):
            return self.error("05", "illegal move")
        if flips(self.board, index(line[2:]), opp):
            self.board = play(self.board, line[2:], opp)
        self.think()

    def on_pa(self, line):
        if self.state != "WAIT":
            return self.bad_state()
        self.think()

    def on_end(self, line):
        if self.state == "IDLE":
            return self.bad_state()
        self.state = "IDLE"

    def think(self):
        if self.full:
            self.tx("ST d=1")
        moves = legal(self.board, self.me)
        if moves:
            self.board = play(self.board, moves[0], self.me)
            self.tx("MO" + moves[0])
        else:
            self.tx("PA")
        if self.full:
            self.tx("NC1,1")
        self.state = "WAIT"
