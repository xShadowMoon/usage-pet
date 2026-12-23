# -*- coding: utf-8 -*-
"""屏幕顶部 / 边缘的额度条与液态玻璃浮层（参考 Token Monitor）。

支持两种外观与三种停靠位置：
- 简洁（默认）：每家一个图标加一个数字，快用完时才变色并显示倒计时；悬停出文字说明，点一下打开面板清单；
- 灵动圆环：
  - 顶部居中胶囊 / 左右屏幕边缘竖条（Edge Dock），展示今日用量、各平台圆环进度、活跃会话与实时 tok/s；
  - 鼠标悬停或点击展开磨砂玻璃浮层：各平台双列额度条、重置倒计时、耗尽预测、运行中会话、今日/本月汇总卡。
- 经典细条：
  - 保留原有紧凑单行细条样式。

行为：
- 展开时点任意平台打开对应详情页，点底部今日/本月汇总打开统一统计看板；
- 可拖动并记住位置，右键切换样式、停靠位置、显示项、排序、倒计时、自动收起与显示器；
- 前台全屏程序（游戏、全屏视频）自动隐藏；
- 无数据的平台显灰并标短原因，不用旧数字冒充。
"""

import datetime
import json
import time

from PySide6.QtCore import QPoint, QPointF, QRect, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import (QAction, QColor, QFont, QFontMetrics, QLinearGradient,
                           QPainter, QPainterPath, QPen)
from PySide6.QtWidgets import QApplication, QMenu, QWidget

from . import brand_icons, pace, winutil
from .common import (BAD, GOOD, WARN, WEEK, WEEKDAYS, fmt_clock, fmt_hm, fmt_money, fmt_span, fmt_tokens,
                     get_accent_color, get_theme, is_dark_theme, is_glass_theme, palette, provider_rgb)
from .providers import win_value_text

LEVEL_RGB = {"good": GOOD, "warn": WARN, "bad": BAD, "none": (168, 174, 190)}
SIZE_PRESETS = {
    "sm": {
        "label": "小（扁平 26px）",
        "h": 26,
        "classic_h": 22,
        "ring": 20.0,
        "stroke": 2.1,
        "val_px": 11,
        "sub_px": 9,
        "pad": 9,
        "cell_gap": 10,
        "stacked": False,
    },
    "md": {
        "label": "中（标准 34px）",
        "h": 34,
        "classic_h": 26,
        "ring": 26.0,
        "stroke": 2.4,
        "val_px": 11,
        "sub_px": 9,
        "pad": 11,
        "cell_gap": 12,
        "stacked": True,
    },
    "lg": {
        "label": "大（醒目 42px）",
        "h": 42,
        "classic_h": 30,
        "ring": 32.0,
        "stroke": 2.8,
        "val_px": 13,
        "sub_px": 10,
        "pad": 13,
        "cell_gap": 14,
        "stacked": True,
    },
}
COLLAPSED_H = SIZE_PRESETS["sm"]["h"]
CLASSIC_H = SIZE_PRESETS["sm"]["classic_h"]
AUTO_HIDE_H = 5
AUTO_HIDE_W = 132
EDGE_DOCK_W = 76
STRIP_STYLES = ("simple", "ring", "classic")
SIMPLE_SIZES = {            # 简洁样式：图标边长、数字字号、低额倒计时字号
    "sm": (15, 12, 10),
    "md": (18, 13, 11),
    "lg": (22, 15, 12),
}
SIMPLE_DOCK_W = 54
LOW_FRAC = 0.2              # 剩这么多以下，数字才变色
OUT_FRAC = 0.05
POPOVER_W = 360
POPOVER_GAP = 8
PAD = 9
GAP = 12
ROW_H = 42


def age_text(age):
    if age is None:
        return ""
    if age < 90:
        return "刚刚更新"
    if age < 3600:
        return f"{int(age // 60)} 分钟前"
    if age < 86400:
        return f"{int(age // 3600)} 小时前"
    return f"{int(age // 86400)} 天前"


def short_age(age):
    if age is None:
        return ""
    if age < 90:
        return "刚刚"
    if age < 3600:
        return f"{int(age // 60)}m前"
    if age < 86400:
        return f"{int(age // 3600)}h前"
    return f"{int(age // 86400)}d前"


def short_win_value(win):
    """圆环下/旁用的超短主值：88% 或 ¥110 / $12。"""
    if win.get("balance") is not None:
        val = float(win["balance"])
        unit = (win.get("unit") or "").upper()
        if unit == "CNY":
            return f"¥{val:.0f}" if abs(val) >= 100 else f"¥{val:.1f}"
        if unit == "USD":
            return f"${val:.0f}" if abs(val) >= 100 else f"${val:.1f}"
        return win_value_text(win)
    if win.get("used") is not None:
        return f"{max(0.0, 100.0 - float(win['used'])):.0f}%"
    return "…" if win.get("pending") else "?"


def _pick_secondary_window(wins):
    """挑出第二窗口（优先周额度 / 7d，供下半圆弧与紧凑周余量展示）。"""
    if not wins or len(wins) < 2:
        return None
    for w in wins[1:]:
        k = str(w.get("key") or "").lower()
        lb = str(w.get("label") or "").lower()
        if any(tok in k or tok in lb for tok in ("seven", "week", "7d", "周")):
            return w
    return wins[1]


def short_reset_clock(ts, now=None):
    """圆环旁紧凑重置时刻：今天 15:30 / 明天 明08:00 / 本周内 周四15:00 / 更远 12/14。"""
    if not ts:
        return ""
    try:
        now_ts = time.time() if now is None else float(now)
        lt = time.localtime(float(ts))
        today = datetime.date.fromtimestamp(now_ts)
        target = datetime.date(lt.tm_year, lt.tm_mon, lt.tm_mday)
    except (TypeError, ValueError, OSError, OverflowError):
        return ""
    days = (target - today).days
    hm = f"{lt.tm_hour}:{lt.tm_min:02d}"
    if days == 0:
        return hm
    if days == 1:
        return f"明{hm}"
    if 2 <= days <= 6:
        return f"周{WEEKDAYS[lt.tm_wday]}{lt.tm_hour:02d}:{lt.tm_min:02d}"
    return f"{lt.tm_mon}/{lt.tm_mday}"


def low_state(frac, level):
    """额度算不算紧张："low" 快用完 / "out" 基本没了 / "" 正常。余额没有比例，看提供方给的档位。"""
    if frac is not None:
        if frac <= OUT_FRAC:
            return "out"
        return "low" if frac <= LOW_FRAC else ""
    return "low" if level == "bad" else ""


def low_rgb(state, dark=None):
    """紧张时的文字颜色；浅色底上用深一档的，保证小字看得清。"""
    if dark is None:
        dark = is_dark_theme()
    if state == "out":
        return (240, 110, 112) if dark else (200, 52, 58)
    return (240, 176, 72) if dark else (168, 98, 0)


def simple_cell(cell, show_countdown=True):
    """简洁样式的一格：一个数字；只有快用完时才带颜色和倒计时。周额度更紧时改显示周额度。"""
    if cell["grey"]:
        return {"text": "…" if cell["reason"] == "等数据" else "–", "note": "", "short_note": "", "low": ""}
    text = cell["short_value"] or cell["value"]
    low = low_state(cell["frac"], cell["level"])
    left, short_left = cell.get("reset_span") or "", cell.get("countdown") or ""
    week = cell.get("week_frac")
    if week is not None and cell["frac"] is not None and week < cell["frac"] and low_state(week, ""):
        text = f"周 {cell['week_short_value']}"
        low = low_state(week, "")
        left, short_left = cell.get("week_reset_span") or "", cell.get("week_countdown") or ""
    show = bool(low and left and show_countdown)
    return {"text": text, "low": low, "note": f"{left}后重置" if show else "",
            "short_note": short_left if show else ""}


def cell_model(state, now=None, countdown=True):
    """一个提供方的状态 -> 格子里要画的东西。纯函数，方便测。"""
    now = time.time() if now is None else now
    wins = state.get("windows") or []
    main = wins[0] if wins else None
    sec = _pick_secondary_window(wins)
    raw_name = (state.get("name") or state["id"]).replace(" (AG)", "").strip()
    cell = {
        "id": state["id"],
        "kind": state.get("kind") or state["id"],
        "name": state.get("name") or state["id"],
        "short_name": raw_name,
        "icon": state.get("icon") or "•",
        "panel": state.get("panel") or "providers",
        "grey": main is None,
        "reason": state.get("error") or "等数据",
        "value": "",
        "short_value": "",
        "frac": None,
        "level": "none",
        "countdown": "",
        "reset_clock": "",
        "week_frac": None,
        "week_short_value": "",
        "week_level": "none",
        "week_label": "",
        "week_countdown": "",
        "week_reset_clock": "",
        "reset_span": "",
        "week_reset_span": "",
        "rows": [],
        "age": age_text(state.get("age")),
        "short_age": short_age(state.get("age")),
    }
    if main is not None:
        cell["value"] = win_value_text(main)
        cell["short_value"] = short_win_value(main)
        cell["frac"] = main.get("frac")
        cell["level"] = main.get("level") or "none"
        reset = main.get("resets_at")
        if countdown and reset and reset > now:
            cell["countdown"] = fmt_hm(reset - now)
            cell["reset_clock"] = short_reset_clock(reset, now)
            cell["reset_span"] = fmt_span(reset - now)
    if sec is not None and sec.get("frac") is not None:
        cell["week_frac"] = sec.get("frac")
        cell["week_short_value"] = short_win_value(sec)
        cell["week_level"] = sec.get("level") or "none"
        cell["week_label"] = str(sec.get("label") or "周")
        wreset = sec.get("resets_at")
        if countdown and wreset and wreset > now:
            cell["week_countdown"] = fmt_hm(wreset - now)
            cell["week_reset_clock"] = short_reset_clock(wreset, now)
            cell["week_reset_span"] = fmt_span(wreset - now)
    for w in wins:
        line = {
            "key": w.get("key") or "",
            "label": w.get("label") or "",
            "value": win_value_text(w),
            "short_value": short_win_value(w),
            "frac": w.get("frac"),
            "level": w.get("level") or "none",
            "reset": "",
            "reset_short": "",
            "reset_clock": "",
            "detail": w.get("detail") or "",
            "mark": pace.mark(w, now),
        }
        if w.get("resets_at") and w["resets_at"] > now:
            hm = fmt_hm(w["resets_at"] - now)
            sclk = short_reset_clock(w["resets_at"], now)
            line["reset_clock"] = sclk
            line["reset"] = f"{hm} 后重置（{fmt_clock(w['resets_at'])}）"
            line["reset_short"] = f"{hm}后 · {sclk}重置" if sclk else ("重置 " + hm)
        cell["rows"].append(line)
    return cell


