# -*- coding: utf-8 -*-
"""绘制角色气泡及每轮用量提示。

单独一个透明窗口，鼠标点不到它，只负责显示文字。
主文字下面还能挂一行灰色小字，比如这一轮花了多少。
"""

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QCursor, QFont, QFontMetrics, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QWidget

PAD_X = 14
PAD_Y = 9
TAIL_H = 9
RADIUS = 12
MAX_W = 300
MIN_W = 46
SUB_GAP = 6
MIN_READ_MS = 5000
MAX_READ_MS = 14000
HOVER_HOLD_MS = 1500


def reading_duration_ms(text, sub="", base_ms=0):
    """按文字长度计算舒适阅读时长（5s ~ 14s），短消息不闪退、长消息看得完。"""
    n = len((text or "").strip()) + len((sub or "").strip())
    auto = max(MIN_READ_MS, min(MAX_READ_MS, 4800 + n * 135))
    return max(int(base_ms or 0), auto)


class Bubble(QWidget):
    def __init__(self, parent=None):
        super().__init__(None)
        self.setWindowFlags(
            Qt.FramelessWindowHint
            | Qt.WindowStaysOnTopHint
            | Qt.Tool
            | Qt.WindowTransparentForInput
        )
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)

        self.text = ""
        self.lines = []
        self.sub = ""
        self.sub_lines = []
        self._font = QFont()
        self._font.setFamilies(["Microsoft YaHei UI", "Microsoft YaHei", "PingFang SC", "Segoe UI"])
        self._font.setPixelSize(14)
        self._sub_font = QFont(self._font)
        self._sub_font.setPixelSize(12)
        self._line_h = 18
        self._sub_h = 16
        self._last_duration_ms = 0

        self._hide_timer = QTimer(self)
        self._hide_timer.setSingleShot(True)
        self._hide_timer.timeout.connect(self._on_timeout)

    def _is_hovered(self, cursor_pos=None):
        pos = cursor_pos if cursor_pos is not None else QCursor.pos()
        return self.isVisible() and self.frameGeometry().contains(pos)

    def _on_timeout(self):
        # 保持鼠标穿透不挡点击，同时指针停在气泡上时暂不消失，方便慢慢读完
        if self._is_hovered():
            self._hide_timer.start(HOVER_HOLD_MS)
            return
        self.hide()

    # ------------------------------------------------------------------
    def say(self, text, duration_ms=5200, sub=None):
        text = (text or "").strip()
        if not text:
            self.dismiss()
            return
        if len(text) > 120:
            text = text[:117] + "…"
        self.text = text
        self.sub = (sub or "").strip()
        self._layout_text()
        self.update()
        self.show()
        self.raise_()
        if duration_ms > 0:
            dur = reading_duration_ms(self.text, self.sub, base_ms=duration_ms)
            self._last_duration_ms = dur
            self._hide_timer.start(dur)
        else:
            self._last_duration_ms = 0
            self._hide_timer.stop()

    def set_sub(self, sub, extend_ms=0):
        """给正在显示的气泡补一行小字。气泡已经收起来了就返回 False。"""
        if not self.isVisible():
            return False
        self.sub = (sub or "").strip()
        self._layout_text()
        self.update()
        if self._hide_timer.isActive():
            rem = max(0, self._hide_timer.remainingTime())
            extra = max(int(extend_ms or 0), 2500)
            self._hide_timer.start(min(MAX_READ_MS, rem + extra))
        return True

    def dismiss(self):
        self._hide_timer.stop()
        self.hide()

    # ------------------------------------------------------------------
    @staticmethod
    def _wrap(fm, text, max_w):
        lines = []
        for para in text.split("\n"):
            if not para:
                lines.append("")
                continue
            cur = ""
            for ch in para:
                if fm.horizontalAdvance(cur + ch) > max_w and cur:
                    lines.append(cur)
                    cur = ch
                else:
                    cur += ch
            lines.append(cur)
        return lines

    def _layout_text(self):
        fm = QFontMetrics(self._font)
        sfm = QFontMetrics(self._sub_font)
        max_text_w = MAX_W - PAD_X * 2

        lines = self._wrap(fm, self.text, max_text_w)
        self.lines = lines[:6]
        if len(lines) > 6:
            self.lines[-1] = self.lines[-1][:-1] + "…"
        sub = self._wrap(sfm, self.sub, max_text_w) if self.sub else []
        self.sub_lines = sub[:2]
        if len(sub) > 2:
            self.sub_lines[-1] = self.sub_lines[-1][:-1] + "…"

        widths = [fm.horizontalAdvance(s) for s in self.lines]
        widths += [sfm.horizontalAdvance(s) for s in self.sub_lines]
        text_w = max(widths or [0])
        self._line_h = fm.height() + 2
        self._sub_h = sfm.height() + 1
        w = max(MIN_W, min(MAX_W, text_w + PAD_X * 2))
        h = self._line_h * len(self.lines) + PAD_Y * 2 + TAIL_H
        if self.sub_lines:
            h += SUB_GAP + self._sub_h * len(self.sub_lines)
        self.resize(int(w), int(h))

    def anchor_to(self, cx, bottom_y):
        """把气泡的尖尖对准 (cx, bottom_y)，并限制在屏幕可用区域内避免裁切。"""
        from PySide6.QtCore import QPoint
        from PySide6.QtGui import QGuiApplication
        x = int(cx - self.width() / 2)
        y = int(bottom_y - self.height())
        sc = QGuiApplication.screenAt(QPoint(int(cx), int(bottom_y))) or QGuiApplication.primaryScreen()
        if sc is not None:
            area = sc.availableGeometry()
            x = max(area.left() + 6, min(x, area.right() - self.width() - 6))
            y = max(area.top() + 6, min(y, area.bottom() - self.height() - 6))
        if x != self.x() or y != self.y():
            self.move(x, y)

    # ------------------------------------------------------------------
    def paintEvent(self, _event):
        from .common import palette
        pal = palette()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)

        w = self.width()
        h = self.height()
        body = QRectF(0.5, 0.5, w - 1, h - TAIL_H - 1)

        path = QPainterPath()
        path.addRoundedRect(body, RADIUS, RADIUS)

        tail = QPainterPath()
        cx = w / 2
        tail.moveTo(cx - 7, body.bottom() - 1)
        tail.lineTo(cx, h - 1)
        tail.lineTo(cx + 7, body.bottom() - 1)
        tail.closeSubpath()
        path = path.united(tail)

        p.setPen(QPen(QColor(*pal["border"]), 1.2))
        p.setBrush(QColor(*pal["card"], int(pal.get("card_alpha", 244))))
        p.drawPath(path)
        if pal.get("glass"):
            from PySide6.QtGui import QLinearGradient
            p.save()
            p.setClipPath(path)
            sheen = QLinearGradient(0, 0, 0, min(26, body.height() * 0.45))
            sheen.setColorAt(0.0, QColor(255, 255, 255, 42 if pal.get("dark") else 125))
            sheen.setColorAt(1.0, QColor(255, 255, 255, 0))
            p.fillRect(body, sheen)
            p.restore()
            p.setPen(QPen(QColor(*pal["border_hi"]), 0.9))
            p.drawLine(QPointF(RADIUS, 1.0), QPointF(w - RADIUS, 1.0))

        p.setFont(self._font)
        p.setPen(QColor(*pal["ink"]))
        y = PAD_Y
        for line in self.lines:
            p.drawText(QRectF(PAD_X, y, w - PAD_X * 2, self._line_h),
                       Qt.AlignLeft | Qt.AlignVCenter, line)
            y += self._line_h

        if self.sub_lines:
            y += SUB_GAP / 2
            p.setPen(QPen(QColor(*pal["sep"]), 1))
            p.drawLine(QPointF(PAD_X, y), QPointF(w - PAD_X, y))
            y += SUB_GAP / 2
            p.setFont(self._sub_font)
            p.setPen(QColor(*pal["muted"]))
            for line in self.sub_lines:
                p.drawText(QRectF(PAD_X, y, w - PAD_X * 2, self._sub_h),
                           Qt.AlignLeft | Qt.AlignVCenter, line)
                y += self._sub_h


