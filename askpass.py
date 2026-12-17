#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""via54Askpass - a cross-platform secure prompt for AI agents.

Give an agent a way to ask a human for a secret (password, API key, TOTP code,
passphrase) without that secret ever landing in the conversation, logs, shell
history or process arguments.

Contract for callers:
  * stdout carries exactly one line: the value (raw, UTF-8, no quotes).
  * every human-facing hint goes to stderr.
  * the exit code says what happened.

Exit codes: 0 ok, 1 cancelled, 2 usage error, 3 no usable backend,
            4 timeout, 5 validation failed.

License: MIT
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import shutil
import subprocess
import sys
from dataclasses import dataclass, field
from typing import Optional

try:
    import askpass_brand
except Exception:  # branded surface is optional
    askpass_brand = None

__version__ = "1.2.1"

EXIT_OK = 0
EXIT_CANCEL = 1
EXIT_USAGE = 2
EXIT_NO_BACKEND = 3
EXIT_TIMEOUT = 4
EXIT_INVALID = 5

DEFAULT_TIMEOUT = 120
SELFTEST_ENV = "ASKPASS_SELFTEST_VALUE"


class PromptCancelled(Exception):
    """The human dismissed the dialog."""


class PromptTimeout(Exception):
    """No answer within the allotted time."""


class BackendUnavailable(Exception):
    """This backend cannot run here; try the next one."""


# --------------------------------------------------------------------------
# configuration
# --------------------------------------------------------------------------

@dataclass
class PromptConfig:
    mode: str = "secret"          # secret | totp | confirm
    title: str = "via54Askpass"
    prompt: str = "Enter value"
    note: str = ""
    timeout: int = DEFAULT_TIMEOUT
    min_len: int = 0
    max_len: int = 0
    charset: str = "any"          # any | digits | alnum
    allow_empty: bool = False
    mask: bool = True
    backend: str = "auto"
    as_json: bool = False
    theme: str = "auto"
    lang: str = "auto"            # auto | zh | en
    ui: str = "brand"
    requestor: str = ""
    command: str = ""
    extra: dict = field(default_factory=dict)


def resolve_language(preference: str = "auto") -> str:
    """Effective UI language (``zh`` / ``en``) for this process.

    Delegates to the brand module so the dialog, the CLI and ``check`` all
    agree on a single answer. Resolution order: explicit ``--lang`` >
    ``ASKPASS_LANG`` > ``LANG`` / ``LC_ALL`` / ``LANGUAGE`` >
    Windows ``GetUserDefaultUILanguage()`` > English.
    """
    if askpass_brand is not None and hasattr(askpass_brand, "resolve_language"):
        return askpass_brand.resolve_language(preference)
    return "zh" if (preference or "").lower().startswith("zh") else "en"


def default_protocol_title() -> str:
    """Localised default title for askpass-protocol invocations."""
    if resolve_language(os.environ.get("ASKPASS_LANG", "auto")) == "zh":
        return "SSH 凭据请求"
    return "SSH credentials requested"


# --------------------------------------------------------------------------
# platform helpers
# --------------------------------------------------------------------------

def os_name() -> str:
    return platform.system().lower()   # windows | darwin | linux


def has_module(name: str) -> bool:
    try:
        __import__(name)
        return True
    except Exception:
        return False


