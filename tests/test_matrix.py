#!/usr/bin/env python3
"""Comprehensive torture-test matrix for via54Askpass v1.3.0.

Uses 100% synthetic payloads ONLY — never reads or prints real credentials.
Covers:
  1. Protocol prompt classification (22 prompts, EN & ZH) + bogus rejection
  2. Adversarial byte-for-byte lossless payload transmission (10+ payloads)
  3. Multi-terminal / multi-runtime invocation (exe aliases, PS STA/MTA, CMD, Git Bash, Node)
  4. Legacy v54-ask PowerShell flags & pass session reuse
  5. Exit codes (0 ok, 1 cancel, 2 usage, 4 timeout, 5 validation)
  6. Real end-to-end Git HTTP Basic Auth via GIT_ASKPASS + key-based SSH sanity check
  7. Branded UI bugfix regression checks (Reveal toggle & TOTP single-cell fan-out)
"""
from __future__ import annotations

import base64
import http.server
import json
import os
import shutil
import socketserver
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BIN_DIR = Path(r"D:\agent\ai\projects\via54OS\bin")
EXE = str(BIN_DIR / "via54askpass.exe")
ASKPASS_PY = str(ROOT / "askpass.py")
GIT_BASH = r"C:\Program Files\Git\bin\bash.exe"

results: list[tuple[bool, str]] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    results.append((ok, name))
    tag = "PASS" if ok else "FAIL"
    print(f"{tag}  {name}" + (f"   [{detail}]" if not ok and detail else ""))


def run_bin(cmd: list[str], *, env_extra: dict[str, str] | None = None, timeout: int = 30) -> subprocess.CompletedProcess:
    e = os.environ.copy()
    for k in ("ASKPASS_SELFTEST_VALUE", "ASKPASS_SELFTEST_ACTION", "ASKPASS_PROTOCOL", "V54_MASTER_PASS"):
        e.pop(k, None)
    e["PYTHONUTF8"] = "1"
    if env_extra:
        e.update(env_extra)
    return subprocess.run(cmd, env=e, stdin=subprocess.DEVNULL, capture_output=True, timeout=timeout)


def test_classification_matrix() -> None:
    print("\n--- 1. Protocol Classification Matrix ---")
    cases = [
        ("veawho@10.0.0.197's password:", "en", "ssh_password", "secret", True, "veawho@10.0.0.197"),
        ("root@43.156.49.251's password:", "zh", "ssh_password", "secret", True, "root@43.156.49.251"),
        ("Enter passphrase for key '/home/u/.ssh/id_ed25519':", "en", "ssh_passphrase", "secret", True, "id_ed25519"),
        ("请输入密钥口令 '/Users/a/.ssh/my_key':", "zh", "ssh_passphrase", "secret", True, "my_key"),
        ("The authenticity of host 'github.com' can't be established. Are you sure you want to continue connecting (yes/no/[fingerprint])?", "en", "ssh_confirm", "confirm", False, ""),
        ("Are you sure you want to continue connecting (yes/no)?", "zh", "ssh_confirm", "confirm", False, ""),
        ("Username for 'https://github.com':", "en", "git_username", "secret", False, "github.com"),
        ("Username for 'http://10.0.0.197:3000':", "zh", "git_username", "secret", False, "10.0.0.197"),
        ("login:", "en", "git_username", "secret", False, ""),
        ("Password for 'https://veawho@github.com':", "en", "git_password", "secret", True, "github.com"),
        ("Password for 'http://10.0.0.197:3000':", "zh", "git_password", "secret", True, "10.0.0.197"),
        ("[sudo] password for via54lab:", "en", "sudo_password", "secret", True, "via54lab"),
        ("[sudo] via54lab 的密码：", "zh", "sudo_password", "secret", True, "via54lab"),
        ("sudo password:", "en", "sudo_password", "secret", True, ""),
        ("Enter your 6-digit TOTP code:", "en", "totp", "totp", True, ""),
        ("请输入 6 位动态码：", "zh", "totp", "totp", True, ""),
        ("Verification code:", "en", "totp", "totp", True, ""),
        ("请输入验证码：", "zh", "totp", "totp", True, ""),
        ("2FA one-time passcode:", "en", "totp", "totp", True, ""),
        ("Enter API token:", "en", "secret", "secret", True, ""),
        ("请输入 DSM 密码：", "zh", "secret", "secret", True, ""),
        ("PIN:", "en", "secret", "secret", True, ""),
    ]
    for prompt, lang, exp_kind, exp_mode, exp_mask, exp_title_sub in cases:
        p = run_bin([EXE, "classify", prompt, "--lang", lang, "--json"])
        try:
            d = json.loads(p.stdout.decode("utf-8"))
        except Exception:
            d = {}
        ok = (
            p.returncode == 0
            and d.get("kind") == exp_kind
            and d.get("mode") == exp_mode
            and d.get("mask") is exp_mask
            and (not exp_title_sub or exp_title_sub in d.get("title", ""))
        )
        check(f"classify[{lang}] {exp_kind}: {prompt[:38]}", ok, f"got={d}")

    # Bogus bare command MUST exit 2
    p = run_bin([EXE, "bogus-command"])
    check("bogus-command still exits 2", p.returncode == 2, f"rc={p.returncode} err={p.stderr!r}")

    # Bare prompt auto-detected as protocol mode (without SSH_ASKPASS env!)
    p = run_bin([EXE, "Username for 'https://example.test':"], env_extra={"ASKPASS_SELFTEST_VALUE": "demo-user"})
    check("smart auto-protocol handles bare git username prompt", p.returncode == 0 and p.stdout == b"demo-user\n",
          f"rc={p.returncode} out={p.stdout!r}")


