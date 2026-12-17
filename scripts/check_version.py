#!/usr/bin/env python3
"""版本一致性校验（本地与 CI 共用，只读）。

Askpass 的版本号写在三处，任何一处漏改都会让 Release 产物与代码自述对不上：

* ``askpass.py``        ``__version__ = "x.y.z"``（``--version`` / ``check --json`` 的取值源）
* ``askpass_brand.py``  ``BRAND["version"]``（品牌弹窗标题栏的版本字样）
* ``README.md``         ``Current version **x.y.z**``（对外文档）

本脚本解析三处并互相比对；给了 ``--tag`` 时再校验 tag（可带 ``v`` 前缀或
``refs/tags/`` 前缀）与之一致；给了 ``--expect`` 时校验期望版本。

用法::

    python scripts/check_version.py                  # 仅校验三处来源一致
    python scripts/check_version.py --tag v1.2.1     # 再校验 tag 与版本一致
    python scripts/check_version.py --expect 1.2.1   # 指定期望版本
    python scripts/check_version.py --print-version  # 只打印版本号（供脚本消费）
    python scripts/check_version.py --json           # 机器可读输出

退出码：0 一致 / 1 不一致或解析失败。
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _console import force_utf8_console  # noqa: E402  (scripts/ 下同级模块)

force_utf8_console()

ROOT = Path(__file__).resolve().parent.parent
SEMVER = re.compile(r"^\d+\.\d+\.\d+$")

ASKPASS_RE = re.compile(r'^__version__\s*=\s*"([^"]+)"', re.MULTILINE)
BRAND_RE = re.compile(r'^BRAND\s*=\s*\{(.*?)^\}', re.MULTILINE | re.DOTALL)
BRAND_VERSION_RE = re.compile(r'"version"\s*:\s*"([^"]+)"')
README_RE = re.compile(r"Current version\s*\*\*([^*]+?)\*\*")


def _read(path: Path) -> str:
    if not path.is_file():
        raise SystemExit("找不到文件：%s" % path)
    return path.read_text(encoding="utf-8")


def read_version(root: Path = ROOT) -> str:
    """从 askpass.py 解析 ``__version__``；失败即 SystemExit。"""
    match = ASKPASS_RE.search(_read(root / "askpass.py"))
    if not match:
        raise SystemExit("无法从 askpass.py 解析 __version__")
    return match.group(1).strip()


def _from_brand_py(root: Path) -> str:
    text = _read(root / "askpass_brand.py")
    block = BRAND_RE.search(text)
    scope = block.group(1) if block else text
    match = BRAND_VERSION_RE.search(scope)
    return match.group(1).strip() if match else ""


def _from_readme(root: Path) -> str:
    match = README_RE.search(_read(root / "README.md"))
    return match.group(1).strip() if match else ""


def normalise_tag(tag: str) -> str:
    """把 ``refs/tags/v1.2.1`` / ``v1.2.1`` / ``1.2.1`` 统一成 ``1.2.1``。"""
    value = tag.strip()
    if value.startswith("refs/tags/"):
        value = value[len("refs/tags/"):]
    if value[:1] in ("v", "V"):
        value = value[1:]
    return value


def collect(root: Path = ROOT) -> dict:
    """收集三处来源的版本号；缺失的来源记为 ``None``。"""
    sources = {
        "askpass.py": read_version(root),
        "askpass_brand.py": _from_brand_py(root),
        "README.md": _from_readme(root),
    }
    return sources


def check(root: Path = ROOT, tag: str = "", expect: str = "") -> tuple[dict, list[str]]:
    """执行全部一致性校验，返回 (结果字典, 错误列表)。"""
    errors: list[str] = []
    sources = collect(root)

    for name, value in sources.items():
        if not value:
            errors.append("%s 中未找到版本号（解析失败）" % name)
        elif not SEMVER.match(value):
            errors.append("%s 的版本号 %r 不是 x.y.z 形式" % (name, value))

    distinct = sorted({v for v in sources.values() if v})
    if len(distinct) > 1:
        detail = "，".join("%s=%s" % (k, v) for k, v in sources.items())
        errors.append("三处版本号不一致：%s" % detail)

    result = {
        "ok": not errors,
        "version": distinct[0] if len(distinct) == 1 else "",
        "sources": sources,
        "tag": tag,
        "tag_version": "",
        "expected": expect,
        "errors": errors,
    }

    if tag:
        tag_version = normalise_tag(tag)
        result["tag_version"] = tag_version
        if not SEMVER.match(tag_version):
            errors.append("tag %r 去掉前缀后不是 x.y.z 形式：%r" % (tag, tag_version))
        elif result["version"] and tag_version != result["version"]:
            errors.append("tag %s 与代码版本 %s 不一致" % (tag, result["version"]))

    if expect:
        if not SEMVER.match(expect):
            errors.append("--expect %r 不是 x.y.z 形式" % expect)
        elif result["version"] and expect != result["version"].strip():
            errors.append("期望版本 %s 与代码版本 %s 不一致" % (expect, result["version"]))

    result["ok"] = not errors
    result["errors"] = errors
    return result, errors


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="check_version.py",
        description="校验 askpass.py / askpass_brand.py / README.md 三处版本号（及可选 tag）一致。",
    )
    parser.add_argument("--tag", default="", help="git tag 或 GITHUB_REF_NAME，如 v1.2.1")
    parser.add_argument("--expect", default="", help="期望版本号，如 1.2.1")
    parser.add_argument("--root", default=str(ROOT), help="仓库根目录（默认脚本上一级）")
    parser.add_argument("--print-version", action="store_true", help="只打印版本号，便于脚本消费")
    parser.add_argument("--json", action="store_true", help="以 JSON 输出结果")
    args = parser.parse_args(argv)

    root = Path(args.root).resolve()
    if args.print_version:
        print(read_version(root))
        return 0

    result, errors = check(root, tag=args.tag, expect=args.expect)

    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0 if not errors else 1

    print("版本来源：")
    for name, value in result["sources"].items():
        print("  %-18s %s" % (name, value or "（未找到）"))
    if args.tag:
        print("  %-18s %s" % ("git tag", result["tag_version"] or "（无效）"))
    if errors:
        print()
        for item in errors:
            print("FAIL  " + item)
        return 1
    print()
    print("一致：%s" % result["version"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
