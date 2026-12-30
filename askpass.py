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
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass, field
from typing import Optional

try:
    import askpass_brand
except Exception:  # branded surface is optional
    askpass_brand = None

__version__ = "1.3.0"

EXIT_OK = 0
EXIT_CANCEL = 1
EXIT_USAGE = 2
EXIT_NO_BACKEND = 3
EXIT_TIMEOUT = 4
EXIT_INVALID = 5

DEFAULT_TIMEOUT = 120
SELFTEST_ENV = "ASKPASS_SELFTEST_VALUE"
SELFTEST_ACTION_ENV = "ASKPASS_SELFTEST_ACTION"


def _configure_stdio() -> None:
    """Force UTF-8 text decoding/encoding on stderr/stdout without altering binary buffer writes."""
    for stream in (sys.stdout, sys.stderr):
        reconf = getattr(stream, "reconfigure", None)
        if reconf is not None:
            try:
                reconf(encoding="utf-8", errors="replace")
            except (AttributeError, OSError, ValueError):
                pass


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
    no_newline: bool = False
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
            import ctypes
            from ctypes import wintypes

            GENERIC_READ = 0x80000000
            FILE_SHARE_READ = 0x00000001
            FILE_SHARE_WRITE = 0x00000002
            OPEN_EXISTING = 3
            INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value

            k32 = ctypes.windll.kernel32
            k32.CreateFileW.restype = wintypes.HANDLE
            k32.CreateFileW.argtypes = [
                wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
                ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE,
            ]
            h = k32.CreateFileW(
                "CONIN$", GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_WRITE,
                None, OPEN_EXISTING, 0, None,
            )
            if not h or h == INVALID_HANDLE_VALUE:
                return False
            try:
                mode = wintypes.DWORD()
                return bool(k32.GetConsoleMode(h, ctypes.byref(mode)))
            finally:
                k32.CloseHandle(h)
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

    selftest_action = (os.environ.get(SELFTEST_ACTION_ENV) or "").strip().lower()
    if selftest_action == "cancel":
        root.after(200, cancel)
    elif selftest_action == "timeout":
        root.after(200, on_timeout)
    elif self_test is not None:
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
        ending = b"" if cfg.no_newline else b"\n"
        sys.stdout.buffer.write(value.encode("utf-8", "surrogateescape") + ending)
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

def _capture_prompt(cfg: PromptConfig) -> tuple:
    """Run prompt backends and return (exit_code, value, backend_name)."""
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
            return EXIT_CANCEL, "", name
        except PromptTimeout as exc:
            emit_error(cfg, EXIT_TIMEOUT, "timeout", str(exc))
            return EXIT_TIMEOUT, "", name

        # Strip only stray trailing CR from Windows/osascript/zenity; never touch spaces or tabs.
        if isinstance(value, str):
            value = value.rstrip("\r")

        problem = validate(cfg, value)
        if problem:
            emit_error(cfg, EXIT_INVALID, "invalid", problem)
            return EXIT_INVALID, "", name
        return EXIT_OK, value, name

    emit_error(cfg, EXIT_NO_BACKEND, "no-backend",
               "no usable input backend here (" + "; ".join(errors or ["none"]) + ")")
    return EXIT_NO_BACKEND, "", ""