class WhatsNewCard(QWidget):
    """升级后首次启动浮在桌宠头顶的精简新功能卡片：一句话 + 「去看看 ›」「知道了」，30 秒自动收起。"""

    def __init__(self, on_open=None, on_dismiss=None):
        super().__init__(None)
        from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        self.setFixedWidth(258)

        self._on_open = on_open
        self._on_dismiss = on_dismiss
        self._count = 0

        outer = QVBoxLayout(self)
        outer.setContentsMargins(4, 4, 4, 4)
        self.card = QFrame()
        self.card.setObjectName("wnCard")
        outer.addWidget(self.card)

        lay = QVBoxLayout(self.card)
        lay.setContentsMargins(12, 10, 12, 10)
        lay.setSpacing(8)

        self.title_lbl = QLabel("")
        self.title_lbl.setObjectName("wnTitle")
        self.title_lbl.setWordWrap(True)
        lay.addWidget(self.title_lbl)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(6)
        self.open_btn = QPushButton("去看看 ›")
        self.open_btn.setObjectName("wnPrimary")
        self.open_btn.setCursor(Qt.PointingHandCursor)
        self.open_btn.clicked.connect(self._handle_open)
        btn_row.addWidget(self.open_btn, 1)

        self.dismiss_btn = QPushButton("知道了")
        self.dismiss_btn.setObjectName("wnSecondary")
        self.dismiss_btn.setCursor(Qt.PointingHandCursor)
        self.dismiss_btn.clicked.connect(self.dismiss)
        btn_row.addWidget(self.dismiss_btn)
        lay.addLayout(btn_row)

        self._auto_timer = QTimer(self)
        self._auto_timer.setSingleShot(True)
        self._auto_timer.timeout.connect(self.dismiss)
        self.apply_theme()

    def apply_theme(self):
        from .common import accent_palette, get_accent_color, get_theme, is_dark_theme, palette
        pal = palette()
        dark = is_dark_theme(get_theme())
        ap = accent_palette(dark=dark, color=get_accent_color())
        bg = f"rgba({pal['card'][0]}, {pal['card'][1]}, {pal['card'][2]}, {int(pal.get('card_alpha', 244))})"
        bd = f"rgba({ap['solid'][0]}, {ap['solid'][1]}, {ap['solid'][2]}, 205)"
        ink = f"rgb({pal['ink'][0]}, {pal['ink'][1]}, {pal['ink'][2]})"
        sec_bg = f"rgba({pal['box'][0]}, {pal['box'][1]}, {pal['box'][2]}, {220 if dark else 235})"
        sec_bd = f"rgba({pal['border'][0]}, {pal['border'][1]}, {pal['border'][2]}, 190)"
        pri_bg = f"rgb({ap['solid'][0]}, {ap['solid'][1]}, {ap['solid'][2]})"
        pri_hov = f"rgb({ap['hover'][0]}, {ap['hover'][1]}, {ap['hover'][2]})"
        self.setStyleSheet(
            f"QFrame#wnCard {{ background: {bg}; border: 1.3px solid {bd}; border-radius: 12px; }}"
            f"QLabel#wnTitle {{ color: {ink}; font-size: 13px; font-weight: 600; background: transparent; }}"
            f"QPushButton#wnPrimary {{ background: {pri_bg}; color: #ffffff; border: none; border-radius: 7px; "
            f"padding: 5px 10px; font-size: 12px; font-weight: 600; }}"
            f"QPushButton#wnPrimary:hover {{ background: {pri_hov}; }}"
            f"QPushButton#wnSecondary {{ background: {sec_bg}; color: {ink}; border: 1px solid {sec_bd}; "
            f"border-radius: 7px; padding: 5px 10px; font-size: 12px; }}"
        )

    def show_upgrade(self, count, version="", timeout_ms=30000):
        n = max(1, int(count or 1))
        self._count = n
        ver_tag = f" v{version}" if version else ""
        self.title_lbl.setText(f"✨ 更新好啦{ver_tag}！这次多了 {n} 个新功能")
        self.apply_theme()
        self.adjustSize()
        self.show()
        self.raise_()
        if timeout_ms and timeout_ms > 0:
            self._auto_timer.start(int(timeout_ms))
        else:
            self._auto_timer.stop()

    def anchor_to(self, cx, bottom_y):
        from PySide6.QtCore import QPoint
        from PySide6.QtGui import QGuiApplication
        x = int(cx - self.width() / 2)
        y = int(bottom_y - self.height())
        sc = QGuiApplication.screenAt(QPoint(int(cx), int(bottom_y))) or QGuiApplication.primaryScreen()
        if sc is not None:
            area = sc.availableGeometry()
            x = max(area.left() + 6, min(x, area.right() - self.width() - 6))
            y = max(area.top() + 6, min(y, area.bottom() - self.height() - 6))
        if x != self.x() or y != self.y():
            self.move(x, y)

    def _handle_open(self):
        self._auto_timer.stop()
        self.hide()
        if callable(self._on_open):
            self._on_open()

    def dismiss(self):
        self._auto_timer.stop()
        was_vis = self.isVisible()
        self.hide()
        if was_vis and callable(self._on_dismiss):
            self._on_dismiss()

