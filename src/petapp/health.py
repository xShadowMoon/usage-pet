# -*- coding: utf-8 -*-
"""连接健康：每个数据来源最近一次成功是什么时候、为什么不行、能不能一键修好。纯逻辑，不碰界面。

每一行是 {"id", "name", "level", "text", "at", "fix"}：
level 是 good（正常）/ warn（要留意）/ bad（不通）/ off（没开，不算问题）；
at 是最近一次成功的 Unix 秒，没有就是 None；fix 是按钮上的字，空的就是桌宠自己修不了。
"""

import os

from . import agent_stats, common, install_hooks, ledger, presence, service_status

API_LATE_S = 45 * 60        # 接口平时 5 到 15 分钟问一次，超过这么久没成功就提醒
CODEX_LATE_S = 15 * 60

_EVENTS_CACHE = {"key": None, "seen": {}}


def last_events():
    """本机端口最近收到的各类事件的时间，从事件流水账里读，重启后也还在。"""
    path = ledger.ledger_path("hook")
    try:
        st = os.stat(path)
    except OSError:
        return {}
    key = (path, st.st_mtime_ns, st.st_size)
    if _EVENTS_CACHE["key"] != key:
        seen = {}
        for row in ledger.read_recent("hook", ledger.LEDGER_MAX):
            if row.get("result") != "received":
                continue
            src = row.get("src")
            seen[row.get("tool") if src == "agent" else "claude" if src == "permission" else src] = row.get("t")
        _EVENTS_CACHE.update(key=key, seen=seen)
    return _EVENTS_CACHE["seen"]


def _row(rid, name, level, text, at=None, fix=""):
    return {"id": rid, "name": name, "level": level, "text": text, "at": at, "fix": fix}


def _hook_row(port, at):
    name = "Claude Code 事件"
    st = install_hooks.hooks_status(port=port)
    if st.get("error"):
        return _row("claude_hook", name, "bad", st["error"], at)
    if not st.get("installed"):
        return _row("claude_hook", name, "off", "没连接，看不到 Claude Code 在干什么", at, "连接")
    if not st.get("path_matches"):
        return _row("claude_hook", name, "warn", "桌宠换过位置，接入脚本还指向旧的地方", at, "修复")
    if not st.get("port_matches"):
        return _row("claude_hook", name, "warn", f"事件还在发往旧端口，桌宠现在用的是 {port}", at, "修复")
    return _row("claude_hook", name, "good", "已连接" if at else "已连接，还没收到过事件", at)


def _agent_row(aid, name, status, port, at):
    st = status(port=port)
    if not st.get("installed"):
        return None
    if not st.get("port_matches"):
        return _row(aid, name, "warn", f"事件还在发往旧端口，桌宠现在用的是 {port}", at, "修复")
    return _row(aid, name, "good", "已连接" if at else "已连接，还没收到过事件", at)


def _api_row(hub, now):
    name = "Claude 额度接口"
    at = hub.api_ok_at or None
    if not hub.fetch_enabled:
        return _row("claude_api", name, "off", "官方额度抓取已关闭", at)
    if hub.api_error:
        return _row("claude_api", name, "bad" if not at or now - at > API_LATE_S else "warn", hub.api_error, at, "重试")
    if not at:
        return _row("claude_api", name, "warn", "还没问到过", None, "重试")
    late = now - at > API_LATE_S
    return _row("claude_api", name, "warn" if late else "good", "好一会儿没更新了" if late else "正常", at,
                "重试" if late else "")


def _codex_row(codex, now):
    at = (codex.quota or {}).get("fetched_at")
    if codex.quota_error:
        return _row("codex", "Codex 额度", "warn" if at and now - at < CODEX_LATE_S else "bad", codex.quota_error, at, "重试")
    if not at:
        return _row("codex", "Codex 额度", "warn", "还没问到过", None, "重试")
    late = now - at > CODEX_LATE_S and not presence.settling(now)
    return _row("codex", "Codex 额度", "warn" if late else "good", "好一会儿没更新了" if late else "正常", at,
                "重试" if late else "")


