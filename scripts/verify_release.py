#!/usr/bin/env python3
"""发布产物自检（本地与 CI 共用，只读）。

校验 ``dist/``（或任意下载回来的目录）里的产物真的可用，而不只是"文件存在"：

1. 三个产物齐全且非空：``via54Askpass-<ver>.zip`` / ``via54askpass-<ver>.pyz`` /
   ``SHA256SUMS.txt``；
2. ``SHA256SUMS.txt`` 覆盖目录内全部产物，且逐项重算 SHA256 与记录一致；
3. 源码 zip 内必需成员齐全（三个模块、README、LICENSE、截图）；
4. zipapp 内 ``__main__.py`` 与三个模块齐全；
5. 真实执行 ``python <pyz> --version``，输出必须是 ``via54Askpass <ver>``；
6. 真实执行 ``python <pyz> check --json``，返回 JSON 且 ``version`` 与产物版本一致
   （无 GUI 环境下退出码 3 也算通过，与 tests/smoke.py 的判定一致）。

CI 的 publish 阶段会先把 Release 附件下载回来，再用本脚本 ``--dist <下载目录>``
做一次"远端回读校验"，确保上传的东西能下回来、能跑起来。

用法::

    python scripts/verify_release.py
    python scripts/verify_release.py --dist dist --json
    python scripts/verify_release.py --dist verify --skip-run   # 只校验文件与清单

退出码：0 全部通过 / 1 有失败项。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _console import force_utf8_console  # noqa: E402  (scripts/ 下同级模块)
from check_version import read_version  # noqa: E402

force_utf8_console()

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DIST = ROOT / "dist"
PACKAGE_SUFFIX = ".zip"
ZIPAPP_SUFFIX = ".pyz"
SUMS_NAME = "SHA256SUMS.txt"

REQUIRED_PACKAGE_MEMBERS = [
    "askpass.py",
    "askpass_brand.py",
    "askpass_brand_assets.py",
    "README.md",
    "LICENSE",
    "docs/screenshots/",
]
REQUIRED_ZIPAPP_MEMBERS = ["__main__.py", "askpass.py", "askpass_brand.py", "askpass_brand_assets.py"]


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def run(args: list[str], timeout: int = 120) -> subprocess.CompletedProcess:
    return subprocess.run(args, capture_output=True, text=True, timeout=timeout,
                          stdin=subprocess.DEVNULL, cwd=str(ROOT))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="verify_release.py",
        description="校验 via54Askpass 发布产物（清单、SHA256、zip 成员、zipapp 可执行）。",
    )
    parser.add_argument("--dist", default=str(DEFAULT_DIST), help="产物目录（默认 dist/）")
    parser.add_argument("--skip-run", action="store_true", help="跳过实际执行 zipapp 的两项检查")
    parser.add_argument("--json", action="store_true", help="以 JSON 输出结果")
    args = parser.parse_args(argv)

    dist = Path(args.dist).resolve()
    results: list[tuple[bool, str]] = []

    def case(name: str, ok: bool, detail: str = "") -> None:
        results.append((ok, name))
        if not args.json:
            print(("PASS  " if ok else "FAIL  ") + name + (("   " + detail) if detail and not ok else ""))

    try:
        version = read_version(ROOT)
    except SystemExit as exc:
        print("FAIL  无法读取代码版本：%s" % exc)
        return 1

    case("产物目录存在：%s" % dist, dist.is_dir())
    if not dist.is_dir():
        return 1

    package = dist / ("via54Askpass-%s%s" % (version, PACKAGE_SUFFIX))
    zipapp = dist / ("via54askpass-%s%s" % (version, ZIPAPP_SUFFIX))
    sums = dist / SUMS_NAME

    for path in (package, zipapp, sums):
        case("产物存在且非空：%s" % path.name, path.is_file() and path.stat().st_size > 0)

    # ---- SHA256 清单 ----
    recorded: dict[str, str] = {}
    if sums.is_file():
        for line in sums.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line:
                continue
            parts = line.split()
            if len(parts) >= 2:
                recorded[parts[-1]] = parts[0]
        case("SHA256SUMS.txt 记录了 %d 项" % len(recorded), len(recorded) >= 2)

    actual = sorted(p.name for p in dist.iterdir() if p.is_file() and p.name != SUMS_NAME)
    missing_in_sums = [n for n in actual if n not in recorded]
    case("清单覆盖目录内全部产物", not missing_in_sums, "未登记：%s" % ", ".join(missing_in_sums))

    for name, expected in sorted(recorded.items()):
        target = dist / name
        if not target.is_file():
            case("清单项存在：%s" % name, False, "文件缺失")
            continue
        case("SHA256 匹配：%s" % name, sha256(target) == expected.lower(),
             "记录 %s / 实际 %s" % (expected[:16], sha256(target)[:16]))

    # ---- zip 成员 ----
    if package.is_file():
        try:
            with zipfile.ZipFile(package) as zf:
                names = zf.namelist()
                broken = zf.testzip()
        except zipfile.BadZipFile as exc:
            names, broken = [], str(exc)
        case("源码包是合法 zip", broken is None, str(broken))
        prefix = "via54Askpass-%s/" % version
        case("源码包带顶层目录 %s" % prefix, all(n.startswith(prefix) for n in names) if names else False,
             "存在越界成员")
        for member in REQUIRED_PACKAGE_MEMBERS:
            want = prefix + member
            hit = any(n.startswith(want) for n in names)
            case("源码包含 %s" % member, hit)

        # 解压到临时目录并真实执行，避免"成员齐全但跑不起来"。
        if not args.skip_run:
            stage = Path(tempfile.mkdtemp(prefix="askpass-src-"))
            try:
                with zipfile.ZipFile(package) as zf:
                    zf.extractall(stage)
                inner = stage / ("via54Askpass-%s" % version)
                case("源码包解压后有 askpass.py", (inner / "askpass.py").is_file())
                proc = subprocess.run([sys.executable, "askpass.py", "--version"],
                                      capture_output=True, text=True, timeout=120,
                                      stdin=subprocess.DEVNULL, cwd=str(inner))
                case("解压后的 askpass.py --version 输出正确版本",
                     proc.returncode == 0 and proc.stdout.strip() == "via54Askpass %s" % version,
                     "exit=%d out=%r" % (proc.returncode, proc.stdout))
            finally:
                shutil.rmtree(stage, ignore_errors=True)

    # ---- zipapp 成员 ----
    if zipapp.is_file():
        try:
            with zipfile.ZipFile(zipapp) as zf:
                names = zf.namelist()
                broken = zf.testzip()
        except zipfile.BadZipFile as exc:
            names, broken = [], str(exc)
        case("zipapp 是合法 zip", broken is None, str(broken))
        for member in REQUIRED_ZIPAPP_MEMBERS:
            case("zipapp 含 %s" % member, member in names)

        if not args.skip_run:
            proc = run([sys.executable, str(zipapp), "--version"])
            case("zipapp --version 退出 0", proc.returncode == 0, "exit=%d" % proc.returncode)
            case("zipapp --version 输出正确版本",
                 proc.stdout.strip() == "via54Askpass %s" % version, repr(proc.stdout))

            proc = run([sys.executable, str(zipapp), "check", "--json"])
            case("zipapp check --json 退出 0 或 3", proc.returncode in (0, 3),
                 "exit=%d err=%s" % (proc.returncode, proc.stderr.strip()[:120]))
            ok_json = False
            payload = {}
            try:
                payload = json.loads(proc.stdout)
                ok_json = payload.get("version") == version and "language" in payload and "theme" in payload
            except (ValueError, TypeError):
                ok_json = False
            case("zipapp check --json 结构正确且版本一致", ok_json, proc.stdout[:120])

    failed = [name for ok, name in results if not ok]
    if args.json:
        print(json.dumps({
            "ok": not failed,
            "version": version,
            "dist": str(dist),
            "passed": len(results) - len(failed),
            "total": len(results),
            "failures": failed,
        }, ensure_ascii=False, indent=2))
    else:
        print()
        print("%d/%d passed" % (len(results) - len(failed), len(results)))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
