# -*- coding: utf-8 -*-
"""纯桌宠与日常健康陪伴界面组件：
- MiniTimerPill：桌宠头顶极简倒计时微胶囊（站立 / 护眼 / 番茄专注 / 小闹钟）
- ReminderCard：久坐 / 喝水 / 护眼 / 闹钟到点时的轻量桌面交互提醒卡（一键打卡或稍后提醒）
- WellnessHistoryChart：近 7 天 / 近 30 天健康打卡柱状图
- WellnessPage：主面板「🌿 日常」2 列 Bento 陪伴看板
"""

import os
import time

from PySide6.QtCore import QPoint, QRect, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QGuiApplication, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import (QCheckBox, QFrame, QGridLayout, QHBoxLayout, QInputDialog, QLabel, QLineEdit,
                               QProgressBar, QPushButton, QSizePolicy, QToolTip, QVBoxLayout, QWidget)

from .common import GOOD, WARN, accent_palette, get_accent_color, get_theme, is_dark_theme, palette
from .wellness import fmt_mmss

FONT_FAMILIES = ["Microsoft YaHei UI", "Microsoft YaHei", "PingFang SC", "Segoe UI"]


# ---------------------------------------------------------------------------
# 1. 桌宠头顶极简倒计时微胶囊
# ---------------------------------------------------------------------------
class MiniTimerPill(QWidget):
    """进行站立 / 护眼 / 番茄专注 / 快捷闹钟时浮在桌宠头顶的小胶囊。"""

    clicked = Signal()

    def __init__(self):
        super().__init__(None)
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        self.setCursor(Qt.PointingHandCursor)
        self._text = ""
        self._kind = "stand"
        self._frac = 1.0
        self._font = QFont()
        self._font.setFamilies(FONT_FAMILIES)
        self._font.setPixelSize(12)
        self._font.setBold(True)
        self.setToolTip("点击打开「🌿 日常」面板查看或管理倒计时")

    def set_countdown(self, text, kind="stand", frac=1.0):
        text = str(text or "").strip()
        if not text:
            if self.isVisible():
                self.hide()
            return
        self._kind = kind
        self._frac = max(0.0, min(1.0, float(frac)))
        if text != self._text:
            self._text = text
            fm = QFontMetrics(self._font)
            w = max(92, fm.horizontalAdvance(text) + 22)
            h = 26
            if self.width() != w or self.height() != h:
                self.resize(w, h)
        self.update()

    def anchor_to(self, cx, bottom_y):
        nx = int(cx - self.width() / 2)
        ny = int(bottom_y - self.height())
        sc = QGuiApplication.screenAt(QPoint(int(cx), int(bottom_y))) or QGuiApplication.primaryScreen()
        if sc is not None:
            area = sc.availableGeometry()
            nx = max(area.left() + 6, min(nx, area.right() - self.width() - 6))
            ny = max(area.top() + 6, min(ny, area.bottom() - self.height() - 6))
        if nx != self.x() or ny != self.y():
            self.move(nx, ny)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.clicked.emit()
            event.accept()

    def paintEvent(self, _event):
        if not self._text:
            return
        pal = palette()
        dark = is_dark_theme(get_theme())
        ap = accent_palette(dark=dark, color=get_accent_color())
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        r = QRectF(0.5, 0.5, self.width() - 1, self.height() - 1)
        bg = QColor(*pal["card"])
        bg.setAlpha(226 if pal.get("glass") else 242)
        p.setBrush(bg)
        p.setPen(QPen(QColor(*ap["solid"], 180), 1.2))
        p.drawRoundedRect(r, 12.5, 12.5)

        # 底部极细进度条
        bar_w = max(0.0, (self.width() - 16) * self._frac)
        if bar_w > 1.0:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(*ap["solid"], 200))
            p.drawRoundedRect(QRectF(8, self.height() - 4.0, bar_w, 2.2), 1.1, 1.1)

        p.setFont(self._font)
        p.setPen(QColor(*pal["ink"]))
        p.drawText(QRectF(0, 0, self.width(), self.height() - 2), Qt.AlignCenter, self._text)


