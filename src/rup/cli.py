"""The `rup` command."""
import argparse
import locale
import os
import sys
from contextlib import closing
from importlib.metadata import version

from rup.link import LinkError, SerialLink
from rup.report import format_result, format_summary, text, violations
from rup.runner import Runner, load_vectors, select_cases

EXIT_OK, EXIT_VIOLATION, EXIT_ERROR, EXIT_INTERRUPTED = 0, 1, 2, 130


def default_lang(env=os.environ):
    name = env.get("LC_ALL") or env.get("LC_MESSAGES") or env.get("LANG")
    name = name or locale.getlocale()[0] or ""
    return "ja" if name.lower().startswith("ja") else "en"


def build_parser():
    parser = argparse.ArgumentParser(
        prog="rup", description="Tools for the Reversi UART Protocol (RUP) v0.2"
    )
    parser.add_argument("--version", action="version", version=version("rup-tools"))
    commands = parser.add_subparsers(dest="command", required=True)
    check = commands.add_parser(
        "check",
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
        type=float,
        default=0,
        metavar="SECONDS",
        help="wait after opening the port, for boards that reset when it opens",
    )
    check.add_argument(
        "--lang", choices=("en", "ja"), default=default_lang(), help="report language"
    )
    return parser


def check(args):
    def fail(key, **params):
        print("rup check: " + text(args.lang, key, **params), file=sys.stderr)
        return EXIT_ERROR

    doc = load_vectors()
    if not select_cases(doc, args.only):
        return fail("no_match", patterns=" ".join(args.only))
    try:
        link = SerialLink(args.port, args.baud)
    except LinkError as e:
        return fail("cannot_open", port=args.port, error=e)
    results = []
    with closing(link):
        try:
            link.sleep(args.wait)
            runner = Runner(link, doc, args.only)
            if not runner.is_alive():
                return fail("no_answer")
            major, minor = doc["rup"]
            header = text(
                args.lang, "header", version=f"{major}.{minor}", port=args.port
            )
            print(header, flush=True)
            for result in runner.run():
                results.append(result)
                print(format_result(result, args.lang), flush=True)
        except LinkError as e:
            return fail("lost", error=e)
    print("\n" + format_summary(results, args.lang, is_partial=bool(args.only)))
    return EXIT_VIOLATION if violations(results) else EXIT_OK


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")  # a console that lacks Japanese
    args = build_parser().parse_args(argv)
    try:
        return check(args)
    except KeyboardInterrupt:
        print("rup check: " + text(args.lang, "interrupted"), file=sys.stderr)
        return EXIT_INTERRUPTED
