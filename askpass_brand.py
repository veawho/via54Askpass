"""via54Lab branded prompt surface for via54Askpass.

Implements the via54Lab v5.0 ``EI/EIS`` micro-popup skeleton:

* 520 px (secret / TOTP) and 390 px (confirm) zero-chrome compact frames
* single-line Tier 2 navbar lockup pinned in the title row
* signal blue ``#0866FF`` primary action, pill status semantics
* 8 pt spacing scale (4/8/12/16/24/32/48), squircle-ish radii (14/20)
* spring-ish hover lift (-2 px) and 160-260 ms colour transitions
* cosmic-dark variant (``#040D24 -> #091536``) when the OS prefers dark
* TOTP six-cell segmented code entry with a 30 s countdown rail

The module is imported by ``askpass.py`` and is intentionally dependency free:
the only third-party artefact is the embedded brand asset module, which holds
base64 PNGs so no image library is required at runtime.
"""

from __future__ import annotations

import base64
import os
import sys

try:  # pragma: no cover - tkinter may be missing on headless hosts
    import tkinter as tk
    from tkinter import font as tkfont
except Exception:  # pragma: no cover
    tk = None  # type: ignore[assignment]
    tkfont = None  # type: ignore[assignment]

try:
    from askpass_brand_assets import ASSETS
except Exception:  # pragma: no cover - assets missing
    ASSETS = {}

__all__ = [
    "run",
    "available",
    "tokens_for",
    "resolve_theme",
    "resolve_language",
    "SUPPORTED_LANGUAGES",
    "BRAND",
]


BRAND = {
    "name": "via54 Askpass",
    "product": "via54Askpass",
    "lab": "via54Lab",
    "tagline": "Scalable Automation Lab",
    "version": "1.3.0",
}

SUPPORTED_LANGUAGES = ("zh", "en")

# ---------------------------------------------------------------------------
# design tokens (mirrors via54Brand/tokens/via54-desktop-palette.json v6.1)
# ---------------------------------------------------------------------------

LIGHT = {
    "canvas": "#F5F6F8",
    "surface": "#FFFFFF",
    "surface_alt": "#EEF0F4",
    "surface_sunken": "#E3E7EE",
    "border": "#E2E5EB",
    "border_strong": "#CBD5E1",
    "text": "#111318",
    "text_muted": "#4B5565",
    "text_faint": "#7A8496",
    "primary": "#0866FF",
    "primary_hover": "#0052D9",
    "primary_press": "#003EC4",
    "on_primary": "#FFFFFF",
    "pill_bg": "#E6F0FF",
    "pill_fg": "#0866FF",
    "success": "#167934",
    "warning": "#9A5500",
    "danger": "#B42318",
    "danger_soft": "#FEECEB",
    "shadow": "#DCE1EA",
    "hover_ghost": "#EEF0F4",
}

DARK = {
    "canvas": "#111215",
    "surface": "#1D1E22",
    "surface_alt": "#25272D",
    "surface_sunken": "#2E3138",
    "border": "#31343D",
    "border_strong": "#1E3A7B",
    "text": "#EAF2FF",
    "text_muted": "#9DB0D4",
    "text_faint": "#6E82A8",
    "primary": "#1E88FF",
    "primary_hover": "#4D97FF",
    "primary_press": "#0866FF",
    "on_primary": "#04122E",
    "pill_bg": "#0F204B",
    "pill_fg": "#85B8FF",
    "success": "#34D399",
    "warning": "#FBBF24",
    "danger": "#F87171",
    "danger_soft": "#2A1A2C",
    "shadow": "#02081A",
    "hover_ghost": "#0F204B",
}

SPACING = (4, 8, 12, 16, 24, 32, 48, 64)
RADIUS_SM, RADIUS_MD, RADIUS_LG, RADIUS_PILL = 8, 14, 20, 999

DISPLAY_STACK = (
    "Segoe UI Variable Display",
    "Segoe UI Variable Text",
    "Segoe UI",
    "SF Pro Display",
    "Helvetica Neue",
    "Inter",
    "Noto Sans",
    "DejaVu Sans",
)
MONO_STACK = (
    "JetBrains Mono",
    "Cascadia Mono",
    "Consolas",
    "SF Mono",
    "Menlo",
    "DejaVu Sans Mono",
    "Courier New",
)

TOKENS = {"light": LIGHT, "dark": DARK}


def available() -> bool:
    """True when a branded Tk surface can be created on this host."""
    return tk is not None and bool(ASSETS)


