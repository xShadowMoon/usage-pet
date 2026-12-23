# -*- coding: utf-8 -*-
"""升级后「新功能」发现与版本比对（纯逻辑，零 Qt 依赖）。

设计原则：
- 只讲对普通用户有用的新功能，不堆砌修 bug 流水账。
- 随包发布，不额外联网拉取。
- 比较版本号时自动剥离 prerelease 后缀（如 -beta.1），避免测试版之间重复弹窗。
- 跨版本升级时自动合并中间所有版本的条目。
"""

import re

# 按版本号从新到旧排列；每条可附带 go=(section_key, target_key) 用于设置页一键直达并高亮
RELEASES = (
    {
        "version": "1.3.0",
        "items": (
            {
                "icon": "⏳",
                "title": "用得太快会提醒你",
                "text": "比如 5 小时才过 40%，额度已经用了 70%，桌宠会说一声。额度条上的竖线是按时间该剩多少，条比线短就是偏快。",
            },
            {
                "icon": "🩺",
                "title": "分清是谁的问题",
                "text": "Claude、Codex 或 Copilot 官方出故障时，清单里会直接写出来；平台正常而桌宠没拿到数据，也会说明。",
            },
            {
                "icon": "🔁",
                "title": "两台电脑用同一套设置",
                "text": "在「快捷键、备份与更新」的系统页点「只导出设置」，到另一台电脑导入就行，密钥不会跟着走。",
            },
        ),
    },
    {
        "version": "1.2.0",
        "items": (
            {
                "icon": "📋",
                "title": "一张清单看完额度",
                "text": "点一下顶部条，或右键桌宠选「查看额度」，就能看到每个平台还剩多少；点一行，在原地展开明细。",
            },
            {
                "icon": "➖",
                "title": "更简洁的顶部条",
                "text": "平时只有图标和一个数，剩 20% 以下才变色并显示多久重置。想用回圆环或细条，在设置的「顶部条、密钥与连接」里换。",
            },
            {
                "icon": "⚙️",
                "title": "常用设置放在一页",
                "text": "显示什么、用哪些平台、要不要提醒，一页改完；其余都收在「更多」里。主题还能跟随系统。",
            },
        ),
    },
    {
        "version": "1.1.9",
        "items": (
            {
                "icon": "🎯",
                "title": "单个模型的周额度",
                "text": "Claude 给某个模型（比如 Fable）单独设了周额度时，额度页会多一张卡，快用完也会提醒。",
            },
            {
                "icon": "📊",
                "title": "用量统计更准",
                "text": "能读新版 Gemini CLI 的记录了，Codex 归档或分叉的会话也不会再重复计算。",
            },
            {
                "icon": "🧭",
                "title": "没数据就说没数据",
                "text": "Copilot 没返回额度时不再写「无限额」，Codex 没有 5 小时额度时也不再一直「等待数据」。",
            },
        ),
    },
    {
        "version": "1.1.8",
        "items": (
            {
                "icon": "🩺",
                "title": "连接健康页",
                "text": "每个数据来源最近一次成功是什么时候、为什么没更新，一页看清，还能一键修复。",
                "go": ("health", "health_fix"),
            },
            {
                "icon": "📈",
                "title": "24 小时额度走势",
                "text": "Claude 额度页能看到 5 小时和本周额度这一天是怎么用掉的，虚线是重置的时刻。",
            },
            {
                "icon": "💰",
                "title": "价格表在线更新",
                "text": "出了新模型不用等桌宠发新版，在统计页的价格表里点「在线更新」就行，你手动改过的价格不会动。",
            },
            {
                "icon": "🔔",
                "title": "额度提醒跟着你的设置走",
                "text": "Claude 和 Codex 的低额度提醒现在也用设置里的百分比，还可以各自单独设。",
            },
        ),
    },
    {
        "version": "1.1.5",
        "items": (
            {
                "icon": "🖱",
                "title": "悬停按 Ctrl 临时穿透让开",
                "text": "鼠标停在桌宠身上按一下 Ctrl（macOS 为 ⌥），她会立刻半透明穿透；松开键也能正常点背后按钮，鼠标移开自动恢复。",
                "go": ("pet", "yield_ctrl"),
            },
            {
                "icon": "🌗",
                "title": "DeepSeek / 智谱 GLM 24h 峰谷时段条",
                "text": "按北京时间自动展示红（高峰）/ 绿（半价空闲）24 小时时间条与下次切换倒计时，一眼看清现在是不是半价时段。",
                "go": ("ai", "peak_hours_bar"),
            },
            {
                "icon": "🐧",
                "title": "Codex 优雅退出 & Windows WSL 自动兜底",
                "text": "查完 Codex 额度先关闭输入让其自行退出，避免偶发 git.exe 报错窗；本机没装 Codex 时若 WSL 正在运行会自动兜底查额度。",
                "go": ("ai", "codex_toggle"),
            },
            {
                "icon": "🩺",
                "title": "双端事件流水账 & 分类脱敏诊断",
                "text": "本地滚动记录最近 200 条 Hook 与桌宠处理状态（不含对话内容、路径或密钥），支持按「AI 没反应 / 额度不对 / 显示异常」精准复制排障报告。",
                "go": ("system", "copy_diag"),
            },
        ),
    },
    {
        "version": "1.1.0",
        "items": (
            {
                "icon": "🌿",
                "title": "纯桌宠 & 日常健康陪伴模式",
                "text": "不用 AI 也能直接用：一键关闭 AI 额度轮询，直达久坐站立倒计时、喝水打卡、20-20-20 护眼、今日待办与亲密度投喂。",
                "go": ("wellness", "ai_mode"),
            },
        ),
    },
    {
        "version": "0.9.9",
        "items": (
            {
                "icon": "🎨",
                "title": "皮肤缩略图一键换皮 & 休眠唤醒自动刷新",
                "text": "设置页支持可视化缩略图卡片直接切换内置或 .petpkg 皮肤；电脑休眠唤醒或 5h 额度重置到点后自动拉取最新额度。",
                "go": ("look", "skin_grid"),
            },
        ),
    },
    {
        "version": "0.9.7",
        "items": (
            {
                "icon": "🌸",
                "title": "自定义主题强调色 & 顶栏拖拽排序",
                "text": "内置 7 款预设色与自由取色器，实时同步全界面与勾选框；顶部额度条支持直接拖拽调整各 AI 平台顺序。",
                "go": ("strip", "strip_order"),
            },
        ),
    },
    {
        "version": "0.9.5",
        "items": (
            {
                "icon": "🔔",
                "title": "预算超支提醒、Webhook 推送与全局鼠标穿透",
                "text": "支持每月预算提醒、飞书/企微/钉钉/Discord/Slack 异步通知，以及快捷键一键切换全局鼠标穿透。",
                "go": ("alerts", "webhook"),
            },
        ),
    },
)


