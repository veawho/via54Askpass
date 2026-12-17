# askpass-agent

**A cross-platform secure prompt for AI agents.** When an agent needs a password,
an API key, a TOTP code or a passphrase, it opens a native dialog on the human's
desktop. The value goes to `stdout` as a single clean line; everything a human
reads goes to `stderr`. The secret never enters the conversation, the logs, the
shell history or the process argument list.

```
 ┌──────────┐   askpass secret --title "GitHub" --prompt "Personal access token"
 │ AI agent │ ─────────────────────────────────────────────────────────┐
 └──────────┘                                                          │
        ▲                                                              ▼
        │  stdout: ghp_xxxxxxxx  (one line, nothing else)      ┌───────────────┐
        └──────────────────────────────────────────────────── │  桌面弹窗      │
                                                              │  •••••••••••  │
                                                              └───────────────┘
```

Windows · macOS · Linux. Python 3.8+. Standard library only. Single file.

---

## Why

Agents are bad at secrets. Pasting a password into a chat window writes it into
transcripts, model context, telemetry and log files. Passing it as a CLI argument
publishes it in `ps` output. Reading it from `stdin` steals the pipe the agent is
already using. `askpass-agent` solves exactly this one problem and nothing else:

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
curl -fsSLO https://raw.githubusercontent.com/veawho/askpass-agent/main/askpass.py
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
| `askpass check` | environment report | human text or `--json` |
| `askpass backends` | list candidate backends | text or `--json` |

### Common options

| Option | Default | Meaning |
|---|---|---|
| `--title` | `askpass-agent` | dialog title, name the service here |
| `--prompt` | `Enter value` | what the human should type |
| `--note` | empty | extra context above the prompt |
| `--timeout` | `120` | seconds, `0` waits forever |
| `--json` | off | structured output on stdout |
| `--backend` | `auto` | `tk` `osascript` `zenity` `kdialog` `tty` |

### `secret` options

| Option | Meaning |
|---|---|
| `--min-len` / `--max-len` | length validation, checked before the value is returned |
| `--charset any\|digits\|alnum` | character validation |
| `--allow-empty` | accept an empty answer |
| `--no-mask` | show what is typed (for identifiers, not for secrets) |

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
  without display forwarding, there is no window to show — `askpass` exits `3`
  rather than hanging. This is intentional: a prompt nobody can see is worse
  than a clean failure.
- Remote hosts (NAS, routers, cloud VMs) have no desktop. Prompt locally, then
  deliver over SSH or an API. Do not run the dialog on the far side.

---

## Testing the GUI without a human

Set `ASKPASS_SELFTEST_VALUE` and the `tk` backend fills and submits itself after
400 ms. Used by this repo's smoke test; harmless elsewhere.

```bash
ASKPASS_SELFTEST_VALUE=hunter2 askpass secret --title test --prompt test
# → hunter2   (exit 0)
```

---

## FAQ

**Can an agent use this for anything it needs typed in?**
Yes — passwords, API keys, tokens, TOTP codes, recovery codes, e-mail addresses,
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

## License

MIT. See [LICENSE](LICENSE).

---

## 中文说明

**用途**：给 AI agent 一个安全取值的入口。agent 需要密码、API Key、验证码、
口令时，在人的桌面上弹出原生对话框；值只走 `stdout` 一行，提示和错误走
`stderr`。密钥不进对话、不进日志、不进 shell 历史、不进进程参数列表。

**平台**：Windows / macOS / Linux，Python 3.8+，零第三方依赖，单文件。

**常用命令**

```bash
askpass secret --title "GitHub" --prompt "Personal access token"
askpass totp   --title "2FA" --note "认证器里的 6 位码"
askpass confirm --title "部署" --prompt "推送到生产环境？" --timeout 30
askpass check --json
```

**退出码**：`0` 成功 / `1` 用户取消 / `2` 参数错误 / `3` 无可用后端（无桌面、无终端）/
`4` 超时 / `5` 校验失败。

**三条边界**

1. 必须有交互桌面。服务、计划任务、无显示转发的 SSH 会话里没有窗口可弹，
   工具会直接以 `3` 退出，而不是挂死等超时。
2. 远端机器没有桌面。正确姿势是在人所在的机器上弹窗取到值，再经 SSH/API 下发。
3. 它只做传输，不做存储与加密。需要持久化请配合 age / sops / Keychain /
   Credential Manager / Vault 等真正的凭据库使用。