def resolve_theme(preference: str = "auto") -> str:
    """Resolve ``auto`` into ``light``/``dark`` using the desktop preference."""
    if preference in ("light", "dark"):
        return preference
    env = (os.environ.get("ASKPASS_THEME") or "").strip().lower()
    if env in ("light", "dark"):
        return env
    try:
        if sys.platform == "win32":
            import winreg

            key = winreg.OpenKey(
                winreg.HKEY_CURRENT_USER,
                r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize",
            )
            value, _ = winreg.QueryValueEx(key, "AppsUseLightTheme")
            winreg.CloseKey(key)
            return "light" if int(value) else "dark"
        if sys.platform == "darwin":
            import subprocess

            out = subprocess.run(
                ["defaults", "read", "-g", "AppleInterfaceStyle"],
                capture_output=True,
                text=True,
                timeout=2,
            )
            return "dark" if "Dark" in (out.stdout or "") else "light"
        import subprocess

        out = subprocess.run(
            ["gsettings", "get", "org.gnome.desktop.interface", "color-scheme"],
            capture_output=True,
            text=True,
            timeout=2,
        )
        return "dark" if "dark" in (out.stdout or "").lower() else "light"
    except Exception:
        return "light"


def _normalize_language(value) -> str:
    """Map a loose language tag (``zh-CN``, ``en_US.UTF-8``) onto ``zh``/``en``."""
    text = (value or "").strip().strip('"').lower()
    if not text:
        return ""
    text = text.split(":")[0].split(".")[0].split("@")[0].replace("-", "_")
    head = text.split("_")[0]
    if head == "zh":
        return "zh"
    if head == "en":
        return "en"
    return ""


def _windows_ui_language() -> str:
    """Ask Windows for the user's UI language; ``""`` when unknown/not Windows."""
    if sys.platform != "win32":
        return ""
    try:
        import ctypes

        lang = ctypes.windll.kernel32.GetUserDefaultUILanguage()
        if not lang:
            return ""
        primary = lang & 0xFF
        if primary in (0x04, 0x02):  # LANG_CHINESE / LANG_CHINESE_SIMPLIFIED|TRADITIONAL
            return "zh"
        if primary == 0x09:          # LANG_ENGLISH
            return "en"
        return ""
    except Exception:
        return ""


def resolve_language(preference: str = "auto") -> str:
    """Resolve the effective UI language: ``zh`` or ``en``.

    Priority (highest first):

    1. explicit ``--lang zh|en`` from the caller
    2. ``ASKPASS_LANG`` environment variable
    3. ``LANG`` / ``LC_ALL`` / ``LANGUAGE`` locale variables
    4. Windows ``GetUserDefaultUILanguage()``
    5. English as the final fallback

    ``auto`` (or any unknown value) means "consult the next source in line".
    Callers are expected to pass the language of the ongoing conversation so
    the popup matches whatever language the agent is talking to the human in.
    """
    chosen = _normalize_language(preference)
    if chosen:
        return chosen

    chosen = _normalize_language(os.environ.get("ASKPASS_LANG"))
    if chosen:
        return chosen

    for name in ("LC_ALL", "LC_MESSAGES", "LANG", "LANGUAGE"):
        chosen = _normalize_language(os.environ.get(name))
        if chosen:
            return chosen

    chosen = _windows_ui_language()
    if chosen:
        return chosen

    return "en"


def tokens_for(theme: str) -> dict:
    return TOKENS.get(theme, LIGHT)


def _pick_family(root: "tk.Tk", stack) -> str:
    try:
        families = {name.lower() for name in tkfont.families(root)}
    except Exception:
        return stack[-1]
    for family in stack:
        if family.lower() in families:
            return family
    return stack[-1]


def _load_logo(root: "tk.Tk", dark: bool):
    """Return a PhotoImage for the Tier 2 navbar lockup (26 px, 2x aware)."""
    try:
        scaling = root.winfo_fpixels("1i") / 72.0
    except Exception:
        scaling = 1.0
    if scaling >= 1.5:
        key = "LOCKUP_DARK_2X" if dark else "LOCKUP_LIGHT_2X"
    else:
        key = "LOCKUP_DARK_1X" if dark else "LOCKUP_LIGHT_1X"
    data = ASSETS.get(key)
    if not data:
        return None
    try:
        image = tk.PhotoImage(data=data)
        if scaling >= 1.5:
            image = image.subsample(2, 2)
        return image
    except Exception:
        return None


def _set_window_icon(root: "tk.Tk", dark: bool) -> None:
    images = []
    for key in ("MARK_SQUIRCLE_64", "MARK_DARK_64" if dark else "MARK_64", "MARK_32"):
        data = ASSETS.get(key)
        if not data:
            continue
        try:
            images.append(tk.PhotoImage(data=data))
        except Exception:
            continue
    if images:
        try:
            root.iconphoto(True, *images)
            root._v54_icons = images  # keep references alive
        except Exception:
            pass


