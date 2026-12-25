<div align="center">

# 🐾 Usage Pet

**A cozy desktop pet & real-time AI quota HUD for every AI coding assistant you use.**

[简体中文](README.md) | **English**

[![Latest Release](https://img.shields.io/github/v/release/xShadowMoon/usage-pet?include_prereleases&style=flat-square&color=5865F2)](https://github.com/xShadowMoon/usage-pet/releases)
[![Platform](https://img.shields.io/badge/Platform-Windows%20%7C%20macOS%20%7C%20Linux-38bdf8?style=flat-square)](https://github.com/xShadowMoon/usage-pet/releases)
[![Python](https://img.shields.io/badge/Python-3.9%2B%20%7C%20PySide6-22c55e?style=flat-square)](pyproject.toml)
[![License](https://img.shields.io/badge/License-MIT-f59e0b?style=flat-square)](LICENSE)
[![Privacy](https://img.shields.io/badge/Telemetry-Zero%20(100%25%20Local)-a855f7?style=flat-square)](#faq)

<br/>

<img src="docs/screenshots/hero-overview.png" alt="Usage Pet Overview — Frosted Glass Quota Panel, Top Bar, Desktop Approval Card, and Hanaki Pixel Pet" width="960"/>
<br/>
<img src="docs/screenshots/simple-ui.png" alt="Top bar, quota list, settings and right-click menu" width="960"/>

</div>

---

## ✨ What Can Usage Pet Do?

Never guess how much quota is left across **Claude Code, Codex, Gemini, DeepSeek, GitHub Copilot, Cursor, OpenCode, Cline**, and custom APIs again. Usage Pet lives quietly at the top of your screen (with an optional 16-bit pixel companion) and keeps everything one glance away:

- **Live Multi-Platform Quota Strip with Reset Times**: Always-on-top frosted glass bar showing **5-hour (upper semicircle)** & **weekly (lower semicircle)** remaining quota, real official brand logos, inline **reset countdown + exact reset clock time** (with optional platform names), **Small (`26px`) / Medium (`34px`) / Large (`42px`)** presets, left/right **Edge Dock**, and **drag-and-drop platform reordering**.
- **Clean 2-Column Bento Panel & Smart Alerts**: Click the strip or pet for a responsive dashboard with burn-rate predictions, live sessions, **daily & monthly budget alerts**, 5h quota recovery cheers, tray toasts, and async **Webhook notifications** (Lark/Feishu, WeCom, DingTalk, Discord, Slack).
- **Desktop Approval Cards, Click-Through & Wake Recovery**: Approve or deny Claude Code tool calls right next to your pet; toggle **Click-through Mode** (`Alt+Shift+X`) anytime; automatic quota refresh on sleep/wake and single-instance focus recovery.
- **1-Click Usage Share Cards & Reports**: Export multi-platform usage to **CSV / JSON** or generate themed **PNG share cards** copied straight to your clipboard.
- **4 Themes + Custom Accent Color (Pink Default) + 5%–95% Glass Slider**: Switch between **Light**, **Dark**, **Glass Dark**, and **Glass Light** with real Windows Acrylic blur, 7 accent swatches + custom color picker, and themed checkboxes across the entire UI.
- **🐾 Pure Pet & Daily Health Companion Mode (Zero-AI Option)**: Toggle AI quota monitoring on or off anytime from the Welcome Wizard, Settings, or tray menu. In **Pure Pet Mode**, all AI polling and top quota bars stay completely off, opening directly to the clean **🌿 Daily** Bento dashboard with **Sit Reminder + 1-Click Stand Countdown**, **Water Reminder + Daily Cup Tracker**, **20-20-20 Eye Rest**, **Pomodoro / Quick Alarm / Off-Work Countdown**, **Today's To-Do List**, **7/30-Day Trend Charts**, **Head-Top Mini Timer Pill**, **Lightweight Reminder Action Cards**, and **Cozy Affinity / Snack Feeding / Floating Heart Particles** (every item independently toggleable and customizable).
- **3 Built-in 16-bit Pixel Pets + Visual Skin Cards**: Ships with **Witch Hanaki**, **Pixel Cat**, and **Cyber Bot** with 1-click visual thumbnail cards, `.petpkg` skin packs, and 3×3 AI sprite-sheet slicing. Hanaki is unofficial fan art of the streamer 雾冬Hanaki.

---

## 🚀 Quick Start (30 Seconds, No Coding Needed)

### Windows — Recommended (No Python Required)

1. Open [**Releases**](https://github.com/xShadowMoon/usage-pet/releases/latest) and download either:
   - **One-Click Installer (Easiest)**: `usage-pet-*-win-x64-setup.exe` *(no admin/UAC required)*
   - **Portable ZIP (No install)**: `usage-pet-*-win-x64.zip` → unzip & double-click `usage-pet.exe`
   - *(If Windows SmartScreen shows an unsigned-app prompt on first run, see [FAQ below](#faq) — click **More info → Run anyway**.)*
2. Follow the **3-step Welcome Wizard** on first launch:
   - Pick your favorite **theme & pixel pet**
   - Let Usage Pet **auto-detect** your installed AI tools (1-click connect for Claude Code, Cursor, Gemini CLI; zero-config for Codex, Copilot, OpenCode, Cline)
   - Choose your desktop style: **Pet + Top Bar** / **Top Bar Only** / **Pet Only**
3. Done! Right-click the top bar → <b>更多</b> anytime to switch **Small / Medium / Large** size or dock it to the left/right screen edge.

### macOS / Linux (From Source)

```bash
git clone https://github.com/xShadowMoon/usage-pet.git
cd usage-pet
pip install -e .
usage-pet
```
*(An on-demand macOS `.app` build workflow is also included in [`.github/workflows/build-macos.yml`](.github/workflows/build-macos.yml).)*

---

## 📸 Feature Tour

### 1. Top Quota Strip & Edge Dock (3 Sizes + Split 5h / Weekly Arcs)
Switch between ultra-flat **Small (`26px`)** that stays clear of browser tabs, balanced **Medium (`34px`)**, prominent **Large (`42px`)**, or a vertical **Edge Dock**. By default each platform is one icon and one number, which turns amber with a countdown when 20% or less is left; click it to open the quota list. The ring style (upper semicircle = 5h, lower = weekly) is still available in settings.

<p align="center">
  <img src="docs/screenshots/top-strip-modes.png" alt="Usage Pet Top Quota Strip Sizes and Edge Dock" width="920"/>
</p>

### 2. Multi-Platform Stats & 1-Click PNG Usage Share Cards
Track tokens, estimated cost, cache hit rate, and top models across all platforms — then export **CSV / JSON** or copy a clean themed **PNG usage card** with 1 click.

<p align="center">
  <img src="docs/screenshots/dashboard-and-share.png" alt="Usage Pet PNG Usage Share Cards" width="920"/>
</p>

### 3. Adjustable Crystal Glass (`5%–95%`) & 3 Built-in Pixel Pets
Dial glass translucency from `5%` ultra-clear crystal to `95%` high contrast, and switch between **Hanaki**, **Pixel Cat**, **Cyber Bot**, or drag-and-drop community `.petpkg` skin packs.

<p align="center">
  <img src="docs/screenshots/themes-and-pets.png" alt="Crystal Glass Opacity and 3 Built-in Pixel Pets" width="920"/>
</p>

---

## 🧩 Supported AI Platforms & Agents

| Platform / Agent | Live Quota / Balance | Usage Stats | Pet Live State | Setup Difficulty |
| --- | :---: | :---: | :---: | --- |
| **Claude Code** | 5h / Weekly / Extra | Auto-scanned | Hooks + Approval Cards | `1-Click` in Wizard / Settings |
| **OpenAI Codex** | 5h / Weekly | Auto-scanned | Auto-detected | `Zero-Config` toggle |
| **Gemini (Antigravity)** | Model quotas | — | Auto-detected | `Zero-Config` / Google OAuth |
| **Gemini CLI** | — | Auto-scanned (`~/.gemini`) | 1-click Hook | `1-Click` in Wizard / `🔌 Agent` |
| **GitHub Copilot** | Premium Requests % | — | — | `Zero-Config` (`apps.json`/`gh`) |
| **Cursor** | — | — | 1-click Hook | `1-Click` in Wizard / `🔌 Agent` |
| **OpenCode** | — | Auto-scanned (`opencode.db`) | Webhook / CLI | `Zero-Config` background scan |
| **Cline / Roo Code** | — | Auto-scanned (`taskHistory.json`) | Webhook / CLI | `Zero-Config` background scan |
| **DeepSeek** | Live CNY/USD balance | — | — | `Paste API Key` + low-balance alert |
| **Custom APIs & Presets** | OpenRouter / SiliconFlow / Kimi / Zhipu / MiniMax / NewAPI | Webhook log | `POST /agent/event` | Built-in presets & templates |

---

## ❓ FAQ

<details>
<summary><b>Do I need Python or technical knowledge to use Usage Pet?</b></summary>
<br/>
No! On Windows, simply download the <code>setup.exe</code> installer or portable <code>.zip</code> from Releases and double-click to run. Everything (including Python and PySide6) is bundled.
</details>

<details>
<summary><b>Why does Windows SmartScreen warn on first run? Is it safe?</b></summary>
<br/>
Usage Pet is a free, independent open-source project without a paid commercial EV code-signing certificate, so Windows Defender SmartScreen displays a standard warning for unsigned binaries.<br/>
• All source code is 100% open and auditable, and all official releases are built transparently by <b>GitHub Actions</b> with matching <code>.sha256</code> checksums;<br/>
• Verify with <code>Get-FileHash .\usage-pet-*-win-x64-setup.exe -Algorithm SHA256</code> in PowerShell, then click <b>More info → Run anyway</b> (or run directly from source).
</details>

<details>
<summary><b>Does Usage Pet upload my API keys, prompts, or chat history?</b></summary>
<br/>
Never. Usage Pet has <b>zero telemetry</b> and runs 100% locally. API keys are stored in your OS Credential Manager (or local redacted storage), and backup/diagnostic exports automatically redact secrets by default. See <a href="SECURITY.md">SECURITY.md</a> for details.
</details>

<details>
<summary><b>I only want the top quota bar — can I hide the desktop pet?</b></summary>
<br/>
Yes! Choose <b>Top Bar Only</b> in the Welcome Wizard, or right-click the tray icon / use the global hotkey anytime to hide the pet while keeping the top quota strip visible (press <code>Alt+Shift+P</code> Boss Key to hide everything, or <code>Alt+Shift+X</code> for Click-Through Mode).
</details>

<details>
<summary><b>How do I change the top bar size or glass transparency?</b></summary>
<br/>
Right-click the top quota bar → <b>更多</b> → <b>顶部条尺寸</b> to pick <b>Small (26px)</b>, <b>Medium (34px)</b>, or <b>Large (42px)</b>. Open <code>⚙ Settings → 桌宠与皮肤</code> to pick any of the 4 themes and slide <b>Glass Opacity (5%–95%)</b> in real time.
</details>

<details>
<summary><b>How do I update to new versions without losing my skins or settings?</b></summary>
<br/>
When a new version is released, the <code>⚙</code> button highlights automatically. Click <b>One-Click Update</b> — Usage Pet verifies the SHA-256 checksum, backs up binaries for automatic rollback, and preserves your <code>data/</code> and custom skins.
</details>

<details>
<summary><b>Does Usage Pet use a lot of CPU or RAM?</b></summary>
<br/>
No — it is built to stay out of your way. Usage Pet uses a <b>3-tier adaptive frame rate</b> (30 FPS while moving/dragging, 10 FPS when idle, 2 Hz with GIF decoding paused when hidden) and stops background timers for closed panels and approval cards. Typical idle CPU is <b>&lt; 0.5%</b> (near <b>0%</b> in Top Bar Only mode) and memory sits around <b>60–90 MB</b> (mostly the PySide6/Qt runtime).
</details>

---

## 📚 Documentation

| Topic | English | 简体中文 |
| --- | --- | --- |
| Configuration, Hooks, Providers, Multi-Device Sync & Hotkeys | [docs/CONFIGURATION.md](docs/CONFIGURATION.md) | [docs/CONFIGURATION.zh-CN.md](docs/CONFIGURATION.zh-CN.md) |
| Development, Architecture (`src/petapp/`) & Packaging | [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md) | [docs/DEVELOPMENT.zh-CN.md](docs/DEVELOPMENT.zh-CN.md) |
| AI Pixel Sprite Prompts & 3×3 Slicer Guide | — | [docs/ASSET-PROMPTS.md](docs/ASSET-PROMPTS.md) |
| Changelog | [docs/CHANGELOG.md](docs/CHANGELOG.md) | [docs/CHANGELOG.md](docs/CHANGELOG.md) |
| Security, Contributing & Credits | [SECURITY.md](SECURITY.md) · [CONTRIBUTING.md](CONTRIBUTING.md) · [CREDITS.md](CREDITS.md) | [SECURITY.md](SECURITY.md) · [CONTRIBUTING.md](CONTRIBUTING.md) · [CREDITS.md](CREDITS.md) |

---

## ⚖️ Disclaimer & Privacy

- **Independent Unofficial Project**: Usage Pet is an independent open-source utility and is **not affiliated with, endorsed by, or officially connected to** Anthropic, OpenAI, Google, DeepSeek, GitHub, Cursor, or any other AI provider. All third-party brand names and logos belong to their respective owners and are used strictly for nominative identification (see [CREDITS.md](CREDITS.md)).
- **Read-Only & Compliance**: Usage Pet only reads local logs/configuration of tools you already use or queries quota endpoints you explicitly configure. It **never bypasses rate limits, alters billing, or sends chat prompts on your behalf**. Upstream API changes may temporarily affect provider readings.
- **Estimates Only**: Quota readings, burn-rate projections, and estimated API costs are provided for convenience only — always refer to each provider's official billing dashboard as the source of truth.
- **User Extensions**: When configuring third-party relay APIs, webhooks, or community `.petpkg` skin packs, users are responsible for verifying endpoint trustworthiness and artwork copyright compliance.
- **License**: Released under the [MIT License](LICENSE) on an **"AS IS"** basis. Pixel Cat and Cyber Bot are original work by the repository author. Witch Hanaki is unofficial fan art of the streamer 雾冬Hanaki, and that likeness is not covered by this license — see [CREDITS.md](CREDITS.md).
