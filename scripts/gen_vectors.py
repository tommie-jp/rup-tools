"""Generate vectors-v02.json.

Usage: uv run python scripts/gen_vectors.py OUTPUT
"""
import json
import re
import sys

from rup.reversi import INITIAL, board_of, legal, play

ERR = r"-[0-9]{2}( [ -~]{0,64})?"
MOVE_TIMEOUT = 30000
SILENCE = 300


def alt(moves):
    return "^MO(" + "|".join(moves) + ")$"


FIRST = alt(legal(INITIAL, "1"))                       # CPU is black, first move
AFTER_F5 = alt(legal(play(INITIAL, "f5", "1"), "2"))   # CPU is white, after black f5

# black e2, white f2: black's only legal move is g2
B_SOLE = board_of(e2="1", f2="2")
assert legal(B_SOLE, "1") == ["g2"], legal(B_SOLE, "1")
AFTER_G2 = play(B_SOLE, "g2", "1")
assert legal(AFTER_G2, "2") == []                      # white must pass
# white a1, black b1: black cannot move, white's only legal move is c1
W_SOLE = board_of(a1="2", b1="1")
assert legal(W_SOLE, "1") == [] and legal(W_SOLE, "2") == ["c1"]
# on W_SOLE, black f5 is not legal (used to prove BO was ignored during a game)
assert "f5" not in legal(W_SOLE, "1")
assert "a1" not in legal(INITIAL, "1")


def send(s):
    return {"send": s}


def line(cmd):
    return send(cmd + "\r\n")


def expect(rx, timeout=None):
    d = {"expect": rx}
    if timeout:
        d["timeout_ms"] = timeout
    return d


def err(code):
    return {"expect_error": code}


def silence(ms=SILENCE):
    return {"silence_ms": ms}


PI_OK = [line("PI"), expect(r"^\+PI$")]
END = [line("ED")]
STATE_ERR = ["^-(06|00)( [ -~]{0,64})?$"]

cases = []


def case(id, ref, level, en, ja, steps, **extra):
    c = {"id": id, "ref": ref, "level": level, "title": {"en": en, "ja": ja}}
    c.update(extra)
    c["steps"] = steps
    cases.append(c)


# --- queries in IDLE ---------------------------------------------------
case("query-pi", "7.1 #10", "required",
     "PI is answered with +PI, once, with no echo",
     "PI に +PI を 1 回だけ返す。エコーしない",
     [line("PI"), expect(r"^\+PI$"), silence()])
case("query-ve-format", "7.2 #10", "required",
     "+VE carries the 2-digit protocol version and a name of 0-16 printable characters",
     "+VE は 2 桁のプロトコルバージョンと、0〜16 文字の名前",
     [line("VE"), expect(r"^\+VE02[ -~]{0,16}$"), silence()])
case("query-ca-format", "7.2 #11", "required",
     "+CA lists 2-letter mnemonics separated by single spaces",
     "+CA は 2 文字の mnemonic を空白 1 つで区切って並べる",
     [line("CA"), expect(r"^\+CA( [A-Z]{2}(:[!-~]*)?)+$"), silence()])
case("query-back-to-back", "11", "required",
     "Queries sent in one burst are all answered, in order (RX must not drop bytes while TX is busy)",
     "続けて送ったクエリに、順番どおり全部応答する（送信中も受信を取りこぼさない）",
     [send("PI\r\nVE\r\nCA\r\nPI\r\n"), expect(r"^\+PI$"), expect(r"^\+VE02[ -~]{0,16}$"),
      expect(r"^\+CA( [A-Z]{2}(:[!-~]*)?)+$"), expect(r"^\+PI$"), silence()])

# --- empty lines -------------------------------------------------------
case("empty-line", "5.1", "required",
     "An empty line (CR+LF only) is dropped silently",
     "空行（CR+LF だけ）は黙って捨てる",
     [send("\r\n"), silence()])
case("empty-lines-then-pi", "5.1", "required",
     "Empty lines before a command do not disturb it",
     "空行のあとのコマンドは普通に処理する",
     [send("\r\n\r\n\r\nPI\r\n"), expect(r"^\+PI$"), silence()])

# --- line endings (5.2) ------------------------------------------------
for id, data, en, ja in [
    ("eol-lf-only", "PI\n", "LF without a preceding CR", "LF の直前が CR でない"),
    ("eol-cr-then-char", "PI\rVE\r\n",
     "CR followed by a byte other than LF; the rest up to the next LF (VE) is discarded",
     "CR の直後が LF でない。次の LF まで捨てるので VE には応答しない"),
    ("eol-cr-cr-lf", "PI\r\r\n", "CR followed by CR", "CR の直後が CR"),
    ("eol-bare-lf", "\n", "A lone LF is not an empty line", "LF 単独は空行ではない"),
]:
    case(id, "5.2", "required",
         en + ": exactly one error line, then the parser recovers",
         ja + "。エラーを 1 回だけ返し、次の行から復帰する",
         [send(data), err("03"), silence()] + PI_OK)