def _round_rect(canvas: "tk.Canvas", x1, y1, x2, y2, radius, **kwargs):
    """Squircle-ish rounded rectangle drawn as a smoothed polygon."""
    radius = max(0, min(radius, (x2 - x1) / 2, (y2 - y1) / 2))
    points = [
        x1 + radius, y1,
        x2 - radius, y1,
        x2, y1,
        x2, y1 + radius,
        x2, y2 - radius,
        x2, y2,
        x2 - radius, y2,
        x1 + radius, y2,
        x1, y2,
        x1, y2 - radius,
        x1, y1 + radius,
        x1, y1,
    ]
    return canvas.create_polygon(points, smooth=True, splinesteps=24, **kwargs)


def _apply_native_corner(root: "tk.Tk") -> None:
    """Ask DWM for rounded corners on Windows 11 (silently ignore elsewhere)."""
    if sys.platform != "win32":
        return
    try:
        import ctypes

        hwnd = ctypes.windll.user32.GetParent(root.winfo_id()) or root.winfo_id()
        preference = ctypes.c_int(2)  # DWMWCP_ROUND
        ctypes.windll.dwmapi.DwmSetWindowAttribute(
            hwnd, 33, ctypes.byref(preference), ctypes.sizeof(preference)
        )
    except Exception:
        pass


# ---------------------------------------------------------------------------
# widgets
# ---------------------------------------------------------------------------


class V54Button(tk.Canvas):
    """Pill button with hover lift, press feedback and a focus ring."""

    def __init__(self, master, theme, family, text, command, *, variant="primary",
                 width=104, height=36, font_size=11, on_motion=None):
        self.theme = theme
        super().__init__(
            master,
            width=width,
            height=height,
            bg=theme["surface"],
            highlightthickness=0,
            bd=0,
            cursor="hand2",
        )
        self.family = family
        self.text = text
        self.command = command
        self.variant = variant
        self.w = width
        self.h = height
        self.font_size = font_size
        self._hover = False
        self._pressed = False
        self._enabled = True
        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)
        self.bind("<ButtonPress-1>", self._on_press)
        self.bind("<ButtonRelease-1>", self._on_release)
        self.bind("<Configure>", lambda _e: self._draw())
        self.bind("<FocusIn>", lambda _e: self._draw())
        self.bind("<FocusOut>", lambda _e: self._draw())
        self._draw()

    # -- state -------------------------------------------------------------
    def set_text(self, text: str) -> None:
        self.text = text
        self._draw()

    def set_enabled(self, enabled: bool) -> None:
        self._enabled = enabled
        self.configure(cursor="hand2" if enabled else "arrow")
        self._draw()

    def _on_enter(self, _event=None):
        self._hover = True
        self._draw()

    def _on_leave(self, _event=None):
        self._hover = False
        self._pressed = False
        self._draw()

    def _on_press(self, _event=None):
        if not self._enabled:
            return
        self._pressed = True
        self._draw()

    def _on_release(self, _event=None):
        if not self._enabled:
            return
        was_pressed = self._pressed
        self._pressed = False
        self._draw()
        if was_pressed and self.command:
            self.command()

    # -- paint -------------------------------------------------------------
    def _palette(self):
        t = self.theme
        if self.variant == "primary":
            if not self._enabled:
                return t["surface_sunken"], t["text_faint"], t["surface_sunken"]
            if self._pressed:
                return t["primary_press"], t["on_primary"], t["primary_press"]
            if self._hover:
                return t["primary_hover"], t["on_primary"], t["primary_hover"]
            return t["primary"], t["on_primary"], t["primary"]
        if not self._enabled:
            return t["surface"], t["text_faint"], t["border"]
        if self._pressed:
            return t["surface_sunken"], t["text"], t["border_strong"]
        if self._hover:
            return t["hover_ghost"], t["text"], t["border_strong"]
        return t["surface"], t["text_muted"], t["border"]

    def _draw(self) -> None:
        self.delete("all")
        fill, fg, outline = self._palette()
        w = self.winfo_width() or self.w
        h = self.winfo_height() or self.h
        lift = 2 if (self._hover and self._enabled and not self._pressed) else 0
        y1, y2 = 2, h - 1 - lift
        if self._hover and self._enabled and not self._pressed:
            _round_rect(self, 2, y2, w - 2, y2 + 2.5, 10, fill=self.theme["shadow"], outline="")
        _round_rect(self, 1, y1, w - 1, y2, 10, fill=fill, outline=outline, width=1)
        if self.focus_get() is self:
            _round_rect(self, -0.5, y1 - 1.5, w + 0.5, y2 + 1.5, 12,
                        fill="", outline=self.theme["primary"], width=1)
        self.create_text(
            w / 2,
            (y1 + y2) / 2,
            text=self.text,
            fill=fg,
            font=(self.family, self.font_size, "bold" if self.variant == "primary" else "normal"),
        )