def has_gui_session() -> bool:
    """Best-effort answer to: 'would a dialog actually be visible?'"""
    system = os_name()
    if system == "windows":
        try:
            import ctypes
            from ctypes import wintypes

            user32 = ctypes.windll.user32
            hwinsta = user32.GetProcessWindowStation()
            if not hwinsta:
                return False
            buf = ctypes.create_unicode_buffer(256)
            needed = wintypes.DWORD()
            # UOI_NAME == 2
            ok = user32.GetUserObjectInformationW(
                hwinsta, 2, buf, ctypes.sizeof(buf), ctypes.byref(needed)
            )
            if not ok:
                return True  # cannot tell, do not block the user
            return buf.value.lower() == "winsta0"
        except Exception:
            return True
    if system == "darwin":
        if os.environ.get("SSH_CONNECTION") and not os.environ.get("TERM_PROGRAM"):
            return False
        return shutil.which("osascript") is not None
    if system == "linux":
        return bool(os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"))
    return False


def has_tty() -> bool:
    try:
        if os_name() == "windows":
            with open("CONIN$", "r"):
                return True
        with open("/dev/tty", "r"):
            return True
    except Exception:
        return False
    return False


def backend_candidates():
    system = os_name()
    if system == "windows":
        order = ["tk", "tty"]
    elif system == "darwin":
        # Branded surface first: the via54Lab dialog is the canonical look,
        # osascript is kept as a native fallback only.
        order = ["tk", "osascript", "tty"]
    else:
        order = ["tk", "zenity", "kdialog", "tty"]
    return order


def backend_available(name: str) -> bool:
    if name == "tk":
        return has_module("tkinter") and has_gui_session()
    if name == "osascript":
        return shutil.which("osascript") is not None and has_gui_session()
    if name == "zenity":
        return shutil.which("zenity") is not None and has_gui_session()
    if name == "kdialog":
        return shutil.which("kdialog") is not None and has_gui_session()
    if name == "tty":
        return has_tty()
    return False


# --------------------------------------------------------------------------
# backend: tkinter (Windows / macOS / Linux)
# --------------------------------------------------------------------------

# --------------------------------------------------------------------------
# backend: via54Lab branded surface (EI/EIS micro popup)
# --------------------------------------------------------------------------

def brand_surface_ready() -> bool:
    """True when the branded via54Lab dialog can be shown here."""
    return (
        askpass_brand is not None
        and has_module("tkinter")
        and has_gui_session()
        and askpass_brand.available()
    )


def backend_tk(cfg: PromptConfig) -> str:
    """Show the via54Lab branded prompt, with the classic Tk dialog as fallback."""
    if not has_module("tkinter"):
        raise BackendUnavailable("tkinter is not installed")

    if cfg.ui != "classic" and brand_surface_ready():
        try:
            return askpass_brand.run(cfg, selftest=os.environ.get(SELFTEST_ENV))
        except (PromptCancelled, PromptTimeout, BackendUnavailable):
            raise
        except TimeoutError as exc:
            raise PromptTimeout(str(exc) or "timed out")
        except KeyboardInterrupt:
            raise PromptCancelled()
        except RuntimeError as exc:      # no usable display / Tk init failed
            raise BackendUnavailable(str(exc))
        except Exception as exc:          # a paint bug must never kill the caller
            raise BackendUnavailable("brand surface failed: %s" % exc)

    return _backend_tk_classic(cfg)


def _backend_tk_classic(cfg: PromptConfig) -> str:
    if not has_module("tkinter"):
        raise BackendUnavailable("tkinter is not installed")

    import tkinter as tk
    from tkinter import ttk

    try:
        root = tk.Tk()
    except Exception as exc:                      # no display / no desktop
        raise BackendUnavailable(str(exc))

    root.title(cfg.title or "via54Askpass")
    root.resizable(False, False)
    ui_font = ("Segoe UI", 10)
    system = os_name()
    if system == "darwin":
        ui_font = ("Helvetica Neue", 13)
    elif system == "linux":
        ui_font = ("Noto Sans", 10)

    state = {"value": None, "cancelled": True, "timedout": False}
    self_test = os.environ.get(SELFTEST_ENV)

    outer = tk.Frame(root, padx=18, pady=14)
    outer.pack(fill="both", expand=True)

    if cfg.note:
        tk.Label(
            outer, text=cfg.note, justify="left", anchor="w",
            wraplength=460, font=(ui_font[0], ui_font[1] - 1), fg="#555555",
        ).pack(fill="x", pady=(0, 8))

    tk.Label(
        outer, text=cfg.prompt or "Enter value", justify="left", anchor="w",
        wraplength=460, font=ui_font,
    ).pack(fill="x", pady=(0, 8))

    var = tk.StringVar()
    entry: Optional[tk.Entry] = None

    def accept(event=None):
        state["value"] = var.get()
        state["cancelled"] = False
        root.destroy()

    def cancel(event=None):
        state["cancelled"] = True
        root.destroy()

    def on_timeout():
        state["timedout"] = True
        state["cancelled"] = True
        root.destroy()

    if cfg.mode == "confirm":
        btns = tk.Frame(outer)
        btns.pack(fill="x", pady=(4, 0))
        ttk.Button(btns, text="Cancel", width=10, command=cancel).pack(side="right")
        yes = ttk.Button(btns, text="OK", width=10, command=lambda: (var.set("yes"), accept()))
        yes.pack(side="right", padx=(0, 8))
        yes.focus_set()
    else:
        if cfg.charset == "digits":
            vcmd = (root.register(lambda p: p == "" or (p.isdigit() and (not cfg.max_len or len(p) <= cfg.max_len))), "%P")
            entry = tk.Entry(outer, textvariable=var, show="" if not cfg.mask else "\u2022",
                             width=34, font=ui_font, justify="center",
                             validate="key", validatecommand=vcmd)
        else:
            entry = tk.Entry(outer, textvariable=var, show="" if not cfg.mask else "\u2022",
                             width=34, font=ui_font)
        entry.pack(fill="x", pady=(0, 6))
        if cfg.mask:
            reveal = tk.BooleanVar(value=False)
            ttk.Checkbutton(
                outer, text="Show value", variable=reveal,
                command=lambda: entry.config(show="" if reveal.get() else "\u2022"),
            ).pack(anchor="w")
        btns = tk.Frame(outer)
        btns.pack(fill="x", pady=(10, 0))
        ttk.Button(btns, text="Cancel", width=10, command=cancel).pack(side="right")
        ttk.Button(btns, text="OK", width=10, command=accept).pack(side="right", padx=(0, 8))

    root.bind("<Return>", accept)
    root.bind("<Escape>", cancel)
    root.protocol("WM_DELETE_WINDOW", cancel)

    root.update_idletasks()
    w = max(root.winfo_reqwidth(), 420)
    h = root.winfo_reqheight()
    x = (root.winfo_screenwidth() - w) // 2
    y = (root.winfo_screenheight() - h) // 3
    root.geometry(f"{w}x{h}+{max(x, 0)}+{max(y, 0)}")
    try:
        root.attributes("-topmost", True)
    except Exception:
        pass

    if entry is not None:
        entry.focus_set()
    root.lift()
    try:
        root.focus_force()
    except Exception:
        pass

    if self_test is not None:
        def fake():
            var.set("yes" if cfg.mode == "confirm" else self_test)
            accept()
        root.after(400, fake)
    elif cfg.timeout and cfg.timeout > 0:
        root.after(cfg.timeout * 1000, on_timeout)

    root.mainloop()

    if state["timedout"]:
        raise PromptTimeout(f"no answer within {cfg.timeout}s")
    if state["cancelled"]:
        raise PromptCancelled()
    return state["value"] or ""


# --------------------------------------------------------------------------
# backend: macOS native dialog
# --------------------------------------------------------------------------

def _osa_quote(text: str) -> str:
    return text.replace("\\", "\\\\").replace('"', '\\"')


def backend_osascript(cfg: PromptConfig) -> str:
    exe = shutil.which("osascript")
    if not exe:
        raise BackendUnavailable("osascript not found")

    title = _osa_quote(cfg.title or "via54Askpass")
    body = _osa_quote((cfg.note + "\n\n" if cfg.note else "") + (cfg.prompt or "Enter value"))

    if cfg.mode == "confirm":
        script = (
            f'display dialog "{body}" with title "{title}" '
            f'buttons {{"Cancel", "OK"}} default button "OK"'
        )
    else:
        hidden = "" if not cfg.mask else " with hidden answer"
        script = (
            f'display dialog "{body}" with title "{title}" default answer ""{hidden} '
            f'buttons {{"Cancel", "OK"}} default button "OK"'
        )

    try:
        proc = subprocess.run(
            [exe, "-e", script], capture_output=True, text=True,
            timeout=cfg.timeout if cfg.timeout and cfg.timeout > 0 else None,
        )
    except subprocess.TimeoutExpired:
        raise PromptTimeout(f"no answer within {cfg.timeout}s")

    if proc.returncode != 0:
        err = (proc.stderr or "").strip()
        if "-128" in err or "User canceled" in err or "cancel" in err.lower():
            raise PromptCancelled()
        raise BackendUnavailable(err or "osascript failed")

    out = proc.stdout.strip()
    if cfg.mode == "confirm":
        return "yes" if "button returned:OK" in out else "no"
    marker = "text returned:"
    if marker in out:
        return out.split(marker, 1)[1]
    return ""


# --------------------------------------------------------------------------
# backends: Linux dialogs
# --------------------------------------------------------------------------

def backend_zenity(cfg: PromptConfig) -> str:
    exe = shutil.which("zenity")
    if not exe:
        raise BackendUnavailable("zenity not found")

    text = (cfg.note + "\n\n" if cfg.note else "") + (cfg.prompt or "Enter value")
    if cfg.mode == "confirm":
        args = [exe, "--question", f"--title={cfg.title}", f"--text={text}",
                "--ok-label=OK", "--cancel-label=Cancel"]
    else:
        args = [exe, "--entry", f"--title={cfg.title}", f"--text={text}"]
        if cfg.mask:
            args.append("--hide-text")
    if cfg.timeout and cfg.timeout > 0:
        args.append(f"--timeout={cfg.timeout}")

    try:
        proc = subprocess.run(args, capture_output=True, text=True,
                              timeout=(cfg.timeout + 10) if cfg.timeout else None)
    except subprocess.TimeoutExpired:
        raise PromptTimeout(f"no answer within {cfg.timeout}s")

    if proc.returncode == 1:
        raise PromptCancelled()
    if proc.returncode == 5:
        raise PromptTimeout(f"no answer within {cfg.timeout}s")
    if proc.returncode != 0:
        raise BackendUnavailable((proc.stderr or "").strip() or "zenity failed")
    if cfg.mode == "confirm":
        return "yes"
    return proc.stdout.rstrip("\n")


def backend_kdialog(cfg: PromptConfig) -> str:
    exe = shutil.which("kdialog")
    if not exe:
        raise BackendUnavailable("kdialog not found")

    text = (cfg.note + "\n\n" if cfg.note else "") + (cfg.prompt or "Enter value")
    if cfg.mode == "confirm":
        args = [exe, "--yesno", text, f"--title={cfg.title}"]
    else:
        args = [exe, "--password", text, f"--title={cfg.title}"]

    try:
        proc = subprocess.run(args, capture_output=True, text=True,
                              timeout=cfg.timeout if cfg.timeout else None)
    except subprocess.TimeoutExpired:
        raise PromptTimeout(f"no answer within {cfg.timeout}s")

    if proc.returncode != 0:
        if proc.returncode == 1:
            raise PromptCancelled()
        raise BackendUnavailable((proc.stderr or "").strip() or "kdialog failed")
    if cfg.mode == "confirm":
        return "yes"
    return proc.stdout.rstrip("\n")


# --------------------------------------------------------------------------
# backend: terminal fallback
# --------------------------------------------------------------------------

def backend_tty(cfg: PromptConfig) -> str:
    hint = cfg.note + "\n" if cfg.note else ""
    label = f"{hint}{cfg.prompt or 'Enter value'}: "
    if cfg.mode == "confirm":
        label += " [y/N] "
        mask = False
    else:
        mask = cfg.mask

    try:
        value = _read_line_secure(label, cfg.timeout, mask)
    except (PromptTimeout, KeyboardInterrupt):
        raise
    except Exception as exc:
        raise BackendUnavailable(str(exc))

    if cfg.mode == "confirm":
        return "yes" if value.strip().lower() in ("y", "yes") else "no"
    return value


def _read_line_secure(prompt: str, timeout: int, mask: bool) -> str:
    """Read one line from the real terminal, honouring timeout and masking.

    Reads the console directly (CONIN$ on Windows, /dev/tty elsewhere) so the
    agent's stdin pipe is never consumed.
    """
    if os_name() == "windows":
        return _read_line_windows(prompt, timeout, mask)
    return _read_line_posix(prompt, timeout, mask)


def _read_line_windows(prompt: str, timeout: int, mask: bool) -> str:
    import msvcrt
    import time as _time

    sys.stderr.write(prompt)
    sys.stderr.flush()
    buf: list[str] = []
    deadline = _time.monotonic() + timeout if timeout and timeout > 0 else None
    while True:
        if msvcrt.kbhit():
            ch = msvcrt.getwch()
            if ch in ("\r", "\n"):
                sys.stderr.write("\n")
                sys.stderr.flush()
                return "".join(buf)
            if ch == "\x08":
                if buf:
                    buf.pop()
                    sys.stderr.write("\b \b")
                    sys.stderr.flush()
                continue
            if ch == "\x03":
                sys.stderr.write("\n")
                sys.stderr.flush()
                raise KeyboardInterrupt
            if ch in ("\x00", "\xe0"):        # function keys arrive as two codes
                msvcrt.getwch()
                continue
            if ch == "\x1a":                  # Ctrl-Z would also kill the reader
                continue
            buf.append(ch)
            sys.stderr.write("*" if mask else ch)
            sys.stderr.flush()
        else:
            if deadline is not None and _time.monotonic() > deadline:
                sys.stderr.write("\n")
                sys.stderr.flush()
                raise PromptTimeout(f"no answer within {timeout}s")
            _time.sleep(0.03)


def _read_line_posix(prompt: str, timeout: int, mask: bool) -> str:
    import select
    import termios
    import time as _time
    import tty as ttymod

    fd = os.open("/dev/tty", os.O_RDWR | os.O_NOCTTY)
    try:
        saved = termios.tcgetattr(fd)
        ttymod.setcbreak(fd)                  # signals stay alive, echo stays off
        os.write(fd, prompt.encode("utf-8", "replace"))
        buf: list[str] = []
        deadline = _time.monotonic() + timeout if timeout and timeout > 0 else None
        while True:
            wait = 0.05
            if deadline is not None:
                remain = deadline - _time.monotonic()
                if remain <= 0:
                    os.write(fd, b"\n")
                    raise PromptTimeout(f"no answer within {timeout}s")
                wait = min(wait, remain)
            ready, _, _ = select.select([fd], [], [], wait)
            if not ready:
                continue
            data = os.read(fd, 1)
            if not data:
                raise BackendUnavailable("terminal closed")
            ch = data.decode("utf-8", "replace")
            if ch in ("\r", "\n"):
                os.write(fd, b"\n")
                return "".join(buf)
            if ch in ("\x7f", "\x08"):
                if buf:
                    buf.pop()
                    os.write(fd, b"\b \b")
                continue
            if ch == "\x03":
                os.write(fd, b"\n")
                raise KeyboardInterrupt
            if ch == "\x04" and not buf:
                raise PromptCancelled()
            buf.append(ch)
            os.write(fd, b"*" if mask else ch.encode("utf-8"))
    finally:
        try:
            termios.tcsetattr(fd, termios.TCSADRAIN, saved)
        except Exception:
            pass
        os.close(fd)


BACKENDS = {
    "tk": backend_tk,
    "osascript": backend_osascript,
    "zenity": backend_zenity,
    "kdialog": backend_kdialog,
    "tty": backend_tty,
}


# --------------------------------------------------------------------------
# validation / output
# --------------------------------------------------------------------------

def validate(cfg: PromptConfig, value: str) -> Optional[str]:
    if cfg.mode == "confirm":
        return None
    if not value and not cfg.allow_empty:
        return "value is empty"
    if cfg.min_len and len(value) < cfg.min_len:
        return f"value shorter than {cfg.min_len} characters"
    if cfg.max_len and len(value) > cfg.max_len:
        return f"value longer than {cfg.max_len} characters"
    if cfg.charset == "digits" and value and not value.isdigit():
        return "value must contain digits only"
    if cfg.charset == "alnum" and value and not value.isalnum():
        return "value must be alphanumeric"
    return None


def emit(cfg: PromptConfig, value: str, backend: str) -> None:
    if cfg.as_json:
        payload = {"ok": True, "backend": backend, "mode": cfg.mode, "value": value}
        sys.stdout.buffer.write(json.dumps(payload, ensure_ascii=False).encode("utf-8") + b"\n")
    else:
        sys.stdout.buffer.write(value.encode("utf-8", "surrogateescape") + b"\n")
    sys.stdout.buffer.flush()


def emit_error(cfg: PromptConfig, code: int, reason: str, message: str) -> None:
    if cfg.as_json:
        payload = {"ok": False, "exit_code": code, "reason": reason, "error": message}
        sys.stderr.write(json.dumps(payload, ensure_ascii=False) + "\n")
    else:
        sys.stderr.write(f"askpass: {reason}: {message}\n")
    sys.stderr.flush()


# --------------------------------------------------------------------------
# driver
# --------------------------------------------------------------------------

def run_prompt(cfg: PromptConfig) -> int:
    candidates = [cfg.backend] if cfg.backend != "auto" else backend_candidates()
    errors = []
    for name in candidates:
        fn = BACKENDS.get(name)
        if fn is None:
            raise SystemExit(_usage(cfg, f"unknown backend: {name}"))
        if cfg.backend == "auto" and not backend_available(name):
            errors.append(f"{name}: unavailable")
            continue
        try:
            value = fn(cfg)
        except BackendUnavailable as exc:
            errors.append(f"{name}: {exc}")
            continue
        except PromptCancelled:
            emit_error(cfg, EXIT_CANCEL, "cancelled", "the user dismissed the prompt")
            return EXIT_CANCEL
        except PromptTimeout as exc:
            emit_error(cfg, EXIT_TIMEOUT, "timeout", str(exc))
            return EXIT_TIMEOUT

        problem = validate(cfg, value)
        if problem:
            emit_error(cfg, EXIT_INVALID, "invalid", problem)
            return EXIT_INVALID
        emit(cfg, value, name)
        return EXIT_OK

    emit_error(cfg, EXIT_NO_BACKEND, "no-backend",
               "no usable input backend here (" + "; ".join(errors or ["none"]) + ")")
    return EXIT_NO_BACKEND


def _usage(cfg: PromptConfig, message: str) -> int:
    emit_error(cfg, EXIT_USAGE, "usage", message)
    return EXIT_USAGE


def cmd_check(cfg: PromptConfig) -> int:
    lang_pref = getattr(cfg, "lang", "auto") or "auto"
    lang_effective = resolve_language(lang_pref)
    theme_pref = getattr(cfg, "theme", "auto") or "auto"
    theme_effective = (askpass_brand.resolve_theme(theme_pref)
                       if askpass_brand is not None else theme_pref)
    info = {
        "tool": "via54Askpass",
        "version": __version__,
        "platform": platform.system(),
        "platform_release": platform.release(),
        "python": platform.python_version(),
        "executable": sys.executable,
        "gui_session": has_gui_session(),
        "tty": has_tty(),
        "language": {
            "preference": lang_pref,
            "effective": lang_effective,
        },
        "theme": {
            "preference": theme_pref,
            "effective": theme_effective,
        },
        "brand": {
            "design_system": "via54Lab BIS/CIS v5.0 EI/EIS micro popup",
            "module": askpass_brand is not None,
            "assets": bool(askpass_brand is not None and askpass_brand.available()),
            "name": getattr(askpass_brand, "BRAND", {}).get("name", "via54 Askpass"),
            "version": getattr(askpass_brand, "BRAND", {}).get("version", ""),
            "theme": theme_effective,
            "lang": lang_effective,
            "ui": getattr(cfg, "ui", "brand"),
            "branded_surface": brand_surface_ready(),
        },
        "backends": [
            {
                "name": name,
                "available": backend_available(name),
                "branded": name == "tk" and brand_surface_ready(),
            }
            for name in backend_candidates() if name != "tty"
        ],
    }
    usable = next((b["name"] for b in info["backends"] if b["available"]), None)
    if not usable and info["tty"]:
        usable = "tty"
    info["selected"] = usable
    info["ready"] = usable is not None

    if cfg.as_json:
        sys.stdout.write(json.dumps(info, ensure_ascii=False, indent=2) + "\n")
    else:
        sys.stdout.write(f"via54Askpass {__version__}\n")
        sys.stdout.write(f"platform   : {info['platform']} {info['platform_release']}\n")
        sys.stdout.write(f"python     : {info['python']}\n")
        sys.stdout.write(f"gui session: {info['gui_session']}\n")
        sys.stdout.write(f"tty        : {info['tty']}\n")
        sys.stdout.write(
            "language   : %s (pref %s)\n" % (info["language"]["effective"], info["language"]["preference"])
        )
        sys.stdout.write(
            "theme      : %s (pref %s)\n" % (info["theme"]["effective"], info["theme"]["preference"])
        )
        brand = info["brand"]
        sys.stdout.write(
            "brand ui   : %s %s (%s, %s)\n"
            % (
                brand["name"],
                brand["version"],
                brand["theme"],
                "branded" if brand["branded_surface"] else "classic",
            )
        )
        for item in info["backends"]:
            sys.stdout.write(f"  backend {item['name']:<10}: {'available' if item['available'] else 'missing'}\n")
        sys.stdout.write(f"selected   : {usable or 'none'}\n")
    return EXIT_OK if info["ready"] else EXIT_NO_BACKEND


def cmd_backends(cfg: PromptConfig) -> int:
    rows = [{"name": n, "available": backend_available(n)} for n in backend_candidates()]
    if cfg.as_json:
        sys.stdout.write(json.dumps(rows, indent=2) + "\n")
    else:
        for row in rows:
            sys.stdout.write(f"{row['name']:<10} {'available' if row['available'] else 'missing'}\n")
    return EXIT_OK


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="askpass",
        description="Cross-platform secure prompt for AI agents. The value goes to stdout, everything else to stderr.",
    )
    parser.add_argument("--version", action="version", version=f"via54Askpass {__version__}")
    sub = parser.add_subparsers(dest="command")

    def add_common(p):
        p.add_argument("--title", default="via54Askpass", help="dialog title")
        p.add_argument("--prompt", default="Enter value", help="what the human should type")
        p.add_argument("--note", default="", help="extra context shown above the prompt")
        p.add_argument("--timeout", type=int, default=DEFAULT_TIMEOUT,
                       help=f"seconds before giving up (default {DEFAULT_TIMEOUT}, 0 = wait forever)")
        p.add_argument("--json", dest="as_json", action="store_true",
                       help="emit structured JSON instead of a bare line")
        p.add_argument("--backend", default="auto",
                       help="auto | tk | osascript | zenity | kdialog | tty")
        p.add_argument("--source", dest="source", default="",
                       help="who is asking (agent name / script), shown in the dialog header")
        p.add_argument("--theme", default="auto", choices=["auto", "light", "dark"],
                       help="branded surface theme; auto follows the desktop")
        p.add_argument("--lang", default="auto", choices=["auto", "zh", "en"],
                       help="UI language; pass the language of the ongoing conversation "
                            "(auto = ASKPASS_LANG > LANG/LC_ALL > OS UI language > English)")
        p.add_argument("--ui", default="brand", choices=["brand", "classic"],
                       help="brand = via54Lab branded surface, classic = plain Tk dialog")

    secret = sub.add_parser("secret", help="ask for a password / API key / any secret")
    add_common(secret)
    secret.add_argument("--min-len", type=int, default=0)
    secret.add_argument("--max-len", type=int, default=0)
    secret.add_argument("--charset", default="any", choices=["any", "digits", "alnum"])
    secret.add_argument("--allow-empty", action="store_true")
    secret.add_argument("--no-mask", action="store_true", help="show the typed characters")

    totp = sub.add_parser("totp", help="ask for a 6-digit one-time code")
    add_common(totp)
    totp.set_defaults(prompt="Enter the 6-digit code", mode="totp")

    confirm = sub.add_parser("confirm", help="ask a yes/no question")
    add_common(confirm)
    confirm.add_argument("--command", dest="command_text", default="",
                         help="the exact command being approved, shown verbatim")
    confirm.set_defaults(mode="confirm")

    check = sub.add_parser("check", help="report environment readiness")
    check.add_argument("--json", dest="as_json", action="store_true")
    check.add_argument("--theme", default="auto", choices=["auto", "light", "dark"])
    check.add_argument("--lang", default="auto", choices=["auto", "zh", "en"])
    check.add_argument("--ui", default="brand", choices=["brand", "classic"])

    backends = sub.add_parser("backends", help="list candidate backends")
    backends.add_argument("--json", dest="as_json", action="store_true")

    return parser