def normalize_version(text):
    """把 'v1.1.4-beta.2' 规范化为可比较的整数元组 (1, 1, 4)。无法解析返回 ()。"""
    s = str(text or "").strip()
    if not s:
        return ()
    if s[0] in ("v", "V"):
        s = s[1:]
    # 剥离 prerelease / build metadata（-beta.1 / +build）
    s = re.split(r"[-+]", s, maxsplit=1)[0].strip()
    if not s:
        return ()
    parts = []
    for seg in s.split("."):
        m = re.match(r"^(\d+)", seg.strip())
        if not m:
            return ()
        parts.append(int(m.group(1)))
    while len(parts) > 3 and parts[-1] == 0:
        parts.pop()
    return tuple(parts)


def _pad_ver(v_tuple):
    t = tuple(v_tuple)
    if not t:
        return ()
    return t + (0,) * max(0, 4 - len(t))


def version_gt(a, b):
    va, vb = _pad_ver(normalize_version(a)), _pad_ver(normalize_version(b))
    if not va or not vb:
        return False
    return va > vb


def version_le(a, b):
    va, vb = _pad_ver(normalize_version(a)), _pad_ver(normalize_version(b))
    if not va or not vb:
        return False
    return va <= vb


def releases_since(last_version, current_version, releases=RELEASES):
    """返回所有满足 last_version < rel.version <= current_version 的版本条目列表。

    - 全新安装（last_version 为空）返回 []，不弹窗打扰。
    - 同版本（含 prerelease 升正式版，如 1.1.4-beta.1 -> 1.1.4）返回 []。
    - 跨版本升级自动合并中间所有版本。
    """
    last_v = normalize_version(last_version)
    cur_v = normalize_version(current_version)
    if not last_v or not cur_v:
        return []
    if _pad_ver(cur_v) <= _pad_ver(last_v):
        return []
    out = []
    for rel in releases or ():
        rv = normalize_version(rel.get("version"))
        if not rv:
            continue
        if _pad_ver(last_v) < _pad_ver(rv) <= _pad_ver(cur_v):
            items = tuple(rel.get("items") or ())
            if items:
                out.append(rel)
    return out


def count_new_items(last_version, current_version, releases=RELEASES):
    return sum(len(r.get("items") or ()) for r in releases_since(last_version, current_version, releases))


def has_unseen(seen_version, current_version, releases=RELEASES):
    """设置页「新功能」是否应亮红点。"""
    return count_new_items(seen_version, current_version, releases) > 0


def recent_releases(limit=5, current_version=None, releases=RELEASES):
    """返回最近 limit 个（且不超过 current_version 的）版本条目。"""
    cur_v = normalize_version(current_version) if current_version else ()
    out = []
    for rel in releases or ():
        if cur_v:
            rv = normalize_version(rel.get("version"))
            if rv and _pad_ver(rv) > _pad_ver(cur_v):
                continue
        if rel.get("items"):
            out.append(rel)
        if len(out) >= max(1, int(limit or 5)):
            break
    return out
