"""Render one branded prompt surface and grab a screenshot for visual QA."""
from __future__ import annotations

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from askpass import PromptConfig  # noqa: E402
import askpass_brand  # noqa: E402

import argparse

_ap = argparse.ArgumentParser(description="Render one branded prompt surface")
_ap.add_argument("--mode", default="secret", choices=["secret", "totp", "confirm"])
_ap.add_argument("--theme", default="light", choices=["light", "dark", "auto"])
_ap.add_argument("--lang", default="auto", choices=["auto", "zh", "en"])
_ap.add_argument("--out", default="shot.png")
_args = _ap.parse_args()
mode, theme, lang, out = _args.mode, _args.theme, _args.lang, _args.out

# Demo copy per language so the screenshot shows the real UI language.
DEMO = {
    "zh": {
        "secret": dict(
            title="GitHub 个人访问令牌",
            prompt="粘贴 token，它只会写入本地凭据库，不会进入聊天记录",
            note="via54Lab 凭据中枢 · 需要 repo / workflow scope",
        ),
        "totp": dict(
            title="二次验证码",
            prompt="输入 authenticator 中的 6 位动态码",
            note="NAS 登录 · veawho@10.0.0.197",
        ),
        "confirm": dict(
            title="允许写入系统凭据库？",
            prompt="请确认是否允许把 SSH 私钥口令保存到本机 DPAPI 加密区。",
            note="操作可回滚 · 仅存本机",
        ),
    },
    "en": {
        "secret": dict(
            title="GitHub personal access token",
            prompt="Paste the token; it goes straight to the local credential store, never into the chat.",
            note="via54Lab credential hub · needs repo / workflow scope",
        ),
        "totp": dict(
            title="Two-factor code",
            prompt="Enter the 6-digit code from your authenticator",
            note="NAS sign-in · veawho@10.0.0.197",
        ),
        "confirm": dict(
            title="Allow writing to the system credential store?",
            prompt="Approve storing the SSH key passphrase in the local DPAPI vault?",
            note="Reversible · local only",
        ),
    },
}

effective_lang = askpass_brand.resolve_language(lang)
text = DEMO[effective_lang][mode]

if mode == "secret":
    cfg = PromptConfig(
        mode="secret",
        title=text["title"],
        prompt=text["prompt"],
        note=text["note"],
        min_len=8,
        theme=theme,
        lang=effective_lang,
    )
    fill = "ghp_example_token_value"
elif mode == "totp":
    cfg = PromptConfig(
        mode="totp",
        title=text["title"],
        prompt=text["prompt"],
        note=text["note"],
        min_len=6,
        max_len=6,
        charset="digits",
        theme=theme,
        lang=effective_lang,
    )
    fill = "418902"
else:
    cfg = PromptConfig(
        mode="confirm",
        title=text["title"],
        prompt=text["prompt"],
        note=text["note"],
        requestor="Claude Code",
        command="v54-root --grant ssh-key --persist dpapi --scope user",
        theme=theme,
        lang=effective_lang,
    )
    fill = ""

surface = askpass_brand.PromptSurface(cfg)
if surface.field is not None:
    surface.field.set(fill)
    surface._on_value_change()
if surface.cells is not None:
    surface.cells.set(fill)


def capture() -> None:
    from PIL import ImageGrab

    surface.root.update_idletasks()
    surface.root.lift()
    x = surface.root.winfo_rootx()
    y = surface.root.winfo_rooty()
    w = surface.root.winfo_width()
    h = surface.root.winfo_height()
    time.sleep(0.55)
    image = ImageGrab.grab(bbox=(x - 1, y - 1, x + w + 1, y + h + 1))
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    image.save(out)
    print(f"saved {out} {image.size} lang={effective_lang} theme={surface.theme_name}")
    surface.root.destroy()


surface.root.after(700, capture)
surface.root.mainloop()
