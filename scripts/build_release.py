#!/usr/bin/env python3
"""via54Askpass 发布打包脚本（本地与 CI 共用）。

产出（默认写入 ``dist/``）：

* ``via54Askpass-<ver>.zip``   源码分发包：三个模块 + 文档 + 示例 + 测试 + 截图，
  解压后是一个同名目录，直接 ``python askpass.py secret`` 即可运行。
* ``via54askpass-<ver>.pyz``   单文件 zipapp：目标机只要有 Python 3.8+，三平台通用；
  Linux/macOS 上 ``chmod +x`` 后可直接执行，Windows 上 ``python via54askpass-<ver>.pyz``。
* ``SHA256SUMS.txt``           全部产物的校验和（``sha256sum -c`` 可直接核对）。

产物不含第三方依赖：工具本身仅用标准库，因此一次构建即可三平台通用，无需
PyInstaller（与 via54Download 的多平台二进制流水线不同）。

用法::

    python scripts/build_release.py                 # 构建到 dist/
    python scripts/build_release.py --clean         # 先清空 dist/
    python scripts/build_release.py --out build/rel  # 自定义输出目录
    python scripts/build_release.py --json          # 机器可读的产物清单

退出码：0 成功 / 1 构建失败。
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import shutil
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

# 源码包成员（相对仓库根）。截图目录单独按 *.png 收集。
PACKAGE_FILES = [
    "askpass.py",
    "askpass_brand.py",
    "askpass_brand_assets.py",
    "README.md",
    "LICENSE",
    ".gitignore",
    "docs/brand-ui.md",
    "docs/competitors.md",
    "examples/agent-usage.md",
    "examples/python_example.py",
    "tests/smoke.py",
    "tools/shot.py",
]
SCREENSHOT_DIR = Path("docs") / "screenshots"

# zipapp 只带运行期必需模块，避免把测试与文档塞进可执行包。
MODULES = ["askpass.py", "askpass_brand.py", "askpass_brand_assets.py"]

ZIPAPP_MAIN = '''"""via54Askpass 单文件入口（zipapp 引导）。"""

import sys

from askpass import main

if __name__ == "__main__":
    sys.exit(main())
'''


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def package_members() -> list[Path]:
    """源码包成员清单：固定文件 + 截图目录下的 png。"""
    members: list[Path] = []
    missing: list[str] = []
    for rel in PACKAGE_FILES:
        path = ROOT / rel
        if path.is_file():
            members.append(path)
        else:
            missing.append(rel)
    shots = sorted((ROOT / SCREENSHOT_DIR).glob("*.png")) if (ROOT / SCREENSHOT_DIR).is_dir() else []
    members.extend(shots)
    if missing:
        raise SystemExit("源码包缺少必需文件：%s" % ", ".join(missing))
    if not shots:
        raise SystemExit("源码包缺少截图：%s 下没有 png" % SCREENSHOT_DIR)
    return members


def build_source_zip(dist: Path, version: str) -> Path:
    """把仓库源码打成 ``via54Askpass-<ver>.zip``，顶层目录同名于包名。"""
    target = dist / ("via54Askpass-%s.zip" % version)
    prefix = "via54Askpass-%s/" % version
    members = package_members()
    with zipfile.ZipFile(target, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for path in members:
            arcname = prefix + path.relative_to(ROOT).as_posix()
            zf.write(path, arcname)
    return target


def build_zipapp(dist: Path, version: str) -> Path:
    """生成单文件 zipapp（含 #!/usr/bin/env python3 shebang），入口转发到 ``askpass.main``。"""
    target = dist / ("via54askpass-%s.pyz" % version)
    with tempfile.TemporaryDirectory(prefix="askpass-pyz-") as tmp:
        stage = Path(tmp)
        for rel in MODULES:
            shutil.copy2(ROOT / rel, stage / rel)
        (stage / "__main__.py").write_text(ZIPAPP_MAIN, encoding="utf-8")
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            for item in sorted(stage.iterdir()):
                zf.write(item, item.name)
        target.write_bytes(b"#!/usr/bin/env python3\n" + buf.getvalue())
    # zipapp 的可执行位（Linux/macOS 上可直接 ./via54askpass-<ver>.pyz）
    try:
        target.chmod(0o755)
    except OSError:
        pass
    return target


def write_checksums(dist: Path, artifacts: list[Path]) -> Path:
    """生成 SHA256SUMS.txt，格式与 ``sha256sum -c`` 兼容。"""
    target = dist / "SHA256SUMS.txt"
    lines = ["%s  %s" % (sha256(path), path.name) for path in artifacts]
    target.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return target


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="build_release.py",
        description="打包 via54Askpass 发布产物：源码 zip + 单文件 zipapp + SHA256SUMS.txt。",
    )
    parser.add_argument("--out", default=str(DEFAULT_DIST), help="输出目录（默认 dist/）")
    parser.add_argument("--clean", action="store_true", help="构建前清空输出目录")
    parser.add_argument("--json", action="store_true", help="以 JSON 输出产物清单")
    args = parser.parse_args(argv)

    dist = Path(args.out).resolve()
    if args.clean and dist.exists():
        shutil.rmtree(dist)
    dist.mkdir(parents=True, exist_ok=True)

    version = read_version(ROOT)
    print("版本：%s" % version)
    print("输出目录：%s" % dist)

    zip_path = build_source_zip(dist, version)
    pyz_path = build_zipapp(dist, version)
    sums = write_checksums(dist, [zip_path, pyz_path])

    artifacts = [
        {"name": p.name, "size": p.stat().st_size, "sha256": sha256(p)}
        for p in (zip_path, pyz_path, sums)
    ]

    if args.json:
        print(json.dumps(
            {"ok": True, "version": version, "dist": str(dist), "artifacts": artifacts},
            ensure_ascii=False, indent=2,
        ))
        return 0

    print()
    for item in artifacts:
        print("  %-32s %8.1f KiB  %s" % (item["name"], item["size"] / 1024.0, item["sha256"][:16] + "…"))
    print()
    print("完成：%d 个产物" % len(artifacts))
    return 0


if __name__ == "__main__":
    sys.exit(main())
