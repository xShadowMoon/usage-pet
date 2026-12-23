# -*- coding: utf-8 -*-
"""只搬设置：把外观、提醒、平台这些选项存成一个 .json，拿到另一台电脑导入，两边就一样。

和整包备份（backup.py）不同：不带统计数据、皮肤文件、密钥，也不带只对这台电脑有意义的东西
（窗口位置、代理、端口、提示音文件路径、多设备同步）。只认下面列出的项，文件里别的一概不理。
"""

import json
import math
import time

from .common import ACCENT_DEFAULT, APP_VERSION, GLASS_OPACITY_DEFAULT, save_json
from .wellness import DEFAULT_PREFS

KIND = "usage-pet-settings"

_BOOL = ("on_top", "wander", "physics", "follow", "bubble", "walk_art", "ambient", "ai_mode_on", "sit_reminder", "hud",
         "quota_alerts", "pace_alerts", "fetch_quota", "cli_fallback", "approvals", "privacy", "sound", "task_alerts",
         "codex", "pixel_sharp", "theme_auto", "quiet_hours_on", "yield_ctrl_on", "peak_hours_bar_on", "toast_notify",
         "pet_hidden", "quota_refill_alerts", "service_status", "auto_price_update", "strip", "strip_countdown",
         "strip_auto_hide", "strip_show_today", "strip_show_sessions", "strip_show_names")
_INT = {"focus_minutes": (0, 600), "approval_wait": (0, 3600), "idle_cleanup": (0, 1440), "quiet_start_hour": (0, 23),
        "quiet_end_hour": (0, 23)}
_FLOAT = {"scale": (0.2, 3.0), "glass_opacity": (5.0, 95.0), "daily_budget_usd": (0.0, 1e9), "monthly_budget_usd": (0.0, 1e9),
          "deepseek_low": (0.0, 1e9), "usd_cny": (0.0, 1000.0), "sub_fee_usd": (0.0, 1e6),
          "quota_alert_low_pct": (0.0, 100.0), "quota_alert_low_pct_claude": (-1.0, 100.0),
          "quota_alert_low_pct_codex": (-1.0, 100.0)}
_TEXT = ("skin", "theme", "accent_color", "dialogue_pack", "hotkey_boss", "hotkey_dnd", "hotkey_pet_hide", "hotkey_theme",
         "hotkey_click_through", "strip_style", "strip_dock", "strip_size", "strip_layout", "providers", "antigravity_mode",
         "panel_mode")
KEYS = frozenset((*_BOOL, *_INT, *_FLOAT, *_TEXT))

# 没改过的设置不会写进系统，导出时按默认值补上，否则另一台改过的话就对不齐
DEFAULTS = {
    **dict.fromkeys(_BOOL, True),
    **dict.fromkeys(("follow", "privacy", "sound", "theme_auto", "quiet_hours_on", "toast_notify", "pet_hidden",
                     "auto_price_update", "strip_auto_hide", "strip_show_names"), False),
    "focus_minutes": 25, "approval_wait": 120, "idle_cleanup": 30, "quiet_start_hour": 23, "quiet_end_hour": 8,
    "scale": 0.7, "glass_opacity": GLASS_OPACITY_DEFAULT, "daily_budget_usd": 0.0, "monthly_budget_usd": 0.0,
    "deepseek_low": 10.0, "usd_cny": 0.0, "sub_fee_usd": 0.0, "quota_alert_low_pct": 20.0,
    "quota_alert_low_pct_claude": -1.0, "quota_alert_low_pct_codex": -1.0,
    "skin": "default", "theme": "light", "accent_color": ACCENT_DEFAULT, "dialogue_pack": "default",
    "hotkey_boss": "Alt+Shift+P", "hotkey_dnd": "Alt+Shift+D", "hotkey_pet_hide": "", "hotkey_theme": "",
    "hotkey_click_through": "Alt+Shift+X", "strip_style": "ring", "strip_dock": "top", "strip_size": "sm",
    "strip_layout": "{}", "providers": "[]", "antigravity_mode": "auto", "panel_mode": "compact",
}

# 特意不搬的：这台电脑自己的位置、网络、路径、身份，或者只是记录
LOCAL_KEYS = frozenset((
    "anchor", "port", "proxy_url", "strip_screen", "sound_done_path", "sound_waiting_path", "sync_hub", "webhook_url",
    "webhook_notify", "dnd", "stats_day", "pace_marks", "budget_alert_day", "budget_alert_month", "notified_update_tag",
    "last_auto_update_check", "last_run_version", "whats_new_seen_version", "onboarded_v1", "ui_simple_v1",
    "panel_provider"))


