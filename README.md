<!-- via54-gh-hero:start -->
# via54Askpass

> 一个跨平台安全输入框：AI Agent 或终端要密码、API Key、TOTP 时，只在这一个原生窗口里输入，秘密永远不进对话、日志、shell history 或进程参数。

**核心能力**

- 秘密只从 stdout 单行输出，给人看的提示全部走 stderr——Agent 拿到干净的值，人看到完整的文案
- 6 类输入：`secret`（密码/Token）、`totp`（6 位动态码）、`confirm`（是/否）、`pass`（主口令，可复用会话）、`vault`（直接加密入库）、`classify`（协议提示分类，不弹窗）
- 单文件、仅标准库、Python 3.8+，Windows / macOS / Linux 共用同一份 `askpass.py`
- 自检与后端可查：`askpass check` 出环境报告（`--json` 机读），`askpass backends` 列出候选后端

**快速开始**

```bash
curl -fsSLO https://raw.githubusercontent.com/veawho/via54Askpass/main/askpass.py
python3 askpass.py check && python3 askpass.py secret --prompt "Personal token"
```

文档索引：[llms.txt](./llms.txt) · 完整说明见下方原有章节。
<!-- via54-gh-hero:end -->

<!-- via54Lab-brand-header:start -->
<div align="center">
  <img src="./assets/via54-icon-128.png?v=70" alt="via54Askpass" width="64" height="64" />
  <br/>
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="./assets/via54lab-mark-dark.svg?v=71" />
    <img src="./assets/via54lab-mark.svg?v=71" alt="54" height="36" />
  </picture>
  <p><strong>via54Askpass</strong></p>
</div>
<!-- via54Lab-brand-header:end -->

<!-- via54Lab-growth-cta:start -->
<p align="center">
  <a href="https://via54.net/index/plugin-via54askpass.html"><strong>🚀 原理与教程</strong></a> · 
  <a href="https://via54.net/index/blog/sovereign-5-node-ai-mesh-askpass-aaif-skills.html"><strong>📖 网格安全实践</strong></a> · 
  <a href="https://via54.net/mcp"><strong>🔌 MCP Index</strong></a> · 
  <a href="https://via54.net/index/services.html?utm_source=github&utm_medium=readme&utm_campaign=via54Askpass"><strong>🛠️ 私有化部署 / 定制开发评估（30秒测算）</strong></a>
</p>
<p align="center"><sub>Want this running behind your firewall in 2–4 weeks? — <a href="https://via54.net/index/services.html?utm_source=github&utm_medium=readme&utm_campaign=via54Askpass">get a 30s estimate &amp; full source code delivery on via54.net</a>.</sub></p>
<!-- via54Lab-growth-cta:end -->

<!-- via54Lab-tagline:start -->
> **AI 要密码？弹个原生窗，明文永不进聊天框。**
>
> *AI needs a key? Answer a native popup—secrets never touch chat.*
<!-- via54Lab-tagline:end -->


**A cross-platform secure prompt for AI agents.** When an agent needs a password,
an API key, a TOTP code or a passphrase, it opens a native dialog on the human's
desktop. The value goes to `stdout` as a single clean line; everything a human
reads goes to `stderr`. The secret never enters the conversation, the logs, the
shell history or the process argument list.

```
┌───────────────────────────────────────────────┐
│  AI agent                                     │
│    │  askpass secret --prompt "Personal token" │
     ▼
┌───────────────────────────────────────────────┐
│  [via54Lab]  SECURE INPUT               ✕     │
│                                               │
│  GitHub                                       │
│  Personal access token                        │
│  ┌─────────────────────────────────────────┐  │
│  │ ••••••••••••••••••                      │  │
│  └─────────────────────────────────────────┘  │
│                        Cancel     Confirm     │
└───────────────────────────────────────────────┘
     │
     ▼
  stdout: ghp_xxxxxxxx   (one line, nothing else)
```
Windows · macOS · Linux. Python 3.8+. Standard library only. Single file. Current version **1.3.0**.

---

## Why

Agents are bad at secrets. Pasting a password into a chat window writes it into
transcripts, model context, telemetry and log files. Passing it as a CLI argument
publishes it in `ps` output. Reading it from `stdin` steals the pipe the agent is
already using. `via54Askpass` solves exactly this one problem and nothing else:

| Property | How |
|---|---|
| Never in the transcript | The human types into a dialog, not into the chat |
| Never in argv | The value is never a command-line argument |
| Never in stdin | The dialog does not read the agent's stdin |
| Never on disk | No cache, no log, no history file |
| Machine readable | Exactly one line on `stdout` |
| Human readable | Prompts, hints and errors on `stderr` |
| Failure is explicit | Distinct exit codes per failure mode |

It is a deliberately small contract. A tool an agent can trust is a tool that
does one thing, never surprises the caller and reports failure unambiguously.

---

## Install

No dependencies. Copy the file, or:

```bash
curl -fsSLO https://raw.githubusercontent.com/veawho/via54Askpass/main/askpass.py
chmod +x askpass.py          # macOS / Linux
python3 askpass.py check     # verify the environment
```

Optional: put `askpass` on your `PATH`

```bash
# macOS / Linux
ln -s "$PWD/askpass.py" ~/.local/bin/askpass

# Windows (PowerShell)
New-Item -ItemType SymbolicLink -Path "$env:USERPROFILE\bin\askpass.py" -Target "$PWD\askpass.py"
```

---

## Commands

| Command | Purpose | stdout |
|---|---|---|
| `askpass secret` | password, API key, token, passphrase | the value |
| `askpass totp` | 6-digit one-time code | the code |
| `askpass confirm` | yes / no question | `yes` or `no` |
| `askpass pass` | master passphrase (reuses cached session unless `--no-session`) | the passphrase |
| `askpass vault` | prompt and store encrypted directly into an encrypted vault (`--vault-key`) | success/status only |
| `askpass classify` | classify a protocol prompt without opening a dialog | JSON / category |
| `askpass version` | print version and exit | version string |
| `askpass check` | environment report | human text or `--json` |
| `askpass backends` | list candidate backends | text or `--json` |

### Common options