COMMANDS = ("secret", "totp", "confirm", "check", "backends", "version")
PROTOCOL_NAMES = (
    "ssh-askpass", "ssh-askpass.exe",
    "sudo-askpass", "sudo-askpass.exe",
    "git-askpass", "git-askpass.exe",
)


def protocol_mode(exe_name: str) -> bool:
    """True when we are being driven by OpenSSH / sudo / git as an askpass helper."""
    flag = os.environ.get("ASKPASS_PROTOCOL", "").strip().lower()
    if flag in ("1", "true", "yes", "on"):
        return True
    return os.path.basename(exe_name).lower() in PROTOCOL_NAMES


def askpass_protocol_config(raw):
    """Map the askpass protocol (SSH_ASKPASS & friends) onto a prompt config.

    OpenSSH, sudo and git all invoke the helper with a single positional
    argument that holds the prompt text. Supporting it means the tool can be
    dropped into SSH_ASKPASS / SUDO_ASKPASS / GIT_ASKPASS as-is.
    """
    return PromptConfig(
        mode="secret",
        title=os.environ.get("ASKPASS_TITLE", default_protocol_title()),
        prompt=raw,
        timeout=DEFAULT_TIMEOUT,
        requestor=os.environ.get("ASKPASS_SOURCE", "").strip(),
        theme=os.environ.get("ASKPASS_THEME", "auto"),
        lang=os.environ.get("ASKPASS_LANG", "auto"),
        ui=os.environ.get("ASKPASS_UI", "brand"),
    )


