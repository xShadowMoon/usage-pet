# 开发、测试与打包指南

[English](DEVELOPMENT.md) | **简体中文**

## 仓库目录结构（标准 `src/` Layout）

```text
usage-pet/
├── src/petapp/          # 核心源码、额度插件与命令行入口
│   ├── main.py          # GUI 主入口（支持 `usage-pet` / `python -m petapp`）
│   ├── cli_entry.py     # 统一 CLI 分发器（打包为 usage-pet-cli.exe）
│   ├── window.py        # 桌宠主窗口、物理互动、事件反应与托盘菜单
│   ├── panel.py         # 用量仪表盘、统一设置页与可视化换皮卡片编辑器
│   ├── strip.py         # 屏幕顶部额度条、边缘竖条与悬停玻璃浮窗
│   ├── updater.py       # GitHub Release 检测与带文件锁校验的 PowerShell 自更新器
│   ├── animator.py      # 多皮肤动画解码器与动作槽位替换工具
│   ├── sprite_slicer.py # 零 Pillow 依赖的绿幕抠底切图器与纯 Python GIF89a 编码器
│   └── providers/       # 可插拔额度来源（claude / codex / antigravity / copilot / deepseek / custom）
├── packaging/           # PyInstaller 配置（usage-pet.spec）、Inno Setup（usage-pet.iss）与 ZIP 脚本（build_release.py）
├── scripts/             # Windows `.bat`/`.cmd` 与 Unix `.sh` 启动/hook 包装脚本
├── assets/              # 内置原创像素角色（default/、presets/）与官方品牌图标（brands/）
├── docs/                # 分层文档（配置、开发、AI 提示词、更新日志）
├── tests/               # 单元测试（零 Pillow 依赖，无头 offscreen 执行）
├── .github/             # CI/CD 工作流、Issue 表单模板与 PR 模板
└── pyproject.toml       # PEP 621 项目元数据与 src/ 包发现配置
```

## 从源码运行

需要 Python 3.9 或更高版本：

```bash
# 1. 可编辑模式安装（自动注册 src/petapp 包与依赖）
pip install -e .

# 2. 启动桌宠
usage-pet
# 或：python -m petapp

# 也可不安装直接运行：
PYTHONPATH=src python -m petapp
```

Windows 下也可直接双击 `scripts\install.bat` 安装依赖，再双击 `scripts\run.bat` 启动（排障用 `scripts\run-debug.bat`）。

## 运行测试

所有测试在 Ubuntu 和 Windows 下均使用 Qt `offscreen` 模式无头执行：

```bash
python -m compileall -q src packaging tests
PYTHONPATH=src QT_QPA_PLATFORM=offscreen python -m unittest discover -s tests -v
```

> 约定：运行时与测试代码不强依赖 Pillow，确保 CI 与便携包体积精简。

## 本地打包 Windows 便携版 ZIP

```bash
pip install -e . pyinstaller
python packaging/build_release.py --version v1.0.0
```

构建产物：
- `dist/usage-pet/`：完整免安装便携目录（`usage-pet.exe`、`usage-pet-cli.exe`、`_internal/`、`tools/`、`assets/default/`、`assets/presets/`、`assets/brands/`、`docs/ASSET-PROMPTS.md`、`CREDITS.md`、`SECURITY.md`、`LICENSE`）。
- `dist/usage-pet-v1.0.0-win-x64.zip` 与 `.sha256` 校验文件。

## 自动化 CI 与发版

- **CI**（`.github/workflows/ci.yml`）：每次 push 到 `main` 或发起 PR 自动在 `ubuntu-latest` 与 `windows-latest` 执行编译检查与全套单元测试。
- **Release**（`.github/workflows/release.yml`）：推送 `v*` 标签或手动 `workflow_dispatch` 自动构建便携版 ZIP 与一键安装程序（`usage-pet-v*-win-x64-setup.exe`）、执行 `usage-pet-cli.exe` 与 `usage-pet.exe` 真实启动冒烟测试，并发布 GitHub Release 与 `.sha256` 校验文件。
- **macOS 按需构建**（`.github/workflows/build-macos.yml`）：手动触发构建 `UsagePet.app` 与 `usage-pet-v*-macos.zip` 及 `.sha256`。