class StripPrefs:
    """顶部/边缘额度条设置：开关、样式、尺寸、停靠位置、显示项、顺序、倒计时、自动收起、显示器、位置。"""

    def __init__(self, settings):
        self.s = settings
        self.enabled = _bool(settings.value("strip", True))
        self.countdown = _bool(settings.value("strip_countdown", True))
        self.auto_hide = _bool(settings.value("strip_auto_hide", False))
        self.screen = str(settings.value("strip_screen", "") or "")
        style = str(settings.value("strip_style", "ring") or "ring").lower()
        self.style = style if style in STRIP_STYLES else "ring"
        dock = str(settings.value("strip_dock", "top") or "top").lower()
        self.dock = dock if dock in ("top", "right", "left") else "top"
        sz = str(settings.value("strip_size", "sm") or "sm").lower()
        self.size = sz if sz in SIZE_PRESETS else "sm"
        self.show_today = _bool(settings.value("strip_show_today", True))
        self.show_sessions = _bool(settings.value("strip_show_sessions", True))
        self.show_names = _bool(settings.value("strip_show_names", False))
        try:
            raw = json.loads(settings.value("strip_layout", "") or "{}")
        except (TypeError, ValueError):
            raw = {}
        self.order = [str(x) for x in raw.get("order") or []]
        self.hidden = set(str(x) for x in raw.get("hidden") or [])
        try:
            self.offset = [int(v) for v in (raw.get("offset") or [0, 0])][:2]
        except (TypeError, ValueError):
            self.offset = [0, 0]

    def arrange(self, ids):
        """按记住的顺序排，新出现的接在后面；自动去重保证与去重后的 ids 一一对应。"""
        id_set = set(ids)
        out = []
        seen = set()
        for i in self.order:
            if i in id_set and i not in seen:
                seen.add(i)
                out.append(i)
        for i in ids:
            if i not in seen:
                seen.add(i)
                out.append(i)
        return out

    def visible(self, ids):
        return [i for i in self.arrange(ids) if i not in self.hidden]

    def move(self, ids, pid, step):
        order = self.arrange(ids)
        if pid not in order:
            return
        i = order.index(pid)
        j = max(0, min(len(order) - 1, i + step))
        order[i], order[j] = order[j], order[i]
        self.order = order
        self.save()

    def save(self):
        self.s.setValue("strip", self.enabled)
        self.s.setValue("strip_countdown", self.countdown)
        self.s.setValue("strip_auto_hide", self.auto_hide)
        self.s.setValue("strip_screen", self.screen)
        self.s.setValue("strip_style", self.style)
        self.s.setValue("strip_dock", self.dock)
        self.s.setValue("strip_size", self.size)
        self.s.setValue("strip_show_today", self.show_today)
        self.s.setValue("strip_show_sessions", self.show_sessions)
        self.s.setValue("strip_show_names", self.show_names)
        self.s.setValue("strip_layout", json.dumps({"order": self.order, "hidden": sorted(self.hidden),
                                                    "offset": self.offset}))


def _bool(v):
    if isinstance(v, str):
        return v.lower() in ("1", "true", "yes")
    return bool(v)


def _accent_for_cell(cell):
    if cell["grey"]:
        return palette()["grey"]
    lv = cell.get("level") or "none"
    if lv == "bad":
        return BAD
    if lv == "warn":
        return WARN
    return provider_rgb(cell.get("kind"))


