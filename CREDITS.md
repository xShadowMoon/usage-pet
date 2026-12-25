# 素材版权、商标声明与开源致谢 / Credits & Notices

本文件说明 **Usage Pet** 所包含的内置美术素材、第三方品牌图标、开源依赖及历史灵感来源的版权边界。

---

## 1. 内置像素角色素材

以下 16-bit 像素精灵动画均由本仓库作者（**xShadowMoon**）制作，随本仓库及官方 Release 压缩包免费分发，供所有用户开箱即用：

- **`assets/default/01_dizzy.gif` ~ `09_walk_left.gif` & `app.ico`**：默认银发小魔女像素角色 **Hanaki（花木）**（含 9 套状态动作与多尺寸应用图标，原图总览见 [`docs/hanaki_spritesheet.png`](docs/hanaki_spritesheet.png)）。**形象来自主播 雾冬Hanaki，是非官方粉丝作品。**
- **`assets/presets/cat/`**：内置原创像素角色 **像素橘猫（Pixel Cat）**。
- **`assets/presets/bot/`**：内置原创像素角色 **赛博小机（Cyber Bot）**。

> **使用边界**：像素橘猫与赛博小机如需用于商业再分发或二次创作，请遵守仓库 [`LICENSE`](LICENSE) 并保留作者署名。Hanaki 的形象不属于本仓库作者，不在 `LICENSE` 的授权范围内；本项目与 雾冬Hanaki 本人没有隶属、合作或背书关系。

---

## 2. 第三方品牌图标与商标声明（`assets/brands/`）

本软件在界面中展示各 AI 平台的品牌图标（`assets/brands/*.png` 及 `src/petapp/brand_icons_data.py`），**仅用于指示性地标识用户本机所连接或查询的对应 AI 服务**：

- **Claude / Anthropic** 为 Anthropic, PBC 的商标；
- **OpenAI / Codex** 为 OpenAI, L.L.C. 的商标；
- **Google / Gemini** 为 Google LLC 的商标；
- **DeepSeek** 为深度求索（DeepSeek）的商标；
- **GitHub / GitHub Copilot** 为 GitHub, Inc. / Microsoft Corporation 的商标；
- **Cursor**、**OpenCode**、**Cline**、**OpenRouter**、**Moonshot (Kimi)**、**智谱 (Zhipu)**、**MiniMax**、**硅基流动 (SiliconFlow)** 等名称与标识均为各自权利人的注册商标或商标。

**Usage Pet 为独立开源的第三方效率工具，与上述任何公司或产品均不存在官方隶属、合作、授权或背书关系。** 若任何商标权利人对图标使用有任何关切，欢迎通过 GitHub Issue 联系，我们将第一时间配合调整或移除。

---

## 3. 自定义皮肤与社区素材责任说明

用户可通过应用内的 **可视化换皮编辑器**、**3×3 AI 精灵表切图** 或 **`.petpkg` 皮肤包** 导入个人专属角色（指南见 [`docs/ASSET-PROMPTS.md`](docs/ASSET-PROMPTS.md)）。自定义皮肤仅保存在用户本机的 `assets/skins/` 目录中，不会被本软件上传。请勿将受第三方版权保护的素材未经授权重新打包或公开发布。

---

## 4. 核心开源依赖与工具致谢

| 项目 | 用途 | 开源协议 |
| --- | --- | --- |
| [PySide6 (Qt for Python)](https://doc.qt.io/qtforpython-6/) | 跨平台桌面 GUI 框架 | LGPL-3.0 |
| [psutil](https://github.com/giampaolo/psutil) | 本机系统状态（CPU / 内存 / 磁盘 / 网络）采集 | BSD-3-Clause |
| [tzdata](https://github.com/python/tzdata) | IANA 时区数据支持 | Apache-2.0 |
| [PyInstaller](https://pyinstaller.org/) | Windows / macOS 免安装单目录打包 | GPL-2.0 with Bootloader Exception |
| [Inno Setup](https://jrsoftware.org/isinfo.php) | Windows 一键安装程序制作 | Inno Setup License |

---

## 5. 灵感致谢

- 早期动作槽位设计与桌面陪伴灵感参考了 [小蕾米 Codex 桌宠资源包](https://github.com/HanaAyane/remielle-codex-pet)（HanaAyane / 小蕾米）。**本仓库不包含任何该项目的版权素材、图片或代码文件。**