def test_lossless_payloads() -> None:
    print("\n--- 2. Adversarial Lossless Payload Matrix ---")
    payloads = [
        ("symbols", "P@ss!#$%^&*()_+-=[]{}|;:'\",.<>?/`~\\"),
        ("spaces", "  leading and trailing  "),
        ("shell_traps", "$HOME $(whoami) %PATH% !VAR! & | > < ^"),
        ("quotes", "a\"b'c\\d"),
        ("cjk_emoji", "中文密码#🔑测试2026"),
        ("api_key_256", "sk-test-" + ("AbCd1234" * 30) + "=="),
        ("tab_inside", "part1\tpart2"),
        ("equals_base64", "dGVzdA==+/" * 4),
        ("leading_dash", "--not-a-flag-value"),
        ("single_char", "!"),
    ]
    for label, val in payloads:
        # Standard stdout: exact UTF-8 + LF (no CRLF, no BOM)
        p = run_bin([EXE, "secret", "--title", "t", "--prompt", "p"], env_extra={"ASKPASS_SELFTEST_VALUE": val})
        exp = val.encode("utf-8") + b"\n"
        ok = (
            p.returncode == 0
            and p.stdout == exp
            and b"\xef\xbb\xbf" not in p.stdout
            and b"\r\n" not in p.stdout
            and p.stderr == b""
        )
        check(f"lossless[{label}] stdout raw UTF-8+LF", ok, f"rc={p.returncode} got={p.stdout!r} exp={exp!r}")

    # --no-newline exact bytes
    special = "  中文!@#  "
    p = run_bin([EXE, "secret", "-n", "--title", "t", "--prompt", "p"], env_extra={"ASKPASS_SELFTEST_VALUE": special})
    check("lossless --no-newline exact bytes", p.returncode == 0 and p.stdout == special.encode("utf-8"),
          f"rc={p.returncode} got={p.stdout!r}")

    # --json roundtrip
    json_val = "中文\"quoted\\$HOME\t!@#"
    p = run_bin([EXE, "secret", "--json", "--title", "t", "--prompt", "p"], env_extra={"ASKPASS_SELFTEST_VALUE": json_val})
    try:
        parsed = json.loads(p.stdout.decode("utf-8"))
    except Exception:
        parsed = {}
    check("lossless --json roundtrip", p.returncode == 0 and parsed.get("value") == json_val and parsed.get("ok") is True,
          f"rc={p.returncode} got={p.stdout!r}")


