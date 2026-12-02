"""Minimal reversi rules (board = 64 chars, row-major, as in the RUP BO line)."""
DIRS = [(-1, -1), (-1, 0), (-1, 1), (0, -1), (0, 1), (1, -1), (1, 0), (1, 1)]
INITIAL = "0000000000000000000000000002100000012000000000000000000000000000"


def flips(board, idx, me):
    if board[idx] != "0":
        return []
    opp = "2" if me == "1" else "1"
    r0, c0 = divmod(idx, 8)
    out = []
    for dr, dc in DIRS:
        r, c, line = r0 + dr, c0 + dc, []
        while 0 <= r < 8 and 0 <= c < 8 and board[r * 8 + c] == opp:
            line.append(r * 8 + c)
            r, c = r + dr, c + dc
        if line and 0 <= r < 8 and 0 <= c < 8 and board[r * 8 + c] == me:
            out += line
    return out


def name(idx):
    return "abcdefgh"[idx % 8] + "12345678"[idx // 8]


def index(coord):
    return (ord(coord[1]) - ord("1")) * 8 + (ord(coord[0]) - ord("a"))


def legal(board, me):
    return sorted(name(i) for i in range(64) if flips(board, i, me))


def play(board, coord, me):
    idx = index(coord)
    f = flips(board, idx, me)
    if not f:
        raise ValueError(f"illegal move: {coord}")
    b = list(board)
    for i in f + [idx]:
        b[i] = me
    return "".join(b)


def board_of(**stones):
    b = ["0"] * 64
    for coord, v in stones.items():
        b[index(coord)] = v
    return "".join(b)
