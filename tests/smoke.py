#!/usr/bin/env python3
"""Smoke tests that do not need a human in front of the screen.

The tk backend honours ASKPASS_SELFTEST_VALUE: it fills the entry and submits
itself after 400 ms, which lets CI exercise the whole path (dialog -> validation
-> stdout -> exit code) without a person clicking.

Run: python tests/smoke.py
"""

from __future__ import annotations

import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOOL = os.path.join(ROOT, "askpass.py")
PY = sys.executable

results: list[tuple[bool, str]] = []


def run(args, selftest=None, env=None):
    e = os.environ.copy()
    e.pop("ASKPASS_SELFTEST_VALUE", None)
    if selftest is not None:
        e["ASKPASS_SELFTEST_VALUE"] = selftest
    if env:
        e.update(env)
    return subprocess.run([PY, TOOL] + args, capture_output=True, text=True,
                          env=e, stdin=subprocess.DEVNULL, timeout=120)


def case(name, ok, detail=""):
    results.append((ok, name))
    print(("PASS  " if ok else "FAIL  ") + name + (f"   {detail}" if detail and not ok else ""))


def main() -> int:
    has_gui = run(["check"]).returncode == 0

    proc = run(["check", "--json"])
    case("check --json exits 0 or 3", proc.returncode in (0, 3), proc.stderr.strip())
    case("check --json is valid json", proc.stdout.strip().startswith("{"), proc.stdout[:80])

    proc = run(["backends"])
    case("backends lists tk", "tk" in proc.stdout, proc.stdout)

    proc = run(["secret", "--title", "t", "--prompt", "p", "--json"], selftest="s3cret")
    if has_gui:
        ok = proc.returncode == 0 and '"s3cret"' in proc.stdout
    else:
        ok = proc.returncode == 3
    case("secret returns the value on stdout", ok,
         f"exit={proc.returncode} out={proc.stdout!r} err={proc.stderr!r}")

    if has_gui:
        proc = run(["secret", "--title", "t", "--prompt", "p"], selftest="s3cret")
        case("secret stdout carries the value and nothing else",
             proc.returncode == 0 and proc.stdout == "s3cret\n",
             f"exit={proc.returncode} out={proc.stdout!r}")

        proc = run(["secret", "--title", "t", "--prompt", "p", "--min-len", "10"],
                   selftest="short")
        case("min-len rejects a short value with exit 5", proc.returncode == 5,
             f"exit={proc.returncode}")

        proc = run(["secret", "--title", "t", "--prompt", "p", "--max-len", "3"],
                   selftest="toolong")
        case("max-len rejects a long value with exit 5", proc.returncode == 5,
             f"exit={proc.returncode}")

        proc = run(["totp", "--title", "t"], selftest="123456")
        case("totp accepts six digits", proc.returncode == 0 and proc.stdout == "123456\n",
             f"exit={proc.returncode} out={proc.stdout!r}")

        proc = run(["totp", "--title", "t"], selftest="12ab")
        case("totp rejects non-digits with exit 5", proc.returncode == 5,
             f"exit={proc.returncode}")

        proc = run(["confirm", "--title", "t", "--prompt", "sure?"], selftest="")
        case("confirm answers yes on OK", proc.returncode == 0 and proc.stdout.strip() == "yes",
             f"exit={proc.returncode} out={proc.stdout!r}")

    proc = run(["secret", "--backend", "tty", "--title", "t", "--timeout", "2"])
    case("tty backend honours --timeout instead of hanging",
         proc.returncode in (1, 3, 4, 5), f"exit={proc.returncode}")

    proc = run(["bogus-command"])
    case("unknown command exits 2", proc.returncode == 2, f"exit={proc.returncode}")

    failed = [n for ok, n in results if not ok]
    print()
    print(f"{len(results) - len(failed)}/{len(results)} passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