def test_multi_terminal_matrix() -> None:
    print("\n--- 3. Multi-Terminal & Alias Matrix ---")
    val = "中文!#$%pass"

    # Canonical single binary in protocol mode
    p = run_bin([EXE, "Password for 'https://example.test':"], env_extra={"ASKPASS_SELFTEST_VALUE": val})
    check("via54askpass.exe protocol mode", p.returncode == 0 and p.stdout == val.encode("utf-8") + b"\n",
          f"rc={p.returncode} out={p.stdout!r} err={p.stderr!r}")

    # Legacy PS flags directly on via54askpass.exe
    p = run_bin(
        [EXE, "secret", "-Title", "测试标题", "-Prompt", "请输入", "-Note", "说明", "-TimeoutSec", "30", "-MaxLength", "64", "-Json"],
        env_extra={"ASKPASS_SELFTEST_VALUE": val},
    )
    try:
        d = json.loads(p.stdout.decode("utf-8"))
    except Exception:
        d = {}
    check("legacy PS flags on via54askpass.exe", p.returncode == 0 and d.get("value") == val,
          f"rc={p.returncode} out={p.stdout!r} err={p.stderr!r}")

    # Legacy PS flags without subcommand (-Title ...)
    p = run_bin([EXE, "-Title", "标题", "-Prompt", "口令"], env_extra={"ASKPASS_SELFTEST_VALUE": "bare-flag-ok"})
    check("legacy bare -Title flag defaults to secret", p.returncode == 0 and p.stdout == b"bare-flag-ok\n",
          f"rc={p.returncode} out={p.stdout!r}")

    # Confirm all deleted legacy popup tools/aliases are ABSENT
    removed_names = [
        "v54-ui.cmd", "v54-ui.ps1", "v54-prompt.ps1",
        "v54-ask", "v54-ask.cmd", "v54-ask.ps1", "v54-ask.exe",
        "via54Askpass.cmd", "via54Askpass.ps1",
        "askpass", "askpass.exe", "ssh-askpass.exe", "git-askpass.exe",
    ]
    leftover = [n for n in removed_names if (BIN_DIR / n).exists()]
    check("all legacy popup tools and duplicate aliases removed", not leftover, f"leftover={leftover}")

    # Confirm v54-root.ps1 parses cleanly and has zero Show-V54Input / Read-Host -AsSecureString
    root_ps1 = BIN_DIR / "v54-root.ps1"
    root_text = root_ps1.read_text(encoding="utf-8")
    check("v54-root.ps1 free of Show-V54Input and Read-Host",
          "Show-V54Input" not in root_text and "Read-Host" not in root_text)
    p_parse = run_bin([
        "powershell.exe", "-NoProfile", "-Command",
        f"$errs=$null; [void][System.Management.Automation.Language.Parser]::ParseFile('{root_ps1}', [ref]$null, [ref]$errs); if ($errs.Count -gt 0) {{ $errs | ForEach-Object {{ $_.Message }}; exit 1 }}"
    ])
    check("v54-root.ps1 PowerShell AST syntax OK", p_parse.returncode == 0, p_parse.stdout.decode("utf-8", "replace"))

    # CMD /c via54askpass.exe
    p = run_bin(["cmd.exe", "/c", EXE, "secret", "--title", "t", "--prompt", "p"],
                env_extra={"ASKPASS_SELFTEST_VALUE": "cmd-ok"})
    check("cmd.exe /c via54askpass.exe", p.returncode == 0 and p.stdout == b"cmd-ok\n",
          f"rc={p.returncode} out={p.stdout!r} err={p.stderr!r}")

    # PowerShell expression capture
    p = run_bin(
        ["powershell.exe", "-NoProfile", "-Command",
         "[Console]::OutputEncoding=[System.Text.Encoding]::UTF8; $v = & via54askpass.exe secret --title '测试' --prompt '密码'; if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }; [Console]::Out.Write($v)"],
        env_extra={"ASKPASS_SELFTEST_VALUE": "pwsh-中文-ok"},
    )
    check("PowerShell command capture UTF-8", p.returncode == 0 and p.stdout == "pwsh-中文-ok".encode("utf-8"),
          f"rc={p.returncode} out={p.stdout!r} err={p.stderr!r}")

    # Git Bash: which via54askpass + secret roundtrip with Chinese args
    if os.path.isfile(GIT_BASH):
        p = run_bin([GIT_BASH, "-c", "which via54askpass"])
        check("Git Bash which finds via54askpass", p.returncode == 0 and "via54askpass" in p.stdout.decode("utf-8"),
              f"rc={p.returncode} out={p.stdout!r} err={p.stderr!r}")

        p = run_bin([GIT_BASH, "-c", "via54askpass secret --title '中文测试' --prompt '请输入'"],
                    env_extra={"ASKPASS_SELFTEST_VALUE": val})
        check("Git Bash secret roundtrip UTF-8+specials", p.returncode == 0 and p.stdout == val.encode("utf-8") + b"\n",
              f"rc={p.returncode} out={p.stdout!r} err={p.stderr!r}")
    else:
        check("Git Bash present", False, "git bash not found")

    # Node.js execFileSync
    if shutil.which("node"):
        node_js = (
            "const { execFileSync } = require('child_process');"
            f"const out = execFileSync({json.dumps(EXE)}, ['secret', '--title', 't', '--prompt', 'p']);"
            "process.stdout.write(out);"
        )
        p = run_bin(["node", "-e", node_js], env_extra={"ASKPASS_SELFTEST_VALUE": val})
        check("Node.js execFileSync lossless", p.returncode == 0 and p.stdout == val.encode("utf-8") + b"\n",
              f"rc={p.returncode} out={p.stdout!r} err={p.stderr!r}")

    # pass subcommand reuses V54_MASTER_PASS session without popup
    p = run_bin([EXE, "pass"], env_extra={"V54_MASTER_PASS": "synthetic-master-123"})
    check("pass subcommand reuses V54_MASTER_PASS", p.returncode == 0 and p.stdout == b"synthetic-master-123\n" and p.stderr == b"",
          f"rc={p.returncode} out={p.stdout!r}")