class V54Pill(tk.Canvas):
    """Status pill: the via54Lab semantic capsule."""

    def __init__(self, master, theme, family, text, *, tone="info", height=20, font_size=8):
        self.theme = theme
        self.text = text
        self.tone = tone
        self.h = height
        self.font_size = font_size
        text_w = max(len(text) * (font_size + 1), 48)
        super().__init__(master, width=text_w + 20, height=height,
                         bg=theme["surface"], highlightthickness=0, bd=0)
        self.family = family
        self._draw()

    def _colors(self):
        t = self.theme
        tone = self.tone
        if tone == "danger":
            return t["danger_soft"], t["danger"]
        if tone == "success":
            return t["pill_bg"], t["success"]
        if tone == "warning":
            return t["pill_bg"], t["warning"]
        return t["pill_bg"], t["pill_fg"]

    def _draw(self):
        self.delete("all")
        bg, fg = self._colors()
        w = self.winfo_width() or int(self["width"])
        _round_rect(self, 0, 0, w, self.h, self.h / 2, fill=bg, outline=bg)
        self.create_text(w / 2, self.h / 2, text=self.text, fill=fg,
                         font=(self.family, self.font_size, "bold"))


class V54Field(tk.Frame):
    """Squircle input shell: 1 px hairline -> 2 px signal blue on focus."""

    def __init__(self, master, theme, family, *, show="\u2022", height=44,
                 font_size=13, justify="left", digits_only=False, big=False):
        super().__init__(master, bg=theme["surface"], height=height)
        self.theme = theme
        self.h = height
        self.focused = False
        self.canvas = tk.Canvas(self, bg=theme["surface"], highlightthickness=0, bd=0, height=height)
        self.canvas.pack(fill="both", expand=True)
        self.var = tk.StringVar()
        self.entry = tk.Entry(
            self.canvas,
            textvariable=self.var,
            bd=0,
            relief="flat",
            highlightthickness=0,
            bg=theme["surface"],
            fg=theme["text"],
            insertbackground=theme["primary"],
            font=(family, font_size + (4 if big else 0), "normal"),
            show=show,
            justify=justify,
        )
        if digits_only:
            self.entry.configure(validate="key",
                                 validatecommand=(self.register(self._digits), "%P"))
        self._win = self.canvas.create_window(16, height / 2, window=self.entry,
                                             anchor="w", width=320, height=height - 18)
        self.canvas.bind("<Configure>", self._layout)
        self.entry.bind("<FocusIn>", self._focus_in)
        self.entry.bind("<FocusOut>", self._focus_out)
        self.canvas.bind("<Button-1>", lambda _e: self.entry.focus_set())

    def _digits(self, proposed: str) -> bool:
        if proposed == "":
            return True
        if proposed.isdigit():
            if len(proposed) == 1:
                return True
            self.after_idle(lambda p=proposed: self.set(p))
            return False
        digits = "".join(ch for ch in proposed if ch.isdigit())
        if len(digits) > 1:
            self.after_idle(lambda p=digits: self.set(p))
        return False

    def _layout(self, event=None):
        w = self.canvas.winfo_width()
        self.canvas.coords(self._win, 16, self.h / 2)
        self.canvas.itemconfigure(self._win, width=max(40, w - 32))
        self._paint()

    def _focus_in(self, _event=None):
        self.focused = True
        self._paint()

    def _focus_out(self, _event=None):
        self.focused = False
        self._paint()

    def _paint(self):
        self.canvas.delete("shell")
        w = self.canvas.winfo_width() or 320
        h = self.h
        color = self.theme["primary"] if self.focused else self.theme["border"]
        width = 2 if self.focused else 1
        _round_rect(self.canvas, 1, 1, w - 1, h - 1, RADIUS_MD,
                    fill=self.theme["surface"], outline=color, width=width, tags="shell")
        self.canvas.tag_lower("shell")

    def get(self) -> str:
        return self.var.get()

    def set(self, value: str) -> None:
        self.var.set(value)

    def reveal(self, shown: bool) -> None:
        self.entry.configure(show="" if shown else "\u2022")

    def focus(self) -> None:
        self.entry.focus_set()

    def bind_key(self, sequence: str, handler) -> None:
        self.entry.bind(sequence, handler)