# --- bytes that may not be used (5) ------------------------------------
for id, data, en, ja in [
    ("char-tab", "P\tI\r\n", "TAB (0x09)", "タブ (0x09)"),
    ("char-nul", "P\x00I\r\n", "NUL (0x00)", "NUL (0x00)"),
    ("char-del", "PI\x7f\r\n", "DEL (0x7F)", "DEL (0x7F)"),
    ("char-0x80", "P\x80I\r\n", "byte 0x80", "0x80 のバイト"),
    ("char-0xff", "\xffPI\r\n", "byte 0xFF", "0xFF のバイト"),
]:
    case(id, "5", "required",
         en + " in a line: exactly one error line, the line is discarded, then the parser recovers",
         ja + "を含む行。エラーを 1 回だけ返してその行を捨て、次の行から復帰する",
         [send(data), err("07"), silence()] + PI_OK)

# --- command spelling (5, 5.1) ------------------------------------------
for id, data, code, en, ja in [
    ("cmd-lowercase", "pi", "02", "A lowercase command", "小文字のコマンド"),
    ("cmd-mixed-case", "Pi", "02", "A mixed-case command", "大文字と小文字が混ざったコマンド"),
    ("cmd-unknown", "AA", "01", "An unknown command", "未知のコマンド"),
    ("cmd-one-letter", "Q", "01", "A one-letter line", "1 文字だけの行"),
]:
    case(id, "5.1", "required",
         en + " gets exactly one error line",
         ja + "に、エラーを 1 回だけ返す",
         [line(data), err(code), silence()] + PI_OK)

# --- X* extension ------------------------------------------------------
case("x-unhandled-silent", "7.1 #12", "required",
     "An X* command with no handler is dropped silently (no error)",
     "ハンドラのない X* は、エラーも返さず黙って捨てる",
     [line("XZ"), silence()] + PI_OK, unless_ca=["XZ"])
for m in ("XI", "XB"):
    case("x-" + m.lower(), "7.2 #12", "required",
         m + " listed in +CA is answered with +" + m + " or an error line",
         "+CA に載せた " + m + " には、+" + m + " かエラーを返す",
         [line(m), expect(r"^(\+" + m + "[ -~]*|" + ERR + ")$"), silence()], requires_ca=[m])

# --- lines that are invalid in IDLE (12) --------------------------------
for id, cmd, en, ja in [
    ("idle-mo-discarded", "MOd3", "MO", "MO"),
    ("idle-pa-discarded", "PA", "PA", "PA"),
    ("idle-end-discarded", "EB", "EB", "EB"),
]:
    case(id, "12", "required",
         en + " received in IDLE is discarded (an optional -06 is allowed); no move is sent",
         "IDLE で受けた " + ja + " は捨てる（-06 は返してもよい）。着手は送らない",
         [line(cmd), silence()] + PI_OK, ignore=STATE_ERR)

# --- game flow ----------------------------------------------------------
case("game-sb-first-move", "7.1 #1", "required",
     "After SB the CPU plays a legal first move as black",
     "SB を受けたら、黒として合法な初手を指す",
     [line("SB"), expect(FIRST, MOVE_TIMEOUT)] + END)
case("game-sw-reply", "7.1 #2", "required",
     "After SW and the opponent's MOf5 the CPU plays a legal reply as white",
     "SW と相手の MOf5 を受けたら、白として合法な手を指す",
     [line("SW"), silence(), line("MOf5"), expect(AFTER_F5, MOVE_TIMEOUT)] + END)
case("game-queries-in-wait-opp", "12", "required",
     "PI, VE and CA are answered while waiting for the opponent",
     "相手の手を待つ間も、PI・VE・CA に応答する",
     [line("SW"), line("PI"), expect(r"^\+PI$"), line("VE"), expect(r"^\+VE02[ -~]{0,16}$"),
      line("CA"), expect(r"^\+CA( [A-Z]{2}(:[!-~]*)?)+$"), silence()] + END)
case("game-end-returns-to-idle", "12", "required",
     "EB / EW end the game; a following SB starts a new game from the initial position",
     "EB・EW で終局する。続く SB で、初期局面から新しい対局が始まる",
     [line("SW"), line("EB"), line("SW"), line("EW"), silence(),
      line("SB"), expect(FIRST, MOVE_TIMEOUT)] + END)
case("game-bo-ignored-in-game", "11", "required",
     "BO received during a game does not overwrite the board (MOf5 is legal only on the original board)",
     "対局中に受けた BO では盤面を上書きしない（MOf5 は元の盤面でだけ合法）",
     [line("SW"), line("BO" + W_SOLE), silence(), line("MOf5"), expect(AFTER_F5, MOVE_TIMEOUT)] + END,
     ignore=STATE_ERR)

