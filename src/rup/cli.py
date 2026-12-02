"""The `rup` command."""
import argparse
import locale
import math
import os
import sys
from contextlib import closing
from importlib.metadata import version

from rup.link import LinkError, SerialLink
from rup.model_cpu import FAULTS, MODES, Cpu
from rup.report import format_result, format_summary, text, violations
from rup.runner import Runner, load_vectors, select_cases
from rup.sim import ExchangeLog, serve_pty, serve_tcp

EXIT_OK, EXIT_VIOLATION, EXIT_ERROR, EXIT_INTERRUPTED = 0, 1, 2, 130


def default_lang(env=os.environ):
    name = env.get("LC_ALL") or env.get("LC_MESSAGES") or env.get("LANG")
    name = name or locale.getlocale()[0] or ""
    return "ja" if name.lower().startswith("ja") else "en"


def seconds(value):
    number = float(value)
    if not (math.isfinite(number) and number >= 0):
        raise ValueError(value)
    return number


def count(value):
    number = int(value)
    if number < 1:
        raise ValueError(value)
    return number


def tcp_address(value):
    """Parse [HOST:]PORT. Only this machine can connect unless HOST says otherwise."""
    host, _, port = value.rpartition(":")
    if not 0 <= int(port) <= 65535:
        raise ValueError(value)
    return host or "127.0.0.1", int(port)


def build_parser():
    parser = argparse.ArgumentParser(
        prog="rup", description="Tools for the Reversi UART Protocol (RUP) v0.2"
    )
    parser.add_argument("--version", action="version", version=version("rup-tools"))
    commands = parser.add_subparsers(dest="command", required=True)
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument(
        "--lang", choices=("en", "ja"), default=default_lang(), help="language"
    )
    add_check_parser(commands, common)
    add_sim_parser(commands, common)
    return parser


def add_check_parser(commands, common):
    check = commands.add_parser(
        "check",
        parents=[common],
        help="run the conformance tests against a CPU",
        epilog="Exit status: 0 no violation, 1 violation found, 2 could not test.",
    )
    check.add_argument(
        "port", help="serial port (/dev/ttyUSB0, COM3) or socket://HOST:PORT"
    )
    check.add_argument("--baud", type=int, default=115200, help="default: %(default)s")
    check.add_argument(
        "--only",
        action="append",
        default=[],
        metavar="PATTERN",
        help="run only the tests whose id matches, e.g. 'eol-*' (repeatable)",
    )
    check.add_argument(
        "--wait",
        type=seconds,
        default=0,
        metavar="SECONDS",
        help="wait after opening the port, for boards that reset when it opens",
    )
    check.set_defaults(run=run_check)


def add_sim_parser(commands, common):
    sim = commands.add_parser(
        "sim",
        parents=[common],
        help="run a model CPU that a host program can connect to",
        description="Run a model CPU. Without --tcp it opens a pseudo terminal, "
        "which a host program can use like a serial port (not on Windows).",
    )
    sim.add_argument(
        "--tcp",
        type=tcp_address,
        metavar="[HOST:]PORT",
        help="listen on TCP instead (HOST defaults to 127.0.0.1; PORT 0 picks one)",
    )
    sim.add_argument("--mode", choices=MODES, default="full", help="default: full")
    sim.add_argument("--fault", choices=FAULTS, help="violate the specification")
    sim.add_argument(
        "--think",
        type=seconds,
        default=0,
        metavar="SECONDS",
        help="time to think before each move; PI is still answered",
    )
    sim.add_argument(
        "--delay",
        type=seconds,
        default=0,
        metavar="SECONDS",
        help="hold back every line by this much, +PI included",
    )
    sim.add_argument(
        "--reset-at",
        type=count,
        metavar="N",
        help="lose the game and send RE instead of the Nth move (once)",
    )
    sim.add_argument(
        "--desync-at",
        type=count,
        metavar="N",
        help="lose the board and send RS on the host's Nth move (once)",
    )
    sim.add_argument("--quiet", action="store_true", help="do not print the exchange")
    sim.set_defaults(run=run_sim, parser=sim)


def fail(args, key, **params):
    print(f"rup {args.command}: " + text(args.lang, key, **params), file=sys.stderr)
    return EXIT_ERROR


def run_check(args):
    doc = load_vectors()
    if not select_cases(doc, args.only):
        return fail(args, "no_match", patterns=" ".join(args.only))
    try:
        link = SerialLink(args.port, args.baud)
    except LinkError as e:
        return fail(args, "cannot_open", port=args.port, error=e)
    results = []
    with closing(link):
        try:
            link.sleep(args.wait)
            runner = Runner(link, doc, args.only)
            if not runner.is_alive():
                return fail(args, "no_answer")
            major, minor = doc["rup"]
            header = text(
                args.lang, "header", version=f"{major}.{minor}", port=args.port
            )
            print(header, flush=True)
            for result in runner.run():
                results.append(result)
                print(format_result(result, args.lang), flush=True)
        except LinkError as e:
            return fail(args, "lost", error=e)
    print("\n" + format_summary(results, args.lang, is_partial=bool(args.only)))
    return EXIT_VIOLATION if violations(results) else EXIT_OK


def run_sim(args):
    if args.mode == "minimal" and args.desync_at:
        args.parser.error("--desync-at needs --mode full (recovery uses BO)")
    if args.tcp is None and sys.platform == "win32":
        args.parser.error("--tcp is required on Windows")

    def new_cpu():
        return Cpu(
            args.mode,
            args.fault,
            think_ms=args.think * 1000,
            reset_at=args.reset_at,
            desync_at=args.desync_at,
            is_uart=args.tcp is None,
        )

    def announce(key, **params):
        print(text(args.lang, key, mode=args.mode, **params), flush=True)

    log = None if args.quiet else ExchangeLog()
    try:
        if args.tcp is None:
            serve_pty(new_cpu(), announce, args.delay, log)
        else:
            serve_tcp(new_cpu, args.tcp, announce, args.delay, log)
    except KeyboardInterrupt:
        return EXIT_OK  # the normal way to stop it
    except BrokenPipeError:  # stdout was closed, as by `rup sim | head`
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
        return EXIT_OK
    except OSError as e:
        port = "pty" if args.tcp is None else "{}:{}".format(*args.tcp)
        return fail(args, "cannot_open", port=port, error=e)


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")  # a console that lacks Japanese
    args = build_parser().parse_args(argv)
    try:
        return args.run(args)
    except KeyboardInterrupt:
        fail(args, "interrupted")
        return EXIT_INTERRUPTED