def main(argv=None) -> int:
    raw_argv = list(sys.argv[1:] if argv is None else argv)
    exe_name = sys.argv[0]
    if (
        raw_argv
        and not raw_argv[0].startswith("-")
        and raw_argv[0] not in COMMANDS
        and protocol_mode(exe_name)
    ):
        return run_prompt(askpass_protocol_config(" ".join(raw_argv)))

    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "check":
        return cmd_check(PromptConfig(as_json=getattr(args, "as_json", False), theme=getattr(args, "theme", "auto"),
                                  lang=getattr(args, "lang", "auto"),
                                  ui=getattr(args, "ui", "brand")))
    if args.command == "backends":
        return cmd_backends(PromptConfig(as_json=getattr(args, "as_json", False), theme=getattr(args, "theme", "auto"),
                                     lang=getattr(args, "lang", "auto"),
                                     ui=getattr(args, "ui", "brand")))
    if not args.command:
        parser.print_help(sys.stderr)
        return EXIT_USAGE

    cfg = PromptConfig(
        title=args.title,
        prompt=args.prompt,
        note=args.note,
        timeout=args.timeout,
        backend=args.backend,
        as_json=args.as_json,
        theme=getattr(args, "theme", "auto"),
        lang=getattr(args, "lang", "auto"),
        ui=getattr(args, "ui", "brand"),
        requestor=getattr(args, "source", "") or "",
        command=getattr(args, "command_text", "") or "",
    )

    if args.command == "secret":
        cfg.mode = "secret"
        cfg.min_len = args.min_len
        cfg.max_len = args.max_len
        cfg.charset = args.charset
        cfg.allow_empty = args.allow_empty
        cfg.mask = not args.no_mask
    elif args.command == "totp":
        cfg.mode = "totp"
        cfg.min_len = 6
        cfg.max_len = 6
        cfg.charset = "digits"
    elif args.command == "confirm":
        cfg.mode = "confirm"

    return run_prompt(cfg)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.stderr.write("askpass: interrupted\n")
        sys.exit(EXIT_CANCEL)
