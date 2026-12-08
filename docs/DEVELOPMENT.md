# Development & Packaging Guide

**English** | [简体中文](DEVELOPMENT.zh-CN.md)

## Repository Structure (`src/` Layout)

```text
usage-pet/
├── src/petapp/          # Application source code, providers, CLI & entrypoints
│   ├── main.py          # GUI entry point (`python -m petapp` / `usage-pet`)
│   ├── cli_entry.py     # Unified CLI dispatcher (bundled as usage-pet-cli.exe)
│   ├── window.py        # Pet widget, physics, event handling, tray & menu
│   ├── panel.py         # Unified dashboard, settings & visual skin card editor
│   ├── strip.py         # Top quota pill, edge dock & hover glass popover
│   ├── updater.py       # GitHub Release checker & lock-safe PowerShell self-updater
│   ├── animator.py      # Multi-skin GIF animator & slot replacement helpers
│   ├── sprite_slicer.py # Zero-dependency chroma-key slicer & pure-Python GIF89a writer
│   └── providers/       # Pluggable quota providers (claude, codex, antigravity, copilot, deepseek, custom)
├── packaging/           # PyInstaller spec (`usage-pet.spec`), Inno Setup (`usage-pet.iss`) & ZIP builder (`build_release.py`)
├── scripts/             # Windows `.bat`/`.cmd` and Unix `.sh` launcher & hook scripts
├── assets/              # Built-in original pixel pets (`default/`, `presets/`) & brand icons (`brands/`)
├── docs/                # Layered user, configuration, development & prompt documentation
├── tests/               # Unit tests (no Pillow dependency; single QApplication in test_strip.py)
├── .github/             # CI/CD workflows, issue templates & PR template
└── pyproject.toml       # PEP 621 project metadata & src/ package configuration
```

## Running from Source

Requires Python 3.9+.

```bash
# 1. Install in editable mode (registers `petapp` from src/)
pip install -e .

# 2. Launch the desktop pet
usage-pet
# or: python -m petapp

# Or run directly without editable install:
PYTHONPATH=src python -m petapp
```

On Windows, you can also double-click `scripts/install.bat` and `scripts/run.bat` (or `scripts/run-debug.bat` to keep the console window open).

## Running Tests

Tests run headless via Qt's `offscreen` platform plugin on both Linux and Windows:

```bash
python -m compileall -q src packaging tests
PYTHONPATH=src QT_QPA_PLATFORM=offscreen python -m unittest discover -s tests -v
```

> Note: Keep runtime and test code Pillow-free so CI and portable packages stay minimal.

## Building the Windows Portable ZIP Locally

```bash
pip install -e . pyinstaller
python packaging/build_release.py --version v1.0.0
```

Outputs:
- `dist/usage-pet/` — Standalone portable folder (`usage-pet.exe`, `usage-pet-cli.exe`, `_internal/`, `tools/`, `assets/default/`, `assets/presets/`, `assets/brands/`, `docs/ASSET-PROMPTS.md`, `CREDITS.md`, `SECURITY.md`, `LICENSE`).
- `dist/usage-pet-v1.0.0-win-x64.zip` + `.sha256` checksum.

## Automated CI & Releases (GitHub Actions)

- **CI** (`.github/workflows/ci.yml`): Runs compile checks and all unit tests on `ubuntu-latest` and `windows-latest` for every push to `main` and every pull request.
- **Release** (`.github/workflows/release.yml`): Triggered on `v*` tags or manual `workflow_dispatch`. Builds the portable Windows ZIP and Inno Setup one-click installer (`usage-pet-v*-win-x64-setup.exe`), smoke-tests both `usage-pet-cli.exe` and `usage-pet.exe` startup, and publishes the GitHub Release with SHA-256 checksums.
- **macOS On-Demand** (`.github/workflows/build-macos.yml`): Manual workflow that builds `UsagePet.app` and `usage-pet-v*-macos.zip` + `.sha256`.
