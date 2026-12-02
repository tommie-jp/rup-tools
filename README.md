# rup-tools

Tools for the
[Reversi UART Protocol (RUP)](https://github.com/tommie-jp/reversi-uart-protocol),
draft v0.2.

**Status: early.** `rup check` works against the model CPU in this repository. It
has not been tried on real hardware yet. `rup sim` is that model CPU.

## `rup check`

Runs the conformance tests against a CPU and reports each violation, with the
section of the specification and the bytes that were exchanged.

```bash
uv tool install git+https://github.com/tommie-jp/rup-tools
rup check /dev/ttyUSB0 --baud 115200
```

From a checkout of this repository, without installing:

```bash
scripts/check.sh /dev/ttyUSB0 --baud 115200
scripts/check.sh /dev/ttyUSB0 --only 'eol-*'
```

On Windows the port is a name such as `COM3`. Use `socket://HOST:PORT` for a CPU
behind TCP. The CPU must be running and idle (no game in progress), and no other
program may have the port open.

| Option | Meaning |
| ---- | ---- |
| `--baud N` | Baud rate (default 115200), always 8N1 |
| `--only PATTERN` | Run only the tests whose id matches, such as `'eol-*'`. Repeatable |
| `--wait SECONDS` | Wait after opening the port, for boards that reset when it opens |
| `--lang en\|ja` | Language of the report (default: from the locale) |

| Exit status | Meaning |
| ---- | ---- |
| 0 | No violation. Recommendations that are not met do not count |
| 1 | At least one violation |
| 2 | Could not test: bad arguments, port not available, no answer, connection lost |

It runs the 43
[test vectors](https://github.com/tommie-jp/reversi-uart-protocol/tree/main/conformance)
and three tests written as code: `+CA` lists every mandatory command, and every
move is legal in a full game as black and as white. Recovery with `RE` and `RS`
(section 13) is not tested.

## `rup sim`

Runs a model CPU, so that a host program can be developed without hardware. It
prints the port to connect to, and then the bytes exchanged.

```bash
scripts/sim.sh              # a pseudo terminal, used like a serial port
scripts/sim.sh --tcp 5000   # socket://127.0.0.1:5000 (the only way on Windows)
```

After installing as above, the command is `rup sim`. Over TCP, each connection
gets a fresh CPU. On a pseudo terminal the CPU keeps its state, like a real one,
and lines that the previous host did not read are still waiting for the next one.
If a host stops reading, the CPU drops lines instead of waiting.

| Option | Meaning |
| ---- | ---- |
| `--tcp [HOST:]PORT` | Listen on TCP. Only this machine can connect, unless `HOST` is given. There is no authentication |
| `--mode full\|minimal` | `full` (default): error codes, `BO`, `XI`, `ST`, `NC`, `BS`. `minimal`: the mandatory commands, and `-00` for every error |
| `--think SECONDS` | Time to think before each move. `PI` is still answered |
| `--delay SECONDS` | Hold back every line, `+PI` included |
| `--reset-at N` | Lose the game and send `RE` instead of the Nth move, once |
| `--desync-at N` | Lose the board and send `RS` on the host's Nth move, once |
| `--fault NAME` | Violate the specification: `echo`, `accept-lf` (LF alone ends a line) or `no-legality` (illegal moves are not refused) |
| `--quiet` | Do not print the exchange |

Two points that the specification leaves unclear, and what the model CPU does:

- **After `RE`** it is idle, so it discards a lone `MO` (section 12), although the
  example in section 13 resends only `MO`. Send `BO` with the position before the
  last move, then `SB` or `SW`, then the last `MO` if there was one.
- **After `RS`** it accepts a `BO` with the position either before or after the
  move that is sent again.

## Files

| Path | Contents |
| ---- | ---- |
| `src/rup/cli.py`, `report.py` | The command and its messages |
| `src/rup/runner.py` | Runs the vectors |
| `src/rup/game.py` | The tests written as code |
| `src/rup/session.py` | Line framing, waiting, transcript |
| `src/rup/link.py` | Serial port, TCP, and the in-memory link with simulated time |
| `src/rup/model_cpu.py` | Model CPU (full, minimal, and deliberately faulty) |
| `src/rup/sim.py` | Serves the model CPU on a pseudo terminal or TCP |
| `src/rup/reversi.py` | Reversi rules |
| `src/rup/data/vectors-v02.json` | Copy of the vectors from the specification repository |
| `scripts/gen_vectors.py` | Generates the vectors |
| `scripts/*.sh` | Shortcuts: `check.sh`, `sim.sh`, `test.sh`, `update-vectors.sh` |
| `docs/対応ツール検討.md` | Design notes for the tools (Japanese) |

## Scope

Two commands:

- `rup check`: runs the conformance tests against a CPU
- `rup sim`: a model CPU that other programs can connect to

Playing against a CPU and refereeing CPU-vs-CPU games are out of scope. See
[tommie-reversi](https://github.com/tommie-jp/tommie-reversi) and
[verilog-reversi-league](https://github.com/tommie-jp/verilog-reversi-league).

## Development

```bash
scripts/test.sh
```

This clones the specification repository from GitHub into a temporary directory
and also checks that the copy of the vectors matches the authoritative file. CI
makes the same check. Offline, run `uv run pytest`, which skips it.

## Updating the vectors

The authoritative file is `conformance/vectors-v02.json` in the specification
repository. The copy here was taken from commit `ad8bb20`. It is generated, so do
not edit the JSON by hand in either repository. To change the vectors:

1. Edit `scripts/gen_vectors.py`.
2. Run `scripts/update-vectors.sh`. It regenerates the file and runs the tests.
3. Copy the file to the specification repository, then commit and push it there
   first. `scripts/test.sh` and CI here fail until the two files match.
4. Update the commit hash above, and commit the change here.

## License

The code is under the [MIT License](LICENSE).
`src/rup/data/vectors-v02.json` is part of the specification, and
`docs/対応ツール検討.md` was moved from its repository. Both are under
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
