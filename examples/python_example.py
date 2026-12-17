#!/usr/bin/env python3
"""Minimal, dependency-free caller for askpass-agent.

Run: python examples/python_example.py
"""

from __future__ import annotations

import os
import subprocess
import sys

TOOL = os.environ.get("ASKPASS", "askpass")


def ask(prompt: str, title: str, note: str = "", extra: list[str] | None = None) -> str:
    """Ask a human for a secret and return it. Raises RuntimeError on any failure."""
    cmd = [TOOL, "secret", "--title", title, "--prompt", prompt]
    if note:
        cmd += ["--note", note]
    if extra:
        cmd += extra
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False,
                          stdin=subprocess.DEVNULL)
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.strip() or f"askpass exit {proc.returncode}")
    return proc.stdout.rstrip("\r\n")


def ask_code(title: str) -> str:
    proc = subprocess.run([TOOL, "totp", "--title", title],
                          capture_output=True, text=True, check=False,
                          stdin=subprocess.DEVNULL)
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.strip() or f"askpass exit {proc.returncode}")
    return proc.stdout.rstrip("\r\n")


def main() -> int:
    check = subprocess.run([TOOL, "check"], capture_output=True, text=True, check=False)
    print(check.stdout.strip(), file=sys.stderr)
    if check.returncode != 0:
        print("no usable backend on this machine", file=sys.stderr)
        return 3

    try:
        value = ask("Enter a test value", "askpass demo", "nothing is stored anywhere")
        code = ask_code("2FA demo")
    except RuntimeError as exc:
        print(f"prompt failed: {exc}", file=sys.stderr)
        return 1

    # Print only lengths and fingerprints: the values themselves stay out of the log.
    print(f"secret received: {len(value)} chars", file=sys.stderr)
    print(f"code received  : {len(code)} digits", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