class QuotaStrip(QWidget):
    open_page = Signal(str, str)        # (面板页 claude / codex / providers, 提供方 id)
    open_dashboard = Signal()           # 点击底部今日/本月汇总 -> 打开统一统计页
    closed = Signal()                   # 右键"关掉顶部额度条"
    order_changed = Signal()            # 排序或显示项变化时通知设置页/总览同步

    def __init__(self, providers, settings, fullscreen_check=None, stats_fn=None, suppressed_fn=None):
        super().__init__(None)
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool
                            | Qt.WindowDoesNotAcceptFocus | Qt.NoDropShadowWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        self.setAttribute(Qt.WA_AlwaysShowToolTips, True)
        self.setMouseTracking(True)
        self.providers = providers          # 可调用：返回 {id: Provider}
        self.stats_fn = stats_fn            # 可选：返回今日/本月/会话/速率/预测快照
        self._suppressed_fn = suppressed_fn # 可选：返回 True 时强制抑制显示（纯桌宠模式 / 老板键）
        self._suppressed = False
        self.prefs = StripPrefs(settings)
        self.fullscreen_check = fullscreen_check or winutil.foreground_fullscreen
        self.expanded = False
        self.cells = []
        self._meta = {}                     # stats_fn 快照
        self._rects = []                    # [(QRectF, cell)]
        self._link_rects = []               # [(QRectF, url)] 浮层右上角官网账单直达按钮
        self._summary_rect = None           # 点击底部汇总卡区域
        self._dock_rect = None              # 竖向边缘栏自身区域
        self._pop_rect = None               # 浮层卡片区域
        self._hover_id = None
        self._press = None
        self._press_pos = None
        self._dragged = False
        self._fs_hidden = False
        self._bound = []
        self._render_sig = None

        self._font = QFont()
        self._font.setFamilies(["Microsoft YaHei UI", "Microsoft YaHei", "PingFang SC", "Segoe UI"])
        self._font.setPixelSize(12)
        self._bold = QFont(self._font)
        self._bold.setBold(True)
        self._small = QFont(self._font)
        self._small.setPixelSize(10)
        self._tiny = QFont(self._font)
        self._tiny.setPixelSize(9)
        self._big = QFont(self._font)
        self._big.setPixelSize(15)
        self._big.setBold(True)
        self._icon_font = QFont(self._font)
        self._icon_font.setPixelSize(14)
        self._icon_font.setBold(True)

        self._menu_open = False
        self._collapse_timer = QTimer(self)
        self._collapse_timer.setSingleShot(True)
        self._collapse_timer.timeout.connect(self._on_collapse_timeout)
        self._tick = QTimer(self)
        self._tick.timeout.connect(self._on_tick)
        self._fs_timer = QTimer(self)
        self._fs_timer.timeout.connect(self._check_fullscreen)
        self._sync_timers()
        self.bind_providers()
        self.refresh(force=True)

    def _is_suppressed(self):
        """纯桌宠模式、老板键隐藏或外部抑制时，顶部额度条绝不弹出。"""
        if getattr(self, "_suppressed", False):
            return True
        if callable(getattr(self, "_suppressed_fn", None)):
            try:
                if self._suppressed_fn():
                    return True
            except Exception:
                pass
        try:
            if not _bool(self.prefs.s.value("ai_mode_on", True)):
                return True
        except Exception:
            pass
        return False

    def set_suppressed(self, suppressed):
        self._suppressed = bool(suppressed)
        self._sync_timers()
        self.apply_visibility()

    def _sync_timers(self):
        if self.prefs.enabled and not self._is_suppressed():
            if not self._tick.isActive():
                self._tick.start(10000)             # 10 秒核一次倒计时与用量摘要
            if not self._fs_timer.isActive():
                self._fs_timer.start(2000)          # 2 秒检查一次全屏占用
        else:
            self._tick.stop()
            self._fs_timer.stop()

    # ---------------- 数据 ----------------

    def bind_providers(self):
        """监听提供方的 changed 信号，数据变了立刻刷新，不靠每秒盲刷。"""
        for p in self._bound:
            try:
                p.changed.disconnect(self._on_provider_changed)
            except (RuntimeError, TypeError):
                pass
        self._bound = []
        for p in self.providers().values():
            try:
                p.changed.connect(self._on_provider_changed)
                self._bound.append(p)
            except Exception:
                pass

    def _on_provider_changed(self):
        if self.prefs.enabled:
            self.refresh()

    def _on_tick(self):
        if self.isVisible():
            self.refresh()

    def provider_ids(self):
        return list(self.providers().keys())

    def _fetch_meta(self):
        if not callable(self.stats_fn):
            return {}
        try:
            data = self.stats_fn()
            return data if isinstance(data, dict) else {}
        except Exception:
            return {}

    @staticmethod
    def _cell_sig(cell):
        return (
            cell["id"], cell["name"], cell["icon"], cell["grey"], cell["reason"],
            cell["value"], round(cell["frac"], 3) if cell["frac"] is not None else None,
            cell["level"], cell["countdown"], cell["reset_clock"],
            cell.get("week_countdown", ""), cell.get("week_reset_clock", ""), cell["age"],
            tuple((r["label"], r["value"], r["level"], r["reset"], r["detail"]) for r in cell["rows"]),
        )

    def _active_providers(self, now=None):
        now = time.time() if now is None else now
        provs = self.providers()
        active = {}
        for pid, p in provs.items():
            st = p.state(now)
            if st.get("error_kind") == "off":
                continue
            active[pid] = (p, st)
        return active

    def refresh(self, force=False):
        now = time.time()
        active = self._active_providers(now)
        cells = [cell_model(active[i][1], now, self.prefs.countdown)
                 for i in self.prefs.visible(list(active)) if i in active]
        meta = self._fetch_meta()
        meta_sig = (
            int(meta.get("today_tokens") or 0),
            round(float(meta.get("today_cost") or 0.0), 2),
            int(meta.get("month_tokens") or 0),
            round(float(meta.get("month_cost") or 0.0), 2),
            int(meta.get("running_count") or 0),
            int(round(float(meta.get("tok_s") or 0.0))),
            len(meta.get("sessions") or []),
            tuple(sorted((meta.get("plans") or {}).items())),
            tuple(sorted((meta.get("forecasts") or {}).items())),
        )
        sig = (
            self.expanded, self.prefs.style, self.prefs.dock, self.prefs.size, self.prefs.auto_hide,
            self.prefs.countdown, self.prefs.show_today, self.prefs.show_sessions,
            self.prefs.show_names, get_theme(), get_accent_color(),
            tuple(self._cell_sig(c) for c in cells), meta_sig,
        )
        had_cells = bool(self.cells)
        self.cells = cells
        self._meta = meta
        if not force and sig == self._render_sig:
            return
        self._render_sig = sig
        self._relayout()
        self.update()
        if had_cells != bool(cells):
            self.apply_visibility()

    def apply_visibility(self):
        """开着、未处于纯桌宠/老板键抑制、没被全屏挡、有格子可画，才显示。"""
        want = self.prefs.enabled and not self._is_suppressed() and not self._fs_hidden and bool(self.cells)
        if want and not self.isVisible():
            self.refresh()
            self.show()
            self.raise_()
        elif not want and self.isVisible():
            self.hide()

    def set_enabled(self, on):
        self.prefs.enabled = bool(on)
        self.prefs.save()
        self._sync_timers()
        self.refresh(force=True)
        self.apply_visibility()

    def set_style(self, style):
        target = style if style in STRIP_STYLES else "ring"
        if target != self.prefs.style:
            self.prefs.style = target
            self.prefs.save()
            self.refresh(force=True)
            self.order_changed.emit()

    def set_dock(self, dock):
        target = dock if dock in ("top", "right", "left") else "top"
        if target != self.prefs.dock:
            self.prefs.dock = target
            self.prefs.offset = [0, 0]
            self.prefs.save()
            self.refresh(force=True)
            self.order_changed.emit()

    def set_size(self, size):
        target = str(size or "sm").lower()
        if target not in SIZE_PRESETS:
            target = "sm"
        if target != self.prefs.size:
            self.prefs.size = target
            self.prefs.save()
            self.refresh(force=True)
            self.order_changed.emit()

    def _size_cfg(self):
        return SIZE_PRESETS.get(self.prefs.size, SIZE_PRESETS["sm"])

    def _size_fonts(self):
        cfg = self._size_cfg()
        f_val = QFont(self._bold)
        f_val.setPixelSize(cfg["val_px"])
        f_sub = QFont(self._small)
        f_sub.setPixelSize(cfg["sub_px"])
        return f_val, f_sub

    # ---------------- 尺寸和位置 ----------------

    def _is_edge_dock(self):
        return self.prefs.style in ("ring", "simple") and self.prefs.dock in ("right", "left")

    def _pop_open(self):
        """悬停详情浮层是否开着。简洁样式没有浮层，详情都在面板里。"""
        return self.expanded and self.prefs.style != "simple"

    def _is_slim_hidden(self):
        return self.prefs.auto_hide and not self.expanded

    def _has_today_chip(self):
        if not self.prefs.show_today:
            return False
        return bool((self._meta.get("today_tokens") or 0) > 0 or (self._meta.get("today_cost") or 0) > 0)

    def _has_session_chip(self):
        if not self.prefs.show_sessions:
            return False
        return bool((self._meta.get("running_count") or 0) > 0 or (self._meta.get("tok_s") or 0) > 0)

    def _classic_cell_width(self, cell):
        fm, fb, fs = QFontMetrics(self._font), QFontMetrics(self._bold), QFontMetrics(self._small)
        if not self.expanded:
            w = fb.horizontalAdvance(f"{cell['icon']} {cell['name']}") + 6
            if cell["grey"]:
                return w + fm.horizontalAdvance(cell["reason"])
            w += fm.horizontalAdvance(cell["value"]) + 6 + 34
            if cell["countdown"]:
                w += 6 + fs.horizontalAdvance(cell["countdown"])
            return w
        w = fb.horizontalAdvance(f"{cell['icon']} {cell['name']}")
        for r in cell["rows"]:
            w = max(w, fm.horizontalAdvance(f"{r['label']}  {r['value']}") + 8,
                    fs.horizontalAdvance(r["reset"] + ("  " + r["detail"] if r["detail"] else "")))
        w = max(w, fs.horizontalAdvance(cell["age"] or cell["reason"]), fm.horizontalAdvance(cell["reason"]))
        return min(260, w + 4)

    def _ring_reset_text(self, cell, stacked=False, large=False):
        """灵动圆环旁显示的重置时间文案（遵循「重置倒计时」开关）。"""
        if cell.get("grey") or not self.prefs.countdown:
            return ""
        cd = cell.get("countdown") or cell.get("week_countdown") or ""
        clk = cell.get("reset_clock") or cell.get("week_reset_clock") or ""
        if not cd and not clk:
            return ""
        if large:
            if cd and clk:
                return f"↻ {cd} · {clk}重置"
            return f"↻ {clk}重置" if clk else f"↻ {cd}后重置"
        if stacked:
            if cd and clk:
                return f"↻ {cd} · {clk}"
            return f"↻ {clk}" if clk else f"↻ {cd}"
        # 扁平小尺寸单行：短时刻同时展示倒计时与具体几点（如 ↻2:10·15:30），跨多天时直接显示具体时刻（如 ↻周四15:00）
        if cd and clk and len(clk) <= 6:
            return f"↻{cd}·{clk}"
        return f"↻{clk}" if clk else f"↻{cd}"

    def _edge_reset_text(self, cell):
        """左右边缘竖条下方的紧凑重置时刻（如 ↻2:10·15:30 或 ↻周四15:00）。"""
        if cell.get("grey") or not self.prefs.countdown:
            return ""
        cd = cell.get("countdown") or cell.get("week_countdown") or ""
        clk = cell.get("reset_clock") or cell.get("week_reset_clock") or ""
        if not cd and not clk:
            return ""
        if cd and clk and len(cd) + len(clk) <= 10:
            return f"↻{cd}·{clk}"
        return f"↻{clk}" if clk else f"↻{cd}"

    def _ring_name_text(self, cell):
        if not getattr(self.prefs, "show_names", False):
            return ""
        raw = str(cell.get("short_name") or cell.get("id") or "").strip()
        return raw if len(raw) <= 8 else raw[:7] + "…"

    def _edge_cell_step(self, cell):
        if cell.get("grey"):
            return 58 + (12 if self._ring_name_text(cell) else 0)
        h = 58
        if self._ring_name_text(cell):
            h += 12
        if cell.get("week_short_value"):
            h += 12
        if self._edge_reset_text(cell):
            h += 13
        return h

    def _ring_top_cell_width(self, cell):
        cfg = self._size_cfg()
        f_val, f_sub = self._size_fonts()
        fb, fs = QFontMetrics(f_val), QFontMetrics(f_sub)
        ring_d = cfg["ring"]
        name_txt = self._ring_name_text(cell)
        name_w = (fs.horizontalAdvance(name_txt) + 4) if name_txt else 0
        if cell["grey"]:
            return ring_d + 6 + name_w + fs.horizontalAdvance(cell["reason"])
        main_w = fb.horizontalAdvance(cell["short_value"] or cell["value"])
        wk_txt = f"周{cell['week_short_value']}" if cell.get("week_short_value") else ""
        is_lg = (self.prefs.size == "lg")
        rst_txt = self._ring_reset_text(cell, stacked=cfg["stacked"], large=is_lg)
        if cfg["stacked"]:
            if rst_txt:
                # 顶部双行：第一行 [平台名] 主数值 + 周余量，第二行 重置倒计时与具体时间
                line1_w = name_w + main_w + (4 + fs.horizontalAdvance(wk_txt) if wk_txt else 0)
                line2_w = fs.horizontalAdvance(rst_txt)
                return ring_d + 6 + max(line1_w, line2_w)
            if wk_txt:
                return ring_d + 6 + max(name_w + main_w, fs.horizontalAdvance(wk_txt))
            return ring_d + 6 + name_w + main_w
        # 小尺寸单行：[平台名] 主数值 [+ 周余量] [+ 重置时间]
        w = ring_d + 5 + name_w + main_w
        if wk_txt:
            w += 4 + fs.horizontalAdvance(wk_txt)
        if rst_txt:
            w += 5 + fs.horizontalAdvance(rst_txt)
        return w

    def _popover_provider_height(self, cell):
        plans = self._meta.get("plans") or {}
        forecasts = self._meta.get("forecasts") or {}
        h = 24  # header row
        if cell["grey"]:
            h += 22
        else:
            rows = cell["rows"]
            if len(rows) >= 2:
                # 前两个窗口并排显示（Session | Weekly），其余逐行
                extra = max(0, len(rows) - 2)
                h += 42 + extra * 36
            else:
                h += 40
            if forecasts.get(cell["id"]):
                h += 18
        if plans.get(cell["id"]):
            pass  # plan 放在 header 右侧，不占额外高度
        return h + 8

    def _popover_height(self):
        h = 12
        for i, cell in enumerate(self.cells):
            if i:
                h += 8
            h += self._popover_provider_height(cell)
        sessions = (self._meta.get("sessions") or [])[:3] if self.prefs.show_sessions else []
        if sessions:
            h += 10 + 20 + len(sessions) * 38
        if self.prefs.show_today and (
            (self._meta.get("today_tokens") or 0) > 0
            or (self._meta.get("month_tokens") or 0) > 0
            or (self._meta.get("today_cost") or 0) > 0
            or (self._meta.get("month_cost") or 0) > 0
        ):
            h += 12 + 56
        return h + 12

    def _edge_dock_height(self):
        h = 14
        if self._has_today_chip():
            h += 46
        for c in self.cells:
            h += self._edge_cell_step(c)
        if self._has_session_chip() or (self._meta.get("sessions") or []):
            h += 46
        if (self._meta.get("tok_s") or 0) > 0:
            h += 32
        return max(96, h + 10)

    def _classic_expanded_height(self):
        rows = max([len(c["rows"]) for c in self.cells] + [1])
        return 30 + rows * ROW_H + 22

    def _relayout(self):
        self._summary_rect = None
        self._dock_rect = None
        self._pop_rect = None
        self._rects = []
        cfg = self._size_cfg()

        if self._is_slim_hidden():
            if self._is_edge_dock():
                w, h = AUTO_HIDE_H, AUTO_HIDE_W
            else:
                w, h = AUTO_HIDE_W, AUTO_HIDE_H
            if (w, h) != (self.width(), self.height()):
                self.resize(int(w), int(h))
            self.place()
            return

        if self.prefs.style == "simple":
            self._relayout_simple()
            return

        # --- 模式 1：经典细条 ---
        if self.prefs.style == "classic":
            widths = [self._classic_cell_width(c) for c in self.cells]
            w = max(80, PAD * 2 + sum(widths) + GAP * max(0, len(widths) - 1))
            h = self._classic_expanded_height() if self.expanded else cfg["classic_h"]
            if (w, h) != (self.width(), self.height()):
                self.resize(int(w), int(h))
            x = PAD
            for cell, cw in zip(self.cells, widths):
                self._rects.append((QRectF(x - GAP / 2, 0, cw + GAP, h), cell))
                x += cw + GAP
            self.place()
            return

        # --- 模式 2：灵动圆环 · 左右边缘竖条 (Edge Dock) ---
        if self._is_edge_dock():
            dock_h = self._edge_dock_height()
            if not self.expanded:
                w, h = EDGE_DOCK_W, dock_h
                self._dock_rect = QRectF(0, 0, EDGE_DOCK_W, dock_h)
                y = 14 + (46 if self._has_today_chip() else 0)
                for cell in self.cells:
                    step = self._edge_cell_step(cell)
                    self._rects.append((QRectF(0, y, EDGE_DOCK_W, step - 2), cell))
                    y += step
            else:
                pop_h = self._popover_height()
                h = max(dock_h, pop_h)
                w = POPOVER_W + POPOVER_GAP + EDGE_DOCK_W
                dock_y = (h - dock_h) / 2
                pop_y = (h - pop_h) / 2
                if self.prefs.dock == "right":
                    self._pop_rect = QRectF(0, pop_y, POPOVER_W, pop_h)
                    self._dock_rect = QRectF(POPOVER_W + POPOVER_GAP, dock_y, EDGE_DOCK_W, dock_h)
                else:
                    self._dock_rect = QRectF(0, dock_y, EDGE_DOCK_W, dock_h)
                    self._pop_rect = QRectF(EDGE_DOCK_W + POPOVER_GAP, pop_y, POPOVER_W, pop_h)
                self._layout_popover_hitboxes()
            if (w, h) != (self.width(), self.height()):
                self.resize(int(w), int(h))
            self.place()
            return

        # --- 模式 3：灵动圆环 · 顶部居中胶囊（支持小 / 中 / 大 3 档尺寸）+ 展开玻璃浮层 ---
        if not self.expanded:
            f_val, f_sub = self._size_fonts()
            fb, fs = QFontMetrics(f_val), QFontMetrics(f_sub)
            pad = cfg["pad"]
            cgap = cfg["cell_gap"]
            pill_h = cfg["h"]
            x = float(pad)
            if self._has_today_chip():
                t_tok = fmt_tokens(self._meta.get("today_tokens") or 0)
                t_cost = fmt_money(self._meta.get("today_cost") or 0.0)
                if cfg["stacked"]:
                    tw = max(fb.horizontalAdvance(t_tok), fs.horizontalAdvance(t_cost) if (self._meta.get("today_cost") or 0) > 0 else 0)
                    x += tw + 14
                else:
                    today_txt = f"{t_tok} · {t_cost}" if (self._meta.get("today_cost") or 0) > 0 else t_tok
                    x += fs.horizontalAdvance(today_txt) + 14
            widths = [self._ring_top_cell_width(c) for c in self.cells]
            for cell, cw in zip(self.cells, widths):
                self._rects.append((QRectF(x - cgap / 2.0, 0, cw + cgap, pill_h), cell))
                x += cw + cgap + 1
            if self._has_session_chip():
                run_n = int(self._meta.get("running_count") or 0)
                ts = float(self._meta.get("tok_s") or 0.0)
                chip = f"● {run_n}" if run_n else ""
                if ts > 0:
                    chip = (chip + " · " if chip else "") + f"{ts:.0f}/s"
                x += fs.horizontalAdvance(chip) + 14
            w = max(96, x + pad - cgap / 2.0)
            h = pill_h
            if (w, h) != (self.width(), self.height()):
                self.resize(int(w), int(h))
            self.place()
            return

        # 顶部展开：上方保留紧凑圆环胶囊提示 + 下方磨砂玻璃详情浮层
        pop_h = self._popover_height()
        w = POPOVER_W
        h = pop_h
        self._pop_rect = QRectF(0, 0, POPOVER_W, pop_h)
        self._layout_popover_hitboxes()
        if (w, h) != (self.width(), self.height()):
            self.resize(int(w), int(h))
        self.place()

    def _simple_metrics(self):
        icon, val_px, note_px = SIMPLE_SIZES.get(self.prefs.size, SIMPLE_SIZES["sm"])
        f_val, f_note = QFont(self._bold), QFont(self._small)
        f_val.setPixelSize(val_px)
        f_note.setPixelSize(note_px)
        return icon, f_val, f_note

    def _relayout_simple(self):
        """简洁样式：品牌图标加一个数字，没有分隔线、今日用量和会话。"""
        icon, f_val, f_note = self._simple_metrics()
        fv, fn = QFontMetrics(f_val), QFontMetrics(f_note)
        if self._is_edge_dock():
            y = 8
            for cell in self.cells:
                it = simple_cell(cell, self.prefs.countdown)
                step = icon + fv.height() + 14 + (fn.height() if it["short_note"] else 0)
                if self._ring_name_text(cell):
                    step += fn.height()
                self._rects.append((QRectF(0, y, SIMPLE_DOCK_W, step), cell))
                y += step
            w, h = SIMPLE_DOCK_W, max(48, y + 8)
            self._dock_rect = QRectF(0, 0, w, h)
        else:
            h = self._size_cfg()["h"]
            x = 5.0
            for cell in self.cells:
                it = simple_cell(cell, self.prefs.countdown)
                cw = 8 + icon + 6 + fv.horizontalAdvance(it["text"]) + 9
                if self._ring_name_text(cell):
                    cw += fn.horizontalAdvance(self._ring_name_text(cell)) + 5
                if it["note"]:
                    cw += 6 + fn.horizontalAdvance(it["note"])
                self._rects.append((QRectF(x, 0, cw, h), cell))
                x += cw
            w = max(48, x + 5)
        if (int(w), int(h)) != (self.width(), self.height()):
            self.resize(int(w), int(h))
        self.place()

    @staticmethod
    def _cell_tip(cell):
        """简洁样式悬停时的说明，把省掉的明细补上。"""
        if cell["grey"]:
            return f"{cell['name']}：{cell['reason']}"
        lines = [cell["name"]]
        for row in cell["rows"]:
            reset = f"，{row['reset']}" if row["reset"] else ""
            lines.append(f"{row['label']} {row['value']}{reset}")
        return "\n".join(lines)

    def _layout_popover_hitboxes(self):
        pr = self._pop_rect
        if pr is None:
            return
        y = pr.top() + 12
        for i, cell in enumerate(self.cells):
            if i:
                y += 8
            bh = self._popover_provider_height(cell)
            self._rects.append((QRectF(pr.left() + 8, y, pr.width() - 16, bh), cell))
            y += bh
        sessions = (self._meta.get("sessions") or [])[:3] if self.prefs.show_sessions else []
        if sessions:
            y += 10 + 20 + len(sessions) * 38
        if self.prefs.show_today and (
            (self._meta.get("today_tokens") or 0) > 0
            or (self._meta.get("month_tokens") or 0) > 0
            or (self._meta.get("today_cost") or 0) > 0
            or (self._meta.get("month_cost") or 0) > 0
        ):
            y += 12
            self._summary_rect = QRectF(pr.left() + 12, y, pr.width() - 24, 56)

    def target_screen(self):
        for sc in QApplication.screens():
            if sc.name() == self.prefs.screen:
                return sc
        return QApplication.primaryScreen()

    def place(self):
        sc = self.target_screen()
        if sc is None:
            return
        geo = sc.geometry()
        pt = strip_pos_for(
            (geo.x(), geo.y(), geo.width(), geo.height()),
            self.width(),
            self.prefs.offset,
            dock=self.prefs.dock if self.prefs.style in ("ring", "simple") else "top",
            height=self.height(),
        )
        if pt != self.pos():
            self.move(pt)
        self._sync_win_glass()

    def showEvent(self, event):
        super().showEvent(event)
        QTimer.singleShot(0, self._sync_win_glass)

    def _sync_win_glass(self):
        if not self.isVisible():
            return
        try:
            dpr = self.devicePixelRatioF() or 1.0
            mode = get_theme() if is_glass_theme() else "none"
            if mode in ("glass_dark", "glass_light") and not self._is_slim_hidden():
                # 边缘展开（左右两块拼成）或收起圆形胶囊时关闭 DWM 矩形 blur，避免 Win11 8px 方圆角从 16px 胶囊外探出
                if self._pop_open() == self._is_edge_dock():
                    winutil.apply_glass_effect(int(self.winId()), "none")
                else:
                    rad = int(8 * dpr)
                    rect = (0, 0, int(self.width() * dpr), int(self.height() * dpr))
                    winutil.apply_glass_effect(int(self.winId()), mode, rect=rect, radius=rad)
            else:
                winutil.apply_glass_effect(int(self.winId()), "none")
        except Exception:
            pass

    # ---------------- 展开 / 收起 ----------------

    def set_expanded(self, on):
        if on == self.expanded:
            return
        self.expanded = on
        self._relayout()
        self.update()

    def enterEvent(self, event):
        self._collapse_timer.stop()
        self.set_expanded(True)

    def _on_collapse_timeout(self):
        if getattr(self, "_menu_open", False) or QApplication.activePopupWidget() is not None:
            return
        self.set_expanded(False)

    def hideEvent(self, event):
        self._press = None
        self._dragged = False
        self._hover_id = None
        self._collapse_timer.stop()
        super().hideEvent(event)

    def leaveEvent(self, event):
        self._hover_id = None
        if self._press is None and not getattr(self, "_menu_open", False):
            self._collapse_timer.start(480)
        self.update()

    # ---------------- 鼠标 ----------------

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._press = event.globalPosition().toPoint()
            self._press_pos = self.pos()
            self._dragged = False

    def mouseMoveEvent(self, event):
        if self._press is not None:
            if not (event.buttons() & Qt.LeftButton):
                was_dragged = self._dragged
                self._press = None
                self._dragged = False
                if was_dragged:
                    self._remember_position()
            else:
                delta = event.globalPosition().toPoint() - self._press
                if not self._dragged and delta.manhattanLength() < 6:
                    return
                self._dragged = True
                self.move(self._press_pos + delta)
                return
        cell = self.cell_at(event.position())
        hid = cell["id"] if cell else ("__summary__" if (self._summary_rect and self._summary_rect.contains(event.position())) else None)
        if hid != self._hover_id:
            self._hover_id = hid
            self.setToolTip(self._cell_tip(cell) if cell and self.prefs.style == "simple" else "")
            self.setCursor(Qt.PointingHandCursor if hid else Qt.ArrowCursor)
            self.update()

    def _billing_url_for_cell(self, cell):
        from . import notify
        if not cell:
            return ""
        custom_url = ""
        prov = self.providers().get(cell.get("id"))
        if prov is not None and hasattr(prov, "endpoint"):
            try:
                custom_url = prov.endpoint()[0] or ""
            except Exception:
                custom_url = ""
        return notify.billing_url_for(cell.get("kind") or cell.get("id"), cell.get("name") or "", custom_url=custom_url)

    def mouseReleaseEvent(self, event):
        if event.button() != Qt.LeftButton or self._press is None:
            return
        self._press = None
        if self._dragged:
            self._dragged = False
            self._remember_position()
            return
        if not self.expanded and (self.prefs.style != "simple" or self.prefs.auto_hide):
            self.set_expanded(True)
            return
        pos = event.position()
        for lrect, url in self._link_rects:
            if lrect.contains(pos) and url:
                import webbrowser
                webbrowser.open(url)
                return
        if self._summary_rect and self._summary_rect.contains(pos):
            self.open_dashboard.emit()
            return
        cell = self.cell_at(pos)
        if cell is not None:
            self.open_page.emit(cell["panel"], cell["id"])

    def cell_at(self, pos):
        for rect, cell in self._rects:
            if rect.contains(pos):
                return cell
        return None

    def cell_geometry(self, pid=""):
        """某一家的格子在屏幕上的位置；找不到就用整条的。"""
        for rect, cell in self._rects:
            if cell["id"] == pid:
                r = rect.toRect()
                return QRect(self.mapToGlobal(r.topLeft()), r.size())
        return self.frameGeometry()

    def dock_side(self):
        return self.prefs.dock if self._is_edge_dock() else "top"

    def _remember_position(self):
        """拖完记住在哪块屏幕和相对偏移；拖到左右边缘自动吸附。"""
        center = self.frameGeometry().center()
        sc = QApplication.screenAt(center) or self.target_screen()
        if sc is None:
            return
        geo = sc.geometry()
        self.prefs.screen = sc.name()
        if self._is_edge_dock():
            self.prefs.offset = [0, self.y() + self.height() // 2 - geo.center().y()]
        else:
            self.prefs.offset = [self.x() + self.width() // 2 - geo.center().x(), self.y() - geo.top()]
        self.prefs.save()
        self.place()

    def contextMenuEvent(self, event):
        from PySide6.QtGui import QCursor
        self._press = None
        self._dragged = False
        self._collapse_timer.stop()
        self._menu_open = True
        menu = None
        try:
            cell = self.cell_at(QPointF(event.pos()))      # QContextMenuEvent 没有 position()
            menu = self.build_menu(cell=cell)
            from .common import style_menu
            style_menu(menu)
            menu.exec(event.globalPos())
        finally:
            self._menu_open = False
            if menu is not None:
                menu.deleteLater()
            if self.expanded and not self.frameGeometry().contains(QCursor.pos()):
                self._collapse_timer.start(250)

    def ordered_active_providers(self):
        """返回 [(pid, provider, visible)]，顺序与顶部栏完全一致。"""
        active = self._active_providers()
        ids = self.prefs.arrange(list(active))
        return [(pid, active[pid][0], pid not in self.prefs.hidden) for pid in ids]

    def build_menu(self, cell=None):
        root = QMenu(self)
        simple = self.prefs.style == "simple"
        menu = root
        active = self._active_providers()
        ids = self.prefs.arrange(list(active))
        if simple:                      # 简洁样式的菜单也只留常用两项，其余收进「更多」
            menu = QMenu("更多", root)
        if cell is not None and cell.get("id") in ids:
            cid = cell["id"]
            cname = active[cid][0].name
            b_url = self._billing_url_for_cell(cell)
            if b_url:
                import webbrowser
                act_open = QAction(f"↗ 打开「{cname}」官网用量/账单页", menu)
                act_open.triggered.connect(lambda _=False, u=b_url: webbrowser.open(u))
                menu.addAction(act_open)
            idx = ids.index(cid)
            if len(ids) > 1:
                act_l = QAction(f"⬅ 把「{cname}」左移", menu)
                act_l.setEnabled(idx > 0)
                act_l.triggered.connect(lambda _=False, p=cid: self.move_provider(p, -1))
                menu.addAction(act_l)
                act_r = QAction(f"➡ 把「{cname}」右移", menu)
                act_r.setEnabled(idx < len(ids) - 1)
                act_r.triggered.connect(lambda _=False, p=cid: self.move_provider(p, 1))
                menu.addAction(act_r)
                if idx > 0:
                    act_first = QAction(f"⇤ 把「{cname}」置顶最左", menu)
                    act_first.triggered.connect(lambda _=False, p=cid: self.move_provider_to(p, 0))
                    menu.addAction(act_first)
            act_hide = QAction(f"隐藏「{cname}」", root)
            act_hide.triggered.connect(lambda _=False, p=cid: self._toggle_provider(p, False))
            root.addAction(act_hide)
            root.addSeparator()

        style_menu = menu.addMenu("外观样式")
        for key, label in (("simple", "简洁"), ("ring", "灵动圆环（Token Monitor）"), ("classic", "经典细条")):
            act = QAction(label, style_menu)
            act.setCheckable(True)
            act.setChecked(self.prefs.style == key)
            act.triggered.connect(lambda _=False, k=key: self.set_style(k))
            style_menu.addAction(act)

        dock_menu = menu.addMenu("停靠位置")
        for key, label in (("top", "顶部居中"), ("right", "右侧边缘"), ("left", "左侧边缘")):
            act = QAction(label, dock_menu)
            act.setCheckable(True)
            act.setChecked(self.prefs.dock == key)
            act.triggered.connect(lambda _=False, k=key: self.set_dock(k))
            dock_menu.addAction(act)

        size_menu = menu.addMenu("顶部条尺寸")
        for key in ("sm", "md", "lg"):
            act = QAction(SIZE_PRESETS[key]["label"], size_menu)
            act.setCheckable(True)
            act.setChecked(self.prefs.size == key)
            act.triggered.connect(lambda _=False, k=key: self.set_size(k))
            size_menu.addAction(act)

        show = menu.addMenu("显示项")
        for pid in ids:
            act = QAction(active[pid][0].name, show)
            act.setCheckable(True)
            act.setChecked(pid not in self.prefs.hidden)
            act.triggered.connect(lambda on, p=pid: self._toggle_provider(p, on))
            show.addAction(act)
        order = menu.addMenu("排序")
        for i, pid in enumerate(ids):
            sub = order.addMenu(active[pid][0].name)
            up = QAction("左移", sub)
            up.setEnabled(i > 0)
            up.triggered.connect(lambda _=False, p=pid: self.move_provider(p, -1))
            sub.addAction(up)
            down = QAction("右移", sub)
            down.setEnabled(i < len(ids) - 1)
            down.triggered.connect(lambda _=False, p=pid: self.move_provider(p, 1))
            sub.addAction(down)
        act = QAction("重置倒计时", menu)
        act.setCheckable(True)
        act.setChecked(self.prefs.countdown)
        act.triggered.connect(self._toggle_countdown)
        menu.addAction(act)
        act = QAction("显示平台名", menu)
        act.setCheckable(True)
        act.setChecked(self.prefs.show_names)
        act.triggered.connect(self._toggle_show_names)
        menu.addAction(act)
        act = QAction("贴边自动收起", menu)
        act.setCheckable(True)
        act.setChecked(self.prefs.auto_hide)
        act.triggered.connect(self._toggle_auto_hide)
        menu.addAction(act)
        if not simple:                  # 简洁样式不显示这两项
            act = QAction("显示今日用量", menu)
            act.setCheckable(True)
            act.setChecked(self.prefs.show_today)
            act.triggered.connect(self._toggle_show_today)
            menu.addAction(act)
            act = QAction("显示活跃会话", menu)
            act.setCheckable(True)
            act.setChecked(self.prefs.show_sessions)
            act.triggered.connect(self._toggle_show_sessions)
            menu.addAction(act)
        screens = QApplication.screens()
        if len(screens) > 1:
            where = menu.addMenu("切换显示器")
            cur = self.target_screen()
            for i, sc in enumerate(screens):
                geo = sc.geometry()
                act = QAction(f"显示器 {i + 1}（{geo.width()}×{geo.height()}）", where)
                act.setCheckable(True)
                act.setChecked(sc is cur)
                act.triggered.connect(lambda _=False, n=sc.name(): self._use_screen(n))
                where.addAction(act)
        act = QAction("居中置顶", menu)
        act.triggered.connect(self._reset_position)
        menu.addAction(act)
        if simple:
            root.addMenu(menu)
        else:
            root.addSeparator()
        act = QAction("隐藏额度条", root)
        act.triggered.connect(lambda: (self.set_enabled(False), self.closed.emit()))
        root.addAction(act)
        return root

    def _toggle_provider(self, pid, on):
        if on:
            self.prefs.hidden.discard(pid)
        else:
            self.prefs.hidden.add(pid)
        self.prefs.save()
        self.refresh(force=True)
        self.apply_visibility()
        self.order_changed.emit()

    def move_provider(self, pid, step):
        """只按当前已启用的来源排序，避免和已关闭的来源空换位导致界面不动。"""
        active_ids = list(self._active_providers())
        self.prefs.move(active_ids, pid, step)
        self.refresh(force=True)
        self.order_changed.emit()

    def move_provider_to(self, pid, target_index):
        active_ids = list(self._active_providers())
        order = self.prefs.arrange(active_ids)
        if pid not in order:
            return
        order.remove(pid)
        idx = max(0, min(len(order), int(target_index)))
        order.insert(idx, pid)
        self.prefs.order = order
        self.prefs.save()
        self.refresh(force=True)
        self.order_changed.emit()

    def set_order(self, new_order):
        """按拖拽后的平台 ID 顺序直接重排顶部栏，并保留未启用平台的既有顺序。"""
        seen = set()
        merged = []
        for pid in (new_order or ()):
            pid = str(pid or "").strip()
            if pid and pid not in seen:
                seen.add(pid)
                merged.append(pid)
        for pid in list(self._active_providers()) + list(self.prefs.order or ()):
            if pid and pid not in seen:
                seen.add(pid)
                merged.append(pid)
        if merged == list(self.prefs.order or ()):
            return
        self.prefs.order = merged
        self.prefs.save()
        self.refresh(force=True)
        self.order_changed.emit()

    def _move(self, pid, step):
        self.move_provider(pid, step)

    def _toggle_countdown(self, on):
        self.prefs.countdown = bool(on)
        self.prefs.save()
        self.refresh(force=True)

    def _toggle_show_names(self, on):
        self.prefs.show_names = bool(on)
        self.prefs.save()
        self.refresh(force=True)

    def _toggle_auto_hide(self, on):
        self.prefs.auto_hide = bool(on)
        if on:
            self.prefs.offset = [self.prefs.offset[0], 0]
        self.prefs.save()
        self.refresh(force=True)

    def _toggle_show_today(self, on):
        self.prefs.show_today = bool(on)
        self.prefs.save()
        self.refresh(force=True)

    def _toggle_show_sessions(self, on):
        self.prefs.show_sessions = bool(on)
        self.prefs.save()
        self.refresh(force=True)

    def _use_screen(self, name):
        self.prefs.screen = name
        self.prefs.offset = [0, 0]
        self.prefs.save()
        self.place()

    def _reset_position(self):
        self.prefs.offset = [0, 0]
        self.prefs.save()
        self.place()

    # ---------------- 全屏时藏起来 ----------------

    def _check_fullscreen(self):
        rect = None
        try:
            rect = self.fullscreen_check()
        except Exception:
            rect = None
        hidden = False
        if rect:
            sc = self.target_screen()
            if sc is not None:
                # Qt 的屏幕左上角就是物理坐标，只有宽高按缩放换算过；多屏缩放不同时只能比左上角
                g = sc.geometry()
                hidden = abs(rect[0] - g.left()) <= 1 and abs(rect[1] - g.top()) <= 1
            else:
                hidden = True
        if hidden != self._fs_hidden:
            self._fs_hidden = hidden
        self.apply_visibility()
        self._keep_on_top()

    def _keep_on_top(self):
        """系统偶尔会把置顶窗口降级，条就沉到普通窗口下面；定时检查，沉了才提回来，不抢焦点。"""
        if not self.isVisible() or self._menu_open:
            return
        try:
            winutil.ensure_topmost(int(self.winId()))
        except Exception:
            pass

    # ---------------- 绘制工具 ----------------

    def _worst_level_rgb(self):
        rank = {"bad": 0, "warn": 1, "good": 2, "none": 3}
        best = "none"
        for c in self.cells:
            lv = c.get("level") or "none"
            if rank.get(lv, 3) < rank.get(best, 3):
                best = lv
        return LEVEL_RGB.get(best, LEVEL_RGB["none"])

    @staticmethod
    def _paint_surface(p, rect, radius, pal):
        """绘制面板外壳：iOS 液态玻璃主题自带通透渐变与顶部镜面高光边。"""
        glass = bool(pal.get("glass"))
        dark = bool(pal.get("dark"))
        alpha = int(pal.get("card_alpha", 238))
        r = rect.adjusted(0.5, 0.5, -0.5, -0.5)
        path = QPainterPath()
        path.addRoundedRect(r, radius, radius)

        if glass:
            grad = QLinearGradient(r.topLeft(), r.bottomLeft())
            if dark:
                grad.setColorAt(0.0, QColor(28, 36, 54, min(244, alpha + 8)))
                grad.setColorAt(0.45, QColor(18, 24, 38, alpha))
                grad.setColorAt(1.0, QColor(12, 17, 28, min(246, alpha + 10)))
            else:
                grad.setColorAt(0.0, QColor(255, 255, 255, min(246, alpha + 10)))
                grad.setColorAt(0.5, QColor(242, 247, 255, alpha))
                grad.setColorAt(1.0, QColor(232, 239, 252, min(244, alpha + 8)))
            p.setPen(Qt.NoPen)
            p.setBrush(grad)
            p.drawPath(path)

            # 顶部液态玻璃折射高光（随透明度等比柔和缩放，低透明度时保持清透）
            p.save()
            p.setClipPath(path)
            sheen_a = max(10, min(42, int(alpha * 0.30))) if dark else max(18, min(115, int(alpha * 0.72)))
            sheen = QLinearGradient(r.topLeft(), QPoint(int(r.left()), int(r.top() + min(42, r.height() * 0.4))))
            sheen.setColorAt(0.0, QColor(255, 255, 255, sheen_a))
            sheen.setColorAt(1.0, QColor(255, 255, 255, 0))
            p.fillRect(r, sheen)
            p.restore()

            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor(*pal["border"]), 1.1))
            p.drawPath(path)
            # 内层顶部 1px 亮高光（完整避开左右圆角）
            hi = r.adjusted(1.0, 1.0, -1.0, -1.0)
            inset_x = min(hi.width() * 0.45, radius + 1.0)
            p.setPen(QPen(QColor(*pal["border_hi"]), 0.8))
            p.drawLine(QPoint(int(hi.left() + inset_x), int(hi.top())),
                       QPoint(int(hi.right() - inset_x), int(hi.top())))
        else:
            p.setPen(QPen(QColor(*pal["border"]), 1))
            p.setBrush(QColor(*pal["bg"], 240))
            p.drawPath(path)

    @staticmethod
    def _week_ring_rgb(cell):
        """下半圆周额度颜色与上半圆保持同品牌色系，仅在预警/低额时独立切换黄/红提醒。"""
        lvl = cell.get("week_level") or "none"
        if lvl == "bad":
            return BAD
        if lvl == "warn":
            return WARN
        return provider_rgb(cell.get("kind"))

    def _draw_ring(self, p, rect, frac, rgb, icon, grey=False, stroke=2.4, icon_px=10,
                   kind="", name="", inner_frac=None, inner_rgb=None):
        pal = palette()
        inset = stroke / 2.0 + 0.4
        arc_r = rect.adjusted(inset, inset, -inset, -inset)
        p.setBrush(Qt.NoBrush)
        has_week = (not grey and inner_frac is not None)

        if has_week:
            # 上下半圆双弧：上半弧 = 5 小时额度（左→右），下半弧 = 本周额度（左→右）
            # 左右 9 点 / 3 点各留 20° 呼吸缺口，单圈直径留出更大空间给中心官方图标
            gap_deg = 10
            span_deg = 180 - gap_deg * 2  # 160°
            track_pen = QPen(QColor(*pal["bar_bg"]), stroke, Qt.SolidLine, Qt.RoundCap)
            p.setPen(track_pen)
            # 上半弧底轨：170° 顺时针扫 -160° -> 10°
            p.drawArc(arc_r, (180 - gap_deg) * 16, -span_deg * 16)
            # 下半弧底轨：190° 逆时针扫 +160° -> 350°
            p.drawArc(arc_r, (180 + gap_deg) * 16, span_deg * 16)

            if frac is not None and frac > 0.005:
                p.setPen(QPen(QColor(*rgb), stroke, Qt.SolidLine, Qt.RoundCap))
                p.drawArc(arc_r, (180 - gap_deg) * 16, int(-round(span_deg * 16 * max(0.0, min(1.0, frac)))))
            if inner_frac > 0.005:
                p.setPen(QPen(QColor(*(inner_rgb or WEEK)), stroke, Qt.SolidLine, Qt.RoundCap))
                p.drawArc(arc_r, (180 + gap_deg) * 16, int(round(span_deg * 16 * max(0.0, min(1.0, inner_frac)))))
        else:
            p.setPen(QPen(QColor(*pal["bar_bg"]), stroke, Qt.SolidLine, Qt.RoundCap))
            p.drawEllipse(arc_r)
            if not grey and frac is not None and frac > 0.005:
                p.setPen(QPen(QColor(*rgb), stroke, Qt.SolidLine, Qt.RoundCap))
                p.drawArc(arc_r, 90 * 16, int(-round(360 * 16 * max(0.0, min(1.0, frac)))))

        # 圆心绘制官方品牌图标（单圈无内环挤压，中心可视面积更大更清晰）
        icon_pad = stroke + 2.3
        icon_side = max(9.0, min(rect.width(), rect.height()) - icon_pad * 2.0)
        icon_r = QRectF(
            rect.center().x() - icon_side / 2.0,
            rect.center().y() - icon_side / 2.0,
            icon_side,
            icon_side,
        )
        brand_icons.paint_brand_icon(p, kind or icon, icon_r, grey=grey, name=name)

    def _bar(self, p, rect, frac, level, rgb_override=None, mark=None):
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(*palette()["bar_bg"]))
        rad = rect.height() / 2
        p.drawRoundedRect(rect, rad, rad)
        if frac is not None and frac > 0:
            fill = QRectF(rect.left(), rect.top(), max(rect.height(), rect.width() * min(1.0, frac)), rect.height())
            col = rgb_override if rgb_override is not None else LEVEL_RGB.get(level, LEVEL_RGB["none"])
            p.setBrush(QColor(*col))
            p.drawRoundedRect(fill, rad, rad)
        if mark is not None:            # 时间刻度：匀速用的话现在该剩到这里
            p.setBrush(QColor(*palette()["ink"]))
            x = rect.left() + min(rect.width() - 2, rect.width() * mark)
            p.drawRect(QRectF(x, rect.top() - 2, 2, rect.height() + 4))

    # ---------------- Paint 分发 ----------------

    def paintEvent(self, event):
        pal = palette()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)

        if self._is_slim_hidden():
            r = QRectF(0.5, 0.5, self.width() - 1, self.height() - 1)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(*self._worst_level_rgb(), 220))
            rad = min(r.width(), r.height()) / 2
            p.drawRoundedRect(r, rad, rad)
            p.end()
            return

        if self.prefs.style == "simple":
            self._paint_simple(p, pal)
            p.end()
            return

        if self.prefs.style == "classic":
            self._paint_classic(p, pal)
            p.end()
            return

        if self._is_edge_dock():
            if self._dock_rect is not None:
                self._paint_edge_dock(p, self._dock_rect, pal)
            if self.expanded and self._pop_rect is not None:
                self._paint_glass_popover(p, self._pop_rect, pal)
            p.end()
            return

        if not self.expanded:
            self._paint_ring_top_pill(p, pal)
        elif self._pop_rect is not None:
            self._paint_glass_popover(p, self._pop_rect, pal)
        p.end()

    # ---------------- 简洁样式 ----------------

    def _paint_simple(self, p, pal):
        icon, f_val, f_note = self._simple_metrics()
        fv, fn = QFontMetrics(f_val), QFontMetrics(f_note)
        edge = self._is_edge_dock()
        r = QRectF(self.rect())
        dark = bool(pal.get("dark"))
        if not pal.get("glass"):        # 边框用中性色，不和数字抢眼
            pal = dict(pal, border=(255, 255, 255, 40) if dark else (0, 0, 0, 30))
        self._paint_surface(p, r, 16 if edge else r.height() / 2.0, pal)
        for rect, cell in self._rects:
            it = simple_cell(cell, self.prefs.countdown)
            if self._hover_id == cell["id"]:
                hl = rect.adjusted(4, 2, -4, -2) if edge else rect.adjusted(0, 3, 0, -3)
                rad = 10 if edge else hl.height() / 2.0
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(255, 255, 255, 26) if dark else QColor(0, 0, 0, 16))
                p.drawRoundedRect(hl, rad, rad)
            kind, name = cell.get("kind") or cell["id"], cell.get("name") or ""
            ink = pal["grey"] if cell["grey"] else (low_rgb(it["low"], dark) if it["low"] else pal["ink"])
            label = self._ring_name_text(cell)
            if edge:
                y = rect.top() + 6
                brand_icons.paint_brand_icon(p, kind, QRectF(rect.center().x() - icon / 2.0, y, icon, icon),
                                             grey=cell["grey"], name=name)
                y += icon + 2
                lines = [(label, f_note, fn, pal["muted"]), (it["text"], f_val, fv, ink),
                         (it["short_note"], f_note, fn, ink)]
                for text, font, fm, rgb in lines:
                    if text:
                        p.setFont(font)
                        p.setPen(QColor(*rgb))
                        p.drawText(QRectF(rect.left(), y, rect.width(), fm.height()), Qt.AlignCenter, text)
                        y += fm.height()
                continue
            x = rect.left() + 8
            brand_icons.paint_brand_icon(p, kind, QRectF(x, (r.height() - icon) / 2.0, icon, icon),
                                         grey=cell["grey"], name=name)
            x += icon + 6
            for text, font, fm, rgb, gap in ((label, f_note, fn, pal["muted"], 5), (it["text"], f_val, fv, ink, 6),
                                             (it["note"], f_note, fn, ink, 0)):
                if text:
                    p.setFont(font)
                    p.setPen(QColor(*rgb))
                    tw = fm.horizontalAdvance(text)
                    p.drawText(QRectF(x, 0, tw + 3, r.height()), Qt.AlignLeft | Qt.AlignVCenter, text)
                    x += tw + gap

    # ---------------- 顶部灵动双半圆胶囊（支持小 / 中 / 大 3 档尺寸） ----------------

    def _paint_ring_top_pill(self, p, pal):
        cfg = self._size_cfg()
        f_val, f_sub = self._size_fonts()
        fb, fs = QFontMetrics(f_val), QFontMetrics(f_sub)
        r = QRectF(self.rect())
        h = self.height()
        self._paint_surface(p, r, h / 2.0, pal)
        pad = float(cfg["pad"])
        cgap = float(cfg["cell_gap"])
        x = pad
        sep_pad = max(5, int(h * 0.22))

        if self._has_today_chip():
            t_tok = fmt_tokens(self._meta.get("today_tokens") or 0)
            t_cost = fmt_money(self._meta.get("today_cost") or 0.0)
            has_cost = (self._meta.get("today_cost") or 0) > 0
            if cfg["stacked"]:
                tw = max(fb.horizontalAdvance(t_tok), fs.horizontalAdvance(t_cost) if has_cost else 0)
                if has_cost:
                    top_y = (h - 24) / 2.0
                    p.setFont(f_val)
                    p.setPen(QColor(*pal["ink"]))
                    p.drawText(QRectF(x, top_y, tw + 4, 13), Qt.AlignLeft | Qt.AlignVCenter, t_tok)
                    p.setFont(f_sub)
                    p.setPen(QColor(*pal["muted"]))
                    p.drawText(QRectF(x, top_y + 12, tw + 4, 12), Qt.AlignLeft | Qt.AlignVCenter, t_cost)
                else:
                    p.setFont(f_val)
                    p.setPen(QColor(*pal["ink"]))
                    p.drawText(QRectF(x, 0, tw + 4, h), Qt.AlignLeft | Qt.AlignVCenter, t_tok)
                x += tw + 8
            else:
                today_txt = f"{t_tok} · {t_cost}" if has_cost else t_tok
                cw = fs.horizontalAdvance(today_txt)
                p.setFont(f_sub)
                p.setPen(QColor(*pal["muted"]))
                p.drawText(QRectF(x, 0, cw + 4, h), Qt.AlignLeft | Qt.AlignVCenter, today_txt)
                x += cw + 8
            p.setPen(QPen(QColor(*pal["sep"]), 1))
            p.drawLine(int(x), sep_pad, int(x), h - sep_pad)
            x += 6

        ring_d = float(cfg["ring"])
        stroke = float(cfg["stroke"])
        acc = pal.get("accent_solid") or pal["accent"]
        dark = bool(pal.get("dark"))
        for i, (rect, cell) in enumerate(self._rects):
            if i:
                p.setPen(QPen(QColor(*pal["sep"]), 1))
                p.drawLine(int(rect.left()), sep_pad, int(rect.left()), h - sep_pad)
            if self._hover_id == cell["id"]:
                hl = rect.adjusted(2, 2, -2, -2)
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(acc[0], acc[1], acc[2], 44 if dark else 28))
                p.drawRoundedRect(hl, max(6.0, hl.height() / 2.0), max(6.0, hl.height() / 2.0))
            cx = rect.left() + cgap / 2.0
            ring_rect = QRectF(cx, (h - ring_d) / 2.0, ring_d, ring_d)
            rgb = _accent_for_cell(cell)
            self._draw_ring(
                p, ring_rect, cell["frac"], rgb, cell["icon"],
                grey=cell["grey"], stroke=stroke, icon_px=10,
                kind=cell.get("kind") or cell["id"], name=cell.get("name") or "",
                inner_frac=cell.get("week_frac"), inner_rgb=self._week_ring_rgb(cell),
            )
            tx = cx + ring_d + (6 if cfg["stacked"] else 5)
            tw = max(10, rect.right() - tx - 2)
            name_txt = self._ring_name_text(cell)
            name_w = (fs.horizontalAdvance(name_txt) + 4) if name_txt else 0
            if cell["grey"]:
                p.setFont(f_sub)
                p.setPen(QColor(*pal["grey"]))
                txt_grey = f"{name_txt} {cell['reason']}" if name_txt else cell["reason"]
                p.drawText(QRectF(tx, 0, tw, h), Qt.AlignLeft | Qt.AlignVCenter, txt_grey)
            else:
                val_txt = cell["short_value"] or cell["value"]
                wk_short = cell.get("week_short_value")
                is_lg = (self.prefs.size == "lg")
                rst_txt = self._ring_reset_text(cell, stacked=cfg["stacked"], large=is_lg)
                mw = fb.horizontalAdvance(val_txt)
                if cfg["stacked"] and (rst_txt or wk_short):
                    line1_h = cfg["val_px"] + 2
                    line2_h = cfg["sub_px"] + 2
                    top_y = (h - (line1_h + line2_h)) / 2.0
                    cur_x = tx
                    if name_txt:
                        p.setFont(f_sub)
                        p.setPen(QColor(*pal["muted"]))
                        p.drawText(QRectF(cur_x, top_y, name_w, line1_h), Qt.AlignLeft | Qt.AlignVCenter, name_txt)
                        cur_x += name_w
                    p.setFont(f_val)
                    p.setPen(QColor(*pal["ink"]))
                    p.drawText(QRectF(cur_x, top_y, mw + 2, line1_h), Qt.AlignLeft | Qt.AlignVCenter, val_txt)
                    if rst_txt:
                        # 第一行右侧顺带显示周余量，第二行专门清晰展示重置倒计时与时刻
                        if wk_short:
                            wk_txt = f"周{wk_short}"
                            p.setFont(f_sub)
                            wk_col = self._week_ring_rgb(cell) if cell.get("week_level") in ("warn", "bad") else pal["muted"]
                            p.setPen(QColor(*wk_col))
                            p.drawText(QRectF(cur_x + mw + 4, top_y, max(8, rect.right() - (cur_x + mw + 4)), line1_h), Qt.AlignLeft | Qt.AlignVCenter, wk_txt)
                        p.setFont(f_sub)
                        p.setPen(QColor(*pal["muted"]))
                        p.drawText(QRectF(tx, top_y + line1_h, tw + 2, line2_h), Qt.AlignLeft | Qt.AlignVCenter, rst_txt)
                    else:
                        p.setFont(f_sub)
                        wk_col = self._week_ring_rgb(cell) if cell.get("week_level") in ("warn", "bad") else pal["muted"]
                        p.setPen(QColor(*wk_col))
                        p.drawText(QRectF(tx, top_y + line1_h, tw, line2_h), Qt.AlignLeft | Qt.AlignVCenter, f"周{wk_short}")
                else:
                    cur_x = tx
                    if name_txt:
                        p.setFont(f_sub)
                        p.setPen(QColor(*pal["muted"]))
                        p.drawText(QRectF(cur_x, 0, name_w, h), Qt.AlignLeft | Qt.AlignVCenter, name_txt)
                        cur_x += name_w
                    p.setFont(f_val)
                    p.setPen(QColor(*pal["ink"]))
                    p.drawText(QRectF(cur_x, 0, mw + 2, h), Qt.AlignLeft | Qt.AlignVCenter, val_txt)
                    cur_x += mw
                    if wk_short:
                        wk_txt = f"周{wk_short}"
                        wk_w = fs.horizontalAdvance(wk_txt)
                        cur_x += 4
                        p.setFont(f_sub)
                        wk_col = self._week_ring_rgb(cell) if cell.get("week_level") in ("warn", "bad") else pal["muted"]
                        p.setPen(QColor(*wk_col))
                        p.drawText(QRectF(cur_x, 0, wk_w + 2, h), Qt.AlignLeft | Qt.AlignVCenter, wk_txt)
                        cur_x += wk_w
                    if rst_txt:
                        cur_x += 5
                        p.setFont(f_sub)
                        p.setPen(QColor(*pal["muted"]))
                        p.drawText(QRectF(cur_x, 0, max(10, rect.right() - cur_x + 2), h), Qt.AlignLeft | Qt.AlignVCenter, rst_txt)

        if self._has_session_chip():
            run_n = int(self._meta.get("running_count") or 0)
            ts = float(self._meta.get("tok_s") or 0.0)
            sx = (self._rects[-1][0].right() + 3) if self._rects else x
            p.setPen(QPen(QColor(*pal["sep"]), 1))
            p.drawLine(int(sx), sep_pad, int(sx), h - sep_pad)
            sx += 6
            chip = f"● {run_n}" if run_n else ""
            if ts > 0:
                chip = (chip + " · " if chip else "") + f"{ts:.0f}/s"
            p.setFont(f_sub)
            p.setPen(QColor(*(GOOD if run_n else pal["muted"])))
            p.drawText(QRectF(sx, 0, self.width() - sx - pad + 4, h), Qt.AlignLeft | Qt.AlignVCenter, chip)

    # ---------------- 左右屏幕边缘竖条 (Token Monitor Edge Dock) ----------------

    def _paint_edge_dock(self, p, r, pal):
        self._paint_surface(p, r, 20, pal)
        x, y, w = r.left(), r.top() + 12, r.width()
        acc = pal.get("accent_solid") or pal["accent"]
        dark = bool(pal.get("dark"))

        if self._has_today_chip():
            p.setFont(self._tiny)
            p.setPen(QColor(*pal["muted"]))
            p.drawText(QRectF(x, y, w, 12), Qt.AlignCenter, "TODAY")
            p.setFont(self._bold)
            p.setPen(QColor(*pal["ink"]))
            p.drawText(QRectF(x, y + 12, w, 16), Qt.AlignCenter, fmt_tokens(self._meta.get("today_tokens") or 0))
            p.setFont(self._small)
            p.setPen(QColor(*pal["muted"]))
            p.drawText(QRectF(x, y + 28, w, 14), Qt.AlignCenter, fmt_money(self._meta.get("today_cost") or 0.0))
            y += 46

        for cell in self.cells:
            step = self._edge_cell_step(cell)
            if self._hover_id == cell["id"]:
                hl = QRectF(x + 4, y - 3, w - 8, step - 1)
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(acc[0], acc[1], acc[2], 44 if dark else 26))
                p.drawRoundedRect(hl, 12, 12)
            ring_d = 36
            ring_r = QRectF(x + (w - ring_d) / 2, y, ring_d, ring_d)
            rgb = _accent_for_cell(cell)
            self._draw_ring(
                p, ring_r, cell["frac"], rgb, cell["icon"],
                grey=cell["grey"], stroke=3.0, icon_px=14,
                kind=cell.get("kind") or cell["id"], name=cell.get("name") or "",
                inner_frac=cell.get("week_frac"), inner_rgb=self._week_ring_rgb(cell),
            )
            sub_y = y + ring_d + 2
            name_txt = self._ring_name_text(cell)
            if name_txt:
                p.setFont(self._tiny)
                p.setPen(QColor(*pal["muted"]))
                p.drawText(QRectF(x + 2, sub_y, w - 4, 12), Qt.AlignCenter, name_txt)
                sub_y += 12
            p.setFont(self._bold if not cell["grey"] else self._tiny)
            p.setPen(QColor(*(pal["grey"] if cell["grey"] else pal["ink"])))
            val = cell["reason"] if cell["grey"] else (cell["short_value"] or cell["value"])
            p.drawText(QRectF(x + 2, sub_y, w - 4, 15), Qt.AlignCenter, val)
            sub_y += 14
            if not cell["grey"] and cell.get("week_short_value"):
                p.setFont(self._tiny)
                wk_col = self._week_ring_rgb(cell) if cell.get("week_level") in ("warn", "bad") else pal["muted"]
                p.setPen(QColor(*wk_col))
                p.drawText(QRectF(x + 2, sub_y, w - 4, 12), Qt.AlignCenter, f"周 {cell['week_short_value']}")
                sub_y += 12
            rst_txt = self._edge_reset_text(cell)
            if rst_txt:
                p.setFont(self._tiny)
                p.setPen(QColor(*pal["muted"]))
                p.drawText(QRectF(x + 2, sub_y, w - 4, 13), Qt.AlignCenter, rst_txt)
            y += step

        run_n = int(self._meta.get("running_count") or 0)
        sessions = self._meta.get("sessions") or []
        if self._has_session_chip() or sessions:
            p.setFont(self._tiny)
            p.setPen(QColor(*pal["muted"]))
            p.drawText(QRectF(x, y + 2, w, 12), Qt.AlignCenter, "SESSIONS")
            p.setFont(self._bold)
            p.setPen(QColor(*(GOOD if run_n else pal["ink"])))
            p.drawText(QRectF(x, y + 14, w, 15), Qt.AlignCenter, str(run_n or len(sessions)))
            icons = " ".join((self._meta.get("active_icons") or [])[:3])
            if icons:
                p.setFont(self._small)
                p.setPen(QColor(*pal["muted"]))
                p.drawText(QRectF(x, y + 29, w, 14), Qt.AlignCenter, icons)
            y += 46

        ts = float(self._meta.get("tok_s") or 0.0)
        if ts > 0:
            p.setFont(self._tiny)
            p.setPen(QColor(*pal["muted"]))
            p.drawText(QRectF(x, y, w, 12), Qt.AlignCenter, "tok/s")
            p.setFont(self._bold)
            p.setPen(QColor(*pal["ink"]))
            p.drawText(QRectF(x, y + 12, w, 16), Qt.AlignCenter, f"{ts:.0f}")

    # ---------------- 展开液态玻璃详情浮层 (Token Monitor Popover) ----------------

    def _paint_glass_popover(self, p, pr, pal):
        import sys
        rad = 8 if (pal.get("glass") and sys.platform.startswith("win") and not self._is_edge_dock()) else 16
        self._paint_surface(p, pr, rad, pal)
        plans = self._meta.get("plans") or {}
        forecasts = self._meta.get("forecasts") or {}
        dark = bool(pal.get("dark"))
        acc = pal.get("accent_solid") or pal["accent"]

        self._link_rects = []
        y = pr.top() + 12
        for idx, cell in enumerate(self.cells):
            if idx:
                p.setPen(QPen(QColor(*pal["sep"]), 1))
                p.drawLine(int(pr.left() + 14), int(y + 2), int(pr.right() - 14), int(y + 2))
                y += 8

            bh = self._popover_provider_height(cell)
            box = QRectF(pr.left() + 10, y, pr.width() - 20, bh - 4)
            if self._hover_id == cell["id"]:
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(255, 255, 255, 16) if dark else QColor(acc[0], acc[1], acc[2], 18))
                p.drawRoundedRect(box, 10, 10)

            lx, rw = pr.left() + 16, pr.width() - 32
            rgb = pal["grey"] if cell["grey"] else provider_rgb(cell.get("kind"))
            # 标题行：矢量官方品牌图标 + 名称 · 更新时间    [Plan] [↗]
            brand_icons.paint_brand_icon(
                p, cell.get("kind") or cell["id"], QRectF(lx, y + 3, 16, 16),
                grey=cell["grey"], name=cell.get("name") or "",
            )
            p.setFont(self._bold)
            p.setPen(QColor(*(pal["grey"] if cell["grey"] else pal["ink"])))
            p.drawText(QRectF(lx + 21, y + 2, rw - 21, 18), Qt.AlignLeft | Qt.AlignVCenter, cell["short_name"])
            b_url = self._billing_url_for_cell(cell)
            right_pad = 0
            if b_url:
                lrect = QRectF(lx + rw - 18, y + 2, 18, 18)
                self._link_rects.append((lrect, b_url))
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(255, 255, 255, 22) if dark else QColor(acc[0], acc[1], acc[2], 20))
                p.drawRoundedRect(lrect, 5, 5)
                p.setFont(self._small)
                p.setPen(QColor(*pal["muted"]))
                p.drawText(lrect, Qt.AlignCenter, "↗")
                right_pad = 22
            right_bits = []
            if plans.get(cell["id"]):
                right_bits.append(str(plans[cell["id"]]))
            if cell["short_age"]:
                right_bits.append(cell["short_age"])
            if right_bits:
                p.setFont(self._small)
                p.setPen(QColor(*pal["muted"]))
                p.drawText(QRectF(lx, y + 2, rw - right_pad, 18), Qt.AlignRight | Qt.AlignVCenter, " · ".join(right_bits))
            cy = y + 24

            if cell["grey"]:
                p.setFont(self._small)
                p.setPen(QColor(*pal["grey"]))
                p.drawText(QRectF(lx, cy, rw, 16), Qt.AlignLeft | Qt.AlignVCenter, cell["reason"])
                y += bh
                continue

            rows = cell["rows"]
            if len(rows) >= 2:
                # 双列并排画前 2 个核心窗口（如 5小时 | 本周），与 Token Monitor 保持一致
                col_gap = 12
                col_w = (rw - col_gap) / 2
                for ci, row in enumerate(rows[:2]):
                    cx = lx + ci * (col_w + col_gap)
                    self._paint_pop_window(p, cx, cy, col_w, row, rgb, pal)
                cy += 42
                for row in rows[2:]:
                    self._paint_pop_window(p, lx, cy, rw, row, rgb, pal, compact=True)
                    cy += 36
            elif rows:
                self._paint_pop_window(p, lx, cy, rw, rows[0], rgb, pal)
                cy += 40

            fc = forecasts.get(cell["id"])
            if fc:
                p.setFont(self._small)
                is_warn = "用完" in fc or "耗尽" in fc
                p.setPen(QColor(*(WARN if is_warn else GOOD)))
                p.drawText(QRectF(lx, cy - 2, rw, 16), Qt.AlignLeft | Qt.AlignVCenter, fc)

            y += bh

        # ---- 活跃 / 最近会话 ----
        sessions = (self._meta.get("sessions") or [])[:3] if self.prefs.show_sessions else []
        if sessions:
            p.setPen(QPen(QColor(*pal["sep"]), 1))
            p.drawLine(int(pr.left() + 14), int(y + 2), int(pr.right() - 14), int(y + 2))
            y += 10
            lx, rw = pr.left() + 16, pr.width() - 32
            p.setFont(self._small)
            p.setPen(QColor(*pal["muted"]))
            p.drawText(QRectF(lx, y, rw, 16), Qt.AlignLeft | Qt.AlignVCenter, "会话")
            run_n = int(self._meta.get("running_count") or 0)
            if run_n:
                p.setPen(QColor(*GOOD))
                p.drawText(QRectF(lx, y, rw, 16), Qt.AlignRight | Qt.AlignVCenter, f"{run_n} 运行中")
            y += 20
            for s in sessions:
                p.setFont(self._bold if s.get("active") else self._font)
                p.setPen(QColor(*pal["ink"]))
                ico = s.get("icon") or "•"
                stitle = str(s.get("title") or "会话")
                fm = QFontMetrics(self._font)
                tok_txt = fmt_tokens(s.get("tokens") or 0) if (s.get("tokens") or 0) > 0 else ""
                tok_w = fm.horizontalAdvance(tok_txt) + 8 if tok_txt else 0
                elided = fm.elidedText(f"{ico} {stitle}", Qt.ElideRight, int(rw - tok_w))
                p.drawText(QRectF(lx, y, rw - tok_w, 16), Qt.AlignLeft | Qt.AlignVCenter, elided)
                if tok_txt:
                    p.setFont(self._bold)
                    p.drawText(QRectF(lx, y, rw, 16), Qt.AlignRight | Qt.AlignVCenter, tok_txt)

                # 第二行：元信息 + 迷你上下文条
                p.setFont(self._small)
                p.setPen(QColor(*pal["muted"]))
                ctx = s.get("ctx_pct")
                right_w = 68 if ctx is not None else 0
                meta_txt = QFontMetrics(self._small).elidedText(str(s.get("meta") or ""), Qt.ElideRight, int(rw - right_w))
                p.drawText(QRectF(lx, y + 17, rw - right_w, 15), Qt.AlignLeft | Qt.AlignVCenter, meta_txt)
                if ctx is not None:
                    frac = max(0.0, min(1.0, float(ctx) / 100.0))
                    bar_col = BAD if ctx >= 85 else (WARN if ctx >= 65 else pal["accent"])
                    self._bar(p, QRectF(lx + rw - 64, y + 22, 32, 4), frac, "none", rgb_override=bar_col)
                    p.setPen(QColor(*(bar_col if ctx >= 65 else pal["muted"])))
                    p.drawText(QRectF(lx + rw - 30, y + 17, 30, 15), Qt.AlignRight | Qt.AlignVCenter, f"{ctx:.0f}%")
                y += 38

        # ---- 底部今日 / 本月双汇总玻璃卡 ----
        if self._summary_rect is not None:
            sr = self._summary_rect
            gap = 8
            tw = (sr.width() - gap) / 2
            tiles = (
                ("今日", self._meta.get("today_tokens") or 0, self._meta.get("today_cost") or 0.0),
                ("本月", self._meta.get("month_tokens") or 0, self._meta.get("month_cost") or 0.0),
            )
            hovered = self._hover_id == "__summary__"
            for i, (label, tok, cost) in enumerate(tiles):
                tr = QRectF(sr.left() + i * (tw + gap), sr.top(), tw, sr.height())
                p.setPen(QPen(QColor(*pal["border"]), 0.9))
                if dark:
                    p.setBrush(QColor(255, 255, 255, 22 if hovered else 14))
                else:
                    p.setBrush(QColor(255, 255, 255, 210 if hovered else 160))
                p.drawRoundedRect(tr, 10, 10)
                p.setFont(self._small)
                p.setPen(QColor(*pal["muted"]))
                p.drawText(QRectF(tr.left() + 10, tr.top() + 5, tr.width() - 20, 13), Qt.AlignLeft, label)
                p.setFont(self._big)
                p.setPen(QColor(*pal["ink"]))
                p.drawText(QRectF(tr.left() + 10, tr.top() + 18, tr.width() - 20, 20), Qt.AlignLeft, fmt_tokens(tok))
                p.setFont(self._small)
                p.setPen(QColor(*pal["muted"]))
                p.drawText(QRectF(tr.left() + 10, tr.top() + 39, tr.width() - 20, 13), Qt.AlignLeft, fmt_money(cost))

    def _paint_pop_window(self, p, x, y, w, row, rgb, pal, compact=False):
        p.setFont(self._small)
        p.setPen(QColor(*pal["muted"]))
        lbl = row["label"].replace(" · 全部模型", "").replace("（CNY）", "")
        p.drawText(QRectF(x, y, w * 0.56, 15), Qt.AlignLeft | Qt.AlignVCenter, lbl)
        p.setFont(self._bold)
        p.setPen(QColor(*pal["ink"]))
        p.drawText(QRectF(x + w * 0.42, y, w * 0.58, 15), Qt.AlignRight | Qt.AlignVCenter, row["value"])
        bar_rgb = LEVEL_RGB["none"] if row["level"] == "none" else BAD if row["level"] == "bad" else (WARN if row["level"] == "warn" else rgb)
        self._bar(p, QRectF(x, y + 18, w, 5), row["frac"], row["level"], rgb_override=bar_rgb,
                  mark=row["mark"])
        sub = row["reset_short"] if self.prefs.countdown else ""
        if row["detail"]:
            sub = (sub + " · " if sub else "") + row["detail"]
        if sub:
            p.setFont(self._small)
            p.setPen(QColor(*pal["muted"]))
            elided = QFontMetrics(self._small).elidedText(sub, Qt.ElideRight, int(w))
            p.drawText(QRectF(x, y + 25, w, 14), Qt.AlignLeft | Qt.AlignVCenter, elided)

    # ---------------- 经典细条渲染（保持原有风格） ----------------

    def _paint_classic(self, p, pal):
        r = QRectF(self.rect())
        radius = 9 if self.expanded else self.height() / 2.0
        self._paint_surface(p, r, radius, pal)
        for i, (rect, cell) in enumerate(self._rects):
            if i:
                p.setPen(QPen(QColor(*pal["sep"]), 1))
                p.drawLine(int(rect.left()), 6, int(rect.left()), int(self.height() - 6))
            inner = rect.adjusted(GAP / 2, 0, -GAP / 2, 0)
            if self.expanded:
                self._paint_classic_expanded(p, inner, cell)
            else:
                self._paint_classic_collapsed(p, inner, cell)

    def _paint_classic_collapsed(self, p, r, cell):
        pal = palette()
        h = self.height()
        x = r.left()
        grey = cell["grey"]
        brand_icons.paint_brand_icon(
            p, cell.get("kind") or cell["id"], QRectF(x, (h - 13) / 2.0, 13, 13),
            grey=grey, name=cell.get("name") or "",
        )
        x += 16
        p.setFont(self._bold)
        p.setPen(QColor(*(pal["grey"] if grey else pal["accent"])))
        name = cell["short_name"]
        fb = QFontMetrics(self._bold)
        p.drawText(QRectF(x, 0, fb.horizontalAdvance(name) + 2, h), Qt.AlignVCenter | Qt.AlignLeft, name)
        x += fb.horizontalAdvance(name) + 6
        p.setFont(self._font)
        fm = QFontMetrics(self._font)
        if grey:
            p.setPen(QColor(*pal["grey"]))
            p.drawText(QRectF(x, 0, r.right() - x + 2, h), Qt.AlignVCenter | Qt.AlignLeft, cell["reason"])
            return
        p.setPen(QColor(*pal["ink"]))
        p.drawText(QRectF(x, 0, fm.horizontalAdvance(cell["value"]) + 2, h), Qt.AlignVCenter | Qt.AlignLeft,
                   cell["value"])
        x += fm.horizontalAdvance(cell["value"]) + 6
        self._bar(p, QRectF(x, h / 2 - 2.5, 34, 5), cell["frac"], cell["level"])
        x += 34
        if cell["countdown"]:
            p.setFont(self._small)
            p.setPen(QColor(*pal["muted"]))
            p.drawText(QRectF(x + 6, 0, r.right() - x, h), Qt.AlignVCenter | Qt.AlignLeft, cell["countdown"])

    def _paint_classic_expanded(self, p, r, cell):
        pal = palette()
        grey = cell["grey"]
        brand_icons.paint_brand_icon(
            p, cell.get("kind") or cell["id"], QRectF(r.left(), 7, 15, 15),
            grey=grey, name=cell.get("name") or "",
        )
        p.setFont(self._bold)
        p.setPen(QColor(*(pal["grey"] if grey else pal["accent"])))
        p.drawText(QRectF(r.left() + 19, 6, r.width() - 19, 18), Qt.AlignLeft | Qt.AlignVCenter,
                   cell["short_name"])
        y = 30
        if grey:
            p.setFont(self._font)
            p.setPen(QColor(*pal["grey"]))
            p.drawText(QRectF(r.left(), y, r.width(), 18), Qt.AlignLeft | Qt.AlignVCenter, cell["reason"])
            if cell["age"]:
                p.setFont(self._small)
                p.drawText(QRectF(r.left(), y + 18, r.width(), 16), Qt.AlignLeft | Qt.AlignVCenter,
                           "上次：" + cell["age"])
            return
        for row in cell["rows"]:
            p.setFont(self._font)
            p.setPen(QColor(*pal["muted"]))
            p.drawText(QRectF(r.left(), y, r.width(), 16), Qt.AlignLeft | Qt.AlignVCenter, row["label"])
            p.setPen(QColor(*pal["ink"]))
            p.drawText(QRectF(r.left(), y, r.width(), 16), Qt.AlignRight | Qt.AlignVCenter, row["value"])
            self._bar(p, QRectF(r.left(), y + 19, r.width(), 4), row["frac"], row["level"], mark=row["mark"])
            sub = row["reset"] if self.prefs.countdown else ""
            if row["detail"]:
                sub = (sub + "  " if sub else "") + row["detail"]
            if sub:
                p.setFont(self._small)
                p.setPen(QColor(*pal["muted"]))
                p.drawText(QRectF(r.left(), y + 25, r.width(), 14), Qt.AlignLeft | Qt.AlignVCenter, sub)
            y += ROW_H
        if cell["age"]:
            p.setFont(self._small)
            p.setPen(QColor(*pal["muted"]))
            p.drawText(QRectF(r.left(), self.height() - 18, r.width(), 14), Qt.AlignLeft | Qt.AlignVCenter,
                       cell["age"])


def strip_pos_for(screen_geo, width, offset, dock="top", height=COLLAPSED_H):
    """给定屏幕矩形 (左, 上, 宽, 高)、条宽/高、偏移与停靠位置，算窗口左上角。"""
    left, top, w, h = screen_geo
    max_x = left + max(0, w - width)
    max_y = top + max(0, h - height)
    if dock == "right":
        x = max(left, left + w - width)
        y = top + (h - height) // 2 + offset[1]
        y = max(top, min(y, max_y))
        return QPoint(int(x), int(y))
    if dock == "left":
        x = left
        y = top + (h - height) // 2 + offset[1]
        y = max(top, min(y, max_y))
        return QPoint(int(x), int(y))
    x = left + w // 2 - width // 2 + offset[0]
    y = top + offset[1]
    x = max(left, min(x, max_x))
    y = max(top, min(y, max_y))
    return QPoint(int(x), int(y))