def run_prompt(cfg: PromptConfig) -> int:
    code, value, backend = _capture_prompt(cfg)
    if code == EXIT_OK:
        emit(cfg, value, backend)
    return code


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
    secret.add_argument("-n", "--no-newline", action="store_true", help="omit trailing newline on stdout")

    totp = sub.add_parser("totp", help="ask for a 6-digit one-time code")
    add_common(totp)
    totp.add_argument("--min-len", type=int, default=6)
    totp.add_argument("--max-len", type=int, default=6)
    totp.add_argument("-n", "--no-newline", action="store_true", help="omit trailing newline on stdout")
    totp.set_defaults(prompt="Enter the 6-digit code", mode="totp")

    confirm = sub.add_parser("confirm", help="ask a yes/no question")
    add_common(confirm)
    confirm.add_argument("--command", dest="command_text", default="",
                         help="the exact command being approved, shown verbatim")
    confirm.add_argument("-n", "--no-newline", action="store_true", help="omit trailing newline on stdout")
    confirm.set_defaults(mode="confirm")

    pass_p = sub.add_parser("pass", help="ask for master passphrase (reuses cached session unless --no-session)")
    add_common(pass_p)
    pass_p.add_argument("--min-len", type=int, default=0)
    pass_p.add_argument("--max-len", type=int, default=0)
    pass_p.add_argument("--no-session", action="store_true", help="ignore cached master passphrase session")
    pass_p.add_argument("-n", "--no-newline", action="store_true", help="omit trailing newline on stdout")

    vault_p = sub.add_parser("vault", help="prompt for a secret and store it directly into v54-vault")
    add_common(vault_p)
    vault_p.add_argument("--vault-key", dest="vault_key", default="", help="vault key name (e.g. nas/dsm_password)")

    classify_p = sub.add_parser("classify", help="classify a protocol prompt without opening a dialog")
    classify_p.add_argument("text", nargs="+", help="prompt text to classify")
    classify_p.add_argument("--lang", default="auto", choices=["auto", "zh", "en"])
    classify_p.add_argument("--json", dest="as_json", action="store_true")

    sub.add_parser("version", help="print version and exit")

    check = sub.add_parser("check", help="report environment readiness")
    check.add_argument("--json", dest="as_json", action="store_true")
    check.add_argument("--theme", default="auto", choices=["auto", "light", "dark"])
    check.add_argument("--lang", default="auto", choices=["auto", "zh", "en"])
    check.add_argument("--ui", default="brand", choices=["brand", "classic"])

    backends = sub.add_parser("backends", help="list candidate backends")
    backends.add_argument("--json", dest="as_json", action="store_true")

    return parser


COMMANDS = ("secret", "totp", "confirm", "pass", "vault", "classify", "check", "backends", "version")
PROTOCOL_NAMES = (
    "ssh-askpass", "ssh-askpass.exe",
    "sudo-askpass", "sudo-askpass.exe",
    "git-askpass", "git-askpass.exe",
)

AUTH_KEYWORDS = (
    "password", "passphrase", "passcode", "pin", "token", "secret", "key",
    "username", "user name", "login", "sudo", "yes/no", "fingerprint",
    "verification", "totp", "otp", "2fa", "code", "credential", "auth",
    "密码", "口令", "动态码", "验证码", "密钥", "令牌", "确认",
)

LEGACY_FLAG_MAP = {
    "-title": "--title",
    "-prompt": "--prompt",
    "-note": "--note",
    "-timeoutsec": "--timeout",
    "-timeout": "--timeout",
    "-maxlength": "--max-len",
    "-minlength": "--min-len",
    "-json": "--json",
    "-nomask": "--no-mask",
    "-nonewline": "--no-newline",
    "-lang": "--lang",
    "-theme": "--theme",
    "-backend": "--backend",
    "-source": "--source",
    "-ui": "--ui",
    "-vaultkey": "--vault-key",
    "-nosession": "--no-session",
    "-allowempty": "--allow-empty",
    "-charset": "--charset",
    "-command": "--command",
}


def normalize_argv(raw_argv: list) -> list:
    """Translate single-dash PowerShell legacy flags (e.g. -Title) to argparse flags."""
    if not raw_argv:
        return raw_argv
    first = raw_argv[0]
    if not (first in COMMANDS or first.startswith("-")):
        return raw_argv
    out = []
    for tok in raw_argv:
        mapped = LEGACY_FLAG_MAP.get(tok.lower())
        out.append(mapped if mapped is not None else tok)
    return out


def _stem_lower(path_str: str) -> str:
    base = os.path.basename(path_str or "").lower()
    for ext in (".exe", ".cmd", ".ps1", ".pyz", ".py"):
        if base.endswith(ext):
            return base[:-len(ext)]
    return base


def looks_like_protocol_prompt(raw_argv: list) -> bool:
    """Heuristic detection for OpenSSH / Git / sudo askpass prompt strings."""
    if not raw_argv:
        return False
    first = raw_argv[0]
    if first.startswith("-") or first in COMMANDS:
        return False
    joined = " ".join(raw_argv).strip()
    if not joined:
        return False
    if joined[-1] in (":", "?", "\uff1a", "\uff1f"):
        return True
    low = joined.lower()
    if re.search(r"\b[a-z0-9._-]+@[a-z0-9._-]+\b", low):
        return True
    if any(ch.isspace() for ch in joined) and any(kw in low for kw in AUTH_KEYWORDS):
        return True
    return False