def _clean(key, val):
    """一个值收拾成能放心写进设置的样子；不像话就返回 None。"""
    if key in _BOOL:
        if isinstance(val, str):
            val = {"true": True, "1": True, "false": False, "0": False}.get(val.lower())
        return bool(val) if isinstance(val, (bool, int)) else None
    if key in _INT or key in _FLOAT:
        low, high = _INT.get(key) or _FLOAT[key]
        try:
            num = float(val)
        except (TypeError, ValueError):
            return None
        if not math.isfinite(num) or not low <= num <= high:
            return None
        return int(num) if key in _INT else num
    return val if isinstance(val, str) and len(val) <= 20000 else None


def _layout(text):
    try:
        raw = json.loads(text or "{}")
    except (TypeError, ValueError):
        raw = {}
    return raw if isinstance(raw, dict) else {}


def _providers(text):
    try:
        raw = json.loads(text or "[]")
    except (TypeError, ValueError):
        raw = []
    return [c for c in raw if isinstance(c, dict) and c.get("id") and c.get("kind")] if isinstance(raw, list) else []


def collect(settings_dict, wellness_prefs=None):
    """当前设置 -> 要存进文件的内容。"""
    out = {}
    for key in sorted(KEYS):
        val = _clean(key, (settings_dict or {}).get(key))
        out[key] = DEFAULTS[key] if val is None else val
    # 没单独改过时，它跟着额度提醒走
    if _clean("pace_alerts", (settings_dict or {}).get("pace_alerts")) is None:
        out["pace_alerts"] = out["quota_alerts"]
    layout = _layout(out["strip_layout"])
    layout.pop("offset", None)              # 摆在哪儿跟屏幕大小有关，不搬
    out["strip_layout"] = json.dumps(layout, ensure_ascii=False)
    return {"kind": KIND, "version": APP_VERSION, "saved_at": int(time.time()), "settings": out,
            "wellness": dict(wellness_prefs or {})}


def export(path, settings_dict, wellness_prefs=None):
    data = collect(settings_dict, wellness_prefs)
    if not save_json(path, data):
        raise OSError("写不进这个位置，换个文件夹试试")
    return len(data["settings"])


def plan(path, current, skins=(), has_secret=None, has_custom_pack=True):
    """读设置文件，算出要写哪些值。返回 (设置, 健康提醒设置, 要告诉用户的话)；文件不对抛 ValueError。"""
    try:
        with open(path, "r", encoding="utf-8-sig") as fh:
            data = json.load(fh)
    except ValueError:
        data = None
    if not isinstance(data, dict) or data.get("kind") != KIND or not isinstance(data.get("settings"), dict):
        raise ValueError("这不是 Usage Pet 导出的设置文件")
    values, notes = {}, []
    for key, val in data["settings"].items():
        val = _clean(key, val) if key in KEYS else None
        if val is not None:
            values[key] = val
    if skins and values.get("skin") and values["skin"] not in skins:
        notes.append(f"皮肤「{values.pop('skin')}」这台电脑上没有，保留现在的")
    if values.get("dialogue_pack") == "custom" and not has_custom_pack:
        values.pop("dialogue_pack")
        notes.append("自定义台词包这台电脑上没有，保留现在的")
    if "strip_layout" in values:
        layout = _layout(values["strip_layout"])
        layout["offset"] = _layout((current or {}).get("strip_layout")).get("offset") or [0, 0]
        values["strip_layout"] = json.dumps(layout, ensure_ascii=False)
    if "providers" in values:
        incoming = _providers(values["providers"])
        known = {c["id"] for c in incoming}
        kept = [c for c in _providers((current or {}).get("providers")) if c["id"] not in known]
        values["providers"] = json.dumps(incoming + kept, ensure_ascii=False)      # 这台自己加的平台不删
        if has_secret is not None:
            need = [str(c.get("name") or c["id"]) for c in incoming
                    if c["kind"] in ("deepseek", "custom") and not has_secret(c)]
            if need:
                notes.append("密钥不会跟着搬，这些要在这台电脑上重新填：" + "、".join(need))
    wellness = data.get("wellness")
    wellness = {k: v for k, v in wellness.items() if k in DEFAULT_PREFS} if isinstance(wellness, dict) else {}
    return values, wellness, notes
