# -*- coding: utf-8 -*-
"""构建 Windows 免安装便携版 ZIP 包（dist/usage-pet-win-x64.zip）。

用法：
    python build_release.py                    # 完整打包并生成 ZIP + SHA256
    python build_release.py --version v1.0.0   # 输出带版本号的压缩包
    python build_release.py --skip-pyinstaller # 仅基于已有 dist/usage-pet 组装并打包 ZIP
"""

import argparse
import hashlib
import os
import shutil
import subprocess
import sys
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DIST_DIR = os.path.join(ROOT, "dist")
BUNDLE_DIR = os.path.join(DIST_DIR, "usage-pet")

# Launcher and hook scripts staged from scripts/ into tools/ inside the portable ZIP
SCRIPT_FILES = [
    "run.bat",
    "run-debug.bat",
    "install-hooks.bat",
    "remove-hooks.bat",
    "pet.bat",
    "check.bat",
    "agent.bat",
    "claude-pet-notify.cmd",
    "claude-pet-ask.cmd",
]

# Top-level documentation staged from repo root
DOC_FILES = [
    "README.md",
    "README.en.md",
    "CREDITS.md",
    "SECURITY.md",
    "LICENSE",
]

QUICKSTART_TEXT = """\
Usage Pet 桌面宠物与全平台 AI 实时额度悬浮条（Windows 免安装便携版）
========================================================================

本便携版已内置运行环境与 3 套原创 16-bit 像素风角色，无需安装 Python，解压即用！

怎么开始（只需一步）：
1. 直接双击 usage-pet.exe 启动 Usage Pet。
   （若 Windows SmartScreen 首次拦截未签名的独立开源程序，请点「更多信息 → 仍要运行」；
   可通过发布页附带的 .sha256 文件核验官方 GitHub Actions 构建完整性。）
2. 首次启动会自动弹出 3 步新手引导，帮你挑选主题风格与像素角色，并一键接入本机的
   Claude Code / Codex / Gemini / Copilot / Cursor / OpenCode / Cline。

常用玩法：
- 单击桌宠 / 点击顶部额度条：打开宽屏用量看板、多平台统一统计与设置页（⚙）。
- 右键顶部额度条：切换「小 / 中 / 大」尺寸、停靠位置（顶部/左侧/右侧）、显示重置时间或隐藏项。
- 自由换皮：在 ⚙ 设置 → 外观与皮肤 中点击缩略图卡片一键换皮，支持拖放 .petpkg 皮肤包或 3×3 AI 精灵表切图（提示词见 docs\\ASSET-PROMPTS.md）。
- 快捷热键：Alt+Shift+P 老板键一键隐身，Alt+Shift+X 鼠标穿透防误触，Alt+Shift+D 快捷勿扰。
- 在线更新：有新版本时 ⚙ 会自动亮起提示，点击即可自动校验 SHA-256 并就地升级（完整保留 data\\ 与自定义皮肤）。

高级命令行工具（都在 tools\\ 文件夹里）：
- tools\\run-debug.bat      带控制台窗口启动，方便排查日志
- tools\\check.bat          命令行自检环境、素材、hooks 与端口
- tools\\install-hooks.bat  命令行安装 Claude Code hooks（应用内也可一键连接）
- tools\\remove-hooks.bat   卸载写入的 Claude Code hooks
- tools\\pet.bat            命令行遥控桌宠（如：pet.bat focus / pet.bat slice 精灵表.png）
- tools\\agent.bat          在另一台电脑上运行，向主电脑同步用量

隐私与免责说明：
- Usage Pet 100% 本地运行、零遥测，不上传你的聊天记录、代码或 API 密钥；所有数据与自定义皮肤仅保存在本地 data\\ 与 assets\\skins\\ 中。
- 本软件为独立开源项目（MIT 协议），与各 AI 平台无官方隶属关系；额度与费用估算仅供参考，请以各平台官方账单页面为准。
- 解压后的整个文件夹可以随意移动；移动路径后请在设置页重新点一次「连接 Claude Code」。
"""


