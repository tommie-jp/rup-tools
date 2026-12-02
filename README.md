# rup-tools

Tools for the
[Reversi UART Protocol (RUP)](https://github.com/tommie-jp/reversi-uart-protocol),
draft v0.2.

**Status: early.** `rup check` works against the model CPU in this repository. It
has not been tried on real hardware yet. `rup sim` does not exist yet.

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

## Files

| Path | Contents |
| ---- | ---- |
| `src/rup/cli.py`, `report.py` | The command and its messages |
| `src/rup/runner.py` | Runs the vectors |
| `src/rup/game.py` | The tests written as code |
| `src/rup/session.py` | Line framing, waiting, transcript |
| `src/rup/link.py` | Serial port, TCP, and the in-memory link with simulated time |
| `src/rup/model_cpu.py` | Model CPU (full, minimal, and deliberately faulty) |
| `src/rup/reversi.py` | Reversi rules |
| `src/rup/data/vectors-v02.json` | Copy of the vectors from the specification repository |
| `scripts/gen_vectors.py` | Generates the vectors |
| `scripts/*.sh` | Shortcuts: `check.sh`, `test.sh`, `update-vectors.sh` |
| `docs/対応ツール検討.md` | Design notes for the tools (Japanese) |

## Scope

Two commands:

- `rup check`: runs the conformance tests against a CPU
- `rup sim` (planned): a model CPU that other programs can connect to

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