def protocol_mode(exe_name: str, raw_argv: Optional[list] = None) -> bool:
    """True when we are being driven by OpenSSH / sudo / git as an askpass helper."""
    flag = os.environ.get("ASKPASS_PROTOCOL", "").strip().lower()
    if flag in ("1", "true", "yes", "on"):
        return True
    base = os.path.basename(exe_name).lower()
    if base in PROTOCOL_NAMES:
        return True
    my_stem = _stem_lower(exe_name)
    for var in ("SSH_ASKPASS", "GIT_ASKPASS", "SUDO_ASKPASS"):
        val = os.environ.get(var, "").strip()
        if (
            val
            and _stem_lower(val) == my_stem
            and raw_argv
            and raw_argv[0] not in COMMANDS
            and not raw_argv[0].startswith("-")
            and looks_like_protocol_prompt(raw_argv)
        ):
            return True
    if raw_argv and looks_like_protocol_prompt(raw_argv):
        return True
    return False


def _extract_host(text: str) -> str:
    m = re.search(r"https?://(?:[^@/\s]+@)?([^/'\"\s:]+)", text, re.IGNORECASE)
    if m:
        return m.group(1)
    m = re.search(r"'([^']+)'", text)
    if m:
        return m.group(1)
    return ""


def _extract_key_name(text: str) -> str:
    m = re.search(r"['\"]([^'\"\n]+)['\"]", text)
    if not m:
        m = re.search(r"(?:passphrase\s+for\s+key|私钥口令|密钥口令|key|密钥)\s*['\"]?([^'\"\n:：]+)['\"]?", text, re.IGNORECASE)
    if not m:
        return ""
    raw = m.group(1).strip()
    return os.path.basename(raw.rstrip("/\\")) or raw


def classify_protocol_prompt(raw: str, lang: str = "auto") -> dict:
    """Classify an askpass protocol prompt into structured mode/mask/title metadata."""
    text = (raw or "").strip()
    low = text.lower()
    eff_lang = resolve_language(lang)
    zh = eff_lang == "zh"

    # 1. SSH host-key / yes-no confirmation
    if (
        "yes/no" in low
        or "continue connecting" in low
        or ("fingerprint" in low and ("authenticity" in low or "trust" in low or "continue" in low))
        or ("继续连接" in text)
        or ("指纹" in text and ("确认" in text or "信任" in text))
    ):
        return {
            "kind": "ssh_confirm",
            "mode": "confirm",
            "mask": False,
            "charset": "any",
            "min_len": 0,
            "max_len": 0,
            "title": "SSH 主机确认" if zh else "SSH Host Verification",
        }

    # 2. Git / HTTP Username (unmasked!)
    if (
        "username for" in low
        or re.search(r"\buser\s*name\s*[:：]", low)
        or re.search(r"^\s*login\s*[:：]", low)
        or ("用户名" in text and "密码" not in text)
    ) and "password" not in low and "密码" not in text:
        host = _extract_host(text)
        base_title = "Git 用户名" if zh else "Git Username"
        return {
            "kind": "git_username",
            "mode": "secret",
            "mask": False,
            "charset": "any",
            "min_len": 0,
            "max_len": 0,
            "title": f"{base_title} · {host}" if host else base_title,
        }

    # 3. Git / HTTP Password or Token
    if "password for" in low and ("http://" in low or "https://" in low or "git" in low):
        host = _extract_host(text)
        base_title = "Git 凭据 / 令牌" if zh else "Git Password / Token"
        return {
            "kind": "git_password",
            "mode": "secret",
            "mask": True,
            "charset": "any",
            "min_len": 0,
            "max_len": 0,
            "title": f"{base_title} · {host}" if host else base_title,
        }

    # 4. SSH Key Passphrase
    if "passphrase for key" in low or "passphrase" in low or "私钥口令" in text or "密钥口令" in text:
        key_name = _extract_key_name(text)
        base_title = "SSH 私钥口令" if zh else "SSH Key Passphrase"
        return {
            "kind": "ssh_passphrase",
            "mode": "secret",
            "mask": True,
            "charset": "any",
            "min_len": 0,
            "max_len": 0,
            "title": f"{base_title} · {key_name}" if key_name else base_title,
        }

    # 5. SSH Password (<user>@<host>'s password:)
    m_ssh = re.search(r"([a-zA-Z0-9._-]+@[a-zA-Z0-9._-]+)(?:'s)?\s+(?:password|密码)", text, re.IGNORECASE)
    if m_ssh:
        target = m_ssh.group(1)
        base_title = "SSH 密码" if zh else "SSH Password"
        return {
            "kind": "ssh_password",
            "mode": "secret",
            "mask": True,
            "charset": "any",
            "min_len": 0,
            "max_len": 0,
            "title": f"{base_title} · {target}",
        }

    # 6. Sudo Password
    if "[sudo]" in low or re.search(r"\bsudo\b", low):
        m_user = re.search(r"for\s+([a-zA-Z0-9._-]+)\s*[:：]", text, re.IGNORECASE)
        if not m_user:
            m_user = re.search(r"(?:\[sudo\]\s*)?([a-zA-Z0-9._-]+)\s*的密码", text)
        base_title = "sudo 密码" if zh else "sudo Password"
        return {
            "kind": "sudo_password",
            "mode": "secret",
            "mask": True,
            "charset": "any",
            "min_len": 0,
            "max_len": 0,
            "title": f"{base_title} · {m_user.group(1)}" if m_user else base_title,
        }

    # 7. TOTP / 2FA / One-time code
    if any(k in low for k in ("totp", "2fa", "one-time", "verification code", "6-digit", "otp code")) or any(
        k in text for k in ("动态码", "验证码", "一次性密码")
    ):
        return {
            "kind": "totp",
            "mode": "totp",
            "mask": True,
            "charset": "digits",
            "min_len": 6,
            "max_len": 6,
            "title": "动态验证码 (TOTP)" if zh else "Verification Code (TOTP)",
        }

    # 8. Generic secret
    return {
        "kind": "secret",
        "mode": "secret",
        "mask": True,
        "charset": "any",
        "min_len": 0,
        "max_len": 0,
        "title": "凭据请求" if zh else "Credentials Requested",
    }