class V54CodeCells(tk.Frame):
    """Six squircle cells for TOTP, with paste fan-out and arrow navigation."""

    def __init__(self, master, theme, family, *, length=6):
        super().__init__(master, bg=theme["surface"])
        self.theme = theme
        self.length = length
        self.cells = []
        for index in range(length):
            cell = tk.Entry(
                self,
                width=1,
                bd=0,
                relief="flat",
                highlightthickness=0,
                justify="center",
                bg=theme["surface_sunken"],
                fg=theme["text"],
                insertbackground=theme["primary"],
                font=(family, 20, "bold"),
            )
            cell.grid(row=0, column=index, padx=(0, 8), ipady=8, sticky="ew")
            cell.configure(validate="key", validatecommand=(self.register(self._digits), "%P"))
            cell.bind("<KeyRelease>", lambda event, i=index: self._on_key(event, i))
            cell.bind("<FocusIn>", lambda event, i=index: self._on_focus(i))
            cell.bind("<FocusOut>", lambda event, i=index: self._on_blur(i))
            cell.bind("<<Paste>>", self._on_paste)
            self.columnconfigure(index, weight=1)
            self.cells.append(cell)

    def _digits(self, proposed: str) -> bool:
        if proposed == "":
            return True
        if proposed.isdigit():
            if len(proposed) == 1:
                return True
            self.after_idle(lambda p=proposed: self.set(p))
            return False
        digits = "".join(ch for ch in proposed if ch.isdigit())
        if len(digits) > 1:
            self.after_idle(lambda p=digits: self.set(p))
        return False

    def _paint(self, index: int, focused: bool) -> None:
        cell = self.cells[index]
        cell.configure(bg=self.theme["surface_sunken"] if not focused else self.theme["surface"])
        if focused:
            cell.configure(highlightthickness=2, highlightbackground=self.theme["primary"],
                           highlightcolor=self.theme["primary"])
        else:
            cell.configure(highlightthickness=1, highlightbackground=self.theme["border"],
                           highlightcolor=self.theme["border"])

    def _on_focus(self, index: int) -> None:
        self._paint(index, True)
        self.cells[index].selection_range(0, "end")

    def _on_blur(self, index: int) -> None:
        self._paint(index, False)

    def _on_key(self, event, index: int) -> None:
        key = event.keysym
        value = self.cells[index].get()
        if key in ("BackSpace",) and not value and index > 0:
            self.cells[index - 1].focus_set()
            self.cells[index - 1].delete(max(0, len(self.cells[index - 1].get()) - 1), "end")
            return
        if key in ("Left",) and index > 0:
            self.cells[index - 1].focus_set()
            return
        if key in ("Right",) and index < self.length - 1:
            self.cells[index + 1].focus_set()
            return
        if value.isdigit() and index < self.length - 1:
            self.cells[index + 1].focus_set()
            self.cells[index + 1].selection_range(0, "end")

    def _on_paste(self, _event=None) -> str:
        try:
            text = self.clipboard_get()
        except Exception:
            return "break"
        digits = "".join(ch for ch in text if ch.isdigit())
        if not digits:
            return "break"
        self.set(digits)
        return "break"

    def set(self, value: str) -> None:
        digits = "".join(ch for ch in value if ch.isdigit())
        for index, cell in enumerate(self.cells):
            cell.delete(0, "end")
            if index < len(digits):
                cell.insert(0, digits[index])
        target = min(len(digits), self.length - 1)
        if self.cells:
            self.cells[target].focus_set()

    def get(self) -> str:
        return "".join(cell.get() for cell in self.cells).strip()

    def focus(self) -> None:
        if self.cells:
            self.cells[0].focus_set()


# ---------------------------------------------------------------------------
# surface
# ---------------------------------------------------------------------------