def test_exit_codes() -> None:
    print("\n--- 4. Exit Codes & Validation Matrix ---")
    p = run_bin([EXE, "secret", "--title", "t", "--prompt", "p"], env_extra={"ASKPASS_SELFTEST_ACTION": "cancel"})
    check("cancel returns exit 1", p.returncode == 1 and p.stdout == b"", f"rc={p.returncode} out={p.stdout!r}")

    p = run_bin([EXE, "secret", "--title", "t", "--prompt", "p"], env_extra={"ASKPASS_SELFTEST_ACTION": "timeout"})
    check("timeout returns exit 4", p.returncode == 4 and p.stdout == b"", f"rc={p.returncode} out={p.stdout!r}")

    p = run_bin([EXE, "secret", "--title", "t", "--prompt", "p", "--min-len", "8"], env_extra={"ASKPASS_SELFTEST_VALUE": "1234"})
    check("min-len violation returns exit 5", p.returncode == 5, f"rc={p.returncode}")

    p = run_bin([EXE, "secret", "--title", "t", "--prompt", "p", "--max-len", "4"], env_extra={"ASKPASS_SELFTEST_VALUE": "123456"})
    check("max-len violation returns exit 5", p.returncode == 5, f"rc={p.returncode}")

    p = run_bin([EXE, "totp", "--title", "t"], env_extra={"ASKPASS_SELFTEST_VALUE": "123456"})
    check("totp 6 digits returns exit 0", p.returncode == 0 and p.stdout == b"123456\n", f"rc={p.returncode} out={p.stdout!r}")

    p = run_bin([EXE, "totp", "--title", "t"], env_extra={"ASKPASS_SELFTEST_VALUE": "12ab56"})
    check("totp non-digits returns exit 5", p.returncode == 5, f"rc={p.returncode}")

    p = run_bin([EXE, "confirm", "--title", "t", "--prompt", "sure?"], env_extra={"ASKPASS_SELFTEST_VALUE": ""})
    check("confirm returns yes exit 0", p.returncode == 0 and p.stdout == b"yes\n", f"rc={p.returncode} out={p.stdout!r}")