def askpass_protocol_config(raw: str) -> PromptConfig:
    """Map the askpass protocol (SSH_ASKPASS & friends) onto a prompt config."""
    lang = os.environ.get("ASKPASS_LANG", "auto")
    info = classify_protocol_prompt(raw, lang=lang)
    return PromptConfig(
        mode=info["mode"],
        title=os.environ.get("ASKPASS_TITLE") or info["title"],
        prompt=raw,
        timeout=DEFAULT_TIMEOUT,
        min_len=info["min_len"],
        max_len=info["max_len"],
        charset=info["charset"],
        mask=info["mask"],
        requestor=os.environ.get("ASKPASS_SOURCE", "").strip(),
        theme=os.environ.get("ASKPASS_THEME", "auto"),
        lang=lang,
        ui=os.environ.get("ASKPASS_UI", "brand"),
    )


def _try_cached_master_pass() -> Optional[str]:
    env_val = os.environ.get("V54_MASTER_PASS")
    if env_val:
        return env_val
    if os_name() == "windows":
        root_cmd = r"D:\agent\ai\projects\via54OS\bin\v54-root.cmd"
        if os.path.isfile(root_cmd):
            try:
                proc = subprocess.run(
                    [root_cmd, "pass"], capture_output=True, text=True,
                    encoding="utf-8", errors="replace", timeout=5,
                    stdin=subprocess.DEVNULL,
                )
                if proc.returncode == 0 and proc.stdout.strip():
                    return proc.stdout.splitlines()[0]
            except Exception:
                return None
    return None


VAULT_PRESETS = {
    "nas/dsm_password": (
        "via54 凭据入库 · 群晖 NAS",
        "请输入 群晖 NAS（10.0.0.197）账号 veawho 的 DSM 登录密码",
        "用途：让 v54-root 在 NAS 上执行 sudo。密码只写入凭据库，不回显、不写日志、不进仓库。",
    ),
}


