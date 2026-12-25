<div align="center">

# 🐾 Usage Pet

**一款轻量级桌面宠物 + 全平台 AI 实时额度悬浮条，一眼看清你所有 AI 编程助手的剩余额度。**

**简体中文** | [English](README.en.md)

[![最新版本](https://img.shields.io/github/v/release/xShadowMoon/usage-pet?include_prereleases&style=flat-square&color=5865F2&label=最新版本)](https://github.com/xShadowMoon/usage-pet/releases)
[![支持系统](https://img.shields.io/badge/系统-Windows%20%7C%20macOS%20%7C%20Linux-38bdf8?style=flat-square)](https://github.com/xShadowMoon/usage-pet/releases)
[![开源协议](https://img.shields.io/badge/协议-MIT-22c55e?style=flat-square)](LICENSE)
[![零遥测](https://img.shields.io/badge/隐私-100%25%20本地运行%20·%20零上传-a855f7?style=flat-square)](#常见问题-faq)

<br/>

<img src="docs/screenshots/hero-overview.png" alt="Usage Pet 主界面总览：磨砂玻璃额度面板、顶部双半圆额度条、桌宠审批卡与像素桌宠 Hanaki" width="960"/>
<br/>
<img src="docs/screenshots/simple-ui.png" alt="顶部条、额度清单、设置首页和右键菜单" width="960"/>

</div>

---

## ✨ 30 秒看懂 Usage Pet 能帮你做什么

写代码同时开着 **Claude Code、Codex、Gemini、DeepSeek、GitHub Copilot、Cursor、OpenCode、Cline**，总要来回切网页看额度还剩多少？Usage Pet 帮你把所有 AI 平台的余量、花费与实时状态直接放到桌面上：

- **顶部额度条**：贴在屏幕顶端的轻量悬浮条，每家只显示**图标加一个数字**，剩 20% 以下才变色并显示重置倒计时；点一下，下面打开额度清单并展开这一家。想看更多可以在设置里换成**灵动圆环**（上半圆 5 小时、下半圆本周）或经典细条。支持 **小（`26px`）/ 中（`34px`）/ 大（`42px`）**、左右边缘竖条与设置页**直接拖拽排序**。
- **宽屏 2 列 Bento 面板 & 预算/Webhook 提醒**：点顶部条或桌宠打开清爽双栏看板，所有平台剩余额度、重置倒计时、耗尽预测与活跃会话一目了然；支持**每日/每月预算超支提醒**、5h 满血复活提醒、系统托盘通知及 **飞书 / 企业微信 / 钉钉 / Discord / Slack** Webhook 异步推送。
- **桌宠桌面审批卡 & 鼠标穿透**：Claude Code 跑命令或改文件时，直接在桌宠旁边弹窗点「允许 / 拒绝」；看视频或写代码需要防误触时可按 `Alt+Shift+X` 一键切换**鼠标穿透**，电脑休眠唤醒后自动刷新最新额度。
- **多平台统一统计 & 一键晒图**：自动汇总各平台 Token、估算花费、缓存命中率与热门模型，一键导出 **CSV / JSON** 或高颜值 **PNG 用量分享卡片**（自动复制到剪贴板）。
- **4 套主题 + 自定义强调配色 + `5%–95%` 极清透玻璃**：内置 **☀ 浅粉 / ☾ 暗夜粉 / ◈ 玻璃深 / ◇ 玻璃浅**，默认**樱花粉**并支持 7 款预设色与**自由取色器**，实时同步全界面与自定义主题色勾选框。
- **🐾 纯桌宠 & 健康陪伴模式（不用 AI 也能直接用！）**：可在新手引导或设置页随时**一键关闭/开启 AI 额度监控**；纯桌宠模式下自动停用全部 AI 轮询与顶栏，直达清爽的 **「🌿 日常」面板**——包含 **久坐提醒 + 一键站立倒计时**、**定时喝水提醒 + 每日打卡**、**20-20-20 护眼倒计时**、**番茄专注 / 快捷小闹钟 / 下班倒计时**、**今日待办 To-Do**、**近 7/30 天打卡柱状图**、**头顶极简倒计时胶囊**、**桌面轻量互动提醒卡** 与 **亲密度投喂飘心互动**（全部项均可独立开关与自定义间隔）。
- **3 只 16-bit 像素桌宠 + 缩略图一键换皮**：开箱内置 **小魔女 Hanaki（花木）**、**像素橘猫**、**赛博小机**（Hanaki 的形象来自主播 雾冬Hanaki，是非官方粉丝作品），设置页可视化缩略图卡片一键切换，支持拖放 `.petpkg` 皮肤包与 3×3 AI 精灵表切图。

---

## 🚀 小白 3 步极简上手（完全不需要装 Python / 敲命令）

### Windows 用户（推荐，开箱即用）

1. 打开 [**Releases 下载页**](https://github.com/xShadowMoon/usage-pet/releases/latest)，二选一下载：
   - **一键安装版（最省心，推荐）**：下载 `usage-pet-*-win-x64-setup.exe`，双击下一步 → 完成（**无需管理员权限**）。
   - **绿色便携版（免安装）**：下载 `usage-pet-*-win-x64.zip`，解压后直接双击 **`usage-pet.exe`**。
   - *（若首次启动遇到 Windows SmartScreen 蓝色提示，见下方 [FAQ #2](#常见问题-faq)，点「更多信息 → 仍要运行」即可。）*
2. 首次启动会自动弹出 **3 步新手引导**：
   - 第 1 步：选一套喜欢的 **主题风格 & 像素小桌宠**
   - 第 2 步：自动扫描你电脑里已装的 AI 工具（Claude Code / Cursor / Gemini CLI 一键接入；Codex / Copilot / OpenCode / Cline 零配置自动读取）
   - 第 3 步：按习惯选择桌面形态（**桌宠 + 顶部条** / **只留顶部条** / **只留桌宠**）
3. 搞定！右键顶部条 →「更多」可随时切换 **小 / 中 / 大** 尺寸或吸附到屏幕左右边缘。

### macOS / Linux 用户（源码运行）

```bash
git clone https://github.com/xShadowMoon/usage-pet.git
cd usage-pet
pip install -e .
usage-pet
```
*（仓库也附带按需构建 macOS `.app` 的工作流 [`.github/workflows/build-macos.yml`](.github/workflows/build-macos.yml)。）*

---

## 📸 主要功能展示

### 1. 顶部额度条（小 / 中 / 大 3 档 + 上下半圆双弧 + 边缘竖条）
默认「小（`26px`）」超扁平不挡网页标签页，高分屏可切「中（`34px`）」或「大（`42px`）」，也可停靠到屏幕左右侧变身竖向 Edge Dock。上半圆代表 5h 额度，下半圆代表周额度，中间展示真实官方品牌图标。

<p align="center">
  <img src="docs/screenshots/top-strip-modes.png" alt="Usage Pet 顶部额度条小中大三档与边缘竖条展示" width="920"/>
</p>

### 2. 跨平台统计大盘 & 一键生成 PNG 用量分享卡片
自动汇总所有 AI 平台的 Token 消耗、花费、缓存命中率与热门模型，支持一键导出 Excel 友好的 **CSV / JSON**，或生成适配当前主题的 **PNG 账单分享卡片**并自动复制剪贴板。

<p align="center">
  <img src="docs/screenshots/dashboard-and-share.png" alt="Usage Pet 一键生成深浅色 PNG 用量分享卡片" width="920"/>
</p>

### 3. `5%–95%` 极清透玻璃滑块 & 3 套像素桌宠
玻璃不透明度可在 `5%`（极清透玻璃）到 `95%`（高对比）之间实时拖动；内置 3 套 16-bit 像素桌宠，还支持导出/拖放导入 `.petpkg` 社区皮肤包与 AI 3×3 精灵表切图。

<p align="center">
  <img src="docs/screenshots/themes-and-pets.png" alt="Usage Pet 玻璃透明度对比与三套内置像素桌宠" width="920"/>
</p>

---

## 🧩 支持的 AI 平台与接入难度

| 平台 / Agent | 实时额度 / 余额 | 本地用量统计 | 桌宠动作联动 | 上手难度 |
| --- | :---: | :---: | :---: | --- |
| **Claude Code** | 5h / 本周 / 额外额度 | 自动扫描 | 一键 Hook + 桌宠审批卡 | `一键接入`（新手引导/设置） |
| **OpenAI Codex** | 5h / 本周额度 | 自动扫描 | 自动感知 | `零配置`（勾选即用） |
| **Gemini (Antigravity)** | 模型配额 | — | 自动感知 | `零配置`（本机读取 / Google 登录） |
| **Gemini CLI** | — | 自动扫描（`~/.gemini`） | 一键 Hook | `一键接入`（新手引导 / `🔌 自助接入`） |
| **GitHub Copilot** | 高级请求剩余 % | — | — | `零配置`（自动读本机登录或粘贴 Token） |
| **Cursor** | — | — | 一键 Hook | `一键接入`（新手引导 / `🔌 自助接入`） |
| **OpenCode** | — | 自动扫描（`opencode.db`） | Webhook / CLI | `零配置`（后台自动汇总） |
| **Cline / Roo Code** | — | 自动扫描（`taskHistory.json`） | Webhook / CLI | `零配置`（后台自动汇总） |
| **DeepSeek** | 实时余额 + 低额提醒 | — | — | `粘贴 API Key` |
| **自定义接口 & 中转站** | OpenRouter / 硅基流动 / Kimi / 智谱 / MiniMax / NewAPI | Webhook 记账 | `POST /agent/event` | `内置预设模板` |

---

## ❓ 常见问题 (FAQ)

<details>
<summary><b>1. 我不懂代码、电脑没装 Python 能直接用吗？</b></summary>
<br/>
完全可以！Windows 用户去 Releases 下载 <code>setup.exe</code> 安装包或 <code>.zip</code> 便携包双击就能运行，不需要配置任何 Python 环境。
</details>

<details>
<summary><b>2. 为什么 Windows 首次打开会弹「Windows 已保护你的电脑」(SmartScreen)？安全吗？</b></summary>
<br/>
Usage Pet 是个人维护的免费开源软件，未购买昂贵的商业 EV 代码签名证书，因此 Windows Defender SmartScreen 对所有未签名的新版本 <code>.exe</code> 都会默认弹出提醒。<br/>
• 全部代码 100% 开源可审计，所有安装包均由 <b>GitHub Actions 公开云端自动构建</b>并附带 <code>.sha256</code> 校验文件；<br/>
• 如需核验完整性，可在 PowerShell 执行 <code>Get-FileHash .\usage-pet-*-win-x64-setup.exe -Algorithm SHA256</code> 与发布页 <code>.sha256</code> 比对，确认一致后点击<b>「更多信息 → 仍要运行」</b>即可（也可直接从源码运行）。
</details>

<details>
<summary><b>3. 会不会上传我的 API Key、聊天记录或代码？</b></summary>
<br/>
绝不上传。Usage Pet <b>100% 本地运行、零遥测</b>；你填写的 API Key 会安全保存在 Windows 凭据管理器中，备份与诊断导出默认自动脱敏隐藏所有密钥。安全策略详见 <a href="SECURITY.md">SECURITY.md</a>。
</details>

<details>
<summary><b>4. 我只想要顶部的 AI 额度条，不想在桌面上显示桌宠可以吗？</b></summary>
<br/>
当然可以！首次引导直接选「仅灵动岛」，或者平时随时在设置里把「在桌面上放」选成「顶部条」。开会/录屏时按老板键 <code>Alt+Shift+P</code> 还能一键全部隐藏，按 <code>Alt+Shift+X</code> 可一键开启鼠标穿透。
</details>

<details>
<summary><b>5. 怎么调顶部条的大/中/小，或者把玻璃调得更透明？</b></summary>
<br/>
• <b>改顶部条大小</b>：右键点击顶部额度条 → <b>更多</b> → <b>顶部条尺寸</b> → 选择「小（26px）/ 中（34px）/ 大（42px）」（设置页里也能切）。<br/>
• <b>调玻璃透明度</b>：打开 <code>⚙ 设置 → 桌宠与皮肤</code>，选「◈ 玻璃深」或「◇ 玻璃浅」，拖动「玻璃不透明度（5%–95%）」滑块实时生效。
</details>

<details>
<summary><b>6. 以后出新版本怎么更新？会丢皮肤和配置吗？</b></summary>
<br/>
有新版本时面板右上角的 <code>⚙</code> 会自动亮红点，点进去按「一键更新」即可自动校验 SHA-256 并就地升级，失败会自动回滚，你的全部设置、历史统计和自定义皮肤都会完整保留。
</details>

<details>
<summary><b>7. 常驻后台会很吃性能、占 CPU 或内存吗？</b></summary>
<br/>
非常轻量！Usage Pet 采用<b>动态自适应帧率</b>（拖动/走动 30 FPS、静止待机 10 FPS、隐藏桌宠 2 Hz 并暂停 GIF 解码），且关闭面板/审批卡/额度条时自动停用对应定时器。日常待机 CPU 占用通常 <b>&lt; 0.5%</b>（仅开顶部条接近 <b>0%</b>），内存约 <b>60–90 MB</b>（主要是 Qt 运行时底噪）。
</details>

---

## 📚 进阶文档与仓库结构

| 文档内容 | 中文 | English |
| --- | --- | --- |
| 配置、Hooks、额度来源、多设备同步、快捷键与备份 | [docs/CONFIGURATION.zh-CN.md](docs/CONFIGURATION.zh-CN.md) | [docs/CONFIGURATION.md](docs/CONFIGURATION.md) |
| 源码结构、本地运行、单元测试与打包构建 | [docs/DEVELOPMENT.zh-CN.md](docs/DEVELOPMENT.zh-CN.md) | [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md) |
| AI 生成像素精灵表提示词 & 3×3 切图教程 | [docs/ASSET-PROMPTS.md](docs/ASSET-PROMPTS.md) | — |
| 完整版本更新日志 | [docs/CHANGELOG.md](docs/CHANGELOG.md) | [docs/CHANGELOG.md](docs/CHANGELOG.md) |
| 安全与隐私策略 / 贡献指南 / 版权与致谢 | [SECURITY.md](SECURITY.md) · [CONTRIBUTING.md](CONTRIBUTING.md) · [CREDITS.md](CREDITS.md) | [SECURITY.md](SECURITY.md) · [CONTRIBUTING.md](CONTRIBUTING.md) · [CREDITS.md](CREDITS.md) |

---

## ⚖️ 免责声明与隐私说明

- **非官方独立项目**：Usage Pet 为独立开源的第三方效率工具，与 **Anthropic、OpenAI、Google、DeepSeek、GitHub、Cursor** 等任何 AI 服务商均无官方隶属、授权或背书关系；界面中展示的第三方品牌名称与图标仅用于标识对应服务，版权与商标均归各自权利人所有（详见 [CREDITS.md](CREDITS.md)）。
- **只读与合规边界**：本工具仅在本地读取已授权工具的本地会话/配置或调用用户主动配置的 API 查询余量，**绝不绕过任何平台配额限制、不篡改计费逻辑、不代发模型对话请求**；若第三方平台调整接口协议，可能导致对应来源暂时不可用。
- **数据仅供参考**：面板内的剩余额度、耗尽预测及按 API 价估算的花费仅供参考，请始终以各 AI 平台官方控制台与账单为准。
- **自定义扩展责任**：使用自定义第三方中转 API、Webhook 推送或社区 `.petpkg` 皮肤包时，请自行核验接口安全性与素材版权合规性。
- **开源协议**：本项目基于 [MIT License](LICENSE) 按「原样（AS IS）」开源提供；像素橘猫和赛博小机为仓库作者原创；小魔女 Hanaki 的形象来自主播 雾冬Hanaki，是非官方粉丝作品，不在该协议的授权范围内。详见 [CREDITS.md](CREDITS.md)。
