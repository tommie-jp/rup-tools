"""Run the conformance tests (the vectors, then the ones written as code)."""
import json
import re
from dataclasses import dataclass
from fnmatch import fnmatchcase
from importlib.resources import files

from rup.game import CODE_CASES, query_ca
from rup.session import Fail, Message, Session

ERROR_LINE = re.compile(r"-([0-9]{2})( [ -~]{0,64})?")
# The 100 ms gap only exists on the UART itself (6); a network may add its own.
UART_ONLY = frozenset({"timeout-inter-character"})
PING_ATTEMPTS = 3


def load_vectors():
    path = files("rup") / "data" / "vectors-v02.json"
    return json.loads(path.read_text(encoding="utf-8"))


def select_cases(doc, only=()):
    """Return the cases whose id matches one of the patterns (all if none)."""
    cases = [*doc["cases"], *CODE_CASES]
    return [c for c in cases if not only or any(fnmatchcase(c["id"], p) for p in only)]


@dataclass(frozen=True)
class Result:
    id: str
    ref: str
    level: str
    title: dict
    status: str  # "pass", "fail" or "skip"
    reason: Message | None = None  # why it failed or was skipped
    notes: tuple = ()
    trace: tuple = ()


class Runner:
    def __init__(self, link, doc, only=()):
        self._link = link
        self._doc = doc
        self._cases = select_cases(doc, only)

    def is_alive(self):
        """Whether the CPU sends anything at all in answer to PI."""
        session = self._session()
        for _ in range(PING_ATTEMPTS):
            session.send(b"PI\r\n")
            try:
                line = session.next_line(self._doc["defaults"]["timeout_ms"] / 1000)
            except Fail:
                return True  # an answer, if a broken one; the tests will say so
            if line is not None:
                return True
        return False

    def run(self):
        """Yield a Result for each case as it finishes."""
        ca = self._read_ca()
        for case in self._cases:
            yield self._run_case(case, ca)

    def _session(self, ignore=()):
        return Session(self._link, [*self._doc["ignore"], *ignore])

    def _read_ca(self):
        session = self._session()
        try:
            self._run_steps(session, self._doc["before_each"])
            return query_ca(session)
        except Fail:
            return frozenset()  # as the vector format requires; query-ca-format reports it

    def _run_case(self, case, ca):
        about = {k: case[k] for k in ("id", "ref", "level", "title")}
        skip = self._skip_reason(case, ca)
        if skip:
            return Result(**about, status="skip", reason=skip)
        session = self._session(case.get("ignore", ()))
        try:
            self._run_steps(session, self._doc["before_each"])
            if "run" in case:
                notes = case["run"](session)
            else:
                notes = self._run_steps(session, case["steps"])
        except Fail as e:
            trace = tuple(session.trace)
            return Result(**about, status="fail", reason=e.message, trace=trace)
        return Result(**about, status="pass", notes=tuple(notes))

    def _skip_reason(self, case, ca):
        missing = set(case.get("requires_ca", ())) - ca
        if missing:
            return Message("ca_lacks", {"commands": " ".join(sorted(missing))})
        present = set(case.get("unless_ca", ())) & ca
        if present:
            return Message("ca_has", {"commands": " ".join(sorted(present))})
        if self._link.is_network and case["id"] in UART_ONLY:
            return Message("uart_only")
        return None

    def _run_steps(self, session, steps):
        notes = []
        for step in steps:
            if "send" in step:
                session.send(step["send"].encode("latin-1"))
            elif "pause_ms" in step:
                session.pause(step["pause_ms"] / 1000)
            elif "drain_ms" in step:
                session.drain(step["drain_ms"] / 1000)
            elif "silence_ms" in step:
                session.expect_silence(step["silence_ms"] / 1000)
            elif "expect" in step or "expect_error" in step:
                notes += self._expect(session, step)
            else:
                raise ValueError(f"unknown step in the vectors: {step}")
        return notes

    def _expect(self, session, step):
        timeout_ms = step.get("timeout_ms", self._doc["defaults"]["timeout_ms"])
        line = session.next_line(timeout_ms / 1000)
        wanted = step.get("expect") or f"-{step['expect_error']}"
        if line is None:
            raise Fail("timeout", wanted=wanted, ms=timeout_ms)
        if "expect" in step:
            if not re.search(step["expect"], line):
                raise Fail("mismatch", wanted=wanted, got=line)
            return []
        match = ERROR_LINE.fullmatch(line)
        if not match:
            raise Fail("not_an_error", wanted=wanted, got=line)
        if match[1] not in (step["expect_error"], "00"):
            return [Message("error_code", {"got": match[1], "wanted": step["expect_error"]})]
        return []