# --- coordinate format (8), tested while waiting for the opponent -------
for id, cmd, en, ja in [
    ("coord-out-of-range", "MOz9", "out of range", "範囲外"),
    ("coord-swapped", "MO9d", "row before column", "行と列が逆"),
    ("coord-uppercase", "MOD3", "uppercase column", "列が大文字"),
    ("coord-space", "MO d3", "a space after MO", "MO の後に空白"),
    ("coord-separator", "MOd-3", "a separator inside the coordinate", "座標の途中に区切り文字"),
    ("coord-too-short", "MOd", "the row is missing", "行がない"),
]:
    case(id, "8", "required",
         "Bad coordinate (" + en + "): exactly one error line, and the game continues",
         "座標の書式違反（" + ja + "）。エラーを 1 回だけ返し、対局は続く",
         [line("SW"), line(cmd), err("04"), silence(),
          line("MOf5"), expect(AFTER_F5, MOVE_TIMEOUT)] + END)

case("move-illegal", "7.3", "recommended",
     "An illegal move from the host is answered with -05 (or RS to request a resync)",
     "ホストから届いた非合法な着手には、-05（または再同期を求める RS）を返す",
     [line("SW"), line("MOa1"), expect(r"^(-(05|00)( [ -~]{0,64})?|RS)$"), silence()] + END)

# --- inter-character timeout (6), UART only -----------------------------
case("timeout-inter-character", "6", "recommended",
     "A line interrupted for more than 100 ms is discarded (UART links only)",
     "途中で 100 ms を超えて止まった行は捨てる（UART 区間だけ）",
     [send("P"), {"pause_ms": 300}, send("I\r\n"), silence()] + PI_OK)

# --- BO -----------------------------------------------------------------
case("bo-line-survives", "7.1 #5", "required",
     "A 68-byte BO line does not break the parser, even if BO is not implemented",
     "68 バイトの BO の行でパーサが壊れない（BO を実装していなくても）",
     [line("BO" + INITIAL), silence()] + PI_OK, ignore=["^" + ERR + "$"])
case("bo-accepted-in-idle", "7.1 #5", "required",
     "BO in IDLE is accepted without an error",
     "IDLE で受けた BO は、エラーなしで受け付ける",
     [line("BO" + INITIAL), silence()] + PI_OK, requires_ca=["BO"])
case("bo-then-sb", "8", "required",
     "BO sets the position: black at e2 and white at f2 leave g2 as black's only move",
     "BO で局面が入る。黒 e2・白 f2 だけの局面で、黒の合法手は g2 だけ",
     [line("BO" + B_SOLE), line("SB"), expect("^MOg2$", MOVE_TIMEOUT)] + END, requires_ca=["BO"])
case("bo-then-opponent-pass", "7.1 #4", "required",
     "After the opponent's PA the CPU moves: white at a1 and black at b1 leave c1 as white's only move",
     "相手の PA を受けたら指す。白 a1・黒 b1 だけの局面で、白の合法手は c1 だけ",
     [line("BO" + W_SOLE), line("SW"), silence(), line("PA"), expect("^MOc1$", MOVE_TIMEOUT)] + END,
     requires_ca=["BO"])
case("bo-cpu-must-pass", "7.2 #2", "required",
     "The CPU sends PA when it has no legal move",
     "合法手がないとき、CPU は PA を送る",
     [line("BO" + B_SOLE), line("SW"), line("MOg2"), expect("^PA$", MOVE_TIMEOUT)] + END,
     requires_ca=["BO"])

doc = {
    "format": 1,
    "rup": "02",
    "defaults": {"timeout_ms": 1000},
    "ignore": [
        "^ST[ -~]*$",
        "^NC[0-9]+,[0-9]+$",
        "^BS[012]{64}$",
        r"^\+(SB|SW|MO|PA|BO|EB|EW|ED)$",
    ],
    "before_each": [line("ED"), {"drain_ms": 300}],
}


def esc(obj):
    s = json.dumps(obj, ensure_ascii=False)
    return re.sub("[\x7f-\xff]", lambda m: "\\u%04x" % ord(m.group()), s)


out = ["{"]
for k, v in doc.items():
    if isinstance(v, list):
        out.append('  "%s": [' % k)
        out += ["    " + esc(x) + ("," if i < len(v) - 1 else "") for i, x in enumerate(v)]
        out.append("  ],")
    else:
        out.append('  "%s": %s,' % (k, esc(v)))
out.append('  "cases": [')
for n, c in enumerate(cases):
    out.append("    {")
    for k, v in c.items():
        if k == "steps":
            continue
        if k == "title":
            out.append('      "title": {')
            out.append('        "en": ' + esc(v["en"]) + ",")
            out.append('        "ja": ' + esc(v["ja"]))
            out.append("      },")
        else:
            out.append('      "%s": %s,' % (k, esc(v)))
    out.append('      "steps": [')
    st = c["steps"]
    out += ["        " + esc(x) + ("," if i < len(st) - 1 else "") for i, x in enumerate(st)]
    out.append("      ]")
    out.append("    }" + ("," if n < len(cases) - 1 else ""))
out.append("  ]")
out.append("}")
text = "\n".join(out) + "\n"
ids = [c["id"] for c in cases]
assert len(ids) == len(set(ids))
assert json.loads(text)["cases"] == cases
assert all(ord(ch) < 0x7f or ord(ch) > 0xff for ch in text if ch != "\n")
with open(sys.argv[1], "w", encoding="utf-8", newline="\n") as f:
    f.write(text)
print(len(cases), "cases")