def test_real_git_askpass() -> None:
    print("\n--- 5. Real End-to-End GIT_ASKPASS HTTP Basic Auth ---")
    captured_auth: list[str] = []
    expected_user = "testuser"
    expected_pass = "G!t_P@ss#2026$"

    class Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self, format, *args):
            return

        def do_GET(self):
            auth = self.headers.get("Authorization", "")
            if not auth.startswith("Basic "):
                self.send_response(401)
                self.send_header("WWW-Authenticate", 'Basic realm="via54test"')
                self.end_headers()
                return
            decoded = base64.b64decode(auth[6:]).decode("utf-8", "replace")
            captured_auth.append(decoded)
            self.send_response(200)
            self.send_header("Content-Type", "application/x-git-upload-pack-advertisement")
            self.end_headers()
            # Valid empty smart-HTTP pkt-line response
            self.wfile.write(b"001e# service=git-upload-pack\n00000000")

    class ReusableServer(socketserver.TCPServer):
        allow_reuse_address = True

    srv = ReusableServer(("127.0.0.1", 0), Handler)
    port = srv.server_address[1]
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()

    # Tiny ephemeral wrapper calling real via54askpass.exe with prompt-matched selftest values
    with tempfile.TemporaryDirectory() as td:
        helper_py = Path(td) / "helper.py"
        helper_py.write_text(
            f"""import os, subprocess, sys
prompt = " ".join(sys.argv[1:])
env = os.environ.copy()
env["ASKPASS_SELFTEST_VALUE"] = {expected_user!r} if "username" in prompt.lower() else {expected_pass!r}
r = subprocess.run([{EXE!r}, prompt], env=env, stdin=subprocess.DEVNULL, capture_output=True)
sys.stdout.buffer.write(r.stdout)
sys.exit(r.returncode)
""",
            encoding="utf-8",
        )
        helper_cmd = Path(td) / "git-test-askpass.cmd"
        helper_cmd.write_text(f'@"{sys.executable}" "{helper_py}" %*\r\n', encoding="utf-8")

        env = os.environ.copy()
        env["GIT_ASKPASS"] = str(helper_cmd).replace("\\", "/")
        env["GIT_TERMINAL_PROMPT"] = "0"
        env["DISPLAY"] = ":0"

        try:
            proc = subprocess.run(
                ["git", "-c", "credential.helper=", "-c", f"core.askPass={env['GIT_ASKPASS']}", "ls-remote", f"http://127.0.0.1:{port}/repo.git"],
                env=env, stdin=subprocess.DEVNULL, capture_output=True, timeout=20,
            )
            want = f"{expected_user}:{expected_pass}"
            ok = want in captured_auth
            check("real git ls-remote transmits user+special password via GIT_ASKPASS",
                  ok, f"rc={proc.returncode} captured={captured_auth!r} err={proc.stderr!r}")
        finally:
            srv.shutdown()
            srv.server_close()


def test_real_ssh_key_auth() -> None:
    print("\n--- 6. SSH Sanity & Non-Regression ---")
    p = run_bin(["ssh", "-o", "ConnectTimeout=6", "-o", "BatchMode=yes", "via54-nas", "echo KEY_AUTH_OK"])
    check("key-based ssh via54-nas still silent & OK", p.returncode == 0 and b"KEY_AUTH_OK" in p.stdout,
          f"rc={p.returncode} out={p.stdout!r} err={p.stderr!r}")

    # Verify User env SSH_ASKPASS & GIT_ASKPASS point to via54askpass.exe
    p_env = run_bin(["powershell.exe", "-NoProfile", "-Command",
                     "[Environment]::GetEnvironmentVariable('SSH_ASKPASS','User') + '|' + [Environment]::GetEnvironmentVariable('GIT_ASKPASS','User')"])
    val = p_env.stdout.decode("utf-8", "replace").strip()
    check("User env SSH_ASKPASS & GIT_ASKPASS set to via54askpass.exe",
          val == f"{EXE}|{EXE}", f"got={val!r}")


def test_brand_regressions() -> None:
    print("\n--- 7. Branded UI Regression Checks ---")
    src = (ROOT / "askpass_brand.py").read_text(encoding="utf-8")
    check("Reveal toggle enabled when mask=True (inverted bug fixed)",
          'if getattr(self.cfg, "mask", True) and self.field is not None:' in src)
    check("V54CodeCells caps single cell to 1 digit and fans out",
          "if len(proposed) == 1:" in src and "self.after_idle(lambda p=proposed: self.set(p))" in src)


def main() -> int:
    test_classification_matrix()
    test_lossless_payloads()
    test_multi_terminal_matrix()
    test_exit_codes()
    test_real_git_askpass()
    test_real_ssh_key_auth()
    test_brand_regressions()

    failed = [n for ok, n in results if not ok]
    print(f"\n=== RESULT: {len(results) - len(failed)}/{len(results)} passed ===")
    if failed:
        print("FAILED:")
        for f in failed:
            print("  -", f)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