def stage_extras(bundle_dir, root=ROOT):
    """把辅助脚本（放进 tools/）、文档、内置像素角色（assets/default/）与使用说明复制到打包目录。"""
    os.makedirs(bundle_dir, exist_ok=True)
    tools_dst = os.path.join(bundle_dir, "tools")
    os.makedirs(tools_dst, exist_ok=True)
    for rel in SCRIPT_FILES:
        src = os.path.join(root, "scripts", rel)
        if not os.path.isfile(src):
            src = os.path.join(root, rel)
        if os.path.isfile(src):
            shutil.copy2(src, os.path.join(tools_dst, rel))
    for rel in DOC_FILES:
        src = os.path.join(root, rel)
        if os.path.isfile(src):
            shutil.copy2(src, os.path.join(bundle_dir, rel))

    # 复制 AI 像素风提示词指南
    prompts_src = os.path.join(root, "docs", "ASSET-PROMPTS.md")
    if os.path.isfile(prompts_src):
        docs_dst = os.path.join(bundle_dir, "docs")
        os.makedirs(docs_dst, exist_ok=True)
        shutil.copy2(prompts_src, os.path.join(docs_dst, "ASSET-PROMPTS.md"))

    # 顶层 assets/ 只放 README.md（不把本机临时测试的第三方外部 GIF 打进去），
    # 仅打包内置原创默认角色 assets/default/*.gif 与应用图标 app.ico
    assets_dst = os.path.join(bundle_dir, "assets")
    os.makedirs(assets_dst, exist_ok=True)
    for existing in os.listdir(assets_dst):
        full = os.path.join(assets_dst, existing)
        if os.path.isfile(full) and existing.lower().endswith((".gif", ".png", ".webp")):
            os.remove(full)
    assets_readme = os.path.join(root, "assets", "README.md")
    if os.path.isfile(assets_readme):
        shutil.copy2(assets_readme, os.path.join(assets_dst, "README.md"))

    default_src = os.path.join(root, "assets", "default")
    if os.path.isdir(default_src):
        default_dst = os.path.join(assets_dst, "default")
        os.makedirs(default_dst, exist_ok=True)
        for fname in sorted(os.listdir(default_src)):
            src_f = os.path.join(default_src, fname)
            if os.path.isfile(src_f) and fname.lower().endswith((".gif", ".ico")):
                shutil.copy2(src_f, os.path.join(default_dst, fname))

    presets_src = os.path.join(root, "assets", "presets")
    if os.path.isdir(presets_src):
        presets_dst = os.path.join(assets_dst, "presets")
        os.makedirs(presets_dst, exist_ok=True)
        for pid in sorted(os.listdir(presets_src)):
            pdir = os.path.join(presets_src, pid)
            if not os.path.isdir(pdir):
                continue
            pdst = os.path.join(presets_dst, pid)
            os.makedirs(pdst, exist_ok=True)
            for fname in sorted(os.listdir(pdir)):
                src_f = os.path.join(pdir, fname)
                if os.path.isfile(src_f) and fname.lower().endswith(".gif"):
                    shutil.copy2(src_f, os.path.join(pdst, fname))

    brands_src = os.path.join(root, "assets", "brands")
    if os.path.isdir(brands_src):
        brands_dst = os.path.join(assets_dst, "brands")
        os.makedirs(brands_dst, exist_ok=True)
        for fname in sorted(os.listdir(brands_src)):
            src_f = os.path.join(brands_src, fname)
            if os.path.isfile(src_f) and fname.lower().endswith(".png"):
                shutil.copy2(src_f, os.path.join(brands_dst, fname))

    guide_path = os.path.join(bundle_dir, "使用说明-便携版.txt")
    with open(guide_path, "w", encoding="utf-8", newline="\r\n") as fh:
        fh.write(QUICKSTART_TEXT)


def build_zip(bundle_dir, zip_path):
    """将 bundle_dir 打包为单顶层目录 usage-pet/ 的 ZIP，并生成同目录 .sha256。"""
    os.makedirs(os.path.dirname(zip_path), exist_ok=True)
    parent = os.path.dirname(bundle_dir)
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for dirpath, dirnames, filenames in os.walk(bundle_dir):
            dirnames.sort()
            filenames.sort()
            for fname in filenames:
                full = os.path.join(dirpath, fname)
                arcname = os.path.relpath(full, parent)
                zf.write(full, arcname)

    h = hashlib.sha256()
    with open(zip_path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    digest = h.hexdigest()
    sha_path = zip_path + ".sha256"
    with open(sha_path, "w", encoding="utf-8") as fh:
        fh.write(f"{digest}  {os.path.basename(zip_path)}\n")
    return zip_path, sha_path, digest


def main():
    parser = argparse.ArgumentParser(description="构建 Usage Pet Windows 便携版 ZIP")
    parser.add_argument("--version", default="", help="可选版本号（如 v1.0.0），用于 ZIP 文件名")
    parser.add_argument("--skip-pyinstaller", action="store_true", help="跳过 PyInstaller，仅组装并压缩")
    parser.add_argument("--no-zip", action="store_true", help="仅生成目录，不打包 ZIP")
    args = parser.parse_args()

    if not args.skip_pyinstaller:
        spec = os.path.join(ROOT, "packaging", "usage-pet.spec")
        cmd = [sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", spec]
        print("Running:", " ".join(cmd))
        subprocess.run(cmd, cwd=ROOT, check=True)

    stage_extras(BUNDLE_DIR, ROOT)
    print(f"Staged portable directory: {BUNDLE_DIR}")

    if args.no_zip:
        return 0

    ver = args.version.strip().lstrip("v")
    name = f"usage-pet-v{ver}-win-x64.zip" if ver else "usage-pet-win-x64.zip"
    zip_path, sha_path, digest = build_zip(BUNDLE_DIR, os.path.join(DIST_DIR, name))
    size_mb = os.path.getsize(zip_path) / (1024 * 1024)
    print(f"Created {zip_path} ({size_mb:.1f} MB)")
    print(f"SHA256 ({sha_path}): {digest}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
