# 核心模块导航

本目录（`src/petapp/`）为 **Usage Pet** 的全部核心源码，负责桌宠窗口、全平台 AI 实时额度采集、统一统计大盘与本地交互。

| 模块 | 用途 |
| --- | --- |
| [__init__.py](__init__.py) / [main.py](main.py) | 应用包标识、单实例唤醒与 GUI 主入口 |
| [cli_entry.py](cli_entry.py) / [pet_cli.py](pet_cli.py) | 统一命令行分发器（`usage-pet-cli`）与桌宠遥控命令 |
| [window.py](window.py) | 桌宠主窗口、动态自适应帧率、物理交互、托盘菜单与睡眠唤醒恢复 |
| [panel.py](panel.py) | 2 列 Bento 面板、设置页（自定义强调色、拖拽排序、皮肤卡片、免责与关于） |
| [strip.py](strip.py) | 顶部双半圆额度条（小/中/大 3 档、重置时刻、边缘竖条与悬停玻璃浮窗） |
| [dashboard.py](dashboard.py) / [reports.py](reports.py) | 跨平台统一统计大盘、CSV/JSON 导出与一键 PNG 分享卡片生成 |
| [wellness.py](wellness.py) / [wellness_ui.py](wellness_ui.py) | 纯桌宠健康陪伴引擎（久坐/站立倒计时、喝水打卡、护眼、闹钟、下班倒计时、待办与亲密度）与「🌿 日常」面板/头顶微胶囊/轻量提醒卡 |
| [onboarding.py](onboarding.py) | 首次启动 3 步新手引导（支持一键选择「AI 完整模式」或「纯桌宠模式」）与本机 AI 工具自动扫描 |
| [approval.py](approval.py) / [hud.py](hud.py) / [bubble.py](bubble.py) | 桌宠审批卡、头顶浮动血条与气泡提示 |
| [animator.py](animator.py) / [sprite_slicer.py](sprite_slicer.py) | 多皮肤 GIF 解码、`.petpkg` 皮肤包与零 Pillow 依赖 3×3 绿幕切图器 |
| [brand_icons.py](brand_icons.py) / [brand_icons_data.py](brand_icons_data.py) | 13 款深浅自适应官方品牌图标加载与内嵌数据 |
| [providers/](providers/__init__.py) | 可插拔额度来源插件：Claude、Codex、Antigravity (Gemini)、GitHub Copilot、DeepSeek、自定义 HTTP API |
| [usage.py](usage.py) / [codex_stats.py](codex_stats.py) / [agent_stats.py](agent_stats.py) / [unified_stats.py](unified_stats.py) | Claude / Codex / OpenCode / Cline / Gemini CLI 等全平台本地用量聚合 |
| [notify.py](notify.py) / [hotkeys.py](hotkeys.py) / [dialogue.py](dialogue.py) | 每日/每月预算提醒、系统托盘与多平台 Webhook 推送、全局热键与个性台词包 |
| [updater.py](updater.py) / [backup.py](backup.py) / [secret_store.py](secret_store.py) | SHA-256 校验自更新（含自动回滚）、脱敏一键备份与 Windows 凭据管理器 |
| [server.py](server.py) / [sync_hub.py](sync_hub.py) / [agent.py](agent.py) | 本机 `127.0.0.1` Hook/遥控服务与局域网/Tailscale 多设备加密同步 |
| [install_hooks.py](install_hooks.py) / [statusline.py](statusline.py) / [check.py](check.py) | Claude Code Hooks / 终端状态栏安装卸载与一键环境体检 |
| [common.py](common.py) / [states.py](states.py) / [sessions.py](sessions.py) / [ambient.py](ambient.py) / [sysinfo.py](sysinfo.py) / [winutil.py](winutil.py) | 公共主题色与代理、动作映射、会话追踪、空闲提醒、硬件采集与 Win32 DWM 玻璃特效 |

版权与素材使用边界详见仓库根目录 [CREDITS.md](../../CREDITS.md)，安全与隐私说明详见 [SECURITY.md](../../SECURITY.md)。