# ---------------------------------------------------------------------------
# 2. 轻量桌面提醒互动卡（一键站立 / 一键喝水 / 稍后提醒）
# ---------------------------------------------------------------------------
class ReminderCard(QWidget):
    """健康提醒到点时浮在桌宠旁边的轻量互动卡片，45 秒后自动淡出，不抢焦点不阻塞。"""

    def __init__(self):
        super().__init__(None)
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        self.setFixedWidth(292)

        self._primary_cb = None
        self._snooze_cb = None

        outer = QVBoxLayout(self)
        outer.setContentsMargins(6, 6, 6, 6)
        self.card = QFrame()
        self.card.setObjectName("remCard")
        outer.addWidget(self.card)

        lay = QVBoxLayout(self.card)
        lay.setContentsMargins(14, 12, 14, 12)
        lay.setSpacing(8)

        head = QHBoxLayout()
        head.setSpacing(6)
        self.title_lbl = QLabel("")
        self.title_lbl.setObjectName("remTitle")
        head.addWidget(self.title_lbl, 1)
        self.close_btn = QPushButton("×")
        self.close_btn.setObjectName("remClose")
        self.close_btn.setFixedSize(22, 22)
        self.close_btn.setCursor(Qt.PointingHandCursor)
        self.close_btn.clicked.connect(self.dismiss)
        head.addWidget(self.close_btn)
        lay.addLayout(head)

        self.body_lbl = QLabel("")
        self.body_lbl.setObjectName("remBody")
        self.body_lbl.setWordWrap(True)
        lay.addWidget(self.body_lbl)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(6)
        self.primary_btn = QPushButton("")
        self.primary_btn.setObjectName("remPrimary")
        self.primary_btn.setCursor(Qt.PointingHandCursor)
        self.primary_btn.clicked.connect(self._on_primary)
        btn_row.addWidget(self.primary_btn, 1)

        self.snooze_btn = QPushButton("稍后")
        self.snooze_btn.setObjectName("remSnooze")
        self.snooze_btn.setCursor(Qt.PointingHandCursor)
        self.snooze_btn.clicked.connect(self._on_snooze)
        btn_row.addWidget(self.snooze_btn)
        lay.addLayout(btn_row)

        self._auto_hide = QTimer(self)
        self._auto_hide.setSingleShot(True)
        self._auto_hide.timeout.connect(self.dismiss)
        self.apply_theme()

    @staticmethod
    def _css_color(c, alpha=None):
        if alpha is not None:
            return f"rgba({c[0]}, {c[1]}, {c[2]}, {alpha})"
        if len(c) >= 4:
            return f"rgba({c[0]}, {c[1]}, {c[2]}, {c[3]})"
        return f"rgb({c[0]}, {c[1]}, {c[2]})"

    def apply_theme(self, _theme=None):
        pal = palette()
        dark = is_dark_theme(get_theme())
        ap = accent_palette(dark=dark, color=get_accent_color())
        bg = pal["card"]
        ink = pal["ink"]
        sub = pal["muted"]
        border = pal["border"]
        sr, sg, sb = ap["solid"]
        ir, ig, ib = ap["ink_on_solid"]
        btn_bg_css = self._css_color(pal["box"])
        btn_bd_css = self._css_color(pal["border"])
        if pal.get("glass"):
            snooze_hover = "rgba(255, 255, 255, 42)" if dark else "rgba(255, 255, 255, 185)"
        else:
            snooze_hover = f"rgba({sr}, {sg}, {sb}, {46 if dark else 28})"
        close_hover_a = min(90, border[3]) if len(border) >= 4 else 90
        self.setStyleSheet(f"""
            QWidget {{ font-family: "Microsoft YaHei UI", "Microsoft YaHei", "Segoe UI"; }}
            #remCard {{
                background: rgba({bg[0]}, {bg[1]}, {bg[2]}, {232 if pal.get("glass") else 248});
                border: 1.5px solid rgba({sr}, {sg}, {sb}, 190);
                border-radius: 14px;
            }}
            #remTitle {{ color: rgb({ink[0]}, {ink[1]}, {ink[2]}); font-size: 13px; font-weight: 700; }}
            #remBody {{ color: rgb({sub[0]}, {sub[1]}, {sub[2]}); font-size: 12px; }}
            #remPrimary {{
                background: rgb({sr}, {sg}, {sb});
                color: rgb({ir}, {ig}, {ib});
                border: none;
                border-radius: 8px;
                padding: 6px 10px;
                font-size: 12px;
                font-weight: 700;
            }}
            #remPrimary:hover {{ background: rgba({sr}, {sg}, {sb}, 225); }}
            #remSnooze {{
                background: {btn_bg_css};
                color: rgb({ink[0]}, {ink[1]}, {ink[2]});
                border: 1px solid {btn_bd_css};
                border-radius: 8px;
                padding: 6px 10px;
                font-size: 12px;
            }}
            #remSnooze:hover {{ background: {snooze_hover}; }}
            #remClose {{
                background: transparent;
                color: rgb({sub[0]}, {sub[1]}, {sub[2]});
                border: none;
                border-radius: 6px;
                font-size: 15px;
                font-weight: 700;
            }}
            #remClose:hover {{ background: rgba({border[0]}, {border[1]}, {border[2]}, {close_hover_a}); }}
        """)

    def show_reminder(self, title, body, primary_text, primary_cb, snooze_text="", snooze_cb=None,
                      anchor_rect=None, timeout_ms=45000):
        self.apply_theme()
        self.title_lbl.setText(title)
        self.body_lbl.setText(body)
        self._primary_cb = primary_cb
        self._snooze_cb = snooze_cb
        self.primary_btn.setText(primary_text)
        if snooze_text and callable(snooze_cb):
            self.snooze_btn.setText(snooze_text)
            self.snooze_btn.show()
        else:
            self.snooze_btn.hide()
        self.adjustSize()
        self._place_near(anchor_rect)
        self.show()
        self.raise_()
        self._auto_hide.start(max(5000, int(timeout_ms)))

    def _place_near(self, rect):
        pt = rect.center() if rect is not None else QPoint(600, 600)
        sc = QGuiApplication.screenAt(pt) or QGuiApplication.primaryScreen()
        area = sc.availableGeometry() if sc is not None else QRect(0, 0, 1920, 1080)
        w, h = self.width(), self.height()
        if rect is not None:
            x = rect.center().x() - w // 2
            y = rect.top() - h - 10
            if y < area.top() + 44:
                y = rect.bottom() + 10
        else:
            x = area.right() - w - 24
            y = area.bottom() - h - 48
        x = max(area.left() + 8, min(x, area.right() - w - 8))
        y = max(area.top() + 44, min(y, area.bottom() - h - 8))
        self.move(int(x), int(y))

    def _on_primary(self):
        cb = self._primary_cb
        self.dismiss()
        if callable(cb):
            cb()

    def _on_snooze(self):
        cb = self._snooze_cb
        self.dismiss()
        if callable(cb):
            cb()

    def dismiss(self):
        self._auto_hide.stop()
        self._primary_cb = None
        self._snooze_cb = None
        self.hide()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            self.dismiss()
        else:
            super().keyPressEvent(event)