def _run_vault_store(args, cfg: PromptConfig) -> int:
    vault_key = (getattr(args, "vault_key", "") or "").strip()
    if not vault_key:
        emit_error(cfg, EXIT_USAGE, "usage", "vault mode requires --vault-key <name>")
        return EXIT_USAGE

    vault_cmd = shutil.which("v54-vault") or r"D:\agent\ai\projects\via54OS\bin\v54-vault.cmd"
    if not vault_cmd or not os.path.isfile(vault_cmd):
        emit_error(cfg, EXIT_NO_BACKEND, "no-backend", "v54-vault CLI is not available on this host")
        return EXIT_NO_BACKEND

    preset = VAULT_PRESETS.get(vault_key)
    zh = resolve_language(cfg.lang) == "zh"
    secret_cfg = PromptConfig(
        mode="secret",
        title=(cfg.title if cfg.title and cfg.title != "via54Askpass" else (preset[0] if preset else ("via54 凭据入库" if zh else "via54 Vault Store"))),
        prompt=(cfg.prompt if cfg.prompt and cfg.prompt != "Enter value" else (preset[1] if preset else (f"请输入要写入凭据库的密钥：{vault_key}" if zh else f"Enter secret value for '{vault_key}'"))),
        note=(cfg.note or (preset[2] if preset else ("仅在本机内存中使用并直接加密入库，不回显、不写日志。" if zh else "Encrypted directly into vault; never echoed or logged."))),
        timeout=cfg.timeout,
        mask=True,
        backend=cfg.backend,
        theme=cfg.theme,
        lang=cfg.lang,
        ui=cfg.ui,
        requestor=cfg.requestor,
    )
    code, secret_val, _ = _capture_prompt(secret_cfg)
    if code != EXIT_OK:
        return code

    master = _try_cached_master_pass()
    if not master:
        master_cfg = PromptConfig(
            mode="secret",
            title="via54 主密码" if zh else "via54 Master Passphrase",
            prompt="请输入主密码以解封凭据库" if zh else "Enter master vault passphrase",
            note="仅在本机内存中使用，不写入磁盘、不写入日志。" if zh else "Used in memory only; never written to disk or logs.",
            timeout=cfg.timeout,
            mask=True,
            backend=cfg.backend,
            theme=cfg.theme,
            lang=cfg.lang,
            ui=cfg.ui,
            requestor=cfg.requestor,
        )
        mcode, master, _ = _capture_prompt(master_cfg)
        if mcode != EXIT_OK:
            return mcode

    child_env = os.environ.copy()
    child_env["V54_MASTER_PASS"] = master
    child_env["V54_SET_VALUE"] = secret_val
    try:
        proc = subprocess.run(
            [vault_cmd, "set", vault_key, "--passphrase-env", "V54_MASTER_PASS", "--value-env", "V54_SET_VALUE"],
            env=child_env,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
    finally:
        child_env.pop("V54_MASTER_PASS", None)
        child_env.pop("V54_SET_VALUE", None)

    if proc.returncode == 0:
        sys.stderr.write(f"askpass: stored '{vault_key}' into vault (value not echoed)\n")
        sys.stderr.flush()
        return EXIT_OK
    safe_err = (proc.stderr or proc.stdout or "").replace(secret_val, "[REDACTED]").replace(master, "[REDACTED]").strip()
    emit_error(cfg, 5, "vault-failed", safe_err or f"v54-vault exited {proc.returncode}")
    return 5


def main(argv=None) -> int:
    _configure_stdio()
    raw_argv = list(sys.argv[1:] if argv is None else argv)
    exe_name = os.environ.get("VIA54_ASKPASS_ARGV0") or sys.argv[0]
    exe_stem = _stem_lower(exe_name)

    if not raw_argv and exe_stem.startswith("v54-ask"):
        raw_argv = ["secret"]

    if (
        raw_argv
        and not raw_argv[0].startswith("-")
        and raw_argv[0] not in COMMANDS
        and protocol_mode(exe_name, raw_argv)
    ):
        return run_prompt(askpass_protocol_config(" ".join(raw_argv)))

    norm_argv = normalize_argv(raw_argv)
    if norm_argv and norm_argv[0].startswith("-") and norm_argv[0] not in ("-h", "--help", "--version"):
        if norm_argv[0] in ("--title", "--prompt", "--note", "--timeout", "--max-len", "--min-len", "--json", "--no-mask", "--no-newline", "--lang", "--theme", "--backend", "--source", "--ui", "--allow-empty", "--charset"):
            norm_argv = ["secret"] + norm_argv
    parser = build_parser()
    args = parser.parse_args(norm_argv)

    if args.command == "version":
        sys.stdout.buffer.write(f"via54Askpass {__version__}\n".encode("utf-8"))
        sys.stdout.buffer.flush()
        return EXIT_OK
    if args.command == "classify":
        text = " ".join(args.text)
        info = classify_protocol_prompt(text, lang=getattr(args, "lang", "auto"))
        info["prompt"] = text
        sys.stdout.buffer.write((json.dumps(info, ensure_ascii=False) + "\n").encode("utf-8"))
        sys.stdout.buffer.flush()
        return EXIT_OK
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
        no_newline=getattr(args, "no_newline", False),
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
    elif args.command == "pass":
        cfg.mode = "secret"
        cfg.mask = True
        if cfg.title == "via54Askpass":
            cfg.title = "via54 主密码" if resolve_language(cfg.lang) == "zh" else "via54 Master Passphrase"
        if not getattr(args, "no_session", False):
            cached = _try_cached_master_pass()
            if cached:
                emit(cfg, cached, "session")
                return EXIT_OK
    elif args.command == "vault":
        return _run_vault_store(args, cfg)

    return run_prompt(cfg)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.stderr.write("askpass: interrupted\n")
        sys.exit(EXIT_CANCEL)
