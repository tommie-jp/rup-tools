"""Run the conformance vectors against an in-memory model CPU.

Time is simulated; there is no serial or TCP transport yet.
"""
import re

ERR_RE = re.compile(r"^-([0-9]{2})( [ -~]{0,64})?$")


class Fail(Exception):
    pass


class Runner:
    def __init__(self, cpu, doc):
        self.cpu, self.doc = cpu, doc
        self.warnings = []

    def lines(self):
        """Pop everything the CPU sent; each line must end with CR+LF."""
        raw = b"".join(self.cpu.out)
        self.cpu.out.clear()
        if not raw:
            return []
        if not raw.endswith(b"\r\n"):
            raise Fail("unterminated output %r" % raw)
        got = raw[:-2].split(b"\r\n")
        for g in got:
            if b"\r" in g or b"\n" in g:
                raise Fail("bad line ending in %r" % raw)
            if any(not 0x20 <= b <= 0x7E for b in g):
                raise Fail("unusable byte in %r" % g)
        return [g.decode("latin-1") for g in got]

    def run_steps(self, steps, ignore):
        queue = []
        for st in steps:
            if "send" in st:
                self.cpu.rx(st["send"].encode("latin-1"))
                continue
            if "pause_ms" in st:
                self.cpu.idle(st["pause_ms"])
                continue
            queue += [g for g in self.lines() if not any(re.search(p, g) for p in ignore)]
            if "drain_ms" in st:
                queue.clear()
            elif "silence_ms" in st:
                if queue:
                    raise Fail("expected silence, got %r" % queue)
            else:
                if not queue:
                    raise Fail("timeout waiting for %r" % st)
                got = queue.pop(0)
                if "expect" in st:
                    if not re.search(st["expect"], got):
                        raise Fail("expected %s, got %r" % (st["expect"], got))
                else:
                    m = ERR_RE.match(got)
                    if not m:
                        raise Fail("expected an error line, got %r" % got)
                    if m.group(1) not in (st["expect_error"], "00"):
                        self.warnings.append("code %s, preferred %s" % (m.group(1), st["expect_error"]))
        queue += [g for g in self.lines() if not any(re.search(p, g) for p in ignore)]
        if queue:
            raise Fail("unexpected trailing lines %r" % queue)

    def run(self):
        self.cpu.rx(b"CA\r\n")
        ca = set()
        for got in self.lines():
            if got.startswith("+CA "):
                ca = set(got.split()[1:])
        result = {}
        for c in self.doc["cases"]:
            if not set(c.get("requires_ca", [])) <= ca or set(c.get("unless_ca", [])) & ca:
                result[c["id"]] = "skip"
                continue
            ignore = self.doc["ignore"] + c.get("ignore", [])
            try:
                self.run_steps(self.doc["before_each"], ignore)
                self.run_steps(c["steps"], ignore)
                result[c["id"]] = "pass"
            except Fail as e:
                result[c["id"]] = "FAIL(%s): %s" % (c["level"], e)
        return result