# ---------------------------------------------------------------------------
# 3. 近期健康打卡趋势柱状图
# ---------------------------------------------------------------------------
class WellnessHistoryChart(QWidget):
    """绘制近 7 天 / 近 30 天的喝水杯数、站立分钟数或专注分钟数柱状图。"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumHeight(112)
        self.setMouseTracking(True)
        self._rows = []
        self._metric = "water"  # water | stand | focus
        self._goal = 8
        self._bar_rects = []

    def set_data(self, rows, metric="water", goal=8):
        self._rows = list(rows or [])
        self._metric = metric
        self._goal = max(1, int(goal or 1))
        self.update()

    def _val(self, row):
        if self._metric == "water":
            return int(row.get("water_cups", 0) or 0)
        if self._metric == "stand":
            return round((row.get("stand_sec", 0) or 0) / 60.0, 1)
        return int(row.get("focus_min", 0) or 0)

    def _unit(self):
        if self._metric == "water":
            return "杯"
        return "分钟"

    def paintEvent(self, _event):
        pal = palette()
        dark = is_dark_theme(get_theme())
        ap = accent_palette(dark=dark, color=get_accent_color())
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        w, h = self.width(), self.height()
        rows = self._rows
        self._bar_rects = []
        if not rows:
            p.setPen(QColor(*pal["muted"]))
            p.drawText(QRectF(0, 0, w, h), Qt.AlignCenter, "还没有打卡记录，点一下喝水或站立开始吧~")
            return

        vals = [self._val(r) for r in rows]
        max_v = max(max(vals or [0]), self._goal if self._metric == "water" else 10, 1)
        pad_l, pad_r, pad_t, pad_b = 6, 6, 14, 20
        plot_w = max(20, w - pad_l - pad_r)
        plot_h = max(20, h - pad_t - pad_b)
        n = len(rows)
        slot = plot_w / n
        bar_w = max(4.0, min(28.0, slot * 0.62))

        # 达标参考虚线（饮水模式）
        if self._metric == "water" and self._goal > 0:
            gy = pad_t + plot_h * (1.0 - min(1.0, self._goal / max_v))
            pen = QPen(QColor(*ap["solid"], 95), 1.0, Qt.DashLine)
            p.setPen(pen)
            p.drawLine(int(pad_l), int(gy), int(w - pad_r), int(gy))

        font = QFont()
        font.setFamilies(FONT_FAMILIES)
        font.setPixelSize(10)
        p.setFont(font)

        step_label = 1 if n <= 7 else max(1, n // 6)
        sr, sg, sb = ap["solid"]
        for i, (row, val) in enumerate(zip(rows, vals)):
            cx = pad_l + (i + 0.5) * slot
            bh = (val / max_v) * plot_h if val > 0 else 2.5
            bx = cx - bar_w / 2.0
            by = pad_t + plot_h - bh
            rect = QRectF(bx, by, bar_w, bh)
            self._bar_rects.append((rect.adjusted(-2, -16, 2, 16), row, val))
            if val <= 0:
                col = QColor(*pal["border"][:3], 110)
            elif self._metric == "water" and val >= self._goal:
                col = QColor(*GOOD, 225)
            else:
                col = QColor(sr, sg, sb, 220 if i == n - 1 else 168)
            p.setPen(Qt.NoPen)
            p.setBrush(col)
            rad = min(4.0, bar_w / 2.0)
            p.drawRoundedRect(rect, rad, rad)

            if i % step_label == 0 or i == n - 1:
                p.setPen(QColor(*pal["muted"]))
                p.drawText(QRectF(cx - 22, h - pad_b + 3, 44, 15), Qt.AlignCenter, row.get("label", ""))

    def mouseMoveEvent(self, event):
        pos = event.position()
        for rect, row, val in self._bar_rects:
            if rect.contains(pos):
                unit = self._unit()
                txt = (
                    f"{row.get('day', '')}\n"
                    f"💧 喝水：{row.get('water_cups', 0)} 杯（{row.get('water_ml', 0)} ml）\n"
                    f"🧍 站立：{row.get('stand_count', 0)} 次（{round((row.get('stand_sec', 0) or 0) / 60.0, 1)} 分钟）\n"
                    f"🍅 专注：{row.get('focus_count', 0)} 次（{row.get('focus_min', 0)} 分钟）\n"
                    f"👀 护眼：{row.get('eye_count', 0)} 次 · ✅ 待办：{row.get('todos_done', 0)} 项"
                )
                QToolTip.showText(event.globalPosition().toPoint(), txt, self)
                return
        QToolTip.hideText()


# ---------------------------------------------------------------------------
# 4. 主面板「🌿 日常」2 列 Bento 陪伴与健康页面
# ---------------------------------------------------------------------------
class WellnessPage(QWidget):
    """面向所有用户（纯桌宠模式默认首页 / AI 模式独立标签页）的健康陪伴看板。"""

    def __init__(self, pet, on_open_settings=None, parent=None):
        super().__init__(parent)
        self.pet = pet
        self._on_open_settings = on_open_settings
        self._wide = False
        self._chart_metric = "water"
        self._chart_days = 7
        self._todo_sig = None

        from .panel import make_box, make_label
        self._make_box = make_box
        self._make_label = make_label

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(8)

        # ---- 顶部模式提示横幅（纯桌宠可一键开 AI，AI 模式可快速去提醒设置） ----
        head_row = QHBoxLayout()
        head_row.setSpacing(6)
        self.summary_chip = make_label("🌿 今日陪伴", "chip")
        head_row.addWidget(self.summary_chip)
        self.streak_chip = make_label("🔥 连续 0 天", "chip")
        head_row.addWidget(self.streak_chip)
        head_row.addStretch(1)
        self.cfg_btn = QPushButton("⚙ 提醒设置")
        self.cfg_btn.setObjectName("smallBtn")
        self.cfg_btn.setCursor(Qt.PointingHandCursor)
        self.cfg_btn.clicked.connect(lambda: self._on_open_settings() if callable(self._on_open_settings) else None)
        head_row.addWidget(self.cfg_btn)
        root.addLayout(head_row)

        # ---- 响应式 2 列 Bento 容器 ----
        self.bento_grid = QGridLayout()
        self.bento_grid.setContentsMargins(0, 0, 0, 0)
        self.bento_grid.setHorizontalSpacing(8)
        self.bento_grid.setVerticalSpacing(8)
        root.addLayout(self.bento_grid)

        # 卡片 1：今日喝水
        self.water_card = self._build_water_card()
        # 卡片 2：久坐与站立倒计时
        self.stand_card = self._build_stand_card()
        # 卡片 3：番茄专注 + 快捷小闹钟 + 护眼 + 下班倒计时
        self.timer_card = self._build_timers_card()
        # 卡片 4：亲密度与互动（可开关隐藏）
        self.bond_card = self._build_bond_card()
        # 卡片 5：今日待办小清单
        self.todo_card = self._build_todo_card()
        # 卡片 6：历史趋势图
        self.history_card = self._build_history_card()

        self._layout_bento()
        root.addStretch(1)

    def _btn(self, text, slot, obj_name="smallBtn"):
        b = QPushButton(text)
        b.setObjectName(obj_name)
        b.setCursor(Qt.PointingHandCursor)
        b.clicked.connect(lambda _=False: slot())
        return b

    def _call(self, name, *args):
        fn = getattr(self.pet, name, None)
        if callable(fn):
            res = fn(*args)
            self.refresh()
            return res
        return None

    # ---- 构建各卡片 ----
    def _build_water_card(self):
        box, lay = self._make_box()
        top = QHBoxLayout()
        top.addWidget(self._make_label("💧 今日喝水", "h"))
        top.addStretch(1)
        self.water_next_lbl = self._make_label("", "tiny")
        top.addWidget(self.water_next_lbl)
        lay.addLayout(top)

        self.water_big = self._make_label("0 / 8 杯", "big")
        lay.addWidget(self.water_big)
        self.water_sub = self._make_label("0 ml · 每次 250 ml", "tiny")
        lay.addWidget(self.water_sub)

        self.water_bar = QProgressBar()
        self.water_bar.setRange(0, 100)
        self.water_bar.setTextVisible(False)
        self.water_bar.setFixedHeight(8)
        lay.addWidget(self.water_bar)

        row = QHBoxLayout()
        row.setSpacing(6)
        self.water_add_btn = self._btn("💧 喝了一杯 (+1)", lambda: self._call("log_water", 1), "choicePill")
        self.water_add_btn.setCheckable(True)
        self.water_add_btn.setChecked(True)
        row.addWidget(self.water_add_btn, 1)
        self.water_undo_btn = self._btn("-1", lambda: self._call("log_water", -1))
        self.water_undo_btn.setToolTip("撤回误点的一杯")
        row.addWidget(self.water_undo_btn)
        lay.addLayout(row)
        return box

    def _build_stand_card(self):
        box, lay = self._make_box()
        top = QHBoxLayout()
        top.addWidget(self._make_label("🧍 久坐与站立", "h"))
        top.addStretch(1)
        self.sit_stat_lbl = self._make_label("", "tiny")
        top.addWidget(self.sit_stat_lbl)
        lay.addLayout(top)

        self.stand_big = self._make_label("待机中", "big")
        lay.addWidget(self.stand_big)
        self.stand_sub = self._make_label("今日站立 0 次 · 共 0 分钟", "tiny")
        lay.addWidget(self.stand_sub)

        self.stand_bar = QProgressBar()
        self.stand_bar.setRange(0, 100)
        self.stand_bar.setTextVisible(False)
        self.stand_bar.setFixedHeight(8)
        lay.addWidget(self.stand_bar)

        row = QHBoxLayout()
        row.setSpacing(6)
        self.stand_start_btn = self._btn("🧍 开始站立", lambda: self._call("start_stand"), "choicePill")
        self.stand_start_btn.setCheckable(True)
        self.stand_start_btn.setChecked(True)
        row.addWidget(self.stand_start_btn, 1)

        self.stand_pause_btn = self._btn("⏸ 暂停", lambda: self._call("toggle_pause_stand"))
        self.stand_done_btn = self._btn("✓ 完成", lambda: self._call("complete_stand", True))
        self.stand_cancel_btn = self._btn("取消", lambda: self._call("cancel_stand"))
        for b in (self.stand_pause_btn, self.stand_done_btn, self.stand_cancel_btn):
            b.hide()
            row.addWidget(b)
        lay.addLayout(row)
        return box

    def _build_timers_card(self):
        box, lay = self._make_box()
        lay.addWidget(self._make_label("🍅 专注 · 护眼 · 定时", "h"))

        # 番茄专注行
        f_row = QHBoxLayout()
        f_row.setSpacing(5)
        f_row.addWidget(self._make_label("番茄", "tiny"))
        for mins in (25, 45, 60):
            f_row.addWidget(self._btn(f"{mins}分", lambda m=mins: self._call("start_focus", m)))
        self.focus_stop_btn = self._btn("停止", lambda: self._call("stop_focus"))
        self.focus_stop_btn.hide()
        f_row.addWidget(self.focus_stop_btn)
        f_row.addStretch(1)
        self.focus_now_lbl = self._make_label("", "tiny")
        f_row.addWidget(self.focus_now_lbl)
        lay.addLayout(f_row)

        # 快捷小闹钟行
        a_row = QHBoxLayout()
        a_row.setSpacing(5)
        a_row.addWidget(self._make_label("闹钟", "tiny"))
        for mins in (5, 15, 30):
            a_row.addWidget(self._btn(f"{mins}分", lambda m=mins: self._call("start_quick_alarm", m, f"{m} 分钟定时")))
        a_row.addWidget(self._btn("自定义", self._prompt_custom_alarm))
        self.alarm_cancel_btn = self._btn("取消", lambda: self._call("cancel_quick_alarm"))
        self.alarm_cancel_btn.hide()
        a_row.addWidget(self.alarm_cancel_btn)
        a_row.addStretch(1)
        self.alarm_now_lbl = self._make_label("", "tiny")
        a_row.addWidget(self.alarm_now_lbl)
        lay.addLayout(a_row)

        # 护眼 + 下班倒计时行
        e_row = QHBoxLayout()
        e_row.setSpacing(6)
        self.eye_btn = self._btn("👀 护眼远眺 (20秒)", lambda: self._call("start_eye_rest"))
        e_row.addWidget(self.eye_btn)
        self.eye_stat_lbl = self._make_label("今日 0 次", "tiny")
        e_row.addWidget(self.eye_stat_lbl)
        e_row.addStretch(1)
        self.offwork_lbl = self._make_label("", "chip")
        self.offwork_lbl.hide()
        e_row.addWidget(self.offwork_lbl)
        lay.addLayout(e_row)
        return box

    def _build_bond_card(self):
        box, lay = self._make_box()
        top = QHBoxLayout()
        top.setSpacing(10)
        self.bond_avatar = QLabel()
        self.bond_avatar.setFixedSize(46, 46)
        self.bond_avatar.setAlignment(Qt.AlignCenter)
        top.addWidget(self.bond_avatar)

        col = QVBoxLayout()
        col.setSpacing(2)
        t_row = QHBoxLayout()
        t_row.setSpacing(6)
        self.bond_title_lbl = self._make_label("Lv.1 初次见面", "h")
        t_row.addWidget(self.bond_title_lbl)
        self.bond_mood_lbl = self._make_label("🙂 悠闲待机", "chip")
        t_row.addWidget(self.bond_mood_lbl)
        t_row.addStretch(1)
        col.addLayout(t_row)

        self.bond_sub_lbl = self._make_label("已一起陪伴第 1 天 · 亲密度 0 / 60", "tiny")
        col.addWidget(self.bond_sub_lbl)
        top.addLayout(col, 1)
        lay.addLayout(top)

        self.bond_bar = QProgressBar()
        self.bond_bar.setRange(0, 100)
        self.bond_bar.setTextVisible(False)
        self.bond_bar.setFixedHeight(7)
        lay.addWidget(self.bond_bar)

        act_row = QHBoxLayout()
        act_row.setSpacing(6)
        self.pat_btn = self._btn("✋ 摸摸头", lambda: self._call("pat_pet_interactive"))
        act_row.addWidget(self.pat_btn, 1)
        self.feed_btn = self._btn("🍰 投喂小点心 (3/3)", lambda: self._call("feed_pet_snack"))
        act_row.addWidget(self.feed_btn, 1)
        lay.addLayout(act_row)
        return box

    def _build_todo_card(self):
        box, lay = self._make_box()
        top = QHBoxLayout()
        top.addWidget(self._make_label("📝 今日待办", "h"))
        top.addStretch(1)
        self.todo_stat_lbl = self._make_label("今日完成 0 项", "tiny")
        top.addWidget(self.todo_stat_lbl)
        self.todo_clear_btn = self._btn("清理已完成", lambda: self._call("clear_done_todos"))
        top.addWidget(self.todo_clear_btn)
        lay.addLayout(top)

        add_row = QHBoxLayout()
        add_row.setSpacing(6)
        self.todo_input = QLineEdit()
        self.todo_input.setPlaceholderText("输入一件今天想完成的小事，按回车添加…")
        self.todo_input.returnPressed.connect(self._on_add_todo)
        add_row.addWidget(self.todo_input, 1)
        add_row.addWidget(self._btn("＋ 添加", self._on_add_todo))
        lay.addLayout(add_row)

        self.todo_list_lay = QVBoxLayout()
        self.todo_list_lay.setContentsMargins(0, 2, 0, 0)
        self.todo_list_lay.setSpacing(4)
        lay.addLayout(self.todo_list_lay)
        return box

    def _build_history_card(self):
        box, lay = self._make_box()
        top = QHBoxLayout()
        top.setSpacing(5)
        top.addWidget(self._make_label("📊 每日打卡记录", "h"))
        top.addStretch(1)
        self._metric_btns = {}
        for mk, label in (("water", "喝水"), ("stand", "站立"), ("focus", "专注")):
            b = QPushButton(label)
            b.setObjectName("choicePill")
            b.setCheckable(True)
            b.setChecked(mk == self._chart_metric)
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda _=False, k=mk: self._set_chart_metric(k))
            self._metric_btns[mk] = b
            top.addWidget(b)
        self._range_btns = {}
        for days, label in ((7, "7天"), (30, "30天")):
            b = QPushButton(label)
            b.setObjectName("choicePill")
            b.setCheckable(True)
            b.setChecked(days == self._chart_days)
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda _=False, d=days: self._set_chart_days(d))
            self._range_btns[days] = b
            top.addWidget(b)
        lay.addLayout(top)

        self.history_chart = WellnessHistoryChart()
        lay.addWidget(self.history_chart)
        self.history_summary = self._make_label("", "tiny")
        lay.addWidget(self.history_summary)
        return box

    def _prompt_custom_alarm(self):
        mins, ok = QInputDialog.getInt(self, "自定义倒计时", "倒计时分钟数（1–360）：", 10, 1, 360)
        if not ok:
            return
        label, ok2 = QInputDialog.getText(self, "提醒备注（可选）", "到点时想提醒自己什么？", text=f"{mins} 分钟提醒")
        if not ok2:
            return
        self._call("start_quick_alarm", mins, label.strip())

    def _on_add_todo(self):
        txt = self.todo_input.text().strip()
        if not txt:
            return
        self.todo_input.clear()
        self._call("add_todo_item", txt)

    def _set_chart_metric(self, metric):
        self._chart_metric = metric
        for k, b in self._metric_btns.items():
            b.setChecked(k == metric)
        self.refresh()

    def _set_chart_days(self, days):
        self._chart_days = days
        for d, b in self._range_btns.items():
            b.setChecked(d == days)
        self.refresh()

    def set_wide(self, wide):
        w = bool(wide)
        if w != self._wide:
            self._wide = w
            self._layout_bento()

    def _layout_bento(self):
        while self.bento_grid.count():
            self.bento_grid.takeAt(0)
        bond_vis = bool(self._wellness().prefs.get("bond_enabled", True)) if self._wellness() else True
        self.bond_card.setVisible(bond_vis)
        if self._wide:
            self.bento_grid.addWidget(self.water_card, 0, 0)
            self.bento_grid.addWidget(self.stand_card, 0, 1)
            if bond_vis:
                self.bento_grid.addWidget(self.timer_card, 1, 0)
                self.bento_grid.addWidget(self.bond_card, 1, 1)
            else:
                self.bento_grid.addWidget(self.timer_card, 1, 0, 1, 2)
            self.bento_grid.addWidget(self.todo_card, 2, 0)
            self.bento_grid.addWidget(self.history_card, 2, 1)
            self.bento_grid.setColumnStretch(0, 1)
            self.bento_grid.setColumnStretch(1, 1)
        else:
            row = 0
            for card in (self.water_card, self.stand_card, self.timer_card,
                         self.bond_card if bond_vis else None, self.todo_card, self.history_card):
                if card is None:
                    continue
                self.bento_grid.addWidget(card, row, 0)
                row += 1
            self.bento_grid.setColumnStretch(0, 1)
            self.bento_grid.setColumnStretch(1, 0)

    def _wellness(self):
        return getattr(self.pet, "wellness", None)

    def _refresh_avatar(self):
        anim = getattr(self.pet, "anim", None)
        if anim is None:
            return
        try:
            path = anim.resolve_path("06_idle.gif") if hasattr(anim, "resolve_path") else ""
            mtime = os.path.getmtime(path) if path and os.path.isfile(path) else 0.0
            key = (path, mtime)
            if getattr(self, "_avatar_key", None) == key and self.bond_avatar.pixmap() and not self.bond_avatar.pixmap().isNull():
                return
            pix = QPixmap(path) if path and os.path.isfile(path) else anim.frame()
            if not pix.isNull():
                self._avatar_key = key
                self.bond_avatar.setPixmap(pix.scaled(44, 44, Qt.KeepAspectRatio, Qt.FastTransformation))
        except Exception:
            pass

    def _rebuild_todos(self, todos):
        sig = tuple((t["id"], t["text"], bool(t["done"])) for t in todos)
        if sig == self._todo_sig:
            return
        self._todo_sig = sig
        while self.todo_list_lay.count():
            item = self.todo_list_lay.takeAt(0)
            w = item.widget()
            if w is not None:
                w.setParent(None)
                w.deleteLater()
        if not todos:
            self.todo_list_lay.addWidget(self._make_label("暂无待办，添一条小目标，完成时桌宠会夸你哦~", "tiny", wrap=True))
            return
        for item in todos[:12]:
            row_w = QWidget()
            rl = QHBoxLayout(row_w)
            rl.setContentsMargins(0, 0, 0, 0)
            rl.setSpacing(6)
            chk = QCheckBox(item["text"])
            chk.setChecked(bool(item["done"]))
            if item["done"]:
                f = chk.font()
                f.setStrikeOut(True)
                chk.setFont(f)
            tid = item["id"]
            chk.clicked.connect(lambda _=False, i=tid: self._call("toggle_todo_item", i))
            rl.addWidget(chk, 1)
            del_b = self._btn("×", lambda i=tid: self._call("delete_todo_item", i))
            del_b.setFixedSize(22, 22)
            rl.addWidget(del_b)
            self.todo_list_lay.addWidget(row_w)

    def refresh(self):
        w = self._wellness()
        if w is None:
            return
        now = time.time()
        rec = w.today_record(now)
        prefs = w.prefs

        # 顶部汇总
        ai_on = bool(getattr(self.pet, "ai_mode_on", True))
        self.summary_chip.setText("🐾 纯桌宠陪伴模式" if not ai_on else "🌿 日常与健康陪伴")
        streak = w.streak_days(now)
        self.streak_chip.setText(f"🔥 连续打卡 {streak} 天")

        # 1. 喝水卡片
        cups = rec["water_cups"]
        goal = prefs["water_goal_cups"]
        cup_ml = prefs["water_cup_ml"]
        self.water_big.setText(f"{cups} / {goal} 杯")
        self.water_sub.setText(f"今日已喝 {rec['water_ml']} ml（每杯 {cup_ml} ml）")
        self.water_bar.setValue(min(100, int(cups * 100 / max(1, goal))))
        self.water_add_btn.setChecked(True)
        self.water_undo_btn.setEnabled(cups > 0)
        nw = w.next_water_in_sec(now)
        self.water_next_lbl.setText(f"下次提醒 {fmt_mmss(nw)}" if nw is not None else "提醒已关")

        # 2. 久坐与站立卡片
        stand_min_today = round(rec["stand_sec"] / 60.0, 1)
        self.stand_sub.setText(f"今日站立 {rec['stand_count']} 次 · 共 {stand_min_today:g} 分钟")
        amb = getattr(self.pet, "ambient", None)
        sat_min = amb.sitting_minutes() if amb is not None else 0
        ns = w.next_sit_in_sec(now)
        if prefs["sit_enabled"]:
            self.sit_stat_lbl.setText(f"已连坐 {sat_min} 分 · 下次 {fmt_mmss(ns)}" if ns is not None else f"已连坐 {sat_min} 分")
        else:
            self.sit_stat_lbl.setText("久坐提醒已关")

        if w.stand_state in ("running", "paused"):
            rem = w.stand_remaining_sec(now)
            tot = max(1, w._stand_total_s)
            pct = max(0, min(100, int((tot - rem) * 100 / tot)))
            self.stand_big.setText(f"{'⏸ ' if w.stand_state == 'paused' else '🧍 '}{fmt_mmss(rem)}")
            self.stand_bar.setValue(pct)
            self.stand_start_btn.hide()
            self.stand_pause_btn.setText("▶ 继续" if w.stand_state == "paused" else "⏸ 暂停")
            self.stand_pause_btn.show()
            self.stand_done_btn.show()
            self.stand_cancel_btn.show()
        else:
            self.stand_big.setText(f"站立 {prefs['stand_target_min']} 分钟")
            self.stand_bar.setValue(0)
            self.stand_start_btn.setText(f"🧍 开始站立（{prefs['stand_target_min']}分）")
            self.stand_start_btn.setChecked(True)
            self.stand_start_btn.show()
            self.stand_pause_btn.hide()
            self.stand_done_btn.hide()
            self.stand_cancel_btn.hide()

        # 3. 番茄 / 闹钟 / 护眼 / 下班
        focus_on = bool(getattr(self.pet, "focus_on", False))
        self.focus_stop_btn.setVisible(focus_on)
        if focus_on and callable(getattr(self.pet, "focus_left_text", None)):
            self.focus_now_lbl.setText(self.pet.focus_left_text().strip("（）"))
        else:
            self.focus_now_lbl.setText(f"今日 {rec['focus_count']} 个（{rec['focus_min']}分）")

        alarm_on = w.alarm_state == "running"
        self.alarm_cancel_btn.setVisible(alarm_on)
        self.alarm_now_lbl.setText(f"{w.alarm_label} · {fmt_mmss(w.alarm_remaining_sec(now))}" if alarm_on else "未运行")

        if w.eye_state == "running":
            self.eye_btn.setText(f"👀 远眺中 {fmt_mmss(w.eye_remaining_sec(now))}")
        else:
            self.eye_btn.setText(f"👀 护眼远眺（{prefs['eye_rest_sec']}秒）")
        self.eye_stat_lbl.setText(f"今日 {rec['eye_count']} 次")

        off_rem = w.offwork_remaining_sec(now)
        if off_rem is not None:
            if off_rem <= 0:
                self.offwork_lbl.setText(f"🎉 已到下班时间（{prefs['offwork_time']}）")
            else:
                h, m = off_rem // 3600, (off_rem % 3600) // 60
                self.offwork_lbl.setText(f"🌇 距下班 {h}小时{m}分" if h else f"🌇 距下班 {m}分钟")
            self.offwork_lbl.show()
        else:
            self.offwork_lbl.hide()

        # 4. 亲密度卡片
        bond = w.bond_status(now)
        if (not self.bond_card.isHidden()) != bond["enabled"]:
            self._layout_bento()
        if bond["enabled"]:
            self._refresh_avatar()
            self.bond_title_lbl.setText(f"Lv.{bond['level']} {bond['title']}")
            self.bond_mood_lbl.setText(bond["mood"])
            if bond["next_xp"] > bond["xp"]:
                self.bond_sub_lbl.setText(f"已相伴第 {bond['days_together']} 天 · 亲密度 {bond['xp']} / {bond['next_xp']}")
            else:
                self.bond_sub_lbl.setText(f"已相伴第 {bond['days_together']} 天 · 亲密度 {bond['xp']}（满级）")
            self.bond_bar.setValue(int(bond["frac"] * 100))
            self.feed_btn.setText(f"🍰 投喂小点心 ({bond['feeds_left']}/{bond['feeds_max']})")
            self.feed_btn.setEnabled(bond["feeds_left"] > 0)

        # 5. 今日待办
        self.todo_stat_lbl.setText(f"今日完成 {rec['todos_done']} 项")
        has_done = any(t.get("done") for t in w.todos)
        self.todo_clear_btn.setVisible(has_done)
        self._rebuild_todos(w.todos)

        # 6. 历史趋势图
        rows = w.recent_days(self._chart_days, now=now)
        self.history_chart.set_data(rows, metric=self._chart_metric, goal=goal)
        tot_cups = sum(r["water_cups"] for r in rows)
        tot_stand = sum(r["stand_count"] for r in rows)
        tot_stand_min = round(sum(r["stand_sec"] for r in rows) / 60.0, 1)
        tot_focus = sum(r["focus_min"] for r in rows)
        self.history_summary.setText(
            f"近 {self._chart_days} 天累计：💧 {tot_cups} 杯 · 🧍 站立 {tot_stand} 次（{tot_stand_min:g} 分）· 🍅 专注 {tot_focus} 分"
        )