class PromptSurface:
    """The branded prompt window itself."""

    WIDTH_SECRET = 520
    WIDTH_CONFIRM = 390
    PAD = 24

    def __init__(self, cfg, selftest=None):
        self.cfg = cfg
        self.selftest = selftest
        self.theme_name = resolve_theme(getattr(cfg, "theme", "auto"))
        self.theme = tokens_for(self.theme_name)
        self.lang_name = resolve_language(getattr(cfg, "lang", "auto"))
        self.value = None
        self.cancelled = True
        self.timedout = False
        self.deadline = None
        self.last_error = ""

        try:
            self.root = tk.Tk()
        except Exception as exc:
            raise RuntimeError(str(exc))

        self.family = _pick_family(self.root, DISPLAY_STACK)
        self.mono = _pick_family(self.root, MONO_STACK)

        mode = getattr(cfg, "mode", "secret")
        self.is_confirm = mode == "confirm"
        self.is_totp = mode == "totp"
        width = self.WIDTH_CONFIRM if self.is_confirm else self.WIDTH_SECRET

        self.root.withdraw()
        self.root.title(f'{BRAND["name"]} · {BRAND["product"]}')
        self.root.configure(bg=self.theme["surface"])
        _set_window_icon(self.root, self.theme_name == "dark")

        self.frameless = self._use_frameless()
        if self.frameless:
            self.root.overrideredirect(True)

        self.root.columnconfigure(0, weight=1)
        self.body = tk.Frame(self.root, bg=self.theme["surface"])
        self.body.pack(fill="both", expand=True)

        self._build(width)
        self._bind_shortcuts()
        self.root.update_idletasks()
        self._place(width)
        _apply_native_corner(self.root)
        self.root.deiconify()
        self.root.attributes("-topmost", True)
        self.root.lift()
        try:
            self.root.focus_force()
        except Exception:
            pass
        self._focus_target()
        self._start_clock()

    # -- chrome ------------------------------------------------------------
    def _use_frameless(self) -> bool:
        # macOS overrideredirect windows lose keyboard focus; keep native chrome.
        return sys.platform != "darwin"

    def _build(self, width: int) -> None:
        t = self.theme
        self.rail = tk.Canvas(self.body, height=3, bg=t["surface"], highlightthickness=0, bd=0)
        self.rail.pack(fill="x", side="top")
        self.rail_bar = self.rail.create_rectangle(0, 0, width, 3, fill=t["primary"], outline="")

        header = tk.Frame(self.body, bg=t["surface"], height=44)
        header.pack(fill="x", side="top")
        header.pack_propagate(False)

        logo = _load_logo(self.root, self.theme_name == "dark")
        if logo is not None:
            label = tk.Label(header, image=logo, bg=t["surface"], bd=0)
            label.image = logo
            label.pack(side="left", padx=(self.PAD - 4, 0))
        else:
            tk.Label(header, text="via54Lab", bg=t["surface"], fg=t["primary"],
                     font=(self.family, 12, "bold")).pack(side="left", padx=(self.PAD - 4, 0))

        self.pill = V54Pill(header, t, self.family, self._pill_text(), tone="info")
        self.pill.pack(side="left", padx=(10, 0), pady=(2, 0))

        if self.frameless:
            close = tk.Canvas(header, width=28, height=28, bg=t["surface"],
                              highlightthickness=0, bd=0, cursor="hand2")
            close.pack(side="right", padx=(0, self.PAD - 6))
            close.create_text(14, 14, text="\u2715", fill=t["text_faint"], font=(self.family, 11))
            close.bind("<Button-1>", lambda _e: self.cancel())
            close.bind("<Enter>", lambda _e: close.itemconfigure(1, fill=t["danger"]))
            close.bind("<Leave>", lambda _e: close.itemconfigure(1, fill=t["text_faint"]))

        requestor = (getattr(self.cfg, "requestor", "") or "").strip()
        if requestor:
            tk.Label(
                header,
                text=self._t("来源 · ", "from · ") + requestor,
                bg=t["surface"],
                fg=t["text_faint"],
                font=(self.family, 9),
            ).pack(side="right", padx=(0, 6), pady=(2, 0))

        self._drag_widgets = [header, self.body, self.rail]
        for widget in (header, self.rail):
            widget.bind("<ButtonPress-1>", self._drag_start)
            widget.bind("<B1-Motion>", self._drag_move)

        divider = tk.Frame(self.body, bg=t["border"], height=1)
        divider.pack(fill="x", side="top")

        content = tk.Frame(self.body, bg=t["surface"])
        content.pack(fill="both", expand=True, padx=self.PAD, pady=(18, 20))

        title_text = getattr(self.cfg, "title", "") or "via54Lab secure input"
        self.title = tk.Label(content, text=title_text, bg=t["surface"], fg=t["text"],
                             font=(self.family, 16, "bold"), anchor="w", justify="left")
        self.title.pack(fill="x")

        self.note = tk.Label(content, text=getattr(self.cfg, "note", "") or "",
                             bg=t["surface"], fg=t["text_muted"],
                             font=(self.family, 10), anchor="w", justify="left",
                             wraplength=width - 2 * self.PAD - 8)
        if getattr(self.cfg, "note", ""):
            self.note.pack(fill="x", pady=(6, 0))

        command_text = (getattr(self.cfg, "command", "") or "").strip()
        if command_text:
            strip = tk.Frame(content, bg=t["surface_alt"],
                             highlightthickness=1, highlightbackground=t["border"])
            strip.pack(fill="x", pady=(12, 0))
            tk.Label(
                strip,
                text="$ " + command_text,
                bg=t["surface_alt"],
                fg=t["text"],
                font=(self.mono, 10),
                anchor="w",
                justify="left",
                wraplength=width - 2 * self.PAD - 28,
                padx=10,
                pady=8,
            ).pack(fill="x")

        prompt_text = getattr(self.cfg, "prompt", "") or "Enter value"
        self.prompt = tk.Label(content, text=prompt_text, bg=t["surface"], fg=t["text_muted"],
                               font=(self.family, 10), anchor="w", justify="left",
                               wraplength=width - 2 * self.PAD - 8)
        self.prompt.pack(fill="x", pady=(10 if command_text else 12, 8))

        self.field = None
        self.cells = None
        if self.is_totp:
            self.cells = V54CodeCells(content, t, self.mono, length=6)
            self.cells.pack(fill="x", pady=(2, 6))
        elif not self.is_confirm:
            self.field = V54Field(
                content,
                t,
                self.mono if getattr(self.cfg, "mask", True) else self.family,
                show="\u2022" if getattr(self.cfg, "mask", True) else "",
                height=44,
                font_size=13,
                justify="center" if getattr(self.cfg, "charset", "any") == "digits" else "left",
                digits_only=getattr(self.cfg, "charset", "any") == "digits",
                big=getattr(self.cfg, "charset", "any") == "digits",
            )
            self.field.pack(fill="x", pady=(2, 0))
            self.field.var.trace_add("write", lambda *_: self._on_value_change())

        self.hint = tk.Label(content, text=self._hint_text(), bg=t["surface"], fg=t["text_faint"],
                             font=(self.mono, 9), anchor="w", justify="left")
        self.hint.pack(fill="x", pady=(8, 0))

        self.error = tk.Label(content, text="", bg=t["surface"], fg=t["danger"],
                              font=(self.family, 9), anchor="w", justify="left",
                              wraplength=width - 2 * self.PAD - 8)
        self.error.pack(fill="x")

        footer = tk.Frame(content, bg=t["surface"])
        footer.pack(fill="x", side="bottom", pady=(10, 0) if self.is_confirm else (18, 0))

        self.clock = tk.Label(footer, text="", bg=t["surface"], fg=t["text_faint"],
                              font=(self.mono, 9), anchor="w")
        self.clock.pack(side="left")
        if getattr(self.cfg, "mask", True) and self.field is not None:
            reveal = tk.Label(footer, text=self._t("显示", "Reveal"), bg=t["surface"],
                              fg=t["text_muted"], font=(self.family, 9), cursor="hand2")
            reveal.pack(side="right", padx=(0, 12))
            reveal.bind("<Button-1>", lambda _e: self._toggle_reveal(reveal))

        self.cancel_button = V54Button(footer, t, self.family, self._t("取消", "Cancel"),
                                       self.cancel, variant="ghost", width=92, height=36)
        self.cancel_button.pack(side="right", padx=(8, 0))

        self.ok_button = V54Button(footer, t, self.family, self._t("确认", "Confirm"),
                                   self.accept, variant="primary", width=104, height=36)
        self.ok_button.pack(side="right")

    def _pill_text(self) -> str:
        if self.is_confirm:
            return self._t("确认请求", "CONFIRM")
        if self.is_totp:
            return "TOTP"
        return self._t("安全输入", "SECURE INPUT")

    def _t(self, zh: str, en: str) -> str:
        """Bilingual pick driven by the resolved UI language.

        Resolution order lives in :func:`resolve_language`: explicit ``--lang``
        from the caller, then ``ASKPASS_LANG``, then the POSIX locale
        variables, then the Windows UI language, then English.
        """
        return zh if self.lang_name == "zh" else en

    def _hint_text(self) -> str:
        cfg = self.cfg
        if self.is_confirm:
            return f'{BRAND["lab"]} · {"scalable automation lab"}'
        if self.is_totp:
            return self._t("6 位动态码 · 粘贴自动分配", "6-digit code · paste to fill")
        bits = []
        min_len = getattr(cfg, "min_len", 0) or 0
        max_len = getattr(cfg, "max_len", 0) or 0
        if min_len:
            bits.append(self._t(f"最少 {min_len} 位", f"min {min_len}"))
        if max_len:
            bits.append(self._t(f"最多 {max_len} 位", f"max {max_len}"))
        charset = getattr(cfg, "charset", "any")
        if charset == "digits":
            bits.append(self._t("仅数字", "digits only"))
        elif charset == "alnum":
            bits.append(self._t("字母+数字", "alphanumeric"))
        bits.append(self._t("回车确认 · Esc 取消", "Enter to confirm · Esc to cancel"))
        return " · ".join(bits)

    def _on_value_change(self) -> None:
        if self.field is None:
            return
        value = self.field.get()
        if getattr(self.cfg, "mask", True):
            text = f'{self._t("长度", "len")} {len(value)}'
            if value:
                strength = self._strength(value)
                text += f' · {self._t("强度", "strength")} {strength}'
            self.hint.configure(text=text)
        else:
            self.hint.configure(text=self._hint_text())

    def _strength(self, value: str) -> str:
        score = 0
        if len(value) >= 8:
            score += 1
        if len(value) >= 14:
            score += 1
        if any(ch.islower() for ch in value) and any(ch.isupper() for ch in value):
            score += 1
        if any(ch.isdigit() for ch in value):
            score += 1
        if any(not ch.isalnum() for ch in value):
            score += 1
        if score <= 1:
            return self._t("弱", "weak")
        if score <= 3:
            return self._t("中", "fair")
        return self._t("强", "strong")

    def _toggle_reveal(self, label) -> None:
        if self.field is None:
            return
        hidden = label.cget("text") == self._t("显示", "Reveal")
        self.field.reveal(hidden)
        label.configure(text=self._t("隐藏", "Hide") if hidden else self._t("显示", "Reveal"))

    # -- window plumbing ---------------------------------------------------
    def _drag_start(self, event) -> None:
        if not self.frameless:
            return
        self._drag = (event.x_root - self.root.winfo_x(), event.y_root - self.root.winfo_y())

    def _drag_move(self, event) -> None:
        if not self.frameless or not getattr(self, "_drag", None):
            return
        dx, dy = self._drag
        self.root.geometry(f"+{event.x_root - dx}+{event.y_root - dy}")

    def _place(self, width: int) -> None:
        self.root.update_idletasks()
        height = self.root.winfo_reqheight()
        screen_w = self.root.winfo_screenwidth()
        screen_h = self.root.winfo_screenheight()
        x = max((screen_w - width) // 2, 0)
        y = max(int(screen_h * 0.32) - height // 2, 0)
        self.root.geometry(f"{width}x{height}+{x}+{y}")

    def _focus_target(self) -> None:
        if self.cells is not None:
            self.cells.focus()
        elif self.field is not None:
            self.field.focus()
        else:
            self.ok_button.focus_set()

    def _bind_shortcuts(self) -> None:
        self.root.bind("<Return>", lambda _e: self.accept())
        self.root.bind("<KP_Enter>", lambda _e: self.accept())
        self.root.bind("<Escape>", lambda _e: self.cancel())
        self.root.protocol("WM_DELETE_WINDOW", self.cancel)

    def _start_clock(self) -> None:
        timeout = getattr(self.cfg, "timeout", 0) or 0
        selftest_action = (os.environ.get("ASKPASS_SELFTEST_ACTION") or "").strip().lower()
        if selftest_action == "cancel":
            self.root.after(200, self.cancel)
            return
        if selftest_action == "timeout":
            self.root.after(200, self.timeout)
            return
        if self.selftest is not None:
            self.root.after(360, self._selftest_fill)
            return
        if timeout > 0:
            self.deadline = timeout
            self._tick(total=timeout, remaining=timeout)
        else:
            self.clock.configure(text=f'{BRAND["lab"]} · {BRAND["tagline"]}')

    def _tick(self, total: int, remaining: int) -> None:
        if remaining < 0:
            return
        theme = self.theme
        frac = max(0.0, min(1.0, remaining / float(total)))
        width = self.rail.winfo_width() or self.root.winfo_width()
        self.rail.coords(self.rail_bar, 0, 0, max(1, int(width * frac)), 3)
        tone = theme["primary"]
        if frac <= 0.25:
            tone = theme["warning"]
        self.rail.itemconfigure(self.rail_bar, fill=tone)
        self.clock.configure(text=f'{self._t("自动关闭", "auto-close")} {remaining}s')
        if remaining <= 0:
            self.timeout()
            return
        self.root.after(1000, lambda: self._tick(total, remaining - 1))

    def _selftest_fill(self) -> None:
        value = "yes" if self.is_confirm else self.selftest
        if self.is_totp and self.cells is not None:
            self.cells.set(value or "")
        elif self.field is not None:
            self.field.set(value or "")
        self.accept()

    # -- lifecycle ---------------------------------------------------------
    def accept(self) -> None:
        if self.is_confirm:
            self.value = "yes"
        elif self.is_totp and self.cells is not None:
            self.value = self.cells.get()
        elif self.field is not None:
            self.value = self.field.get()
        else:
            self.value = ""
        self.cancelled = False
        self.close()

    def cancel(self) -> None:
        self.cancelled = True
        self.close()

    def timeout(self) -> None:
        self.timedout = True
        self.cancelled = True
        self.close()

    def close(self) -> None:
        try:
            self.root.quit()
            self.root.destroy()
        except Exception:
            pass

    def run(self) -> str:
        self.root.mainloop()
        if self.timedout:
            raise TimeoutError(f'no answer within {getattr(self.cfg, "timeout", 0)}s')
        if self.cancelled:
            raise KeyboardInterrupt()
        return self.value or ""


def _win_is_chinese() -> bool:
    """Kept for backwards compatibility: is the Windows UI language Chinese?"""
    return _windows_ui_language() == "zh"


def run(cfg, selftest=None) -> str:
    """Show the branded surface and return the entered value.

    Raises ``KeyboardInterrupt`` on cancel, ``TimeoutError`` on timeout and
    ``RuntimeError`` when no display is usable.
    """
    surface = PromptSurface(cfg, selftest=selftest)
    return surface.run()