def _provider_row(pid, p, now):
    st = p.state(now)
    at = st.get("fetched_at")
    kind = getattr(p, "error_kind", "") or st.get("error_kind") or ""
    text = getattr(p, "error_text", "") or st.get("error_text") or st.get("error") or ""
    rid = "provider:" + pid
    if not kind:
        return _row(rid, st["name"], "good", "正常", at)
    if kind == "wait":
        return _row(rid, st["name"], "warn", text or "等第一次数据", at, "重试")
    if kind in ("key", "nokey", "login", "expired", "verify", "off"):
        return _row(rid, st["name"], "off" if kind == "off" else "bad", text or "需要重新配置", at, "去配置")
    return _row(rid, st["name"], "warn" if st.get("ok") else "bad", text or "接口出错", at, "重试")


def _status_rows(status, now):
    """各家官方状态页：平台自己出故障时，桌宠修不了，只能等。"""
    rows = []
    for kind, r in status.results.items():
        name = service_status.SERVICES[kind][0] + " 官方状态"
        level = status.level(kind, now)
        if level is None:
            rows.append(_row("status:" + kind, name, "off", r.get("error") or "还没问到过", r.get("at")))
        elif level:
            rows.append(_row("status:" + kind, name, "warn" if level < 4 else "bad", status.text(kind, now), None, "看状态页"))
        else:
            rows.append(_row("status:" + kind, name, "good", "平台正常", r.get("at")))
    return rows


def collect(pet, now):
    """所有来源现在的状况。"""
    seen = last_events()
    port = pet.port
    rows = [_row("port", "本机端口", "good", f"127.0.0.1:{port}") if port else
            _row("port", "本机端口", "bad", "没有启动，收不到任何事件", None, "重启桌宠")]
    if port:
        rows.append(_hook_row(port, seen.get("claude")))
    rows.append(_api_row(pet.usage, now))
    bar = seen.get("statusline")
    rows.append(_row("statusline", "Claude 命令行状态栏", "good" if bar else "off",
                     "正常" if bar else "用命令行版 Claude Code 时才会有数据", bar))
    if pet.codex_on:
        rows.append(_codex_row(pet.codex, now))
    if port:
        rows += [r for r in (
            _agent_row("gemini_cli", "Gemini CLI 事件", agent_stats.gemini_hooks_status, port, seen.get("gemini_cli")),
            _agent_row("cursor", "Cursor 事件", agent_stats.cursor_hooks_status, port, seen.get("cursor"))) if r]
    rows += [_provider_row(pid, p, now) for pid, p in pet.providers.items() if p.kind not in ("claude", "codex")]
    if getattr(pet, "service_status", None) is not None:
        rows += _status_rows(pet.service_status, now)
    for name, (at, why) in sorted(common.SAVE_ERRORS.items()):
        rows.append(_row("save:" + name, f"保存 {name}", "bad", f"没存上：{why}"))
    return rows


def fix(pet, rid):
    """修一行。返回 (有没有动手, 说明)；"去配置""看状态页"这类要人来做的由界面打开对应页面。"""
    if rid == "claude_hook":
        return pet.connect_claude_hooks(quiet=True)
    if rid == "claude_api":
        pet.usage.refresh_quota(force=True)
        return True, "正在重新查询 Claude 额度"
    if rid == "codex":
        pet.codex.refresh_quota(force=True)
        return True, "正在重新查询 Codex 额度"
    if rid in ("gemini_cli", "cursor"):
        install = agent_stats.install_gemini_hooks if rid == "gemini_cli" else agent_stats.install_cursor_hooks
        ok, msg = install(port=pet.port)
        return ok, "接入已指向新端口" if ok else msg
    if rid.startswith("provider:") and rid[9:] in pet.providers:
        pet.providers[rid[9:]].refresh(force=True)
        return True, "正在重新查询"
    return False, ""


AUTO_FIXES = ("修复", "重试")      # "连接"要改用户的设置、"去配置"要填密钥、"重启"会打断人，都得单独点


def fix_all(pet, rows):
    """把能自动修的都修一遍，返回一句总结。"""
    todo = [r for r in rows if r["fix"] in AUTO_FIXES]
    failed = []
    for r in todo:
        ok, msg = fix(pet, r["id"])
        if not ok:
            failed.append(f"{r['name']}：{msg}")
    if failed:
        return "没修好：" + "；".join(failed)
    if todo:
        return f"处理了 {len(todo)} 项，稍等几秒看结果"
    left = [r["name"] for r in rows if r["fix"] and r["level"] in ("warn", "bad") and r["fix"] != "看状态页"]
    return "要你来处理：" + "、".join(left) if left else "都正常，没有要修的"