| Option | Default | Meaning |
|---|---|---|
| `--title` | `via54Askpass` | dialog title, name the service here |
| `--prompt` | `Enter value` | what the human should type |
| `--note` | empty | extra context above the prompt |
| `--timeout` | `120` | seconds, `0` waits forever |
| `--json` | off | structured output on stdout |
| `--backend` | `auto` | `tk` `osascript` `zenity` `kdialog` `tty` |
| `--source` | empty | who is asking (agent or script name), shown in the dialog header |
| `--theme` | `auto` | `auto` `light` `dark`, the branded surface theme |
| `--lang` | `auto` | `auto` `zh` `en`, the UI language, see [Language](#language) |
| `--ui` | `brand` | `brand` (via54Lab surface) or `classic` (plain native widgets) |

### `secret` options

| Option | Meaning |
|---|---|
| `--min-len` / `--max-len` | length validation, checked before the value is returned |
| `--charset any\|digits\|alnum` | character validation |
| `--allow-empty` | accept an empty answer |
| `--no-mask` | show what is typed (for identifiers, not for secrets) |

### `confirm` options

| Option | Meaning |
|---|---|
| `--command` | the exact command being approved, rendered verbatim in the dialog |

---

## Examples

```bash
# an API key
askpass secret --title "OpenAI" --prompt "API key" --note "sk-... from platform.openai.com"

# an account password for a site the agent is signing you up on
askpass secret --title "Acme Cloud" --prompt "Choose a password" --min-len 12 --max-len 64

# a one-time code
askpass totp --title "2FA" --note "code from your authenticator app"

# a yes/no gate
askpass confirm --title "Deploy" --prompt "Push to production?" --timeout 30

# structured, for language runtimes that prefer objects
askpass secret --title "Vault" --json
# {"ok": true, "backend": "tk", "mode": "secret", "value": "..."}
```

### Python

```python
import subprocess

def ask(title: str, prompt: str) -> str:
    proc = subprocess.run(
        ["askpass", "secret", "--title", title, "--prompt", prompt],
        capture_output=True, text=True, check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.strip() or "prompt failed")
    return proc.stdout.rstrip("\n")
```

### Node

```js
import { execFileSync } from "node:child_process";

const value = execFileSync("askpass", ["secret", "--title", "GitHub", "--prompt", "Token"], {
  encoding: "utf8",
  stdio: ["ignore", "pipe", "inherit"],   // never hand over stdin
}).replace(/\r?\n$/, "");
```

### Go

```go
out, err := exec.Command("askpass", "secret", "--title", "NAS", "--prompt", "Password").Output()
if err != nil {
    log.Fatal(err)
}
secret := strings.TrimRight(string(out), "\r\n")
```

### Shell

```bash
token=$(askpass secret --title "Registry" --prompt "Token") || exit 1
curl -H "Authorization: Bearer $token" https://registry.example.com/v1/me
```

More in [`examples/`](examples/), including an [`agent-usage.md`](examples/agent-usage.md)
snippet you can paste into an agent's system prompt.

---

## Language

The dialog speaks the language of the **conversation the human is already having**,
not the language of the operating system. An agent should pass the language it is
talking to the human in:

```bash
# the agent is chatting in Chinese
askpass secret --title "GitHub 令牌" --prompt "粘贴 token" --lang zh

# the agent is chatting in English
askpass secret --title "GitHub token" --prompt "Paste the token" --lang en

# no opinion: let the environment decide
askpass secret --title "GitHub token" --prompt "Paste the token"
```

`auto` is the default, and resolution is a single fixed chain — the first hit wins:

| # | Source | Example | Notes |
|---|---|---|---|
| 1 | `--lang zh\|en` | `--lang en` | explicit, always wins |
| 2 | `ASKPASS_LANG` env var | `export ASKPASS_LANG=zh` | per shell / per agent runtime |
| 3 | `LC_ALL`, `LC_MESSAGES`, `LANG`, `LANGUAGE` | `zh_CN.UTF-8` | POSIX convention, first non-empty |
| 4 | OS UI language | `GetUserDefaultUILanguage()` | Windows only |
| 5 | English | — | final fallback, never fails |

Locale strings are normalised by their leading tag: `zh-CN`, `zh_TW.UTF-8`, `zh-Hant` → `zh`;
`en-US`, `en_GB.UTF-8@euro` → `en`. Anything unrecognised or empty falls through to the
next source, and `LANG=C` / `POSIX` counts as "no opinion" rather than as English.

Ask what is actually in effect instead of guessing:

```bash
askpass check --json --lang en
# "language": {"preference": "en", "effective": "en"}
# "theme":    {"preference": "auto", "effective": "dark"}
```

Both the preference and the resolved value are reported, so an agent can verify that
what it passed is what the human will see. `--lang` and `ASKPASS_LANG` govern the
dialog copy only — titles, prompts and notes you pass in are used verbatim.

---

## Branded UI (via54Lab)

The default surface follows the via54Lab BIS/CIS v5.0 tokens rather than looking like a raw toolkit dialog: Deep Navy scrim, `#0866FF` primary, the 8 pt spacing grid (4/8/12/16/24/32/48), a 44 px header carrying the Tier 2 navbar lockup, a status pill, an optional countdown rail, and a 12/14/16 px type scale held at AA or better. Secret and TOTP dialogs use the 520 px micro-dialog width, confirm dialogs the 390 px one.

The same dialog, four ways (`secret` mode):

| Language | Light | Dark |
|---|---|---|
| Chinese (`--lang zh`) | ![](docs/screenshots/ui-secret-zh-light.png) | ![](docs/screenshots/ui-secret-zh-dark.png) |
| English (`--lang en`) | ![](docs/screenshots/ui-secret-en-light.png) | ![](docs/screenshots/ui-secret-en-dark.png) |

Other modes, Chinese surface:

| State | Light | Dark |
|---|---|---|
| TOTP | ![](docs/screenshots/ui-totp-light.png) | — |
| confirm | ![](docs/screenshots/ui-confirm-light.png) | — |

- `--theme auto` follows the OS: Windows apps setting, macOS appearance, GNOME `color-scheme`.
- `--lang auto` follows the chain in [Language](#language); language and theme are
  independent, so all four combinations are valid.
- `--ui classic` falls back to plain native widgets for hosts that must stay unstyled.
- The lockup and mark are embedded as base64 in `askpass_brand_assets.py`; no Pillow or Cairo is needed at runtime.
- Brand assets are © via54Lab / Devin Wei and are not covered by the MIT license that covers the code.
- Token-by-token mapping, structure and platform caveats: [docs/brand-ui.md](docs/brand-ui.md).

## Exit codes

| Code | Meaning | What an agent should do |
|---|---|---|
| `0` | value delivered on stdout | use it |
| `1` | the human cancelled | stop, do not retry blindly |
| `2` | usage error | fix the invocation |
| `3` | no usable backend (no desktop, no tty) | fall back to env var / secret store |
| `4` | timed out | tell the human, offer a retry |
| `5` | validation failed (length, charset, empty) | re-ask with clearer rules |

`--json` mode emits `{"ok": false, "exit_code": n, "reason": "...", "error": "..."}`
on **stderr**; stdout stays reserved for the value so parsing never has to guess.

---

## Backends

| Platform | Order tried | Notes |
|---|---|---|
| Windows | `tk` → `tty` | WinForms-level dialog via `tkinter`; checks for `WinSta0` first |
| macOS | `osascript` → `tk` → `tty` | native `display dialog … with hidden answer` |
| Linux | `zenity` → `kdialog` → `tk` → `tty` | falls back gracefully across desktops |

Force one with `--backend tk` or the `ASKPASS_BACKEND=tk` environment variable.
`ASKPASS_NO_GUI=1` skips every graphical backend and uses the terminal.

`askpass check --json` tells you what is actually available:

```json
{"platform": "Windows", "gui_session": true, "tty": true,
 "backends": [{"name": "tk", "available": true}], "selected": "tk", "ready": true}
```

---

## Drop-in: SSH_ASKPASS / SUDO_ASKPASS / GIT_ASKPASS

OpenSSH, sudo and git invoke the helper with a single positional argument holding the prompt text. Turn protocol mode on in one of two ways:

```bash
export ASKPASS_PROTOCOL=1
export SSH_ASKPASS=/path/to/askpass.py
export SSH_ASKPASS_REQUIRE=force
ssh -o PreferredAuthentications=publickey host
```

```powershell
$env:ASKPASS_PROTOCOL = "1"
$env:SUDO_ASKPASS = "C:\path\askpass.py"
sudo -A whoami
```

Naming the executable `ssh-askpass`, `sudo-askpass` or `git-askpass` enables protocol mode without the variable. Unknown sub-commands still exit `2`, so a typo never turns into a blocking dialog.

## Agent Skill & Zero-Leak MCP Integration

This repository bundles the AAIF-standard skill at [`skills/via54-askpass/SKILL.md`](skills/via54-askpass/SKILL.md) (synced with [`veawho/via54Skills`](https://github.com/veawho/via54Skills)).

**Do not wrap `via54askpass` as a standalone MCP server returning `stdout`.** MCP tool outputs enter the LLM context window and conversation logs, which would defeat the entire zero-leak guarantee. Instead, split by sensitivity:

| Subcommand | Safe as MCP Tool? | Recommended Pattern |
|---|---|---|
| `confirm` | Yes (boolean only) | Expose `ops_askpass_confirm` inside an existing ops MCP returning `{ approved, exit_code, status }` |
| `vault` | Yes (discard `stdout`) | Expose `ops_askpass_vault_store` with `stdout=DEVNULL` so plaintext encrypts straight to vault |
| `secret`, `pass`, `totp` | **NO** | Invoke privately **in-process** inside scripts or a domain-bound browser auth broker (see `via54-webauth` in [`veawho/via54Skills`](https://github.com/veawho/via54Skills)) |

---

## Security model

**What it guarantees.** The value is read from a dialog the agent cannot see,
held in memory only while it is being returned, and written to `stdout` once. No
file is created, no clipboard is touched, no log is written, nothing is cached.

**What it does not do.** It does not store secrets, encrypt anything, audit who
asked, or decide whether a request is legitimate. It is a *transport*, not a
vault. Pair it with a real secret store (age, sops, Keychain, Credential Manager,
Vault, a sealed file) when you need persistence.

**Known limits, stated plainly.**

- Python strings are immutable; zeroing them is best effort, not a guarantee.
  If an attacker already controls the process, they have the secret anyway.
- macOS `osascript` and Linux `zenity`/`kdialog` implementations hand the text to
  a subprocess internally; the dialog is native, but the value traverses a pipe.
  The `tk` backend keeps it in-process.
- A graphical dialog needs a real desktop session. Under a Windows service, a
  scheduled task with "run whether user is logged on or not", or an SSH session
  without display forwarding, there is no window to show —`askpass` exits `3`
  rather than hanging. This is intentional: a prompt nobody can see is worse
  than a clean failure.
- Remote hosts (NAS, routers, cloud VMs) have no desktop. Prompt locally, then
  deliver over SSH or an API. Do not run the dialog on the far side.

---

## Positioning against existing askpass tools

> **Full English Guides**: [via54Askpass — Zero-Plaintext Credential Prompt for MCP, Claude Code & Codex CLI (EN)](https://via54.net/index/en/plugin-via54askpass.html) · [Sovereign 5-Node AI Mesh & Credential Isolation Benchmark (EN)](https://via54.net/index/en/blog/sovereign-5-node-ai-mesh-askpass-aaif-skills.html)

Surveyed on 2026-12-17 with `gh search repos` and `gh api`; star counts are as reported that day. Full notes: [docs/competitors.md](docs/competitors.md).

| Project | Stars | Stack | What it does | Where it stops short |
|---|---|---|---|---|
| [theseal/ssh-askpass](https://github.com/theseal/ssh-askpass) | 228 | AppleScript | macOS confirm dialog for `ssh-add -c` | macOS only, confirm only, returns no secret |
| [r-lib/askpass](https://github.com/r-lib/askpass) | 88 | R | password entry for R, git and ssh | R runtime; in-process API, no CLI contract |
| [Seldaek/hidden-input](https://github.com/Seldaek/hidden-input) | 79 | C++ | non-echoing password prompt on Windows | Windows console only, no GUI session path |
| [GlassOnTin/secure-askpass](https://github.com/GlassOnTin/secure-askpass) | 29 | Python | stores a sudo password encrypted with an SSH key | single purpose, persists the secret |
| [lxqt/lxqt-openssh-askpass](https://github.com/lxqt/lxqt-openssh-askpass) | 22 | C++ | SSH agent password dialog | Linux + Qt/X11 stack required |
| [jdx/password-prompt](https://github.com/jdx/password-prompt) | 22 | JS | Node cross-platform password prompt | archived; library, not a process helper |
| [crypdick/sudoplz](https://github.com/crypdick/sudoplz) | 10 | Python | approve agent sudo requests | sudo approval loop, POSIX only |
| [patdx/sido-askpass](https://github.com/patdx/sido-askpass) | 1 | Go | SUDO_ASKPASS shim for tmux and headless agents | one mode, no cross-platform GUI |
| [svanichkin/Secrets-service](https://github.com/svanichkin/Secrets-service) | 1 | Go | local service for GUI password and permission requests | daemon + client, not an in-process helper |
| [moltenkaizen/sudo-for-ai-agents](https://github.com/moltenkaizen/sudo-for-ai-agents) | 0 | Shell | macOS GUI sudo helper for coding agents | macOS only, sudo only |
| via54Askpass | — | Python | secret, TOTP and confirm on Windows, macOS and Linux, branded surface | — |

Nobody in that list combines the four things this tool is built around:

1. **one process contract** —value on stdout, prompts on stderr, meaningful exit codes, so any language can call it;
2. **three input modes** —secret with validation, 6-digit TOTP, yes/no gate;
3. **all three desktops** —Tk on Windows and macOS, zenity/kdialog on Linux, TTY as last resort;
4. **a designed surface** —one visual language instead of each host's default toolkit look.

### What the survey changed in this tool

| Idea | Source | Adopted as |
|---|---|---|
| tell the human **who** is asking | `sudoplz`, `sudo-for-ai-agents`, `Secrets-service` | `--source`, rendered in the dialog header |
| show the **exact command being approved** | `sudoplz`, `sudo-for-ai-agents` | `--command` on `confirm`, printed verbatim in a monospace strip |
| run as a drop-in **askpass protocol** helper | `sido-askpass`, `r-lib/askpass`, `askpass-trampoline` | `ASKPASS_PROTOCOL=1`, or execute it as `ssh-askpass` |

Deliberately not adopted: storing or decrypting credentials (`secure-askpass`, `rbw`, 1Password helpers). This tool is a **prompt**, not a vault; keeping it stateless is what makes it safe to hand to an agent.

## Testing the GUI without a human

Set `ASKPASS_SELFTEST_VALUE` and the `tk` backend fills and submits itself after
400 ms. Used by this repo's smoke test; harmless elsewhere.

```bash
ASKPASS_SELFTEST_VALUE=hunter2 askpass secret --title test --prompt test
# →hunter2   (exit 0)
```

---

## Releasing

The version number lives in three places and they must agree, or the release
fails before anything is published:

| Source | What it drives |
|---|---|
| `askpass.py` → `__version__` | `--version`, `check --json` |
| `askpass_brand.py` → `BRAND["version"]` | version string on the branded surface |
| `README.md` → the `Current version` line near the top | this document |

### Scripts

Everything the pipeline does is a script in this repo, so the same commands run
locally and in CI — there is no second implementation inside the workflow.

| Script | Purpose |
|---|---|
| `scripts/check_version.py` | Parses the three sources, compares them (and a tag, with `--tag v1.2.1`). `--print-version` prints the bare version for shell use, `--json` for machines. |
| `scripts/build_release.py` | Builds `dist/via54Askpass-<ver>.zip` (source tree, ready to run) and `dist/via54askpass-<ver>.pyz` (single-file zipapp), then writes `SHA256SUMS.txt`. `--clean` wipes `dist/` first. |
| `scripts/verify_release.py` | Checks the artifacts for real: manifest coverage, recomputed SHA-256, zip member lists, extraction of the source zip followed by actually running `askpass.py --version` from it, and execution of the zipapp (`--version` and `check --json`). No GUI needed — exit `3` is accepted, same rule as the smoke test. |
| `scripts/release.ps1` | Local gh-CLI release driver. **Dry run by default**: version check → dirty-tree check → `compileall` → `tests/smoke.py` → build → verify → gh auth → tag/remote resolution → prints the exact `git tag` / `git push` / `gh release create` plan. Add `-Push` to actually tag, push, publish, and then download the published assets back and re-verify them. |

Artifacts are pure Python: no third-party runtime dependency, so one build serves
Windows, macOS and Linux. `via54askpass-<ver>.pyz` needs only Python 3.8+;
`chmod +x` makes it executable on Linux/macOS.

### Local release

```bash
# 1. bump the version in all three places, commit
# 2. rehearse the whole chain (nothing is tagged or pushed)
pwsh scripts/release.ps1

# 3. publish for real
pwsh scripts/release.ps1 -Push
```

Dry run on this machine, version 1.2.1: `check_version` → 1.2.1 in all three
sources, `tests/smoke.py` → `12/12 passed`, `build_release.py` →
`via54Askpass-1.2.1.zip` (296.1 KiB) + `via54askpass-1.2.1.pyz` (60.3 KiB) +
`SHA256SUMS.txt`, `verify_release.py` → `27/27 passed`. Nothing was tagged or
pushed.

### Workflows

| Workflow | Trigger | What it does |
|---|---|---|
| `.github/workflows/ci.yml` | every `push`, every PR, manual | Same checks as the release path: version consistency, `compileall`, `tests/smoke.py` on Python 3.8 / 3.11 / 3.13, cross-platform smoke on Linux/Windows/macOS, packaging + artifact verification (kept 7 days), and a `release.ps1` dry-run rehearsal on `windows-latest`. |
| `.github/workflows/release.yml` | tag `v*`, manual | `verify` (tag vs the three sources) → `smoke` matrix → `package` (artifacts + `SHA256SUMS.txt`) → `publish`: `gh release create --verify-tag` with all three assets, `--generate-notes`; if the Release already exists it switches to `gh release upload --clobber`, so a re-run is safe. |

Platform smoke jobs are advisory (`continue-on-error`): the artifacts contain no
platform binaries, so a failing runner fragment does not block a release, but it
stays visible in the checks list. `publish` only requires `verify` and `package`.

The published assets are downloaded again at the end of `publish` and re-checked
with `scripts/verify_release.py --dist <download-dir>`, so "uploaded but broken"
cannot pass.

To release from CI, push a tag that matches the version:

```bash
git tag -a v1.2.1 -m "via54Askpass 1.2.1"
git push github v1.2.1
```

---

## FAQ

**Can an agent use this for anything it needs typed in?**
Yes —passwords, API keys, tokens, TOTP codes, recovery codes, e-mail addresses,
captcha answers relayed by a human, passphrases for encrypted archives. The tool
does not care what the string means; it only asks, validates and returns.

**Can it fill a signup form for a website the agent is registering me on?**
Yes, in this shape: the agent asks for the password (or the e-mail confirmation
code) through the dialog, receives it on stdout, and types it into the page
itself. What it must never do is read the value back out of the conversation.

**Can it be used on a headless server?**
Not the GUI part. Run `askpass` on the machine where the human is sitting, then
hand the value to the remote side over SSH. `tty` mode works over an interactive
shell, but piping stdin through it defeats the purpose.

**Why not just read from stdin?**
Because agents already use stdin for the task payload, and a pipe is trivially
logged. A dialog is the only input channel that is neither the conversation nor
the pipeline.

**Is a single file really portable?**
Windows 10/11, macOS 12+, and any distro shipping Python 3.8+. On Linux add
`python3-tk` if you want the `tk` fallback; `zenity` or `kdialog` are usually
already present.

---

## English Overview & Live Resources

- **English Guide (Zero-Plaintext Askpass for MCP, Claude Code & Codex CLI)**： [via54Askpass on via54.net (EN)](https://via54.net/index/en/plugin-via54askpass.html)
- **MCP Plugins & Governance Matrix (EN)**： [via54Lab Plugins (EN)](https://via54.net/index/en/plugins.html)

## License

MIT. See [LICENSE](LICENSE).

---

## 中文说明

**用途**：给 AI agent 一个安全取值的入口。agent 需要密码、API Key、验证码、口令时，在人的桌面上弹出原生对话框；值只走 `stdout` 一行，提示和错误走 `stderr`。密钥不进对话、不进日志、不进 shell 历史、不进进程参数列表。

**平台**：Windows / macOS / Linux，Python 3.8+，零第三方依赖，单文件。

**界面**：默认使用 via54Lab 品牌弹窗（BIS/CIS v5.0 令牌），支持 `--theme light|dark|auto` 与 `--ui brand|classic`；`--source` 在标题栏标明谁在请求，`confirm` 的 `--command` 原文展示待批准命令。

**常用命令**

```bash
askpass secret --title "GitHub" --prompt "Personal access token"
askpass totp   --title "2FA" --note "认证器里的 6 位码"
askpass confirm --title "部署" --prompt "推送到生产环境？" --timeout 30
askpass check --json
```

**退出码**：`0` 成功 / `1` 用户取消 / `2` 参数错误 / `3` 无可用后端（无桌面、无终端）/ `4` 超时 / `5` 校验失败。

**三条边界**

1. 必须有交互桌面。服务、计划任务、无显示转发的 SSH 会话里没有窗口可弹，工具会直接以 `3` 退出，而不是挂死等超时。
2. 远端机器没有桌面。正确姿势是在人所在的机器上弹窗取到值，再经 SSH/API 下发。
3. 它只做传递，不做存储与加密。需要持久化请配合 age / sops / Keychain / Credential Manager / Vault 等真正的凭据库使用。

**与同类项目的差异**：GitHub 上现有的 askpass 工具多数只解决单点问题（macOS 确认框、Windows 不回显输入、R 语言入口、sudo 审批循环）。本项目同时做到：统一进程契约、secret/TOTP/confirm 三种模式、三平台覆盖、统一品牌视觉。详见 [docs/competitors.md](docs/competitors.md)。

<!-- via54Lab-brand-footer:start -->
<br/>
---
<div align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="./assets/via54lab-lockup-horizontal-dark.svg?v=71" />
    <img src="./assets/via54lab-lockup-horizontal.svg?v=71" alt="via54Lab · Scalable Automation Lab" height="30" />
  </picture>
  <p><sub><a href="https://via54.net/index/">via54Lab · Scalable Automation Lab</a> · Brand Protocol v7.1 (D4)</sub></p>
</div>
<!-- via54Lab-brand-footer:end -->

<!-- via54-license-policy -->
## License / 许可协议

本项目采用 **双授权（dual licensing）**，可任选其一：

- **MIT License（默认）**：OSI 认可许可证，全文见 [LICENSE](./LICENSE)。允许商业使用、修改、分发、再许可，仅需保留版权与许可声明；选择本协议不受下方排除条款约束。
- **via54Lab Source-Available Permissive License v1.0（Anti-Claude-Code Edition）**：`LicenseRef-via54Lab-SAL-Permissive-NoClaudeCode-1.0`，全文见 [LICENSE-SAL](./LICENSE-SAL) 与 [NOTICE](./NOTICE)。明文禁止 **Anthropic, PBC**、**Claude Code**（CLI / IDE / Cloud / SDK）及任何 Anthropic 爬虫/模型（`ClaudeBot` / `Claude-SearchBot` / `Claude-Web` / `Claude-User` / `anthropic-ai`）读取、索引、修改、提交或用于训练；违者授权立即自动终止。

除在分发或部署时明确声明采用 SAL 外，默认按 MIT 协议使用。详见 [LICENSING.md](./LICENSING.md)。