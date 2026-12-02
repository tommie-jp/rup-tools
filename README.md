# rup-tools

Tools for the
[Reversi UART Protocol (RUP)](https://github.com/tommie-jp/reversi-uart-protocol),
draft v0.2.

**Status: groundwork only.** There is no command-line tool yet, and nothing here
talks to a real serial port. What exists is the code used to create and check
the conformance test vectors.

| Path | Contents |
| ---- | ---- |
| `src/rup/reversi.py` | Reversi rules |
| `src/rup/model_cpu.py` | In-memory model CPU (full, minimal, and deliberately faulty) |
| `src/rup/runner.py` | Runs the vectors against the model CPU, with simulated time |
| `scripts/gen_vectors.py` | Generates the vectors |
| `vectors/vectors-v02.json` | Copy of the vectors from the specification repository |

## Scope

Two commands are planned:

- `rup check`: runs the conformance tests against a CPU
- `rup sim`: a model CPU that other programs can connect to

Playing against a CPU and refereeing CPU-vs-CPU games are out of scope. See
[tommie-reversi](https://github.com/tommie-jp/tommie-reversi) and
[verilog-reversi-league](https://github.com/tommie-jp/verilog-reversi-league).

## Development

```bash
uv run pytest
```

## Updating the vectors

The authoritative file is `conformance/vectors-v02.json` in the specification
repository. The copy here was taken from commit `ad8bb20`. To change the vectors:

1. Edit `scripts/gen_vectors.py`.
2. Run `uv run python scripts/gen_vectors.py vectors/vectors-v02.json`.
3. Run `uv run pytest`.
4. Copy the file to the specification repository and commit it there.

## License

The code is under the [MIT License](LICENSE). `vectors/vectors-v02.json` is part
of the specification and is under
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
