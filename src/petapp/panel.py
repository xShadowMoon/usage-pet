# -*- coding: utf-8 -*-
"""按助手分组展示额度、会话与历史统计。

两个助手大标签下的页面组成：
- 额度：5 小时和本周还剩多少、几点重置、照现在的速度多久用完、附加额度、额外用量、本周用在哪。
- 用量统计：今天 / 近 7 天 / 近 30 天 / 本月 / 全部用了多少 token、按 API 价相当于多少钱、
  柱状图、缓存命中率、一年活跃热力图、按模型 / 项目分、最费的会话（点开看明细）、价格表、订阅回本。
- 会话：每个 Claude Code 会话现在在干什么，点一下把它的窗口叫出来；下面是自定义小组件。
- 电脑：CPU、内存、显卡、系统盘、电池、网速。
"""

import datetime
import os
import sys
import tempfile
import threading
import time

from PySide6.QtCore import (QAbstractAnimation, QEasingCurve, QEvent, QObject, QPoint, QPointF, QRect, QRectF, QSize, Qt,
                            QTimer, QUrl, QVariantAnimation, Signal)
from PySide6.QtGui import (QColor, QDesktopServices, QFont, QGuiApplication, QIcon, QLinearGradient, QPainter,
                           QPainterPath, QPen, QPixmap, QPolygonF)
from PySide6.QtWidgets import (QAbstractItemView, QAbstractSpinBox, QButtonGroup, QCheckBox, QColorDialog, QComboBox,
                               QDoubleSpinBox, QFrame, QGraphicsDropShadowEffect, QGridLayout, QHBoxLayout,
                               QInputDialog, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMenu, QMessageBox,
                               QPlainTextEdit, QPushButton, QScrollArea, QSizeGrip, QSizePolicy, QSlider, QSpinBox,
                               QStackedWidget, QToolButton, QToolTip, QVBoxLayout, QWidget)

from . import pace, winutil
from .common import (ACCENT_DEFAULT, ACCENT_PRESETS, APP_VERSION, BAD, GITHUB_REPO, GLASS_OPACITY_MAX,
                     GLASS_OPACITY_MIN, GOOD, MUTED, ROSE, WARN, WEEK, accent_palette, fmt_ago,
                     fmt_clock, fmt_money, fmt_span, fmt_tokens, get_accent_color, get_glass_opacity,
                     get_theme, glass_card_alpha, is_dark_theme, is_glass_theme, normalize_hex_color,
                     palette, remain_rgb, set_accent_color, set_glass_opacity)
from .dashboard import UnifiedStatsPage
from .sessions import STATE_RGB, clip
from .sysinfo import SysInfo, fmt_bytes
from .wellness_ui import WellnessPage

FONT_FAMILIES = ["Microsoft YaHei UI", "Microsoft YaHei", "PingFang SC", "Segoe UI"]
MODEL_RGB = [ROSE, WEEK, GOOD, WARN, (160, 120, 230), (90, 180, 210)]
MIX_RGB = {"Claude Code": ROSE, "聊天": WEEK, "Cowork": GOOD, "其它": (200, 180, 190)}
TABS = ("额度", "会话", "统计")
HOME_W = 400            # 首页清单的卡片宽度
SETTLE_MS = 30          # 刷新后等排版稳定的时间

QSS = """
QWidget { font-family: "Microsoft YaHei UI", "Microsoft YaHei", "Segoe UI"; font-size: 13px; color: rgb(72, 56, 66); }
#card { background: rgb(255, 253, 254); border: 1px solid rgb(236, 170, 196); border-radius: 16px; }
QLabel { background: transparent; }
QLabel[role="title"] { font-size: 14px; font-weight: 700; }
QLabel[role="chip"] { color: rgb(214, 92, 140); background: rgb(252, 228, 238); border-radius: 8px; padding: 1px 7px; font-size: 11px; font-weight: 700; }
QLabel[role="h"] { font-size: 13px; font-weight: 700; }
QLabel[role="big"] { font-size: 28px; font-weight: 800; }
QLabel[role="mid"] { font-size: 20px; font-weight: 700; }
QLabel[role="sub"] { color: rgb(150, 128, 140); font-size: 12px; }
QLabel[role="tiny"] { color: rgb(170, 150, 160); font-size: 11px; }
QLabel[role="warn"] { color: rgb(214, 84, 70); font-size: 12px; }
QLabel[role="good"] { color: rgb(52, 150, 98); font-size: 12px; }
QFrame#box { background: rgb(255, 247, 250); border: 1px solid rgb(246, 216, 229); border-radius: 12px; }
QFrame#row { background: rgb(255, 247, 250); border: 1px solid rgb(246, 216, 229); border-radius: 12px; }
QFrame#row:hover { border: 1px solid rgb(236, 170, 196); background: rgb(255, 242, 247); }
QPushButton#tab { border: none; padding: 5px 12px; border-radius: 10px; color: rgb(150, 128, 140); background: transparent; font-size: 13px; }
QPushButton#tab:checked { background: rgb(252, 228, 238); color: rgb(214, 92, 140); font-weight: 700; }
QPushButton#tab:hover:!checked { background: rgb(253, 240, 245); }
QPushButton#navChip { border: 1px solid rgb(244, 218, 230); border-radius: 9px; padding: 3px 6px; color: rgb(124, 102, 114); background: rgb(255, 249, 252); font-size: 12px; font-weight: 600; }
QPushButton#navChip:hover:!checked { background: rgb(253, 238, 245); color: rgb(72, 56, 66); }
QPushButton#navChip:checked { background: rgb(252, 224, 236); border-color: rgb(232, 152, 186); color: rgb(214, 82, 134); font-weight: 700; }
QPushButton#miniPill { border: 1px solid rgb(242, 213, 227); border-radius: 8px; padding: 2px 7px; background: rgb(255, 250, 253); color: rgb(120, 96, 110); font-size: 11px; }
QPushButton#miniPill:hover { background: rgb(252, 228, 238); border-color: rgb(236, 170, 196); color: rgb(214, 92, 140); }
QToolButton#slotBtn { border: 1px solid rgb(244, 216, 229); border-radius: 10px; padding: 4px 2px; background: rgb(255, 252, 254); color: rgb(104, 84, 96); font-size: 11px; }
QToolButton#slotBtn:hover { border-color: rgb(228, 138, 174); background: rgb(253, 238, 245); color: rgb(214, 92, 140); }
QPushButton#icon { border: none; border-radius: 9px; padding: 3px 5px; color: rgb(150, 128, 140); background: transparent; font-size: 13px; min-width: 20px; }
QPushButton#icon:hover { background: rgb(252, 228, 238); color: rgb(214, 92, 140); }
QPushButton#collapseBtn { border: none; background: transparent; text-align: left; font-size: 13px; font-weight: 700; color: rgb(72, 56, 66); padding: 2px 0; }
QPushButton#collapseBtn:hover { color: rgb(214, 92, 140); }
QPushButton#smallBtn { border: 1px solid rgb(242, 213, 227); border-radius: 8px; padding: 3px 8px; background: rgb(255, 249, 252); color: rgb(72, 56, 66); font-size: 12px; }
QPushButton#smallBtn:hover { background: rgb(252, 228, 238); border-color: rgb(236, 170, 196); color: rgb(214, 92, 140); }
QPushButton#smallBtn:disabled { color: rgb(190, 175, 184); border-color: rgb(245, 228, 235); }
QPushButton#primary { border: 1px solid rgb(224, 106, 152); border-radius: 9px; padding: 4px 10px; background-color: rgb(232, 118, 162); color: white; font-size: 12px; font-weight: 700; }
QPushButton#primary:hover { background-color: rgb(218, 96, 144); border-color: rgb(206, 84, 132); }
QPushButton#primary:disabled { background-color: rgb(238, 190, 208); border-color: rgb(238, 190, 208); color: white; }
QLineEdit, QPlainTextEdit, QComboBox, QSpinBox, QDoubleSpinBox { background: white; color: rgb(72, 56, 66); border: 1px solid rgb(242, 213, 227); border-radius: 8px; padding: 3px 6px; }
QLineEdit:focus, QPlainTextEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus { border-color: rgb(232, 118, 162); }
QPushButton#soft { border: 1px solid rgb(242, 213, 227); border-radius: 10px; padding: 4px 12px; background: rgb(255, 249, 252); color: rgb(214, 92, 140); }
QPushButton#soft:hover { background: rgb(252, 228, 238); }
QFrame#navSide { background: rgb(255, 247, 250); border: 1px solid rgb(246, 216, 229); border-radius: 12px; }
QPushButton#navBtn { border: none; border-radius: 9px; padding: 8px 11px; text-align: left; background: transparent; color: rgb(118, 96, 108); font-size: 13px; font-weight: 600; }
QPushButton#navBtn:hover:!checked { background: rgb(253, 238, 245); color: rgb(72, 56, 66); }
QPushButton#navBtn:checked { background: rgb(252, 224, 236); color: rgb(214, 82, 134); font-weight: 700; }
QPushButton#navPill { border: 1px solid rgb(244, 216, 229); border-radius: 9px; padding: 4px 4px; background: rgb(255, 249, 252); color: rgb(124, 104, 116); font-size: 12px; font-weight: 600; }
QPushButton#navPill:hover:!checked { background: rgb(253, 238, 245); color: rgb(72, 56, 66); }
QPushButton#navPill:checked { background: rgb(252, 224, 236); border-color: rgb(232, 152, 186); color: rgb(214, 82, 134); font-weight: 700; }
QScrollArea { background: transparent; border: none; }
#holder { background: transparent; }
QStackedWidget { background: transparent; }
QScrollBar:vertical { width: 6px; background: transparent; margin: 4px 0; }
QScrollBar::handle:vertical { background: rgb(240, 200, 216); border-radius: 3px; min-height: 24px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }
QDialog, QMessageBox, QInputDialog { background: rgb(255, 250, 252); color: rgb(72, 56, 66); }
QDialog QPushButton, QMessageBox QPushButton, QInputDialog QPushButton { border: 1px solid rgb(242, 213, 227); border-radius: 8px; padding: 4px 12px; background: rgb(255, 249, 252); color: rgb(72, 56, 66); font-size: 12px; }
QDialog QPushButton:hover, QMessageBox QPushButton:hover, QInputDialog QPushButton:hover { background: rgb(252, 228, 238); border-color: rgb(236, 170, 196); color: rgb(214, 92, 140); }
QDialog QPushButton:disabled, QMessageBox QPushButton:disabled, QInputDialog QPushButton:disabled { color: rgb(190, 175, 184); border-color: rgb(245, 228, 235); }
QProgressBar { background: rgb(246, 228, 236); border: none; border-radius: 5px; text-align: center; color: rgb(72, 56, 66); font-size: 11px; }
QProgressBar::chunk { background: rgb(232, 118, 162); border-radius: 5px; }
QMenu { background: rgb(255, 250, 253); color: rgb(72, 56, 66); border: 1px solid rgb(238, 184, 208); border-radius: 10px; padding: 4px; }
QMenu::item { padding: 5px 14px; border-radius: 6px; }
QMenu::item:selected { background: rgb(252, 228, 238); color: rgb(214, 92, 140); }
QMenu::item:disabled { color: rgb(186, 168, 178); }
QMenu::separator { height: 1px; background: rgb(244, 220, 231); margin: 4px 8px; }
QToolTip { color: rgb(72, 56, 66); background: rgb(255, 253, 254); border: 1px solid rgb(236, 170, 196); padding: 4px; }
"""

QSS_DARK = """
QWidget { font-family: "Microsoft YaHei UI", "Microsoft YaHei", "Segoe UI"; font-size: 13px; color: rgb(245, 236, 242); }
#card { background: rgb(25, 21, 30); border: 1.5px solid rgb(186, 108, 146); border-radius: 16px; }
QLabel { background: transparent; }
QLabel[role="title"] { font-size: 14px; font-weight: 700; color: rgb(250, 240, 246); }
QLabel[role="chip"] { color: rgb(248, 146, 190); background: rgb(66, 38, 56); border: 1px solid rgb(146, 82, 114); border-radius: 8px; padding: 1px 7px; font-size: 11px; font-weight: 700; }
QLabel[role="h"] { font-size: 13px; font-weight: 700; }
QLabel[role="big"] { font-size: 28px; font-weight: 800; }
QLabel[role="mid"] { font-size: 20px; font-weight: 700; }
QLabel[role="sub"] { color: rgb(180, 154, 172); font-size: 12px; }
QLabel[role="tiny"] { color: rgb(150, 128, 144); font-size: 11px; }
QLabel[role="warn"] { color: rgb(248, 122, 134); font-size: 12px; }
QLabel[role="good"] { color: rgb(94, 210, 150); font-size: 12px; }
QFrame#box { background: rgb(36, 29, 42); border: 1px solid rgb(104, 68, 90); border-radius: 12px; }
QFrame#row { background: rgb(36, 29, 42); border: 1px solid rgb(104, 68, 90); border-radius: 12px; }
QFrame#row:hover { border: 1px solid rgb(216, 124, 168); background: rgb(48, 36, 54); }
QPushButton#tab { border: none; padding: 5px 12px; border-radius: 10px; color: rgb(178, 152, 170); background: transparent; font-size: 13px; }
QPushButton#tab:checked { background: rgb(72, 40, 60); color: rgb(248, 146, 190); font-weight: 700; }
QPushButton#tab:hover:!checked { background: rgb(48, 36, 54); }
QPushButton#navChip { border: 1px solid rgb(96, 64, 84); border-radius: 9px; padding: 3px 6px; color: rgb(186, 162, 178); background: rgb(36, 29, 42); font-size: 12px; font-weight: 600; }
QPushButton#navChip:hover:!checked { background: rgb(50, 38, 56); border-color: rgb(164, 96, 132); color: rgb(248, 238, 244); }
QPushButton#navChip:checked { background: rgb(74, 42, 62); border-color: rgb(224, 126, 172); color: rgb(252, 156, 198); font-weight: 700; }
QPushButton#miniPill { border: 1px solid rgb(108, 72, 94); border-radius: 8px; padding: 2px 7px; background: rgb(40, 32, 46); color: rgb(210, 184, 200); font-size: 11px; }
QPushButton#miniPill:hover { background: rgb(72, 40, 60); border-color: rgb(216, 120, 166); color: rgb(252, 156, 198); }
QToolButton#slotBtn { border: 1px solid rgb(104, 68, 90); border-radius: 10px; padding: 4px 2px; background: rgb(30, 24, 36); color: rgb(222, 200, 214); font-size: 11px; }
QToolButton#slotBtn:hover { border-color: rgb(228, 124, 172); background: rgb(62, 38, 54); color: rgb(252, 156, 198); }
QPushButton#icon { border: none; border-radius: 9px; padding: 3px 5px; color: rgb(184, 156, 174); background: transparent; font-size: 13px; min-width: 20px; }
QPushButton#icon:hover { background: rgb(64, 38, 56); color: rgb(252, 154, 196); }
QPushButton#collapseBtn { border: none; background: transparent; text-align: left; font-size: 13px; font-weight: 700; color: rgb(245, 236, 242); padding: 2px 0; }
QPushButton#collapseBtn:hover { color: rgb(248, 146, 190); }
QPushButton#smallBtn { border: 1px solid rgb(112, 74, 98); border-radius: 8px; padding: 3px 8px; background: rgb(44, 34, 52); color: rgb(240, 228, 236); font-size: 12px; }
QPushButton#smallBtn:hover { background: rgb(72, 40, 60); border-color: rgb(220, 122, 168); color: rgb(252, 156, 198); }
QPushButton#smallBtn:disabled { color: rgb(118, 98, 112); border-color: rgb(66, 48, 60); background: rgb(32, 26, 38); }
QPushButton#primary { border: 1px solid rgb(232, 114, 164); border-radius: 9px; padding: 4px 10px; background-color: rgb(224, 102, 154); color: white; font-size: 12px; font-weight: 700; }
QPushButton#primary:hover { background-color: rgb(238, 120, 170); border-color: rgb(246, 142, 186); }
QPushButton#primary:disabled { background-color: rgb(78, 52, 66); border-color: rgb(78, 52, 66); color: rgb(150, 128, 140); }
QLineEdit, QPlainTextEdit, QComboBox, QSpinBox, QDoubleSpinBox { background: rgb(24, 19, 29); color: rgb(245, 236, 242); border: 1px solid rgb(112, 74, 98); border-radius: 8px; padding: 3px 6px; }
QLineEdit:focus, QPlainTextEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus { border-color: rgb(246, 138, 184); }
QComboBox::drop-down { border-left: 1px solid rgb(112, 74, 98); background: rgb(44, 34, 52); width: 20px; border-top-right-radius: 7px; border-bottom-right-radius: 7px; }
QSpinBox::up-button, QDoubleSpinBox::up-button, QSpinBox::down-button, QDoubleSpinBox::down-button { background: rgb(44, 34, 52); border-left: 1px solid rgb(96, 64, 84); width: 16px; }
QSpinBox::up-button:hover, QDoubleSpinBox::up-button:hover, QSpinBox::down-button:hover, QDoubleSpinBox::down-button:hover { background: rgb(72, 40, 60); }
QComboBox QAbstractItemView { background: rgb(34, 27, 40); color: rgb(245, 236, 242); selection-background-color: rgb(74, 42, 62); }
QCheckBox { color: rgb(236, 224, 232); }
QPushButton#soft { border: 1px solid rgb(124, 80, 108); border-radius: 10px; padding: 4px 12px; background: rgb(50, 36, 56); color: rgb(248, 146, 190); }
QPushButton#soft:hover { background: rgb(74, 42, 62); border-color: rgb(220, 122, 168); }
QFrame#navSide { background: rgb(33, 27, 39); border: 1px solid rgb(104, 68, 90); border-radius: 12px; }
QPushButton#navBtn { border: none; border-radius: 9px; padding: 8px 11px; text-align: left; background: transparent; color: rgb(188, 164, 180); font-size: 13px; font-weight: 600; }
QPushButton#navBtn:hover:!checked { background: rgb(50, 38, 56); color: rgb(248, 238, 244); }
QPushButton#navBtn:checked { background: rgb(74, 42, 62); color: rgb(252, 154, 196); font-weight: 700; }
QPushButton#navPill { border: 1px solid rgb(98, 66, 86); border-radius: 9px; padding: 4px 4px; background: rgb(36, 29, 42); color: rgb(186, 162, 178); font-size: 12px; font-weight: 600; }
QPushButton#navPill:hover:!checked { background: rgb(50, 38, 56); color: rgb(248, 238, 244); }
QPushButton#navPill:checked { background: rgb(74, 42, 62); border-color: rgb(220, 122, 168); color: rgb(252, 154, 196); font-weight: 700; }
QScrollArea { background: transparent; border: none; }
#holder { background: transparent; }
QStackedWidget { background: transparent; }
QScrollBar:vertical { width: 6px; background: transparent; margin: 4px 0; }
QScrollBar::handle:vertical { background: rgb(146, 92, 122); border-radius: 3px; min-height: 24px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }
QDialog, QMessageBox, QInputDialog { background: rgb(28, 23, 34); color: rgb(245, 236, 242); }
QDialog QPushButton, QMessageBox QPushButton, QInputDialog QPushButton { border: 1px solid rgb(112, 74, 98); border-radius: 8px; padding: 4px 12px; background: rgb(44, 34, 52); color: rgb(245, 236, 242); font-size: 12px; }
QDialog QPushButton:hover, QMessageBox QPushButton:hover, QInputDialog QPushButton:hover { background: rgb(72, 40, 60); border-color: rgb(220, 122, 168); color: rgb(252, 156, 198); }
QDialog QPushButton:disabled, QMessageBox QPushButton:disabled, QInputDialog QPushButton:disabled { color: rgb(118, 98, 112); border-color: rgb(66, 48, 60); background: rgb(32, 26, 38); }
QProgressBar { background: rgb(46, 36, 54); border: none; border-radius: 5px; text-align: center; color: rgb(245, 236, 242); font-size: 11px; }
QProgressBar::chunk { background: rgb(224, 102, 154); border-radius: 5px; }
QMenu { background: rgb(32, 25, 38); color: rgb(245, 236, 242); border: 1px solid rgb(146, 86, 120); border-radius: 10px; padding: 4px; }
QMenu::item { padding: 5px 14px; border-radius: 6px; }
QMenu::item:selected { background: rgb(74, 42, 62); color: rgb(252, 156, 198); }
QMenu::item:disabled { color: rgb(124, 104, 118); }
QMenu::separator { height: 1px; background: rgb(74, 50, 68); margin: 4px 8px; }
QToolTip { color: rgb(245, 236, 242); background: rgb(34, 27, 40); border: 1px solid rgb(186, 108, 146); padding: 4px; }
"""


QSS_GLASS_DARK = """
QWidget { font-family: "Microsoft YaHei UI", "Microsoft YaHei", "PingFang SC", "Segoe UI"; font-size: 13px; color: rgb(246, 249, 255); }
#card { background: rgba(16, 22, 36, 132); border: 1.2px solid rgba(255, 255, 255, 74); border-radius: 18px; }
QLabel { background: transparent; }
QLabel[role="title"] { font-size: 14px; font-weight: 700; color: rgb(252, 254, 255); }
QLabel[role="chip"] { color: rgb(138, 212, 255); background: rgba(108, 190, 255, 42); border: 1px solid rgba(132, 206, 255, 86); border-radius: 8px; padding: 1px 7px; font-size: 11px; font-weight: 700; }
QLabel[role="h"] { font-size: 13px; font-weight: 700; color: rgb(246, 249, 255); }
QLabel[role="big"] { font-size: 28px; font-weight: 800; color: rgb(255, 255, 255); }
QLabel[role="mid"] { font-size: 19px; font-weight: 700; color: rgb(250, 252, 255); }
QLabel[role="sub"] { color: rgb(186, 198, 218); font-size: 12px; }
QLabel[role="tiny"] { color: rgb(156, 170, 194); font-size: 11px; }
QLabel[role="warn"] { color: rgb(255, 136, 130); font-size: 12px; }
QLabel[role="good"] { color: rgb(98, 226, 162); font-size: 12px; }
QFrame#box { background: rgba(255, 255, 255, 18); border: 1px solid rgba(255, 255, 255, 38); border-radius: 14px; }
QFrame#row { background: rgba(255, 255, 255, 16); border: 1px solid rgba(255, 255, 255, 34); border-radius: 12px; }
QFrame#row:hover { border: 1px solid rgba(255, 255, 255, 76); background: rgba(255, 255, 255, 28); }
QPushButton#tab { border: 1px solid transparent; padding: 5px 12px; border-radius: 11px; color: rgb(184, 198, 218); background: transparent; font-size: 13px; }
QPushButton#tab:checked { background: rgba(255, 255, 255, 34); border: 1px solid rgba(255, 255, 255, 68); color: rgb(255, 255, 255); font-weight: 700; }
QPushButton#tab:hover:!checked { background: rgba(255, 255, 255, 20); color: rgb(246, 250, 255); }
QPushButton#navChip { border: 1px solid rgba(255, 255, 255, 34); border-radius: 10px; padding: 3px 6px; color: rgb(192, 204, 224); background: rgba(255, 255, 255, 16); font-size: 12px; font-weight: 600; }
QPushButton#navChip:hover:!checked { background: rgba(255, 255, 255, 28); color: rgb(252, 254, 255); }
QPushButton#navChip:checked { background: rgba(108, 190, 255, 48); border-color: rgba(146, 214, 255, 130); color: rgb(255, 255, 255); font-weight: 700; }
QPushButton#miniPill { border: 1px solid rgba(255, 255, 255, 34); border-radius: 8px; padding: 2px 7px; background: rgba(255, 255, 255, 16); color: rgb(222, 232, 248); font-size: 11px; }
QPushButton#miniPill:hover { background: rgba(108, 190, 255, 38); border-color: rgba(136, 212, 255, 135); color: white; }
QToolButton#slotBtn { border: 1px solid rgba(255, 255, 255, 32); border-radius: 11px; padding: 4px 2px; background: rgba(255, 255, 255, 16); color: rgb(226, 234, 248); font-size: 11px; }
QToolButton#slotBtn:hover { border-color: rgba(124, 202, 255, 145); background: rgba(108, 190, 255, 34); color: rgb(255, 255, 255); }
QPushButton#icon { border: none; border-radius: 10px; padding: 3px 5px; color: rgb(186, 200, 222); background: transparent; font-size: 13px; min-width: 20px; }
QPushButton#icon:hover { background: rgba(255, 255, 255, 28); color: rgb(255, 255, 255); }
QPushButton#collapseBtn { border: none; background: transparent; text-align: left; font-size: 13px; font-weight: 700; color: rgb(246, 249, 255); padding: 2px 0; }
QPushButton#collapseBtn:hover { color: rgb(134, 212, 255); }
QPushButton#smallBtn { border: 1px solid rgba(255, 255, 255, 38); border-radius: 9px; padding: 3px 8px; background: rgba(255, 255, 255, 20); color: rgb(244, 248, 255); font-size: 12px; }
QPushButton#smallBtn:hover { background: rgba(255, 255, 255, 36); border-color: rgba(134, 212, 255, 135); color: rgb(255, 255, 255); }
QPushButton#smallBtn:disabled { color: rgb(126, 140, 162); border-color: rgba(255, 255, 255, 16); background: rgba(255, 255, 255, 10); }
QPushButton#primary { border: 1px solid rgba(146, 214, 255, 175); border-radius: 10px; padding: 4px 10px; background-color: rgba(46, 142, 245, 200); color: white; font-size: 12px; font-weight: 700; }
QPushButton#primary:hover { background-color: rgba(68, 158, 255, 228); border-color: rgba(176, 226, 255, 210); }
QPushButton#primary:disabled { background-color: rgba(255, 255, 255, 20); border-color: rgba(255, 255, 255, 24); color: rgb(146, 158, 178); }
QLineEdit, QPlainTextEdit, QComboBox, QSpinBox, QDoubleSpinBox { background: rgba(10, 14, 24, 108); color: rgb(246, 250, 255); border: 1px solid rgba(255, 255, 255, 42); border-radius: 9px; padding: 3px 6px; }
QLineEdit:focus, QPlainTextEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus { border-color: rgba(124, 202, 255, 200); }
QComboBox::drop-down { border-left: 1px solid rgba(255, 255, 255, 38); background: rgba(255, 255, 255, 22); width: 20px; border-top-right-radius: 8px; border-bottom-right-radius: 8px; }
QSpinBox::up-button, QDoubleSpinBox::up-button, QSpinBox::down-button, QDoubleSpinBox::down-button { background: rgba(255, 255, 255, 22); border-left: 1px solid rgba(255, 255, 255, 32); width: 16px; }
QSpinBox::up-button:hover, QDoubleSpinBox::up-button:hover, QSpinBox::down-button:hover, QDoubleSpinBox::down-button:hover { background: rgba(108, 190, 255, 58); }
QComboBox QAbstractItemView { background: rgba(18, 24, 38, 220); color: rgb(246, 250, 255); selection-background-color: rgba(108, 190, 255, 72); border: 1px solid rgba(255, 255, 255, 56); }
QCheckBox { color: rgb(236, 242, 252); }
QPushButton#soft { border: 1px solid rgba(255, 255, 255, 40); border-radius: 10px; padding: 4px 12px; background: rgba(255, 255, 255, 22); color: rgb(144, 216, 255); }
QPushButton#soft:hover { background: rgba(108, 190, 255, 42); }
QFrame#navSide { background: rgba(255, 255, 255, 16); border: 1px solid rgba(255, 255, 255, 34); border-radius: 14px; }
QPushButton#navBtn { border: none; border-radius: 10px; padding: 8px 11px; text-align: left; background: transparent; color: rgb(190, 202, 222); font-size: 13px; font-weight: 600; }
QPushButton#navBtn:hover:!checked { background: rgba(255, 255, 255, 22); color: rgb(252, 254, 255); }
QPushButton#navBtn:checked { background: rgba(108, 190, 255, 46); color: rgb(255, 255, 255); font-weight: 700; }
QPushButton#navPill { border: 1px solid rgba(255, 255, 255, 34); border-radius: 10px; padding: 4px 8px; background: rgba(255, 255, 255, 16); color: rgb(192, 204, 224); font-size: 12px; font-weight: 600; }
QPushButton#navPill:hover:!checked { background: rgba(255, 255, 255, 28); color: rgb(252, 254, 255); }
QPushButton#navPill:checked { background: rgba(108, 190, 255, 52); border-color: rgba(146, 216, 255, 145); color: rgb(255, 255, 255); font-weight: 700; }
QScrollArea { background: transparent; border: none; }
#holder { background: transparent; }
QStackedWidget { background: transparent; }
QScrollBar:vertical { width: 6px; background: transparent; margin: 4px 0; }
QScrollBar::handle:vertical { background: rgba(255, 255, 255, 68); border-radius: 3px; min-height: 24px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }
QDialog, QMessageBox, QInputDialog { background: rgb(22, 28, 44); color: rgb(246, 249, 255); }
QDialog QPushButton, QMessageBox QPushButton, QInputDialog QPushButton { border: 1px solid rgba(255, 255, 255, 46); border-radius: 9px; padding: 4px 12px; background: rgb(38, 48, 70); color: rgb(246, 249, 255); font-size: 12px; }
QDialog QPushButton:hover, QMessageBox QPushButton:hover, QInputDialog QPushButton:hover { background: rgb(54, 70, 102); border-color: rgba(134, 212, 255, 165); color: white; }
QDialog QPushButton:disabled, QMessageBox QPushButton:disabled, QInputDialog QPushButton:disabled { color: rgb(126, 140, 162); border-color: rgba(255, 255, 255, 18); background: rgb(28, 34, 52); }
QProgressBar { background: rgba(255, 255, 255, 24); border: none; border-radius: 5px; text-align: center; color: rgb(246, 249, 255); font-size: 11px; }
QProgressBar::chunk { background: rgb(68, 158, 255); border-radius: 5px; }
QToolTip { color: rgb(246, 250, 255); background: rgba(16, 22, 36, 192); border: 1px solid rgba(255, 255, 255, 62); border-radius: 8px; padding: 5px 7px; }
QMenu { background: rgba(16, 22, 36, 216); color: rgb(246, 250, 255); border: 1px solid rgba(255, 255, 255, 62); border-radius: 12px; padding: 4px; }
QMenu::item { padding: 5px 14px; border-radius: 7px; }
QMenu::item:selected { background: rgba(108, 190, 255, 62); }
QMenu::item:disabled { color: rgb(128, 142, 166); }
QMenu::separator { height: 1px; background: rgba(255, 255, 255, 36); margin: 4px 8px; }
"""

QSS_GLASS_LIGHT = """
QWidget { font-family: "Microsoft YaHei UI", "Microsoft YaHei", "PingFang SC", "Segoe UI"; font-size: 13px; color: rgb(20, 28, 42); }
#card { background: rgba(244, 248, 255, 144); border: 1.2px solid rgba(255, 255, 255, 215); border-radius: 18px; }
QLabel { background: transparent; }
QLabel[role="title"] { font-size: 14px; font-weight: 700; color: rgb(16, 24, 38); }
QLabel[role="chip"] { color: rgb(10, 114, 242); background: rgba(10, 122, 255, 28); border: 1px solid rgba(10, 122, 255, 58); border-radius: 8px; padding: 1px 7px; font-size: 11px; font-weight: 700; }
QLabel[role="h"] { font-size: 13px; font-weight: 700; color: rgb(20, 28, 42); }
QLabel[role="big"] { font-size: 28px; font-weight: 800; color: rgb(14, 22, 36); }
QLabel[role="mid"] { font-size: 19px; font-weight: 700; color: rgb(18, 26, 40); }
QLabel[role="sub"] { color: rgb(66, 82, 106); font-size: 12px; }
QLabel[role="tiny"] { color: rgb(88, 104, 128); font-size: 11px; }
QLabel[role="warn"] { color: rgb(206, 56, 52); font-size: 12px; }
QLabel[role="good"] { color: rgb(24, 146, 88); font-size: 12px; }
QFrame#box { background: rgba(255, 255, 255, 106); border: 1px solid rgba(255, 255, 255, 185); border-radius: 14px; }
QFrame#row { background: rgba(255, 255, 255, 96); border: 1px solid rgba(255, 255, 255, 170); border-radius: 12px; }
QFrame#row:hover { border: 1px solid rgba(10, 122, 255, 130); background: rgba(255, 255, 255, 152); }
QPushButton#tab { border: 1px solid transparent; padding: 5px 12px; border-radius: 11px; color: rgb(68, 84, 108); background: transparent; font-size: 13px; }
QPushButton#tab:checked { background: rgba(255, 255, 255, 178); border: 1px solid rgba(255, 255, 255, 230); color: rgb(10, 114, 242); font-weight: 700; }
QPushButton#tab:hover:!checked { background: rgba(255, 255, 255, 110); color: rgb(20, 28, 42); }
QPushButton#navChip { border: 1px solid rgba(255, 255, 255, 165); border-radius: 10px; padding: 3px 6px; color: rgb(62, 78, 102); background: rgba(255, 255, 255, 106); font-size: 12px; font-weight: 600; }
QPushButton#navChip:hover:!checked { background: rgba(255, 255, 255, 166); color: rgb(20, 28, 42); }
QPushButton#navChip:checked { background: rgba(255, 255, 255, 200); border-color: rgba(10, 122, 255, 145); color: rgb(10, 114, 242); font-weight: 700; }
QPushButton#miniPill { border: 1px solid rgba(255, 255, 255, 165); border-radius: 8px; padding: 2px 7px; background: rgba(255, 255, 255, 116); color: rgb(52, 68, 92); font-size: 11px; }
QPushButton#miniPill:hover { background: rgba(10, 122, 255, 28); border-color: rgba(10, 122, 255, 140); color: rgb(10, 114, 242); }
QToolButton#slotBtn { border: 1px solid rgba(255, 255, 255, 165); border-radius: 11px; padding: 4px 2px; background: rgba(255, 255, 255, 116); color: rgb(46, 60, 82); font-size: 11px; }
QToolButton#slotBtn:hover { border-color: rgba(10, 122, 255, 140); background: rgba(10, 122, 255, 26); color: rgb(10, 114, 242); }
QPushButton#icon { border: none; border-radius: 10px; padding: 3px 5px; color: rgb(68, 84, 108); background: transparent; font-size: 13px; min-width: 20px; }
QPushButton#icon:hover { background: rgba(255, 255, 255, 146); color: rgb(10, 114, 242); }
QPushButton#collapseBtn { border: none; background: transparent; text-align: left; font-size: 13px; font-weight: 700; color: rgb(20, 28, 42); padding: 2px 0; }
QPushButton#collapseBtn:hover { color: rgb(10, 114, 242); }
QPushButton#smallBtn { border: 1px solid rgba(255, 255, 255, 175); border-radius: 9px; padding: 3px 8px; background: rgba(255, 255, 255, 126); color: rgb(20, 28, 42); font-size: 12px; }
QPushButton#smallBtn:hover { background: rgba(255, 255, 255, 196); border-color: rgba(10, 122, 255, 140); color: rgb(10, 114, 242); }
QPushButton#smallBtn:disabled { color: rgb(138, 150, 168); border-color: rgba(255, 255, 255, 96); background: rgba(255, 255, 255, 68); }
QPushButton#primary { border: 1px solid rgba(10, 122, 255, 210); border-radius: 10px; padding: 4px 10px; background-color: rgba(10, 122, 255, 212); color: white; font-size: 12px; font-weight: 700; }
QPushButton#primary:hover { background-color: rgba(0, 108, 236, 232); border-color: rgba(0, 108, 236, 232); }
QPushButton#primary:disabled { background-color: rgba(10, 122, 255, 90); border-color: transparent; color: white; }
QLineEdit, QPlainTextEdit, QComboBox, QSpinBox, QDoubleSpinBox { background: rgba(255, 255, 255, 134); color: rgb(20, 28, 42); border: 1px solid rgba(130, 152, 188, 92); border-radius: 9px; padding: 3px 6px; }
QLineEdit:focus, QPlainTextEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus { border-color: rgb(10, 122, 255); }
QComboBox QAbstractItemView { background: rgba(246, 249, 255, 224); color: rgb(20, 28, 42); selection-background-color: rgba(10, 122, 255, 42); }
QCheckBox { color: rgb(24, 34, 50); }
QPushButton#soft { border: 1px solid rgba(255, 255, 255, 175); border-radius: 10px; padding: 4px 12px; background: rgba(255, 255, 255, 126); color: rgb(10, 114, 242); }
QPushButton#soft:hover { background: rgba(10, 122, 255, 26); }
QFrame#navSide { background: rgba(255, 255, 255, 104); border: 1px solid rgba(255, 255, 255, 180); border-radius: 14px; }
QPushButton#navBtn { border: none; border-radius: 10px; padding: 8px 11px; text-align: left; background: transparent; color: rgb(62, 78, 102); font-size: 13px; font-weight: 600; }
QPushButton#navBtn:hover:!checked { background: rgba(255, 255, 255, 132); color: rgb(20, 28, 42); }
QPushButton#navBtn:checked { background: rgba(10, 122, 255, 32); color: rgb(10, 114, 242); font-weight: 700; }
QPushButton#navPill { border: 1px solid rgba(255, 255, 255, 165); border-radius: 10px; padding: 4px 8px; background: rgba(255, 255, 255, 106); color: rgb(62, 78, 102); font-size: 12px; font-weight: 600; }
QPushButton#navPill:hover:!checked { background: rgba(255, 255, 255, 166); color: rgb(20, 28, 42); }
QPushButton#navPill:checked { background: rgba(255, 255, 255, 200); border-color: rgba(10, 122, 255, 145); color: rgb(10, 114, 242); font-weight: 700; }
QScrollArea { background: transparent; border: none; }
#holder { background: transparent; }
QStackedWidget { background: transparent; }
QScrollBar:vertical { width: 6px; background: transparent; margin: 4px 0; }
QScrollBar::handle:vertical { background: rgba(92, 114, 152, 98); border-radius: 3px; min-height: 24px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }
QDialog, QMessageBox, QInputDialog { background: rgb(246, 249, 255); color: rgb(20, 28, 42); }
QDialog QPushButton, QMessageBox QPushButton, QInputDialog QPushButton { border: 1px solid rgba(130, 152, 188, 115); border-radius: 9px; padding: 4px 12px; background: rgb(255, 255, 255); color: rgb(20, 28, 42); font-size: 12px; }
QDialog QPushButton:hover, QMessageBox QPushButton:hover, QInputDialog QPushButton:hover { background: rgba(10, 122, 255, 22); border-color: rgba(10, 122, 255, 140); color: rgb(10, 114, 242); }
QDialog QPushButton:disabled, QMessageBox QPushButton:disabled, QInputDialog QPushButton:disabled { color: rgb(138, 150, 168); border-color: rgba(130, 152, 188, 60); background: rgb(244, 247, 252); }
QProgressBar { background: rgba(120, 142, 178, 52); border: none; border-radius: 5px; text-align: center; color: rgb(20, 28, 42); font-size: 11px; }
QProgressBar::chunk { background: rgb(10, 122, 255); border-radius: 5px; }
QToolTip { color: rgb(20, 28, 42); background: rgba(248, 251, 255, 198); border: 1px solid rgba(255, 255, 255, 210); border-radius: 8px; padding: 5px 7px; }
QMenu { background: rgba(246, 249, 255, 220); color: rgb(20, 28, 42); border: 1px solid rgba(255, 255, 255, 215); border-radius: 12px; padding: 4px; }
QMenu::item { padding: 5px 14px; border-radius: 7px; }
QMenu::item:selected { background: rgba(10, 122, 255, 34); color: rgb(10, 114, 242); }
QMenu::item:disabled { color: rgb(138, 150, 168); }
QMenu::separator { height: 1px; background: rgba(130, 152, 188, 62); margin: 4px 8px; }
"""


_CHECKMARK_CACHE = {}


def _checkmark_icon_url(dark_ink=False):
    """生成并缓存 16×16 透明底对勾 PNG，供 QCheckBox / QListWidget 选中框使用，避免 Windows 原生蓝勾选框。"""
    key = "dark" if dark_ink else "light"
    cached = _CHECKMARK_CACHE.get(key)
    if cached and os.path.isfile(cached):
        return cached.replace("\\", "/")
    path = os.path.join(tempfile.gettempdir(), f"usage_pet_check_{key}_v1.png")
    try:
        pm = QPixmap(16, 16)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.Antialiasing, True)
        ink = QColor(30, 24, 34) if dark_ink else QColor(255, 255, 255)
        pen = QPen(ink, 2.2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
        p.setPen(pen)
        path_obj = QPainterPath()
        path_obj.moveTo(3.4, 8.2)
        path_obj.lineTo(6.7, 11.4)
        path_obj.lineTo(12.6, 4.8)
        p.drawPath(path_obj)
        p.end()
        pm.save(path, "PNG")
        _CHECKMARK_CACHE[key] = path
        return path.replace("\\", "/")
    except Exception:
        return ""


def _simple_rules(theme):
    """首页清单和设置首页的样式：没有边框和底色块，只在悬停、聚焦、展开时浮出一层浅底。"""
    pal = palette(theme)
    ink, muted = "rgb(%d, %d, %d)" % pal["ink"][:3], "rgb(%d, %d, %d)" % pal["muted"][:3]
    base = "255, 255, 255" if pal.get("dark") else "0, 0, 0"
    hover, on, line = (16, 12, 30) if pal.get("dark") else (12, 9, 22)
    return [
        "QFrame#quotaRow { background: transparent; border: 1px solid transparent; border-radius: 12px; }",
        f'QFrame#quotaRow[expanded="true"] {{ background: rgba({base}, {on}); }}',
        f"QFrame#quotaRow:hover {{ background: rgba({base}, {hover}); }}",
        f'QFrame#quotaRow[keyFocus="true"] {{ border-color: {muted}; }}',
        f'QLabel[role="rowNum"] {{ font-size: 22px; font-weight: 700; color: {ink}; }}',
        f"QPushButton#linkBtn {{ border: none; background: transparent; padding: 2px 0; color: {muted}; font-size: 12px; text-align: left; }}",
        f"QPushButton#linkBtn:hover, QPushButton#linkBtn:focus {{ color: {ink}; text-decoration: underline; }}",
        f"QPushButton#linkRow {{ border: 1px solid transparent; border-radius: 9px; background: transparent; padding: 5px 2px; color: {ink}; font-size: 13px; text-align: left; }}",
        f"QPushButton#linkRow:hover {{ background: rgba({base}, {hover}); }}",
        f"QPushButton#linkRow:focus {{ border-color: {muted}; }}",
        f"QFrame#hairline {{ background: rgba({base}, {line}); border: none; }}",
    ]


def _accent_override_qss(theme):
    """按当前用户选择的强调色（默认樱花粉）生成统一的勾选框、选中态按钮、滑块、输入框与拖拽列表样式。"""
    dark = theme in ("dark", "glass_dark")
    glass = theme in ("glass_dark", "glass_light")
    ap = accent_palette(dark=dark)
    sr, sg, sb = ap["solid"]
    hr, hg, hb = ap["hover"]
    tr, tg, tb = ap["text"]
    br, bg, bb = ap["border"]
    soft_r, soft_g, soft_b = ap["soft_bg"]
    ir, ig, ib = ap["ink_on_solid"]
    dark_ink = (ir < 128)
    chk_url = _checkmark_icon_url(dark_ink=dark_ink)
    img_rule = f'image: url("{chk_url}"); ' if chk_url else ""

    if theme == "glass_dark":
        ind_bg = "rgba(255, 255, 255, 22)"
        ind_bd = "rgba(255, 255, 255, 96)"
        ind_hover = f"rgba({sr}, {sg}, {sb}, 210)"
        soft_tint = f"rgba({sr}, {sg}, {sb}, 54)"
        pill_bg = "rgba(255, 255, 255, 16)"
        pill_bd = "rgba(255, 255, 255, 42)"
        pill_fg = "rgb(198, 210, 228)"
        pill_hover = "rgba(255, 255, 255, 32)"
        pill_dis_fg = "rgba(176, 190, 212, 110)"
        pill_dis_bg = "rgba(255, 255, 255, 8)"
        item_bg = "rgba(255, 255, 255, 18)"
        item_bd = "rgba(255, 255, 255, 36)"
        item_fg = "rgb(246, 250, 255)"
        groove_bg = "rgba(255, 255, 255, 42)"
        handle_bg = "rgb(248, 250, 255)"
    elif theme == "glass_light":
        ind_bg = "rgba(255, 255, 255, 178)"
        ind_bd = "rgba(116, 134, 162, 145)"
        ind_hover = f"rgb({sr}, {sg}, {sb})"
        soft_tint = f"rgba({sr}, {sg}, {sb}, 34)"
        pill_bg = "rgba(255, 255, 255, 128)"
        pill_bd = "rgba(130, 148, 178, 108)"
        pill_fg = "rgb(56, 68, 88)"
        pill_hover = "rgba(255, 255, 255, 196)"
        pill_dis_fg = "rgba(116, 130, 150, 145)"
        pill_dis_bg = "rgba(255, 255, 255, 72)"
        item_bg = "rgba(255, 255, 255, 138)"
        item_bd = "rgba(255, 255, 255, 195)"
        item_fg = "rgb(24, 32, 46)"
        groove_bg = "rgba(120, 142, 178, 72)"
        handle_bg = "white"
    elif theme == "dark":
        ind_bg = "rgb(42, 34, 48)"
        ind_bd = "rgb(122, 98, 116)"
        ind_hover = f"rgb({sr}, {sg}, {sb})"
        soft_tint = f"rgb({soft_r}, {soft_g}, {soft_b})"
        pill_bg = "rgb(38, 31, 44)"
        pill_bd = "rgb(92, 74, 92)"
        pill_fg = "rgb(196, 178, 192)"
        pill_hover = "rgb(54, 44, 62)"
        pill_dis_fg = "rgb(112, 96, 108)"
        pill_dis_bg = "rgb(32, 26, 36)"
        item_bg = "rgb(42, 34, 48)"
        item_bd = "rgb(82, 64, 82)"
        item_fg = "rgb(245, 236, 242)"
        groove_bg = "rgb(66, 54, 72)"
        handle_bg = "rgb(252, 246, 250)"
    else:
        ind_bg = "white"
        ind_bd = "rgb(196, 178, 188)"
        ind_hover = f"rgb({sr}, {sg}, {sb})"
        soft_tint = f"rgb({soft_r}, {soft_g}, {soft_b})"
        pill_bg = "white"
        pill_bd = "rgb(226, 208, 218)"
        pill_fg = "rgb(108, 90, 100)"
        pill_hover = f"rgba({sr}, {sg}, {sb}, 22)"
        pill_dis_fg = "rgb(186, 172, 180)"
        pill_dis_bg = "rgb(248, 244, 246)"
        item_bg = "white"
        item_bd = "rgb(236, 218, 228)"
        item_fg = "rgb(72, 56, 66)"
        groove_bg = "rgb(236, 224, 230)"
        handle_bg = "white"

    lines = [
        f"/* Dynamic accent ({ap['hex']}) */",
        "QCheckBox { spacing: 7px; }",
        f"QCheckBox::indicator, QListWidget::indicator {{ width: 16px; height: 16px; border-radius: 5px; border: 1.5px solid {ind_bd}; background: {ind_bg}; }}",
        f"QCheckBox::indicator:hover, QListWidget::indicator:hover {{ border-color: {ind_hover}; }}",
        f"QCheckBox::indicator:checked, QListWidget::indicator:checked {{ background: rgb({sr}, {sg}, {sb}); border: 1.5px solid rgb({sr}, {sg}, {sb}); {img_rule}}}",
        f"QCheckBox::indicator:checked:hover, QListWidget::indicator:checked:hover {{ background: rgb({hr}, {hg}, {hb}); border-color: rgb({hr}, {hg}, {hb}); }}",
        f"QCheckBox::indicator:disabled, QListWidget::indicator:disabled {{ border-color: {pill_dis_fg}; background: {pill_dis_bg}; }}",
        f"QCheckBox::indicator:checked:disabled, QListWidget::indicator:checked:disabled {{ background: rgba({sr}, {sg}, {sb}, 110); border-color: rgba({sr}, {sg}, {sb}, 110); {img_rule}}}",

        # 清晰醒目的选中态胶囊（设置分区、主题卡片、小窗/大窗、额度栏样式/停靠/尺寸、仪表盘切换等）
        f"QPushButton#navPill, QPushButton#choicePill {{ border: 1px solid {pill_bd}; border-radius: 9px; padding: 5px 10px; background: {pill_bg}; color: {pill_fg}; font-size: 12px; font-weight: 600; }}",
        f"QPushButton#navPill:hover:!checked, QPushButton#choicePill:hover:!checked {{ background: {pill_hover}; border-color: rgb({br}, {bg}, {bb}); color: {item_fg}; }}",
        f"QPushButton#navPill:checked, QPushButton#choicePill:checked {{ background: rgb({sr}, {sg}, {sb}); border: 1.5px solid rgb({sr}, {sg}, {sb}); color: rgb({ir}, {ig}, {ib}); font-weight: 700; }}",
        f"QPushButton#navPill:checked:hover, QPushButton#choicePill:checked:hover {{ background: rgb({hr}, {hg}, {hb}); border-color: rgb({hr}, {hg}, {hb}); }}",
        f"QPushButton#navPill:disabled, QPushButton#choicePill:disabled {{ background: {pill_dis_bg}; border-color: {pill_bd}; color: {pill_dis_fg}; }}",
        f"QPushButton#navPill:checked:disabled, QPushButton#choicePill:checked:disabled {{ background: rgba({sr}, {sg}, {sb}, 135); border-color: rgba({sr}, {sg}, {sb}, 135); color: rgba({ir}, {ig}, {ib}, 200); }}",

        # 大窗口左侧导航激活态（左侧强调竖条 + 柔和背景）
        f"QPushButton#navBtn:checked {{ background: {soft_tint}; border: 1px solid rgb({br}, {bg}, {bb}); border-left: 3px solid rgb({sr}, {sg}, {sb}); color: rgb({tr}, {tg}, {tb}); font-weight: 700; }}",

        # 统一强调色：主按钮 / 顶栏标签 / 小徽章 / 滑块 / 焦点边框 / 下拉选中态
        f"QPushButton#primary {{ background: rgb({sr}, {sg}, {sb}); color: rgb({ir}, {ig}, {ib}); border: none; }}",
        f"QPushButton#primary:hover {{ background: rgb({hr}, {hg}, {hb}); }}",
        f"QPushButton#tab:checked {{ background: {soft_tint}; color: rgb({tr}, {tg}, {tb}); font-weight: 700; }}",
        f'QPushButton#icon[hasUpdate="true"] {{ color: rgb({tr}, {tg}, {tb}); font-weight: 700; }}',
        f"QPushButton#navChip:checked {{ background: {soft_tint}; border-color: rgb({sr}, {sg}, {sb}); color: rgb({tr}, {tg}, {tb}); font-weight: 700; }}",
        f'QLabel[role="chip"] {{ color: rgb({tr}, {tg}, {tb}); background: {soft_tint}; }}',
        f"QSlider::groove:horizontal {{ height: 5px; border-radius: 2px; background: {groove_bg}; }}",
        f"QSlider::sub-page:horizontal {{ height: 5px; border-radius: 2px; background: rgb({sr}, {sg}, {sb}); }}",
        f"QSlider::handle:horizontal {{ width: 14px; height: 14px; margin: -5px 0; border-radius: 7px; background: {handle_bg}; border: 2px solid rgb({sr}, {sg}, {sb}); }}",
        f"QProgressBar::chunk {{ background: rgb({sr}, {sg}, {sb}); border-radius: 5px; }}",
        f"QLineEdit:focus, QComboBox:focus, QPlainTextEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus {{ border-color: rgb({sr}, {sg}, {sb}); }}",
        f"QComboBox QAbstractItemView::item:selected {{ background: rgb({sr}, {sg}, {sb}); color: rgb({ir}, {ig}, {ib}); }}",

        # 拖拽排序列表（AI 平台顺序）
        "QListWidget#orderList { background: transparent; border: none; outline: 0; }",
        f"QListWidget#orderList::item {{ background: {item_bg}; border: 1px solid {item_bd}; border-radius: 9px; padding: 6px 10px; margin: 2px 0; color: {item_fg}; font-size: 12px; font-weight: 600; }}",
        f"QListWidget#orderList::item:hover {{ border-color: rgb({br}, {bg}, {bb}); background: {soft_tint}; }}",
        f"QListWidget#orderList::item:selected {{ background: {soft_tint}; border: 1.5px solid rgb({sr}, {sg}, {sb}); color: {item_fg}; }}",

        # 皮肤缩略图快捷切换卡片
        f"QToolButton#skinCard {{ background: {item_bg}; border: 1px solid {item_bd}; border-radius: 10px; padding: 6px 4px; color: {item_fg}; font-size: 11px; font-weight: 600; }}",
        f"QToolButton#skinCard:hover:!checked {{ border-color: rgb({br}, {bg}, {bb}); background: {pill_hover}; }}",
        f"QToolButton#skinCard:checked {{ background: {soft_tint}; border: 2px solid rgb({sr}, {sg}, {sb}); color: rgb({tr}, {tg}, {tb}); font-weight: 700; }}",
    ]
    lines.extend(_simple_rules(theme))
    if not glass:
        lines.append(f"#card {{ border-color: rgb({br}, {bg}, {bb}); }}")
        lines.append(f"QFrame#row:hover {{ border-color: rgb({br}, {bg}, {bb}); }}")
        lines.append(f"QPushButton#smallBtn:hover {{ border-color: rgb({br}, {bg}, {bb}); }}")
    return "\n" + "\n".join(lines) + "\n"


import functools as _functools


@_functools.lru_cache(maxsize=64)
def _panel_qss_cached(t, accent_hex, glass_opacity, is_win):
    if t == "glass_dark":
        ca = glass_card_alpha("glass_dark")
        box_a = max(6, min(46, int(round(ca * 0.16))))
        row_a = max(5, min(38, int(round(ca * 0.13))))
        qss = (
            QSS_GLASS_DARK
            .replace("rgba(16, 22, 36, 132)", f"rgba(16, 22, 36, {ca})")
            .replace("QFrame#box { background: rgba(255, 255, 255, 18);", f"QFrame#box {{ background: rgba(255, 255, 255, {box_a});")
            .replace("QFrame#row { background: rgba(255, 255, 255, 16);", f"QFrame#row {{ background: rgba(255, 255, 255, {row_a});")
        )
        if is_win:
            qss = qss.replace("border-radius: 18px;", "border-radius: 8px;", 1)
        return qss + _accent_override_qss(t)
    if t == "glass_light":
        ca = glass_card_alpha("glass_light")
        box_a = max(16, min(195, int(round(ca * 0.62))))
        row_a = max(14, min(180, int(round(ca * 0.56))))
        qss = (
            QSS_GLASS_LIGHT
            .replace("rgba(244, 248, 255, 144)", f"rgba(244, 248, 255, {ca})")
            .replace("QFrame#box { background: rgba(255, 255, 255, 106);", f"QFrame#box {{ background: rgba(255, 255, 255, {box_a});")
            .replace("QFrame#row { background: rgba(255, 255, 255, 96);", f"QFrame#row {{ background: rgba(255, 255, 255, {row_a});")
        )
        if is_win:
            qss = qss.replace("border-radius: 18px;", "border-radius: 8px;", 1)
        return qss + _accent_override_qss(t)
    return (QSS_DARK if t == "dark" else QSS) + _accent_override_qss(t)


def panel_qss(theme=None):
    t = theme or get_theme()
    return _panel_qss_cached(t, get_accent_color(), get_glass_opacity(), sys.platform.startswith("win"))


# ---------------------------------------------------------------------------
# 小部件
# ---------------------------------------------------------------------------

def make_label(text="", role=None, wrap=False):
    lab = QLabel(text)
    if role:
        lab.setProperty("role", role)
    lab.setWordWrap(wrap)
    return lab


def set_role(widget, role):
    if widget.property("role") == role:
        return
    widget.setProperty("role", role)
    widget.style().unpolish(widget)
    widget.style().polish(widget)


def make_box(name="box"):
    frame = QFrame()
    frame.setObjectName(name)
    lay = QVBoxLayout(frame)
    lay.setContentsMargins(12, 10, 12, 10)
    lay.setSpacing(5)
    return frame, lay


def _sync_parent_scroll(widget):
    """动态增删卡片或折叠展开后，同步外层 _FitScrollArea 的高度与宽度，防止内容被压扁或裁切。"""
    p = widget
    while p is not None:
        if hasattr(p, "sync_width"):
            p.sync_width()
            QTimer.singleShot(0, p.sync_width)
            return
        p = p.parentWidget()


DETAIL_AGE_NOTE_S = 20 * 60      # 分模型限额、钱包比这更旧就写明是多久前的


class CollapsibleBox(QFrame):
    """可折叠分组卡片：标题行点一下展开/收起，右侧可放快捷控件（如预设选择框）。"""

    def __init__(self, title, expanded=False, right_widget=None, icon=None):
        super().__init__()
        self.setObjectName("box")
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self._title = title
        self._expanded = bool(expanded)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 8, 12, 8)
        lay.setSpacing(6)
        head = QHBoxLayout()
        head.setSpacing(6)
        self.toggle_btn = QPushButton()
        self.toggle_btn.setObjectName("collapseBtn")
        self.toggle_btn.setCursor(Qt.PointingHandCursor)
        if icon is not None:
            self.toggle_btn.setIcon(icon)
            self.toggle_btn.setIconSize(QSize(14, 14))
        self.toggle_btn.clicked.connect(lambda: self.set_expanded(not self._expanded))
        head.addWidget(self.toggle_btn, 1)
        if right_widget is not None:
            head.addWidget(right_widget)
        lay.addLayout(head)
        self.body = QWidget()
        self.body.setAutoFillBackground(False)
        self.body.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.body_lay = QVBoxLayout(self.body)
        self.body_lay.setContentsMargins(0, 2, 0, 2)
        self.body_lay.setSpacing(6)
        lay.addWidget(self.body)
        self._sync(resync_scroll=False)

    def set_title(self, title):
        self._title = title
        self._sync(resync_scroll=False)

    def set_expanded(self, on):
        self._expanded = bool(on)
        self._sync(resync_scroll=True)

    def _sync(self, resync_scroll=True):
        arrow = "▾" if self._expanded else "▸"
        self.toggle_btn.setText(f"{arrow} {self._title}")
        self.body.setVisible(self._expanded)
        self.updateGeometry()
        if resync_scroll:
            _sync_parent_scroll(self)


def clear_layout(lay):
    while lay.count():
        item = lay.takeAt(0)
        w = item.widget()
        if w is not None:
            w.hide()
            w.deleteLater()
        elif item.layout() is not None:
            sub = item.layout()
            clear_layout(sub)
            sub.setParent(None)
            sub.deleteLater()


def load_rgb(pct):
    """占用越高越红。"""
    if pct is None:
        return (190, 180, 186)
    if pct < 60:
        return GOOD
    if pct < 85:
        return WARN
    return BAD


class Bar(QWidget):
    """横条。pad 是上下留给时间刻度的空，细条上刻度才看得见。"""

    MARK_TIP = "竖线是按时间该剩多少：条比竖线短，就是用得偏快"

    def __init__(self, height=8, pad=0):
        super().__init__()
        self.setFixedHeight(height + 2 * pad)
        self.pad = pad
        self.mark = None
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.frac = 0.0
        self.color = QColor(*GOOD)
        self.segments = None

    def set(self, frac, rgb):
        frac = max(0.0, min(1.0, float(frac or 0)))
        color = QColor(*rgb)
        if self.segments is None and abs(frac - self.frac) < 1e-4 and color == self.color:
            return
        self.frac, self.color, self.segments = frac, color, None
        self.update()

    def set_segments(self, parts):
        self.segments = [(max(0.0, float(f)), QColor(*c)) for f, c in parts]
        self.update()

    def set_mark(self, frac):
        """时间刻度画在哪（0~1），None 不画。"""
        if frac != self.mark:
            self.mark = frac
            self.setToolTip(self.MARK_TIP if frac is not None else "")
            self.update()

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        r = QRectF(0, self.pad, self.width(), self.height() - 2 * self.pad)
        rad = r.height() / 2
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(*palette()["bar_bg"]))
        p.drawRoundedRect(r, rad, rad)
        if self.segments:
            path = QPainterPath()
            path.addRoundedRect(r, rad, rad)
            p.setClipPath(path)
            x = 0.0
            for frac, color in self.segments:
                w = r.width() * frac
                if w <= 0:
                    continue
                p.setBrush(color)
                p.drawRect(QRectF(x, 0, w, r.height()))
                x += w
            return
        if self.frac > 0:
            p.setBrush(self.color)
            p.drawRoundedRect(QRectF(0, r.top(), max(r.height(), r.width() * self.frac), r.height()), rad, rad)
        if self.mark is not None:
            p.setBrush(QColor(*palette()["ink"]))
            p.drawRect(QRectF(min(r.width() - 2, r.width() * self.mark), 0, 2, self.height()))


class PeakHoursBar(QWidget):
    """24 小时峰谷时段可视化条：红=高峰、绿=空闲半价、高亮竖线=当前北京时间。"""

    def __init__(self, info=None, parent=None):
        super().__init__(parent)
        self._info = info or {}
        self.setFixedHeight(28)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        if self._info.get("note"):
            self.setToolTip(self._info["note"])

    def set_info(self, info):
        self._info = info or {}
        if self._info.get("note"):
            self.setToolTip(self._info["note"])
        self.update()

    def paintEvent(self, _e):
        info = self._info
        segs = info.get("segments") or ()
        if not segs:
            return
        pal = palette()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        pad_x = 4.0
        bar_y = 3.0
        bar_h = 8.0
        bar_w = max(10.0, self.width() - pad_x * 2)
        rect = QRectF(pad_x, bar_y, bar_w, bar_h)
        rad = bar_h / 2.0

        clip_path = QPainterPath()
        clip_path.addRoundedRect(rect, rad, rad)
        p.save()
        p.setClipPath(clip_path)
        p.setPen(Qt.NoPen)
        for start_m, end_m, is_peak in segs:
            x0 = pad_x + (start_m / 1440.0) * bar_w
            x1 = pad_x + (end_m / 1440.0) * bar_w
            col = QColor(*BAD, 215) if is_peak else QColor(*GOOD, 195)
            p.setBrush(col)
            p.drawRect(QRectF(x0, bar_y, max(1.0, x1 - x0 + 0.4), bar_h))
        p.restore()

        # 当前时刻指针线
        now_frac = max(0.0, min(1.0, float(info.get("now_frac") or 0.0)))
        nx = pad_x + now_frac * bar_w
        p.setPen(QPen(QColor(255, 255, 255, 230), 3.0))
        p.drawLine(QPointF(nx, bar_y - 2.0), QPointF(nx, bar_y + bar_h + 2.0))
        p.setPen(QPen(QColor(*pal["ink"]), 1.6))
        p.drawLine(QPointF(nx, bar_y - 2.0), QPointF(nx, bar_y + bar_h + 2.0))

        # 底部关键小时刻度（0 / 9 / 12 / 14 / 18 / 24）
        ticks = info.get("ticks") or (0, 24)
        f = p.font()
        f.setPixelSize(10)
        p.setFont(f)
        p.setPen(QColor(*pal["muted"]))
        for hr in ticks:
            tx = pad_x + (hr / 24.0) * bar_w
            lbl = str(hr)
            if hr == 0:
                align = Qt.AlignLeft | Qt.AlignVCenter
                tr = QRectF(tx, bar_y + bar_h + 3.0, 24.0, 14.0)
            elif hr == 24:
                align = Qt.AlignRight | Qt.AlignVCenter
                tr = QRectF(tx - 24.0, bar_y + bar_h + 3.0, 24.0, 14.0)
            else:
                align = Qt.AlignHCenter | Qt.AlignVCenter
                tr = QRectF(tx - 12.0, bar_y + bar_h + 3.0, 24.0, 14.0)
            p.drawText(tr, align, lbl)


def make_peak_hours_widget(rule_id, ts=None):
    """构造可嵌入额度卡片的峰谷时段小块（含状态、切换倒计时与 24h 色条）。"""
    from . import peak_hours
    info = peak_hours.evaluate_peak_hours(rule_id, ts=ts)
    if not info:
        return None
    wrap = QFrame()
    wrap.setObjectName("row")
    lay = QVBoxLayout(wrap)
    lay.setContentsMargins(10, 7, 10, 6)
    lay.setSpacing(4)

    top = QHBoxLayout()
    top.setSpacing(6)
    status_prefix = "🔥 " if info["is_peak"] else "🌿 "
    st_lbl = make_label(f"{status_prefix}{info['status_text']}", "warn" if info["is_peak"] else "good")
    top.addWidget(st_lbl)
    top.addStretch(1)
    if info.get("next_text"):
        top.addWidget(make_label(info["next_text"], "tiny"))
    lay.addLayout(top)

    bar = PeakHoursBar(info)
    lay.addWidget(bar)
    wrap.setToolTip(f"{info['name']} · {info['summary']}\n{info['note']}")
    return wrap


class RollLabel(QLabel):
    """数字变的时候滚过去，像余额跳动那样。"""

    def __init__(self, fmt, role="big"):
        super().__init__("—")
        self.setProperty("role", role)
        self._fmt = fmt
        self._val = None
        self._anim = QVariantAnimation(self)
        self._anim.setDuration(700)
        self._anim.setEasingCurve(QEasingCurve.OutCubic)
        self._anim.valueChanged.connect(lambda v: self.setText(self._fmt(float(v))))

    def set_value(self, value):
        value = float(value or 0)
        if self._val is None:
            self._val = value
            self.setText(self._fmt(value))
            return
        if abs(value - self._val) < 1e-6:
            return
        start = self._val
        if self._anim.state() == QAbstractAnimation.Running:
            start = float(self._anim.currentValue())
            self._anim.stop()
        self._anim.setStartValue(start)
        self._anim.setEndValue(value)
        self._val = value
        self._anim.start()


class BarChart(QWidget):
    def __init__(self,formatter=fmt_money):
        super().__init__()
        self.formatter=formatter
        self.setMinimumHeight(120)
        self.setMouseTracking(True)
        self.values, self.labels, self.tips, self.ticks, self.hl = [], [], [], set(), -1
        self._sig = None
        self._font = QFont()
        self._font.setFamilies(FONT_FAMILIES)
        self._font.setPixelSize(10)

    def set_data(self, values, labels, tips, ticks, highlight):
        sig = (tuple(round(float(v), 5) for v in values), tuple(labels), highlight)
        if sig == self._sig:
            return
        self._sig = sig
        self.values = [float(v) for v in values]
        self.labels = list(labels)
        self.tips = list(tips)
        self.ticks = set(ticks)
        self.hl = highlight
        self.update()

    def _plot(self):
        return QRectF(4, 16, max(10, self.width() - 8), max(10, self.height() - 34))

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        p.setFont(self._font)
        pal = palette()
        n = len(self.values)
        if not n or max(self.values) <= 0:
            p.setPen(QColor(*pal["muted"]))
            p.drawText(self.rect(), Qt.AlignCenter, "暂无记录")
            return
        plot = self._plot()
        vmax = max(self.values)
        slot = plot.width() / n
        bw = max(2.0, slot * 0.64)
        p.setPen(QColor(*pal["muted"]))
        p.drawText(QRectF(plot.x(), 0, plot.width(), 14), Qt.AlignLeft | Qt.AlignVCenter, f"峰值 {self.formatter(vmax)}")
        p.setPen(QColor(*pal["grid_line"]))
        p.drawLine(plot.bottomLeft(), plot.bottomRight())
        p.setPen(Qt.NoPen)
        bar_c = QColor(*pal["chart_bar"])
        hl_c = QColor(*pal["chart_hl"])
        for i, v in enumerate(self.values):
            h = plot.height() * (v / vmax)
            if v > 0:
                h = max(h, 2.0)
            x = plot.x() + i * slot + (slot - bw) / 2
            p.setBrush(hl_c if i == self.hl else bar_c)
            rad = min(3.0, bw / 2, h / 2)
            p.drawRoundedRect(QRectF(x, plot.bottom() - h, bw, h), rad, rad)
        p.setPen(QColor(*pal["muted"]))
        for i in sorted(self.ticks):
            if 0 <= i < n:
                cx = plot.x() + i * slot + slot / 2
                p.drawText(QRectF(cx - 24, plot.bottom() + 3, 48, 14), Qt.AlignCenter, self.labels[i])

    def mouseMoveEvent(self, e):
        n = len(self.values)
        if not n:
            return
        plot = self._plot()
        i = int((e.position().x() - plot.x()) // (plot.width() / n))
        if 0 <= i < min(n, len(self.tips)):
            QToolTip.showText(e.globalPosition().toPoint(), self.tips[i], self)


class DayTrack(QWidget):
    """最近 24 小时一个额度窗口用了多少：一条折线，虚线是窗口重置的时刻。"""

    GRID = (0, 50, 100)

    def __init__(self, name, color=None):
        super().__init__()
        self.name = name
        self.color = color              # None 就跟主题强调色
        self.segments, self.resets = [], []
        self.start, self.span = 0.0, 86400.0
        self._hover = self._mouse_x = None
        self.setMinimumHeight(104)
        self.setMouseTracking(True)
        self._font = QFont()
        self._font.setFamilies(FONT_FAMILIES)
        self._font.setPixelSize(10)

    def set_data(self, segments, resets, now, span=86400.0):
        self.segments, self.resets = segments, resets
        self.start, self.span = now - span, span
        self._hover = self.nearest(self._mouse_x)      # 每秒刷新时鼠标可能还停在上面
        self.update()

    def _plot(self):
        return QRectF(30, 8, max(10, self.width() - 38), max(10, self.height() - 28))

    def _pos(self, t, used):
        r = self._plot()
        return QPointF(r.x() + r.width() * (t - self.start) / self.span, r.bottom() - r.height() * used / 100.0)

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        p.setFont(self._font)
        pal, r = palette(), self._plot()
        for v in self.GRID:
            y = self._pos(self.start, v).y()
            p.setPen(QColor(*pal["grid_line"]))
            p.drawLine(QPointF(r.x(), y), QPointF(r.right(), y))
            p.setPen(QColor(*pal["muted"]))
            p.drawText(QRectF(0, y - 7, 26, 14), Qt.AlignRight | Qt.AlignVCenter, f"{v}%")
        first = datetime.datetime.fromtimestamp(self.start).replace(minute=0, second=0, microsecond=0)
        for h in range(1, 26):
            tick = first + datetime.timedelta(hours=h)
            x = self._pos(tick.timestamp(), 0).x()
            if tick.hour % 6 == 0 and r.x() + 12 <= x <= r.right() - 8:
                p.drawText(QRectF(x - 24, r.bottom() + 4, 48, 14), Qt.AlignCenter, f"{tick.hour}:00")
        p.setPen(QPen(QColor(*pal["muted"]), 1, Qt.DashLine))
        for t in self.resets:
            x = self._pos(t, 0).x()
            p.drawLine(QPointF(x, r.top()), QPointF(x, r.bottom()))
        color = QColor(*(self.color or pal["chart_hl"]))
        for seg in self.segments:
            pts = [self._pos(t, u) for t, u in seg]
            if len(pts) == 1:
                p.setPen(Qt.NoPen)
                p.setBrush(color)
                p.drawEllipse(pts[0], 2, 2)
                continue
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(color, 2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            p.drawPolyline(QPolygonF(pts))
        if self._hover:
            at = self._pos(*self._hover)
            p.setPen(QPen(QColor(*pal["muted"]), 1))
            p.drawLine(QPointF(at.x(), r.top()), QPointF(at.x(), r.bottom()))
            p.setPen(Qt.NoPen)
            p.setBrush(color)
            p.drawEllipse(at, 4, 4)

    def nearest(self, x):
        """离鼠标最近的一个点，太远就没有。"""
        if x is None:
            return None
        pts = [pt for seg in self.segments for pt in seg]
        best = min(pts, key=lambda pt: abs(self._pos(*pt).x() - x), default=None)
        return best if best and abs(self._pos(*best).x() - x) <= 24 else None

    def mouseMoveEvent(self, e):
        self._mouse_x = e.position().x()
        self._hover = self.nearest(self._mouse_x)
        if self._hover:
            t, used = self._hover
            QToolTip.showText(e.globalPosition().toPoint(), f"{fmt_clock(t)}   {self.name}已用 {used:.0f}%", self)
        else:
            QToolTip.hideText()
        self.update()

    def leaveEvent(self, _e):
        self._hover = self._mouse_x = None
        self.update()


class Heatmap(QWidget):
    """一年的活跃热力图：一列一周，一格一天，颜色越深用得越多。"""

    def __init__(self):
        super().__init__()
        self.days = []
        self.setFixedHeight(7 * 6 + 4)
        self.setMouseTracking(True)

    def set_days(self, days):
        if days != self.days:
            self.days = list(days)
            _, cell, _ = self._layout()
            if cell:
                self.setFixedHeight(int(7 * cell + 4))
            self.update()

    def _layout(self):
        n = len(self.days)
        if not n:
            return 0, 0.0, 0
        import datetime as _dt
        first = _dt.date.fromisoformat(self.days[0][0])
        offset = first.weekday()                       # 周一在最上面
        cols = (offset + n + 6) // 7
        cell = min(11.0, max(4.0, (self.width() - 4) / max(1, cols)))
        return offset, cell, cols

    def resizeEvent(self, e):
        super().resizeEvent(e)
        _, cell, _ = self._layout()
        if cell:
            self.setFixedHeight(int(7 * cell + 4))

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        pal = palette()
        offset, cell, _ = self._layout()
        if not self.days:
            return
        top = max([t for _, t in self.days] + [1])
        empty_c = QColor(*pal["heat_empty"])
        lo, hi = pal["heat_low"], pal["heat_high"]
        for i, (_day, tok) in enumerate(self.days):
            pos = i + offset
            x, y = 2 + (pos // 7) * cell, 2 + (pos % 7) * cell
            if tok <= 0:
                c = empty_c
            else:
                k = min(1.0, (tok / top) ** 0.5)
                c = QColor(
                    int(lo[0] + (hi[0] - lo[0]) * k),
                    int(lo[1] + (hi[1] - lo[1]) * k),
                    int(lo[2] + (hi[2] - lo[2]) * k),
                )
            p.setPen(Qt.NoPen)
            p.setBrush(c)
            p.drawRoundedRect(QRectF(x, y, cell - 2, cell - 2), 2, 2)

    def mouseMoveEvent(self, e):
        offset, cell, _ = self._layout()
        if not cell:
            return
        col = int((e.position().x() - 2) // cell)
        row = int((e.position().y() - 2) // cell)
        i = col * 7 + row - offset
        if 0 <= row < 7 and 0 <= i < len(self.days):
            day, tok = self.days[i]
            QToolTip.showText(e.globalPosition().toPoint(), f"{day} · {fmt_tokens(tok)} tok", self)


def fmt_cny(usd, rate):
    return f"≈ ¥{usd * rate:,.0f}" if usd * rate >= 100 else f"≈ ¥{usd * rate:.2f}"


def parse_price_text(text):
    """"3 15 0.3" -> [3, 15, 0.3]；空 -> None（恢复默认）；看不懂 -> False。"""
    parts = str(text or "").replace(",", " ").replace("/", " ").split()
    if not parts:
        return None
    try:
        nums = [float(x) for x in parts]
    except ValueError:
        return False
    if len(nums) == 2:
        nums.append(nums[0] * 0.1)
    if len(nums) != 3 or any(x < 0 for x in nums):
        return False
    return nums


# ---------------------------------------------------------------------------
# 额度
# ---------------------------------------------------------------------------

class QuotaPage(QWidget):
    def __init__(self, hub, pet=None):
        super().__init__()
        self.hub = hub
        self.pet = pet
        self._other_keys = None
        self._other_rows = {}
        self._tints = {}
        self._wide = False
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)

        self.signin = make_label("", "warn", wrap=True)     # 命令行说登录快到期了
        self.signin.hide()
        lay.addWidget(self.signin)

        self.empty_box, eb = make_box()
        eb.setSpacing(6)
        self.empty_title = make_label("等待 Claude 额度数据", "h")
        eb.addWidget(self.empty_title)
        self.empty = make_label("", "sub", wrap=True)
        eb.addWidget(self.empty)
        empty_acts = QHBoxLayout()
        empty_acts.setSpacing(6)
        self.empty_connect_btn = QPushButton("⚡ 一键连接 Claude Code")
        self.empty_connect_btn.setObjectName("primary")
        self.empty_connect_btn.setCursor(Qt.PointingHandCursor)
        self.empty_connect_btn.clicked.connect(self._on_connect_claude)
        empty_acts.addWidget(self.empty_connect_btn)
        self.empty_refresh_btn = QPushButton("↻ 立即刷新")
        self.empty_refresh_btn.setObjectName("smallBtn")
        self.empty_refresh_btn.setCursor(Qt.PointingHandCursor)
        self.empty_refresh_btn.clicked.connect(lambda: self.hub.refresh_quota(force=True))
        empty_acts.addWidget(self.empty_refresh_btn)
        empty_acts.addStretch(1)
        eb.addLayout(empty_acts)
        lay.addWidget(self.empty_box)

        # 响应式双栏 Bento 网格：宽窗时「5 小时窗口」与「本周 · 全部模型」并排，避免进度条被拉成超长细条
        self.top_grid = QGridLayout()
        self.top_grid.setContentsMargins(0, 0, 0, 0)
        self.top_grid.setHorizontalSpacing(10)
        self.top_grid.setVerticalSpacing(10)

        self.five_box, b = make_box()
        head = QHBoxLayout()
        head.addWidget(make_label("5 小时窗口", "h"))
        head.addStretch(1)
        self.five_used = make_label("", "sub")
        head.addWidget(self.five_used)
        b.addLayout(head)
        row = QHBoxLayout()
        self.five_big = RollLabel(lambda v: f"剩 {v:.0f}%", "big")
        row.addWidget(self.five_big)
        row.addStretch(1)
        col = QVBoxLayout()
        col.setSpacing(1)
        self.five_reset = make_label("", "sub")
        self.five_reset.setAlignment(Qt.AlignRight)
        self.five_left = make_label("", "sub")
        self.five_left.setAlignment(Qt.AlignRight)
        col.addWidget(self.five_reset)
        col.addWidget(self.five_left)
        row.addLayout(col)
        b.addLayout(row)
        self.five_bar = Bar(9, pad=2)
        b.addWidget(self.five_bar)
        self.five_pred = make_label("", "sub", wrap=True)
        b.addWidget(self.five_pred)
        self.five_local = make_label("", "tiny", wrap=True)
        b.addWidget(self.five_local)
        self.five_src = make_label("", "tiny", wrap=True)
        b.addWidget(self.five_src)
        b.addStretch(1)

        self.week_box, b = make_box()
        head = QHBoxLayout()
        head.addWidget(make_label("本周 · 全部模型", "h"))
        head.addStretch(1)
        self.week_used = make_label("", "sub")
        head.addWidget(self.week_used)
        b.addLayout(head)
        self.week_big = RollLabel(lambda v: f"剩 {v:.0f}%", "big")
        b.addWidget(self.week_big)
        self.week_bar = Bar(9, pad=2)
        b.addWidget(self.week_bar)
        self.week_reset = make_label("", "sub", wrap=True)
        b.addWidget(self.week_reset)
        self.week_local = make_label("", "tiny", wrap=True)
        b.addWidget(self.week_local)
        self.week_pred = make_label("", "sub", wrap=True)
        b.addWidget(self.week_pred)
        self.week_src = make_label("", "tiny", wrap=True)
        b.addWidget(self.week_src)
        b.addStretch(1)

        lay.addLayout(self.top_grid)

        self.day_box, b = make_box()
        b.addWidget(make_label("最近 24 小时已用额度", "h"))
        self.day_tracks = {}
        for idx, key, name, color in ((1, "five_hour", "5 小时", None), (2, "seven_day", "本周", WEEK)):
            title = make_label(name, "sub")
            track = DayTrack(name, color)
            b.addWidget(title)
            b.addWidget(track)
            self.day_tracks[key] = (idx, title, track)
        b.addWidget(make_label("虚线是额度重置的时刻；断开的地方是桌宠没开或没拿到数据。", "tiny", wrap=True))
        lay.addWidget(self.day_box)
        self.day_box.hide()

        self.trend_box, b = make_box()
        b.addWidget(make_label("14 天周额度峰值", "h"))
        self.trend = BarChart(lambda v: f"{v:.0f}%")
        b.addWidget(self.trend)
        lay.addWidget(self.trend_box)
        self.trend_box.hide()

        self.other_box, self.other_lay = make_box()
        self.other_box.hide()
        lay.addWidget(self.other_box)

        self.bottom_grid = QGridLayout()
        self.bottom_grid.setContentsMargins(0, 0, 0, 0)
        self.bottom_grid.setHorizontalSpacing(10)
        self.bottom_grid.setVerticalSpacing(10)

        self.money_box, b = make_box()
        b.addWidget(make_label("钱包", "h"))
        self.money_text = make_label("", "sub", wrap=True)
        b.addWidget(self.money_text)
        b.addStretch(1)

        self.mix_box, b = make_box()
        b.addWidget(make_label("本周分布", "h"))
        self.mix_bar = Bar(9)
        b.addWidget(self.mix_bar)
        self.mix_text = make_label("", "sub", wrap=True)
        b.addWidget(self.mix_text)
        b.addStretch(1)

        lay.addLayout(self.bottom_grid)
        lay.addStretch(1)
        self._apply_grid_layout()

    def _apply_grid_layout(self):
        for g in (self.top_grid, self.bottom_grid):
            while g.count():
                g.takeAt(0)
        if self._wide:
            self.top_grid.addWidget(self.five_box, 0, 0)
            self.top_grid.addWidget(self.week_box, 0, 1)
            self.top_grid.setColumnStretch(0, 1)
            self.top_grid.setColumnStretch(1, 1)
            both_bottom = (not self.money_box.isHidden()) and (not self.mix_box.isHidden())
            if both_bottom:
                self.bottom_grid.addWidget(self.money_box, 0, 0)
                self.bottom_grid.addWidget(self.mix_box, 0, 1)
                self.bottom_grid.setColumnStretch(0, 1)
                self.bottom_grid.setColumnStretch(1, 1)
            else:
                self.bottom_grid.addWidget(self.money_box, 0, 0, 1, 2)
                self.bottom_grid.addWidget(self.mix_box, 1, 0, 1, 2)
                self.bottom_grid.setColumnStretch(0, 1)
                self.bottom_grid.setColumnStretch(1, 1)
        else:
            self.top_grid.addWidget(self.five_box, 0, 0)
            self.top_grid.addWidget(self.week_box, 1, 0)
            self.top_grid.setColumnStretch(0, 1)
            self.top_grid.setColumnStretch(1, 0)
            self.bottom_grid.addWidget(self.money_box, 0, 0)
            self.bottom_grid.addWidget(self.mix_box, 1, 0)
            self.bottom_grid.setColumnStretch(0, 1)
            self.bottom_grid.setColumnStretch(1, 0)

    def set_wide(self, wide):
        w = bool(wide)
        if w != self._wide:
            self._wide = w
            self._apply_grid_layout()
            _sync_parent_scroll(self)

    def _on_connect_claude(self):
        fn = getattr(self.pet, "connect_claude_hooks", None) if self.pet is not None else None
        if callable(fn):
            fn()
            self.refresh()

    def _tint(self, key, widget, rgb):
        if self._tints.get(key) != rgb:
            self._tints[key] = rgb
            widget.setStyleSheet("color: rgb(%d, %d, %d);" % tuple(rgb))

    def refresh(self):
        hub = self.hub
        now = time.time()
        q = hub.quota or {}
        five = hub.window("five_hour")
        week = hub.window("seven_day")
        has = bool(hub.windows())
        note = hub.signin_note() if hasattr(hub, "signin_note") else ""
        self.signin.setText("快要重新登录了：" + note if note else "")
        self.signin.setVisible(bool(note))
        self.empty_box.setVisible(not has)
        for w in (self.money_box, self.mix_box):
            w.setVisible(has)
        if not has:
            self.five_box.hide()
            self.week_box.hide()
            self.other_box.hide()
            self.trend_box.hide()
            try:
                from . import install_hooks
                connected = install_hooks.is_hooks_installed()
            except Exception:
                connected = False
            self.empty_connect_btn.setVisible(self.pet is not None and not connected)
            if hub.quota_error:
                self.empty_title.setText(f"✳ {hub.error_short() or '暂时无法读取 Claude 额度'}")
            elif not connected:
                self.empty_title.setText("✳ 还没连接 Claude Code")
            else:
                self.empty_title.setText("✳ 正在获取 Claude 额度…")
            text = hub.stale_note() or (
                f"{hub.quota_error}\n登录 Claude Code 后会自动同步，也可点击下方重试。" if hub.quota_error
                else "点击下方一键连接 Claude Code，或直接发一条消息后这里会自动亮起。"
            )
            old = {w.get("key"): w for w in q.get("windows") or []}
            if old.get("five_hour") or old.get("seven_day"):
                bits = [f"{name} 已用 {old[k]['used']:.0f}%" for k, name in (("five_hour", "5 小时"), ("seven_day", "本周"))
                        if old.get(k)]
                text += "\n\n上次记录：" + "，".join(bits)
            self.empty.setText(text)
            return

        self.five_box.setVisible(five is not None)
        if five is not None:
            used = five["used"]
            remain = max(0.0, 100.0 - used)
            rgb = MUTED if five.get("age", 0) >= DETAIL_AGE_NOTE_S else remain_rgb(remain)
            self.five_src.setText(hub.window_note("five_hour"))
            self.five_big.set_value(remain)
            self._tint("five", self.five_big, rgb)
            used_text = f"已用 {used:.0f}%"
            self.five_used.setText(used_text)
            self.five_bar.set(remain / 100.0, rgb)
            self.five_bar.set_mark(pace.mark(five, now))
            reset = five.get("resets_at")
            if five.get("after_reset"):
                self.five_reset.setText("已重置")
                self.five_left.setText("刷新中…")
            elif reset:
                self.five_reset.setText(f"⏱ {fmt_clock(reset)}")
                self.five_left.setText(f"剩 {fmt_span(reset - now)}")
            else:
                self.five_reset.setText("")
                self.five_left.setText("")
            eta = hub.predict("five_hour")
            if used >= 100:
                pred, role = "⚠ 已用完，等重置", "warn"
            elif eta and reset and eta < reset - now:
                pred, role = f"⚠ 预计 {fmt_span(eta)} 用完（早于重置 {fmt_span(reset - now - eta)}）", "warn"
            elif eta:
                pred, role = "✓ 够用到重置", "good"
            else:
                pred, role = "", "sub"
            self.five_pred.setText(pred)
            self.five_pred.setVisible(bool(pred))
            set_role(self.five_pred, role)
            win = hub.local_window("five_hour")
            per = hub.cost_per_percent()
            bits = []
            if win and win[0]:
                bits.append(f"本机 {fmt_tokens(win[0])} · ≈{fmt_money(win[1])}")
                if per:
                    bits.append(f"1%≈{fmt_money(per)}")
            share = hub.other_share("five_hour")
            if share:
                bits.append(f"本机 {share[0]:.0f}% / 其它 {share[1]:.0f}%")
            if bits:
                self.five_local.setText(" · ".join(bits))
                self.five_local.show()
            else:
                self.five_local.hide()

        self.week_box.setVisible(week is not None)
        if week is not None:
            used = week["used"]
            remain = max(0.0, 100.0 - used)
            rgb = MUTED if week.get("age", 0) >= DETAIL_AGE_NOTE_S else WEEK if remain > 20 else remain_rgb(remain)
            self.week_src.setText(hub.window_note("seven_day"))
            self.week_big.set_value(remain)
            self._tint("week", self.week_big, rgb)
            self.week_used.setText(f"已用 {used:.0f}%")
            self.week_bar.set(remain / 100.0, rgb)
            self.week_bar.set_mark(pace.mark(week, now))
            reset = week.get("resets_at")
            if reset:
                self.week_reset.setText(f"⏱ {fmt_clock(reset)} · {fmt_span(reset - now)}")
            else:
                self.week_reset.setText("已重置，刷新中…" if week.get("after_reset") else "")
            win = hub.local_window("seven_day")
            share = hub.other_share("seven_day")
            wbits = []
            if win and win[0]:
                wbits.append(f"本机 {fmt_tokens(win[0])} · ≈{fmt_money(win[1])}")
                if share:
                    wbits.append(f"本机 {share[0]:.0f}% / 其它 {share[1]:.0f}%")
            self.week_local.setVisible(bool(wbits))
            if wbits:
                self.week_local.setText(" · ".join(wbits))
            weta = hub.predict("seven_day")
            if used >= 100:
                wpred, role = "⚠ 本周已用完", "warn"
            elif weta and reset and weta < reset - now:
                wpred, role = f"⚠ 预计 {fmt_span(weta)} 用完", "warn"
            elif weta:
                wpred, role = "✓ 够用到重置", "good"
            else:
                wpred, role = "", "sub"
            self.week_pred.setText(wpred)
            self.week_pred.setVisible(bool(wpred))
            set_role(self.week_pred, role)

        hist = getattr(hub, "long_history", None)
        self._fill_day_tracks(hub, hist)
        days = hist.daily(14) if hist else []
        self.trend_box.setVisible(sum(1 for _, _, w in days if w is not None) >= 2)
        if days:
            vals = [w or 0.0 for _, _, w in days]
            self.trend.set_data(vals, [d[5:].replace("-", "/") for d, _, _ in days],
                                [f"{d}   本周额度最高用到 {w:.0f}%" if w is not None else f"{d}   没有数据"
                                 for d, _, w in days],
                                {i for i in range(len(days)) if (len(days) - 1 - i) % 4 == 0}, len(days) - 1)

        self._fill_others([w for w in hub.windows() if w["key"] not in ("five_hour", "seven_day")])

        lines = []
        for m in q.get("money") or []:
            s = f"{m['label']}：{fmt_money(m['remaining'])} / {fmt_money(m['limit'])}"
            if m.get("resets_at"):
                s += f"（{fmt_clock(m['resets_at'])} 到期）"
            lines.append(s)
        ex = q.get("extra") or {}
        s = ""
        if ex.get("enabled"):
            s = "额外用量：已开"
            if ex.get("used") is not None:
                s += f" · 本月 {fmt_money(ex['used'])}"
            if ex.get("limit"):
                s += f" / {fmt_money(ex['limit'])}"
            if ex.get("reached"):
                s += "（已达上限）"
        elif ex:                      # 状态栏和命令行都不报这一项，没有数据就不说"已关"
            s = "额外用量：已关"
        if s:
            lines.append(s)
        detail_age = hub.detail_age()
        if q and detail_age >= DETAIL_AGE_NOTE_S:
            lines.append(f"（{fmt_span(detail_age)}前的数据）")
        self.money_text.setText("\n".join(lines))

        mix = q.get("breakdown") or []
        self.mix_box.setVisible(bool(mix))
        if mix:
            self.mix_bar.set_segments([(pct / 100.0, MIX_RGB.get(name, (200, 180, 190))) for name, pct in mix])
            self.mix_text.setText("   ".join(f"{name} {pct:.0f}%" for name, pct in mix))
        if self._wide:
            self._apply_grid_layout()

    def _fill_day_tracks(self, hub, hist):
        now = time.time()
        shown = False
        for key, (idx, title, track) in self.day_tracks.items():
            segments, resets = hist.track(idx, now) if hist else ([], [])
            has = sum(len(s) for s in segments) >= 2
            title.setVisible(has)
            track.setVisible(has)
            shown = shown or has
            win = hub.window(key)
            if has and win and not win.get("after_reset") and win["used"] >= segments[-1][-1][1] \
                    and now - win["age"] - segments[-1][-1][0] < 1800:
                segments[-1].append((now - win["age"], win["used"]))    # 接到现在的数字，图和大字对得上
            track.set_data(segments, resets, now)
        self.day_box.setVisible(shown)

    def _fill_others(self, wins):
        keys = tuple(w["key"] for w in wins)
        if keys != self._other_keys:
            self._other_keys = keys
            clear_layout(self.other_lay)
            self._other_rows = {}
            if wins:
                self.other_lay.addWidget(make_label("分模型 / 分产品的限额", "h"))
            for w in wins:
                top = QHBoxLayout()
                top.addWidget(make_label(w["label"], "sub"))
                top.addStretch(1)
                val = make_label("", "sub")
                top.addWidget(val)
                self.other_lay.addLayout(top)
                bar = Bar(6, pad=2)
                self.other_lay.addWidget(bar)
                self._other_rows[w["key"]] = (val, bar)
        self.other_box.setVisible(bool(wins))
        for w in wins:
            val, bar = self._other_rows[w["key"]]
            remain = max(0.0, 100.0 - w["used"])
            text = f"已用 {w['used']:.0f}%"
            if w.get("resets_at"):
                text += f" · {fmt_clock(w['resets_at'])} 重置"
            if (w.get("age") or 0) >= DETAIL_AGE_NOTE_S:
                text += f" · {fmt_span(w['age'])}前的数据"
            val.setText(text)
            old = (w.get("age") or 0) >= DETAIL_AGE_NOTE_S
            bar.set(remain / 100.0, MUTED if old else remain_rgb(remain))
            bar.set_mark(pace.mark(w, time.time()))


# ---------------------------------------------------------------------------
# 用量统计
# ---------------------------------------------------------------------------

class StatsPage(QWidget):
    RANGES = (("r1", "今天"), ("r7", "7天"), ("r30", "30天"), ("rmonth", "本月"), ("rall", "全部"))
    LOCAL = (("prompts", "你发的消息"), ("turns", "完成的回合"), ("tools", "工具调用"), ("edits", "改文件"),
             ("waits", "等你确认"), ("approvals", "在桌宠上审批"), ("errors", "报错"))

    def __init__(self, hub, pet):
        super().__init__()
        self.hub = hub
        self.pet = pet
        self.range = "r1"
        self._key = None
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)

        row = QHBoxLayout()
        row.setSpacing(4)
        self.group = QButtonGroup(self)
        for i, (_, text) in enumerate(self.RANGES):
            btn = QPushButton(text)
            btn.setObjectName("tab")
            btn.setCheckable(True)
            btn.setChecked(i == 0)
            btn.setCursor(Qt.PointingHandCursor)
            self.group.addButton(btn, i)
            row.addWidget(btn)
        row.addStretch(1)
        self.unified_btn = QPushButton("📊 统一")
        self.unified_btn.setObjectName("smallBtn")
        self.unified_btn.setToolTip("打开跨平台统一统计看板")
        self.unified_btn.setCursor(Qt.PointingHandCursor)
        self.unified_btn.clicked.connect(self._open_unified)
        row.addWidget(self.unified_btn)
        self.group.idClicked.connect(self._pick)
        lay.addLayout(row)

        self.loading = make_label("正在扫描对话记录…", "sub", wrap=True)
        lay.addWidget(self.loading)

        self.head, b = make_box()
        b.addWidget(make_label("API 估值", "sub"))
        self.money = RollLabel(fmt_money, "big")
        b.addWidget(self.money)
        self.extra = make_label("", "sub", wrap=True)      # 人民币、未计价、订阅回本
        b.addWidget(self.extra)
        self.totals = make_label("", "sub", wrap=True)
        b.addWidget(self.totals)
        grid = QGridLayout()
        grid.setHorizontalSpacing(8)
        grid.setVerticalSpacing(0)
        self.tok = {}
        for col, (key, text) in enumerate((("in", "输入"), ("out", "输出"), ("cw", "缓存写"), ("cr", "缓存读"))):
            v = make_label("0", "h")
            v.setAlignment(Qt.AlignCenter)
            t = make_label(text, "tiny")
            t.setAlignment(Qt.AlignCenter)
            grid.addWidget(v, 0, col)
            grid.addWidget(t, 1, col)
            self.tok[key] = v
        b.addLayout(grid)
        lay.addWidget(self.head)

        self.chart_box, b = make_box()
        self.chart_title = make_label("", "h")
        b.addWidget(self.chart_title)
        self.chart = BarChart()
        b.addWidget(self.chart)
        lay.addWidget(self.chart_box)

        self.heat_box, b = make_box()
        self.heat_title = make_label("年活跃度", "h")
        b.addWidget(self.heat_title)
        self.heat = Heatmap()
        b.addWidget(self.heat)
        lay.addWidget(self.heat_box)

        self.model_box, self.model_lay = make_box()
        lay.addWidget(self.model_box)
        self.proj_box, self.proj_lay = make_box()
        lay.addWidget(self.proj_box)
        self.sess_box, self.sess_lay = make_box()
        lay.addWidget(self.sess_box)

        self.price_box, self.price_lay = make_box()
        lay.addWidget(self.price_box)

        self.money_box, b = make_box()
        b.addWidget(make_label("订阅与汇率", "h"))
        st = getattr(pet, "settings", None)
        row2 = QHBoxLayout()
        row2.addWidget(make_label("月费 $", "sub"))
        self.fee = QDoubleSpinBox()
        self.fee.setRange(0, 10000)
        self.fee.setDecimals(0)
        self.fee.setSpecialValueText("不填")
        self.fee.setValue(float(st.value("sub_fee_usd", 0) or 0) if st else 0)
        row2.addWidget(self.fee)
        row2.addSpacing(8)
        row2.addWidget(make_label("1 USD = ¥", "sub"))
        self.rate = QDoubleSpinBox()
        self.rate.setRange(0, 100)
        self.rate.setDecimals(2)
        self.rate.setSingleStep(0.05)
        self.rate.setSpecialValueText("不换算")
        self.rate.setValue(float(st.value("usd_cny", 0) or 0) if st else 0)
        row2.addWidget(self.rate)
        row2.addStretch(1)
        b.addLayout(row2)
        self.fee.valueChanged.connect(lambda v: self._save_setting("sub_fee_usd", v))
        self.rate.valueChanged.connect(lambda v: self._save_setting("usd_cny", v))
        lay.addWidget(self.money_box)

        self.keep_hint = make_label("", "tiny", wrap=True)
        lay.addWidget(self.keep_hint)

        self.local_box, b = make_box()
        b.addWidget(make_label("今日桌宠记录", "h"))
        self.local_text = make_label("", "sub", wrap=True)
        b.addWidget(self.local_text)
        lay.addWidget(self.local_box)

        lay.addWidget(make_label("按 API 标价估算（非实际扣费）· 价格表支持自定义", "tiny", wrap=True))
        lay.addStretch(1)

    def _open_unified(self):
        panel = getattr(self.pet, "panel", None)
        if panel is not None and hasattr(panel, "show_dashboard"):
            panel.show_dashboard()

    def _pick(self, idx):
        self.range = self.RANGES[idx][0]
        self._key = None
        self.refresh()

    def _save_setting(self, key, value):
        st = getattr(self.pet, "settings", None)
        if st is not None:
            st.setValue(key, float(value))
        self._key = None
        self.refresh()

    def _extra_text(self, s):
        parts = []
        rate = self.rate.value()
        if rate > 0:
            parts.append(fmt_cny(s.get("cost", 0.0), rate))
        if s.get("unpriced"):
            parts.append(f"另有 {fmt_tokens(s['unpriced'])} tokens 未计价（价格表里没有这个模型）")
        fee = self.fee.value()
        if fee > 0 and self.range == "rmonth":
            times = s.get("cost", 0.0) / fee
            parts.append(f"本月相当于订阅费的 {times:.1f} 倍" + ("，已经回本" if times >= 1 else ""))
        elif fee > 0 and self.range == "r30":
            parts.append(f"近 30 天相当于一个月订阅费的 {s.get('cost', 0.0) / fee:.1f} 倍")
        return " · ".join(parts)

    def refresh(self):
        snap = self.hub.local or {}
        ready = bool(snap.get("ready"))
        self.loading.setVisible(not ready)
        for w in (self.head, self.chart_box, self.model_box, self.proj_box, self.sess_box, self.heat_box,
                  self.price_box, self.money_box):
            w.setVisible(ready)
        stats = getattr(self.pet, "stats", {}) or {}
        # These old hook counters combine both providers. Do not label them Claude statistics.
        self.local_box.hide()
        parts = [f"{label} {stats.get(k, 0)}" for k, label in self.LOCAL]
        work = int(stats.get("work_s", 0) or 0)
        if work:
            parts.append(f"Claude 干活 {fmt_span(work)}")
        self.local_text.setText("，".join(parts))
        if not ready:
            return
        key = (snap.get("at"), self.range, self.pet.privacy, getattr(self.hub, "price_status", ""))
        if key == self._key:
            return
        self._key = key
        s = snap.get(self.range) or {}
        self.money.set_value(s.get("cost", 0.0))
        extra = self._extra_text(s)
        self.extra.setText(extra)
        self.extra.setVisible(bool(extra))
        hit = s.get("cache_hit")
        hit_text = f" · 缓存命中 {hit * 100:.0f}%" if hit is not None else ""
        since = f" · 从 {s['since']} 起" if s.get("since") else ""
        totals = (f"{fmt_tokens(s.get('tokens', 0))} tokens · {s.get('msgs', 0)} 条回复 · "
                  f"{s.get('nsessions', 0)} 个会话{hit_text}{since}")
        devices = s.get("devices") or []
        if len(devices) > 1:        # 接了别的电脑的记录，就分开列出每台各用了多少
            totals += "\n" + "　".join(f"{name} {fmt_money(c)}（{fmt_tokens(t)}）" for name, c, t in devices)
        self.totals.setText(totals)
        for k, lab in self.tok.items():
            lab.setText(fmt_tokens(s.get(k, 0)))
        if self.range == "r1":
            hours = s.get("hours") or [0.0] * 24
            htok = s.get("htok") or [0] * 24
            self.chart_title.setText("今天每小时（按 API 价）")
            self.chart.set_data(hours, [str(h) for h in range(24)],
                                [f"{h}:00–{h}:59   {fmt_money(hours[h])} · {fmt_tokens(htok[h])} tokens" for h in range(24)],
                                {0, 6, 12, 18, 23}, time.localtime().tm_hour)
        else:
            series = s.get("series") or []
            n = len(series)
            ticks = set(range(n)) if n <= 7 else {i for i in range(n) if (n - 1 - i) % 5 == 0}
            self.chart_title.setText("最近 90 天每天（按 API 价）" if self.range == "rall" and n >= 90
                                     else "每天（按 API 价）")
            self.chart.set_data([c for _, c, _ in series], [d[5:].replace("-", "/") for d, _, _ in series],
                                [f"{d}   {fmt_money(c)} · {fmt_tokens(t)} tokens" for d, c, t in series], ticks, n - 1)
        self._fill_models(s.get("models") or [], s.get("cost", 0.0))
        self._fill_projects(s.get("projects") or [], s.get("cost", 0.0))
        self._fill_sessions(s.get("sessions") or [])
        act = snap.get("activity") or {}
        self.heat.set_days(act.get("days") or [])
        self.heat_title.setText(f"年活跃度 · 连 {act.get('streak', 0)} 天 · 最长 {act.get('best', 0)} 天 · 共 {act.get('active', 0)} 天")
        self._fill_prices(snap.get("prices") or [])
        keep = int(snap.get("cleanup_days") or 30)
        self.keep_hint.setText(f"日汇总已永久归档 · Claude 原始日志保留 {keep} 天")

    def _fill_models(self, models, total):
        clear_layout(self.model_lay)
        self.model_lay.addWidget(make_label("按模型", "h"))
        if not models:
            self.model_lay.addWidget(make_label("这段时间没有记录", "sub"))
            return
        for i, (name, cost, tokens, msgs) in enumerate(models[:6]):
            share = cost / total if total > 0 else 0.0
            top = QHBoxLayout()
            top.addWidget(make_label(name, "sub"))
            top.addStretch(1)
            top.addWidget(make_label(f"{fmt_money(cost)} · {share * 100:.0f}% · {msgs} 条", "sub"))
            self.model_lay.addLayout(top)
            bar = Bar(6)
            bar.set(share, MODEL_RGB[i % len(MODEL_RGB)])
            self.model_lay.addWidget(bar)

    def _fill_projects(self, projects, total):
        clear_layout(self.proj_lay)
        self.proj_lay.addWidget(make_label("按项目（文件夹）", "h"))
        if not projects:
            self.proj_lay.addWidget(make_label("这段时间没有记录", "sub"))
            return
        private = getattr(self.pet, 'privacy', False)
        for i, (name, cost, tokens) in enumerate(projects[:5]):
            share = cost / total if total > 0 else 0.0
            top = QHBoxLayout()
            top.addWidget(make_label(f"项目 {i + 1}" if private else clip(name, 22), "sub"))
            top.addStretch(1)
            top.addWidget(make_label(f"{fmt_money(cost)} · {fmt_tokens(tokens)}", "sub"))
            self.proj_lay.addLayout(top)
            bar = Bar(6)
            bar.set(share, MODEL_RGB[(i + 1) % len(MODEL_RGB)])
            self.proj_lay.addWidget(bar)

    def _fill_sessions(self, sessions):
        clear_layout(self.sess_lay)
        self.sess_lay.addWidget(make_label("最费的会话（点一下看明细）", "h"))
        if not sessions:
            self.sess_lay.addWidget(make_label("这段时间没有记录", "sub"))
            return
        private = getattr(self.pet, 'privacy', False)
        for sid, title, cost, tokens in sessions[:5]:
            row = QHBoxLayout()
            name = QPushButton('Claude 会话' if private else clip(title, 22))
            name.setObjectName("tab")
            name.setCursor(Qt.PointingHandCursor)
            name.setToolTip('' if private else title)
            name.clicked.connect(lambda _=False, sid=sid: self.show_session(sid))
            row.addWidget(name)
            row.addStretch(1)
            row.addWidget(make_label(f"{fmt_money(cost)} · {fmt_tokens(tokens)}", "sub"))
            self.sess_lay.addLayout(row)

    def session_text(self, sid):
        d = ((self.hub.local or {}).get("detail") or {}).get(sid)
        if not d:
            return "这个会话的明细还没算好，过半分钟再点一下。"
        private = getattr(self.pet, 'privacy', False)
        lines = [f"标题：{'（隐私模式下不显示）' if private else d['title']}"]
        if d.get("project") and not private:
            lines.append(f"项目：{d['project']}")
        lines.append(f"一共：{fmt_tokens(d['tokens'])} tokens · 按 API 价 {fmt_money(d['cost'])}")
        if d.get("days"):
            lines.append("")
            lines.append("每天：")
            for day, cost, tok in d["days"]:
                lines.append(f"  {day}   {fmt_money(cost)} · {fmt_tokens(tok)} tokens")
        return "\n".join(lines)

    def show_session(self, sid):
        QMessageBox.information(self, "会话明细", self.session_text(sid))

    def _fill_prices(self, rows):
        clear_layout(self.price_lay)
        self.price_lay.addWidget(make_label("价格表（每百万 token，美元：输入 / 输出 / 缓存读）", "h"))
        if not rows:
            self.price_lay.addWidget(make_label("还没读到任何模型", "sub"))
            self._add_price_update_row()
            return
        for key, pretty, price, custom in rows:
            row = QHBoxLayout()
            row.addWidget(make_label(pretty, "sub"))
            row.addStretch(1)
            text = "未计价" if not price else " / ".join(f"{x:g}" for x in price[:3])
            row.addWidget(make_label(text + ("（你改过）" if custom else ""), "warn" if not price else "sub"))
            btn = QPushButton("改")
            btn.setObjectName("tab")
            btn.setCursor(Qt.PointingHandCursor)
            btn.clicked.connect(lambda _=False, k=key, p=pretty, pr=price: self.edit_price(k, p, pr))
            row.addWidget(btn)
            self.price_lay.addLayout(row)
        self._add_price_update_row()
        self.price_lay.addWidget(make_label("改了只影响以后的回复，之前算过的不重算。", "tiny", wrap=True))

    def _add_price_update_row(self):
        from . import price_feed
        if not hasattr(self.hub, "update_prices"):
            return
        at = price_feed.load_online()[1]
        note = self.hub.price_status or (f"官方价格 · {fmt_ago(at)}更新" if at else "现在用的是程序自带的价格")
        row = QHBoxLayout()
        row.addWidget(make_label(note, "tiny", wrap=True), 1)
        btn = QPushButton("在线更新")
        btn.setObjectName("smallBtn")
        btn.setCursor(Qt.PointingHandCursor)
        btn.setToolTip("从 Anthropic 官方定价页读最新的 Claude 价格，你手动改过的不动")
        btn.setEnabled(not self.hub.price_busy)
        btn.clicked.connect(self.hub.update_prices)
        row.addWidget(btn)
        self.price_lay.addLayout(row)
        st = getattr(self.pet, "settings", None)
        if st is not None:
            auto = QCheckBox("每周自动更新价格")
            auto.setChecked(st.value("auto_price_update", False, type=bool))
            auto.toggled.connect(lambda on: st.setValue("auto_price_update", bool(on)))
            self.price_lay.addWidget(auto)

    def edit_price(self, key, pretty, price):
        cur = " ".join(f"{x:g}" for x in (price or [])[:3])
        text, ok = QInputDialog.getText(self, f"改 {pretty} 的价格",
                                        "每百万 token 多少美元：输入 输出 缓存读（空格隔开）。\n清空 = 恢复默认。",
                                        text=cur)
        if not ok:
            return
        price = parse_price_text(text)
        if price is False:
            QMessageBox.warning(self, "没看懂", "要填三个数字，比如：3 15 0.3")
            return
        setter = getattr(self.hub, "set_price", None)
        if setter:
            setter(key, price)
        self._key = None


# ---------------------------------------------------------------------------
# 会话
# ---------------------------------------------------------------------------

class SessionRow(QFrame):
    def __init__(self, s, pet):
        super().__init__()
        self.setObjectName("row")
        self.sid = s.id
        self.pet = pet
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip("点一下把这个会话的窗口叫到前面")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 9, 12, 9)
        lay.setSpacing(3)
        top = QHBoxLayout()
        dot = QLabel("●")
        dot.setStyleSheet("color: rgb(%d, %d, %d); font-size: 12px;" % STATE_RGB.get(s.color_key(), (190, 180, 186)))
        top.addWidget(dot)
        provider = "Codex" if s.provider == "codex" else "Claude"
        top.addWidget(make_label(f"{provider} · {clip(s.name(), 18)}", "h"))
        top.addStretch(1)
        top.addWidget(make_label(s.status_text(), "sub"))
        lay.addLayout(top)
        act = s.activity_text(pet.privacy)
        if act:
            lay.addWidget(make_label(act, "sub", wrap=True))
        facts = s.facts()
        if facts:
            lay.addWidget(make_label(facts, "tiny", wrap=True))
        if s.unseen and s.last_message and not pet.privacy:
            lay.addWidget(make_label("“" + clip(s.last_message, 70) + "”", "tiny", wrap=True))

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.pet.focus_session(self.sid)
            event.accept()


class SessionsPage(QWidget):
    def __init__(self, pet, provider='claude'):
        super().__init__()
        self.pet = pet
        self.provider = provider
        self._sig = None
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)
        self.list_lay = QVBoxLayout()
        self.list_lay.setSpacing(8)
        lay.addLayout(self.list_lay)
        self.widget_box, self.widget_lay = make_box()
        lay.addWidget(self.widget_box)
        note='只列出 Claude 会话。点一个会话打开原窗口；需要确认时仍可用桌宠的确认卡片。'
        if provider=='codex':
            note='只列出 Codex 会话。需要确认时请回原窗口处理。'
        lay.addWidget(make_label(note, "tiny", wrap=True))
        lay.addStretch(1)

    def refresh(self):
        pet = self.pet
        sessions = [s for s in pet.tracker.ordered() if s.provider == self.provider]
        sig = tuple((s.id, s.state, s.activity, s.status_text(), s.facts(), s.unseen, s.last_message[:24])
                    for s in sessions) + (pet.privacy,)
        wsig = tuple((w["id"], w["title"], w["value"]) for w in pet.widgets.values())
        if (sig, wsig) == self._sig:
            return
        self._sig = (sig, wsig)
        clear_layout(self.list_lay)
        if not sessions:
            name='Codex' if self.provider=='codex' else 'Claude'
            self.list_lay.addWidget(make_label(f"现在没有 {name} 会话在跑。新开一个会话，或者在已有会话里发条消息，"
                                               "这里就会出现。", "sub", wrap=True))
        for s in sessions:
            self.list_lay.addWidget(SessionRow(s, pet))
        clear_layout(self.widget_lay)
        self.widget_box.setVisible(bool(pet.widgets) and self.provider=='claude')
        if pet.widgets and self.provider=='claude':
            self.widget_lay.addWidget(make_label("小组件", "h"))
            for w in pet.widgets.values():
                row = QHBoxLayout()
                row.addWidget(make_label(clip(w["title"], 16), "sub"))
                row.addStretch(1)
                val = make_label(clip(w["value"], 30), "h")
                val.setToolTip(f"{fmt_ago(w['at'])}更新")
                row.addWidget(val)
                self.widget_lay.addLayout(row)


# ---------------------------------------------------------------------------
# 电脑
# ---------------------------------------------------------------------------

class CodexPage(QWidget):
    def __init__(self, pet):
        super().__init__()
        self.pet = pet
        self._wide = False
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)
        self.info = make_label("", "sub", wrap=True)
        lay.addWidget(self.info)
        self.win_grid = QGridLayout()
        self.win_grid.setContentsMargins(0, 0, 0, 0)
        self.win_grid.setHorizontalSpacing(10)
        self.win_grid.setVerticalSpacing(10)
        self.rows = {}
        self._win_boxes = []
        for key, label in (("five_hour", "5 小时窗口"), ("seven_day", "每周额度")):
            box, col = make_box()
            title = make_label(label, "h")
            col.addWidget(title)
            value = make_label("等待 Codex 用量记录", "mid")
            col.addWidget(value)
            bar = Bar(9, pad=2)
            col.addWidget(bar)
            note = make_label("", "tiny", wrap=True)
            col.addWidget(note)
            col.addStretch(1)
            self._win_boxes.append(box)
            self.rows[key] = title, value, bar, note
        lay.addLayout(self.win_grid)
        box, col = make_box()
        col.addWidget(make_label("活跃会话", "h"))
        self.tokens = make_label("", "sub", wrap=True)
        col.addWidget(self.tokens)
        lay.addWidget(box)
        lay.addWidget(make_label("2 分钟轮询账户额度 · 显示实际 Token 数", "tiny", wrap=True))
        lay.addStretch(1)
        self._apply_grid_layout()

    def _apply_grid_layout(self):
        while self.win_grid.count():
            self.win_grid.takeAt(0)
        boxes = [b for b in self._win_boxes if not b.isHidden()]
        if self._wide and len(boxes) >= 2:
            self.win_grid.addWidget(boxes[0], 0, 0)
            self.win_grid.addWidget(boxes[1], 0, 1)
            self.win_grid.setColumnStretch(0, 1)
            self.win_grid.setColumnStretch(1, 1)
        else:
            for idx, box in enumerate(boxes):
                self.win_grid.addWidget(box, idx, 0)
            self.win_grid.setColumnStretch(0, 1)
            self.win_grid.setColumnStretch(1, 0)

    def set_wide(self, wide):
        w = bool(wide)
        if w != self._wide:
            self._wide = w
            self._apply_grid_layout()
            _sync_parent_scroll(self)

    def refresh(self):
        hub = self.pet.codex
        # 有的套餐只有周额度：已经拿到别的窗口时，没有的那个不占位置，不然会一直写着"等待数据"
        have = [bool(hub.window(key)) for key in self.rows]
        show = have if any(have) else [True] * len(have)
        if show != [not b.isHidden() for b in self._win_boxes]:
            for box, on in zip(self._win_boxes, show):
                box.setVisible(on)
            self._apply_grid_layout()
            _sync_parent_scroll(self)
        plan = (hub.quota or {}).get('plan')
        self.info.setText(('Codex · ' + plan.capitalize() if plan else 'Codex') + '  ·  ' +
                          (hub.error or hub.quota_status()))
        for key, (title, value, bar, note) in self.rows.items():
            w = hub.window(key)
            if not w:
                value.setText('等待数据')
                bar.set(0, MUTED)
                bar.set_mark(None)
                note.setText(hub.quota_error or '查询中，可点 ↻ 刷新')
                continue
            remain = max(0., 100. - w['used'])
            title.setText(f"{w['label']}额度" if w.get('label') else title.text())
            cached = '（缓存）' if w.get('expired') or w.get('stale') else ''
            value.setText(f"剩 {remain:.0f}% · 已用 {w['used']:.0f}%{cached}")
            bar.set(remain / 100., remain_rgb(remain))
            bar.set_mark(pace.mark(w, time.time()))
            reset = w.get('resets_at')
            text = f'⏱ {fmt_clock(reset)}' if reset else '无重置时间'
            if w.get('expired'):
                text += ' · 已过期，等刷新'
            elif w.get('stale'):
                text += ' · 数据较旧'
            elif reset:
                text += f' · 剩 {fmt_span(reset - time.time())}'
            note.setText(text)
        lines = []
        for s in self.pet.tracker.ordered():
            if s.provider != 'codex':
                continue
            title = '会话' if self.pet.privacy else clip(s.name(), 22)
            total = s.tokens.get('total_tokens') or 0
            inp = s.tokens.get('input_tokens') or 0
            cached = s.tokens.get('cached_input_tokens') or 0
            hit = f" ({cached / inp * 100:.0f}%)" if inp > 0 else ""
            lines.append(f'{title} · {fmt_tokens(total)} tok\n缓存 {fmt_tokens(cached)}{hit} · 本轮 {fmt_tokens(s.turn_tokens)}')
        self.tokens.setText('\n\n'.join(lines) or '无活跃 Codex 会话')


class CodexStatsPage(QWidget):
    RANGES = (("r1", "今日"), ("r7", "7天"), ("r30", "30天"), ("rmonth", "本月"), ("rall", "全部"))

    def __init__(self, hub, pet):
        super().__init__()
        self.setSizePolicy(QSizePolicy.Preferred,QSizePolicy.Minimum)
        self.hub, self.pet = hub, pet
        self.range='r1'
        self._key=None
        lay=QVBoxLayout(self)
        lay.setContentsMargins(0,0,0,0)
        lay.setSpacing(10)
        row=QHBoxLayout()
        row.setSpacing(4)
        self.group=QButtonGroup(self)
        for i,(_,text) in enumerate(self.RANGES):
            b=QPushButton(text)
            b.setObjectName('tab')
            b.setCheckable(True)
            b.setChecked(i==0)
            b.setCursor(Qt.PointingHandCursor)
            self.group.addButton(b,i)
            row.addWidget(b)
        row.addStretch(1)
        self.unified_btn = QPushButton("📊 统一")
        self.unified_btn.setObjectName("smallBtn")
        self.unified_btn.setToolTip("打开跨平台统一统计看板")
        self.unified_btn.setCursor(Qt.PointingHandCursor)
        self.unified_btn.clicked.connect(self._open_unified)
        row.addWidget(self.unified_btn)
        self.group.idClicked.connect(self._pick)
        lay.addLayout(row)
        self.loading=make_label('正在整理 Codex 记录…','sub',wrap=True)
        lay.addWidget(self.loading)
        self.head,col=make_box()
        col.addWidget(make_label('Codex Token 用量','sub'))
        self.total=RollLabel(fmt_tokens,'big')
        col.addWidget(self.total)
        self.details=make_label('','sub',wrap=True)
        self.details.setMinimumHeight(42)
        col.addWidget(self.details)
        lay.addWidget(self.head)
        self.chart_box,col=make_box()
        self.chart_title=make_label('','h')
        col.addWidget(self.chart_title)
        self.chart=BarChart(lambda n:fmt_tokens(n)+' tok')
        col.addWidget(self.chart)
        self.chart_box.setMinimumHeight(165)
        lay.addWidget(self.chart_box)
        self.models,self.models_lay=make_box()
        lay.addWidget(self.models)
        self.sessions,self.sessions_lay=make_box()
        lay.addWidget(self.sessions)
        lay.addWidget(make_label('仅统计 Codex 本机记录 · 输入含缓存 · 输出含思考（不重复计数）','tiny',wrap=True))
        lay.addStretch(1)

    def _open_unified(self):
        panel = getattr(self.pet, "panel", None)
        if panel is not None and hasattr(panel, "show_dashboard"):
            panel.show_dashboard()

    def _pick(self,idx):
        self.range=self.RANGES[idx][0]
        self._key=None
        self.refresh()

    def refresh(self):
        snap=self.hub.local or {}
        ready=bool(snap.get('ready'))
        self.loading.setVisible(not ready)
        for w in (self.head,self.chart_box,self.models,self.sessions):
            w.setVisible(ready)
        if not ready:
            return
        key=(snap.get('at'),self.range,self.pet.privacy)
        if key==self._key:
            return
        self._key=key
        s=snap.get(self.range) or {}
        self.total.set_value(s.get('tokens',0))
        self.details.setText(f"{s.get('msgs',0)} 次响应 · {s.get('nsessions',0)} 个用量会话\n"
                             f"输入 {fmt_tokens(s.get('in',0))} · 输出 {fmt_tokens(s.get('out',0))}\n"
                             f"其中缓存 {fmt_tokens(s.get('cached',0))} · 思考 {fmt_tokens(s.get('reasoning',0))}")
        if self.range=='r1':
            values=s.get('hours') or [0]*24
            self.chart_title.setText('今天每小时（tokens）')
            self.chart.set_data(values,[str(h) for h in range(24)],
                [f'{h}:00–{h}:59 · {fmt_tokens(v)} tokens' for h,v in enumerate(values)],
                {0,6,12,18,23},time.localtime().tm_hour)
        else:
            series=s.get('series') or []
            n=len(series)
            ticks=set(range(n)) if n<=7 else {i for i in range(n) if (n-1-i)%5==0}
            self.chart_title.setText('每天（tokens）')
            self.chart.set_data([v for _,v in series],[d[5:].replace('-','/') for d,_ in series],
                                 [f'{d} · {fmt_tokens(v)} tokens' for d,v in series],ticks,n-1)
        clear_layout(self.models_lay)
        self.models_lay.addWidget(make_label('按模型','h'))
        for i,(model,tokens,count) in enumerate(s.get('models') or []):
            self.models_lay.addWidget(make_label(f'{model} · {fmt_tokens(tokens)} tokens · {count} 次','sub',wrap=True))
            bar=Bar(5)
            bar.set(tokens/max(s.get('tokens',0),1),MODEL_RGB[i%len(MODEL_RGB)])
            self.models_lay.addWidget(bar)
        clear_layout(self.sessions_lay)
        self.sessions_lay.addWidget(make_label('用量最多的会话','h'))
        for _,title,tokens,count in s.get('sessions') or []:
            title='Codex 会话' if self.pet.privacy else clip(title,25)
            self.sessions_lay.addWidget(make_label(f'{title}\n{fmt_tokens(tokens)} tokens · {count} 次响应','sub',wrap=True))


class RingGauge(QWidget):
    """紧凑圆形环形进度表：中心直出百分比，图文直觉强于长文字。"""

    def __init__(self, size=48):
        super().__init__()
        self.setFixedSize(size, size)
        self._frac = 0.0
        self._rgb = GOOD
        self._label = "0%"

    def set(self, frac, rgb, label=None):
        self._frac = max(0.0, min(1.0, float(frac or 0.0)))
        self._rgb = rgb
        self._label = f"{self._frac * 100:.0f}%" if label is None else str(label)
        self.update()

    def paintEvent(self, _e):
        from PySide6.QtGui import QPen
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        w, h = self.width(), self.height()
        r = QRectF(5, 5, w - 10, h - 10)
        pal = palette()
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(*pal["bar_bg"]), 5.0, Qt.SolidLine, Qt.RoundCap))
        p.drawEllipse(r)
        if self._frac > 0.005:
            p.setPen(QPen(QColor(*self._rgb), 5.0, Qt.SolidLine, Qt.RoundCap))
            p.drawArc(r, 90 * 16, int(-round(360 * 16 * self._frac)))
        f = QFont()
        f.setFamilies(FONT_FAMILIES)
        f.setPixelSize(11)
        f.setBold(True)
        p.setFont(f)
        p.setPen(QColor(*pal["ink"]))
        p.drawText(QRectF(0, 0, w, h), Qt.AlignCenter, self._label)


class MiniSparkline(QWidget):
    """迷你实时趋势折线（用于 CPU / 网速）。"""

    def __init__(self, rgb=ROSE, height=22, max_points=24):
        super().__init__()
        self.setFixedHeight(height)
        self._rgb = rgb
        self._max_points = max_points
        self._pts = []

    def push(self, val, rgb=None):
        self._pts.append(max(0.0, float(val or 0.0)))
        if len(self._pts) > self._max_points:
            self._pts = self._pts[-self._max_points:]
        if rgb is not None:
            self._rgb = rgb
        self.update()

    def paintEvent(self, _e):
        from PySide6.QtGui import QPen
        if len(self._pts) < 2:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        w, h = float(self.width()), float(self.height())
        peak = max(1.0, max(self._pts))
        step = w / max(1, self._max_points - 1)
        offset = (self._max_points - len(self._pts)) * step
        line = QPainterPath()
        fill = QPainterPath()
        for i, v in enumerate(self._pts):
            x = offset + i * step
            y = h - 2.0 - (v / peak) * (h - 5.0)
            if i == 0:
                line.moveTo(x, y)
                fill.moveTo(x, h)
                fill.lineTo(x, y)
            else:
                line.lineTo(x, y)
                fill.lineTo(x, y)
        fill.lineTo(offset + (len(self._pts) - 1) * step, h)
        fill.closeSubpath()
        p.fillPath(fill, QColor(self._rgb[0], self._rgb[1], self._rgb[2], 36))
        p.setPen(QPen(QColor(*self._rgb), 1.6, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawPath(line)


class SystemPage(QWidget):
    """2 列图文可视化硬件仪表盘（环形表 + 实时折线 + 精简数字）。"""

    ROWS = (
        ("cpu", "⚡", "CPU"),
        ("mem", "▤", "内存"),
        ("gpu", "◈", "显卡"),
        ("vram", "▦", "显存"),
        ("disk", "⛁", "系统盘"),
        ("battery", "⚡", "电池"),
    )

    def __init__(self, info):
        super().__init__()
        self.info = info
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)
        self.wait = make_label("正在读取……", "sub")
        lay.addWidget(self.wait)

        self.grid = QGridLayout()
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.grid.setHorizontalSpacing(8)
        self.grid.setVerticalSpacing(8)
        self.tiles = {}
        for key, icon, title in self.ROWS:
            box, b = make_box()
            b.setContentsMargins(10, 8, 10, 8)
            head = QHBoxLayout()
            head.setSpacing(4)
            head.addWidget(make_label(f"{icon} {title}", "h"))
            head.addStretch(1)
            badge = make_label("", "tiny")
            head.addWidget(badge)
            b.addLayout(head)

            body = QHBoxLayout()
            body.setSpacing(8)
            ring = RingGauge(46)
            body.addWidget(ring)
            right = QVBoxLayout()
            right.setSpacing(2)
            val = make_label("", "sub", wrap=True)
            note = make_label("", "tiny", wrap=True)
            note.hide()
            right.addWidget(val)
            right.addWidget(note)
            spark = MiniSparkline(GOOD, height=20) if key == "cpu" else None
            if spark is not None:
                right.addWidget(spark)
            right.addStretch(1)
            body.addLayout(right, 1)
            b.addLayout(body)
            box.hide()
            self.tiles[key] = (box, ring, val, note, badge, spark)
        lay.addLayout(self.grid)

        # 网络卡片（全宽 + 实时吞吐折线 + 开机时长角标）
        self.net_box, nb = make_box()
        nb.setContentsMargins(12, 8, 12, 8)
        nh = QHBoxLayout()
        nh.setSpacing(6)
        nh.addWidget(make_label("⇅ 网络", "h"))
        self.net = make_label("", "sub")
        nh.addWidget(self.net)
        nh.addStretch(1)
        self.misc = make_label("", "tiny")
        nh.addWidget(self.misc)
        nb.addLayout(nh)
        self.net_spark = MiniSparkline(WEEK, height=24)
        nb.addWidget(self.net_spark)
        self.net_box.hide()
        lay.addWidget(self.net_box)
        lay.addStretch(1)

    @staticmethod
    def _short_gpu(name):
        s = str(name or "").strip()
        for prefix in ("NVIDIA GeForce ", "AMD Radeon ", "Intel(R) "):
            if s.startswith(prefix):
                s = s[len(prefix):]
        return s

    @staticmethod
    def _short_gb(b):
        return f"{b / (1024 ** 3):.1f}G"

    def _set(self, key, pct, text, note="", badge="", rgb=None):
        box, ring, val, lab, bdg, spark = self.tiles[key]
        if pct is None:
            box.hide()
            return False
        color = rgb or load_rgb(pct)
        ring.set(pct / 100.0, color)
        val.setText(text)
        bdg.setText(badge)
        lab.setText(note)
        lab.setVisible(bool(note))
        if spark is not None:
            spark.push(pct, color)
        box.show()
        return True

    def refresh(self):
        d = self.info.data or {}
        self.wait.setVisible(not d)
        if not d:
            return
        shown = []
        cpu = d.get("cpu")
        if self._set("cpu", cpu, "实时负载" if cpu is not None else ""):
            shown.append("cpu")
        mem = d.get("mem")
        if self._set("mem", mem[2] if mem else None,
                     f"{self._short_gb(mem[0])}\n/ {self._short_gb(mem[1])}" if mem else ""):
            shown.append("mem")
        gpu = d.get("gpu")
        if gpu:
            if self._set("gpu", gpu["util"], self._short_gpu(gpu["name"]),
                         badge=f"{gpu['temp']:.0f}°C"):
                shown.append("gpu")
            vram_pct = 100.0 * gpu["mem_used"] / max(1.0, gpu["mem_total"])
            if self._set("vram", vram_pct,
                         f"{gpu['mem_used'] / 1024:.1f}G\n/ {gpu['mem_total'] / 1024:.1f}G"):
                shown.append("vram")
        else:
            self._set("gpu", None, "")
            self._set("vram", None, "")
        disk = d.get("disk")
        if self._set("disk", disk[2] if disk else None,
                     f"{self._short_gb(disk[0])}\n/ {self._short_gb(disk[1])}" if disk else "",
                     badge=(disk[3] if disk else "")):
            shown.append("disk")
        bat = d.get("battery")
        if bat:
            pct, plugged, secs = bat
            note = fmt_span(secs) if (not plugged and secs and 0 < secs < 10 ** 7) else ("充电中" if plugged else "")
            if self._set("battery", pct, note or "电量", rgb=remain_rgb(pct)):
                shown.append("battery")
        else:
            self._set("battery", None, "")

        # 按可见项紧凑排成 2 列，奇数项末格自动占满两列保持左右对称
        while self.grid.count():
            self.grid.takeAt(0)
        for idx, key in enumerate(shown):
            span = 2 if (idx == len(shown) - 1 and len(shown) % 2 == 1) else 1
            self.grid.addWidget(self.tiles[key][0], idx // 2, idx % 2, 1, span)

        net = d.get("net")
        boot = d.get("boot")
        self.net_box.setVisible(net is not None or boot is not None)
        if net:
            self.net.setText(f"↑ {fmt_bytes(net[0])}/s   ↓ {fmt_bytes(net[1])}/s")
            self.net_spark.push(float(net[0]) + float(net[1]), WEEK)
        else:
            self.net.setText("")
        self.misc.setText(f"⏱ {fmt_span(time.time() - boot)}" if boot else "")


# ---------------------------------------------------------------------------
# 面板本体
# ---------------------------------------------------------------------------

class DevicesPage(QWidget):
    """多设备同步页：应用内直接开启主电脑同步中心（复制配对码）或连接到主电脑（粘贴配对码即同步），无需命令行。"""

    _test_done = Signal(bool, str)

    def __init__(self, hub, pet):
        super().__init__()
        self.hub = hub
        self.pet = pet
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self._sig = None
        self._loaded_cfg = False
        self._test_done.connect(self._on_test_done)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)

        # ---- 1. 主电脑接收端（同步中心） ----
        self.chk_hub = QCheckBox("开启")
        self.chk_hub.toggled.connect(self._on_toggle_hub)
        self.hub_box = CollapsibleBox("📡 主电脑接收（同步中心）", expanded=True, right_widget=self.chk_hub)
        self.head = make_label("", "sub", wrap=True)
        self.head.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.hub_box.body_lay.addWidget(self.head)
        hub_acts = QHBoxLayout()
        hub_acts.setSpacing(5)
        self.copy_pair_btn = QPushButton("📋 复制配对码")
        self.copy_pair_btn.setObjectName("primary")
        self.copy_pair_btn.setCursor(Qt.PointingHandCursor)
        self.copy_pair_btn.clicked.connect(self._copy_pairing_code)
        hub_acts.addWidget(self.copy_pair_btn)
        self.hub_info_btn = QPushButton("🔑 详情")
        self.hub_info_btn.setObjectName("smallBtn")
        self.hub_info_btn.setCursor(Qt.PointingHandCursor)
        self.hub_info_btn.clicked.connect(lambda: getattr(self.pet, "show_sync_info", lambda: None)())
        hub_acts.addWidget(self.hub_info_btn)
        self.hub_rot_btn = QPushButton("↻ 换密钥")
        self.hub_rot_btn.setObjectName("smallBtn")
        self.hub_rot_btn.setCursor(Qt.PointingHandCursor)
        self.hub_rot_btn.clicked.connect(self._rotate_secret)
        hub_acts.addWidget(self.hub_rot_btn)
        hub_acts.addStretch(1)
        self.hub_box.body_lay.addLayout(hub_acts)
        lay.addWidget(self.hub_box)

        # ---- 2. 连接到主电脑（内置上报客户端，无需找 agent.bat） ----
        self.client_box = CollapsibleBox("📤 连接到主电脑（上报本机）", expanded=True)
        cb = self.client_box.body_lay
        cb.addWidget(make_label("粘贴主电脑复制的「配对码」到地址栏会自动拆分填写", "tiny", wrap=True))

        r1 = QHBoxLayout()
        r1.setSpacing(5)
        r1.addWidget(make_label("地址", "sub"))
        self.agent_hub_edit = QLineEdit()
        self.agent_hub_edit.setMinimumWidth(0)
        self.agent_hub_edit.setPlaceholderText("192.168.1.48:47900 或粘贴配对码")
        self.agent_hub_edit.textChanged.connect(self._on_pairing_paste)
        r1.addWidget(self.agent_hub_edit, 1)
        cb.addLayout(r1)

        r2 = QHBoxLayout()
        r2.setSpacing(5)
        r2.addWidget(make_label("密钥", "sub"))
        self.agent_secret_edit = QLineEdit()
        self.agent_secret_edit.setMinimumWidth(0)
        self.agent_secret_edit.setEchoMode(QLineEdit.PasswordEchoOnEdit)
        self.agent_secret_edit.setPlaceholderText("主电脑同步密钥")
        self.agent_secret_edit.textChanged.connect(self._on_pairing_paste)
        r2.addWidget(self.agent_secret_edit, 1)
        cb.addLayout(r2)

        r3 = QHBoxLayout()
        r3.setSpacing(5)
        r3.addWidget(make_label("本机", "sub"))
        self.agent_name_edit = QLineEdit()
        self.agent_name_edit.setMinimumWidth(0)
        self.agent_name_edit.setPlaceholderText("设备显示名称（可选）")
        r3.addWidget(self.agent_name_edit, 1)
        self.agent_titles_chk = QCheckBox("发标题")
        self.agent_titles_chk.setChecked(True)
        self.agent_titles_chk.setToolTip("同步会话标题（不同步对话内容和代码）")
        r3.addWidget(self.agent_titles_chk)
        cb.addLayout(r3)

        r4 = QHBoxLayout()
        r4.setSpacing(5)
        self.agent_save_btn = QPushButton("💾 保存并同步")
        self.agent_save_btn.setObjectName("primary")
        self.agent_save_btn.setCursor(Qt.PointingHandCursor)
        self.agent_save_btn.clicked.connect(self._on_save_agent)
        r4.addWidget(self.agent_save_btn)
        self.agent_test_btn = QPushButton("🔌 测试")
        self.agent_test_btn.setObjectName("smallBtn")
        self.agent_test_btn.setCursor(Qt.PointingHandCursor)
        self.agent_test_btn.clicked.connect(self._on_test_agent)
        r4.addWidget(self.agent_test_btn)
        self.agent_now_btn = QPushButton("↻")
        self.agent_now_btn.setObjectName("smallBtn")
        self.agent_now_btn.setToolTip("立即同步一次")
        self.agent_now_btn.setCursor(Qt.PointingHandCursor)
        self.agent_now_btn.clicked.connect(self._on_sync_now)
        r4.addWidget(self.agent_now_btn)
        self.agent_stop_btn = QPushButton("⏹")
        self.agent_stop_btn.setObjectName("smallBtn")
        self.agent_stop_btn.setToolTip("停止上报")
        self.agent_stop_btn.setCursor(Qt.PointingHandCursor)
        self.agent_stop_btn.clicked.connect(self._on_stop_agent)
        r4.addWidget(self.agent_stop_btn)
        r4.addStretch(1)
        cb.addLayout(r4)

        self.agent_status = make_label("未开启上报（如这台就是主电脑无需填写）", "tiny", wrap=True)
        cb.addWidget(self.agent_status)
        lay.addWidget(self.client_box)

        # ---- 3. 设备用量汇总 ----
        self.list_lay = QVBoxLayout()
        self.list_lay.setSpacing(8)
        lay.addLayout(self.list_lay)
        lay.addWidget(make_label("只同步 token 与金额数字，不同步对话内容和代码；同一条回复多台设备自动去重。",
                                 "tiny", wrap=True))
        lay.addStretch(1)

    def _on_toggle_hub(self, on):
        fn = getattr(self.pet, "set_sync_hub", None)
        if callable(fn):
            fn(bool(on), show_dialog=False)
        self._sig = None
        self.refresh()

    def _copy_pairing_code(self):
        from PySide6.QtWidgets import QApplication
        fn = getattr(self.pet, "sync_pairing_code", None)
        code = fn() if callable(fn) else ""
        if not code:
            sync = getattr(self.pet, "sync", None)
            code = getattr(sync, "secret", "") if sync is not None else ""
        if code:
            QApplication.clipboard().setText(code)
            say = getattr(self.pet, "say", None)
            if callable(say):
                say("已复制配对码，在另一台电脑粘贴到地址栏即可", 4500)

    def _rotate_secret(self):
        fn = getattr(self.pet, "rotate_sync_secret", None)
        if callable(fn):
            fn()
        self._sig = None
        self.refresh()

    def _on_pairing_paste(self, text):
        from . import agent as sync_agent_mod
        hub, sec = sync_agent_mod.parse_pairing_text(text)
        if hub and sec:
            self.agent_hub_edit.blockSignals(True)
            self.agent_secret_edit.blockSignals(True)
            self.agent_hub_edit.setText(hub)
            self.agent_secret_edit.setText(sec)
            self.agent_hub_edit.blockSignals(False)
            self.agent_secret_edit.blockSignals(False)
            self.agent_status.setText("✓ 已自动拆分地址与密钥，点「💾 保存并同步」即可连接")
            set_role(self.agent_status, "good")

    def _on_save_agent(self):
        hub = self.agent_hub_edit.text().strip()
        sec = self.agent_secret_edit.text().strip()
        name = self.agent_name_edit.text().strip()
        titles = bool(self.agent_titles_chk.isChecked())
        fn = getattr(self.pet, "configure_sync_agent", None)
        if not callable(fn):
            return
        ok, msg = fn(hub, sec, name=name, enabled=True, send_titles=titles)
        self.agent_status.setText(msg)
        set_role(self.agent_status, "good" if ok else "warn")
        self._sig = None
        self.refresh()

    def _on_test_agent(self):
        from . import agent as sync_agent_mod
        hub = self.agent_hub_edit.text().strip()
        sec = self.agent_secret_edit.text().strip()
        name = self.agent_name_edit.text().strip()
        self.agent_test_btn.setEnabled(False)
        self.agent_status.setText("正在测试连接主电脑…")
        set_role(self.agent_status, "sub")

        def job():
            ok, msg = sync_agent_mod.test_connection(hub, sec, name=name)
            self._test_done.emit(ok, msg)

        threading.Thread(target=job, daemon=True).start()

    def _on_test_done(self, ok, msg):
        self.agent_test_btn.setEnabled(True)
        self.agent_status.setText(("✅ " if ok else "⚠ ") + msg)
        set_role(self.agent_status, "good" if ok else "warn")

    def _on_sync_now(self):
        fn = getattr(self.pet, "sync_agent_now", None)
        if callable(fn):
            fn()
        self._sig = None
        self.refresh()

    def _on_stop_agent(self):
        fn = getattr(self.pet, "stop_sync_agent", None)
        if callable(fn):
            fn()
        self._sig = None
        self.refresh()

    def _load_agent_fields_once(self):
        if self._loaded_cfg:
            return
        self._loaded_cfg = True
        cfg_fn = getattr(self.pet, "sync_agent_config", None)
        cfg = cfg_fn() if callable(cfg_fn) else {}
        if isinstance(cfg, dict):
            self.agent_hub_edit.blockSignals(True)
            self.agent_secret_edit.blockSignals(True)
            self.agent_hub_edit.setText(str(cfg.get("hub") or ""))
            self.agent_secret_edit.setText(str(cfg.get("secret") or ""))
            self.agent_name_edit.setText(str(cfg.get("name") or ""))
            self.agent_titles_chk.setChecked(bool(cfg.get("send_titles", True)))
            self.agent_hub_edit.blockSignals(False)
            self.agent_secret_edit.blockSignals(False)

    def _row(self, name, sub, cells, online):
        box, b = make_box()
        top = QHBoxLayout()
        top.addWidget(make_label(name, "h"))
        top.addStretch(1)
        state = make_label("在线" if online else "离线", "good" if online else "sub")
        top.addWidget(state)
        b.addLayout(top)
        if sub:
            b.addWidget(make_label(sub, "tiny", wrap=True))
        grid = QGridLayout()
        grid.setHorizontalSpacing(10)
        for col, (title, value) in enumerate(cells):
            grid.addWidget(make_label(title, "tiny"), 0, col)
            grid.addWidget(make_label(value, "sub"), 1, col)
        b.addLayout(grid)
        return box

    @staticmethod
    def _cell(r):
        text = f"{fmt_tokens(r.get('tokens', 0))} · {fmt_money(r.get('cost', 0))}"
        if r.get("codex_tokens"):
            text += f"\nCodex {fmt_tokens(r['codex_tokens'])}"
        return text

    def refresh(self):
        pet = self.pet
        self._load_agent_fields_once()
        sync = getattr(pet, "sync", None)
        hub_running = bool(sync is not None and sync.running)
        if self.chk_hub.isChecked() != hub_running:
            self.chk_hub.blockSignals(True)
            self.chk_hub.setChecked(hub_running)
            self.chk_hub.blockSignals(False)
        self.copy_pair_btn.setEnabled(hub_running)
        self.hub_info_btn.setEnabled(hub_running)
        self.hub_rot_btn.setEnabled(hub_running)

        st_fn = getattr(pet, "sync_agent_status", None)
        ast = st_fn() if callable(st_fn) else {"running": False, "state": "idle", "message": "未开启", "last_ok": 0.0}
        self.agent_now_btn.setEnabled(bool(ast.get("running") or (self.agent_hub_edit.text().strip() and self.agent_secret_edit.text().strip())))
        self.agent_stop_btn.setEnabled(bool(ast.get("running")))

        store = getattr(pet, "sync_store", None)
        rows = store.device_rows() if store is not None else []
        local = self.hub.local or {}
        codex_local = getattr(getattr(pet, "codex", None), "local", None) or {}
        sig = (
            hub_running,
            getattr(sync, "error", "") if sync is not None else "",
            ast.get("state"), ast.get("message"), int(ast.get("last_ok") or 0),
            tuple((r["id"], r["last_seen"], r["online"]) for r in rows),
            local.get("at"), int(time.time() // 30),
        )
        if sig == self._sig:
            return
        self._sig = sig

        if hub_running:
            from . import sync_hub
            addrs = sync_hub.local_addresses()
            addr_text = " / ".join(f"{a}:{sync.port}" for a, _k in addrs[:2]) if addrs else f"端口 {sync.port}"
            self.head.setText(f"🟢 接收中 · {addr_text}\n点下方「复制配对码」粘贴到另一台电脑即可。")
            set_role(self.head, "good")
        elif sync is not None and sync.error:
            self.head.setText(sync.error)
            set_role(self.head, "warn")
        else:
            self.head.setText("未开启 · 如这台是主电脑，勾上右上角「开启」即可接收其他电脑汇总。")
            set_role(self.head, "sub")

        if ast.get("running"):
            st_kind = ast.get("state")
            msg = ast.get("message") or ""
            if st_kind == "ok":
                ago = fmt_ago(ast.get("last_ok")) if ast.get("last_ok") else ""
                self.agent_status.setText(f"🟢 {msg}" + (f" · {ago}" if ago else ""))
                set_role(self.agent_status, "good")
            elif st_kind == "error":
                self.agent_status.setText(f"🔴 {msg}")
                set_role(self.agent_status, "warn")
            else:
                self.agent_status.setText(f"⏳ {msg}")
                set_role(self.agent_status, "sub")

        clear_layout(self.list_lay)
        cells = []
        for n, title in ((1, "今天"), (7, "近 7 天"), (30, "近 30 天")):
            r = dict(local.get(f"r{n}") or {})
            cx = (codex_local.get(f"r{n}") or codex_local.get(f"d{n}") or {}) if isinstance(codex_local, dict) else {}
            if isinstance(cx, dict) and cx.get("tokens"):
                r["codex_tokens"] = cx.get("tokens")
            cells.append((title, self._cell(r)))
        self.list_lay.addWidget(self._row("这台电脑", "", cells, True))
        for r in rows:
            sub = f"最后一次同步：{fmt_ago(r['last_seen'])}"
            if r.get("platform"):
                sub += f" · {r['platform']}"
            cells = [(title, self._cell(r[f"r{n}"])) for n, title in ((1, "今天"), (7, "近 7 天"), (30, "近 30 天"))]
            self.list_lay.addWidget(self._row(r["name"], sub, cells, r["online"]))


class ProvidersPage(QWidget):
    """AI 平台总开关、密钥配置、自定义接口与网络代理。密钥仅存本机，不显示明文。"""

    _async_done = Signal(str, object)

    def __init__(self, pet, on_focus_lost=None):
        super().__init__()
        self.pet = pet
        self._on_focus_lost = on_focus_lost
        self._editing_custom = ""
        self._oauth_busy = False
        self._ds_verifying = False
        self._cp_verifying = False
        self._claude_connected = False
        self._custom_list_sig = None
        self._async_done.connect(self._on_async_done)
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)

        # ---- 单来源详情卡区（单来源聚焦模式下显示） ----
        self.list_wrap = QWidget()
        self.list_wrap.setAutoFillBackground(False)
        self.list_lay = QVBoxLayout(self.list_wrap)
        self.list_lay.setContentsMargins(0, 0, 0, 0)
        self.list_lay.setSpacing(8)
        lay.addWidget(self.list_wrap)

        # ---- 统一总栏：所有 AI 平台集中在此勾选启用 ----
        self.master_box, mb = make_box()
        self.master_box.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        m_head = QHBoxLayout()
        m_head.setSpacing(6)
        m_head.addWidget(make_label("AI 平台总开关", "h"))
        m_head.addStretch(1)
        m_head.addWidget(make_label("统一勾选启用", "tiny"))
        mb.addLayout(m_head)

        from . import brand_icons
        # 1. Claude Code 行
        r_cl = QHBoxLayout()
        r_cl.setSpacing(6)
        cl_ico = QLabel()
        cl_ico.setFixedSize(16, 16)
        cl_ico.setPixmap(brand_icons.brand_pixmap("claude", 16))
        r_cl.addWidget(cl_ico)
        r_cl.addWidget(make_label("Claude Code", "h"))
        r_cl.addStretch(1)
        self.claude_status_lab = make_label("未连接", "tiny")
        r_cl.addWidget(self.claude_status_lab)
        self.claude_conn_btn = QPushButton("连接")
        self.claude_conn_btn.setObjectName("smallBtn")
        self.claude_conn_btn.setCursor(Qt.PointingHandCursor)
        self.claude_conn_btn.clicked.connect(self._toggle_claude_conn)
        r_cl.addWidget(self.claude_conn_btn)
        mb.addLayout(r_cl)

        # 2. Codex 行
        r_cx = QHBoxLayout()
        r_cx.setSpacing(6)
        self.codex_on = QCheckBox("Codex")
        self.codex_on.setIcon(brand_icons.brand_qicon("codex", 15))
        self.codex_on.setIconSize(QSize(15, 15))
        self.codex_on.toggled.connect(self._toggle_codex)
        r_cx.addWidget(self.codex_on)
        r_cx.addStretch(1)
        self.codex_status_lab = make_label("", "tiny")
        r_cx.addWidget(self.codex_status_lab)
        mb.addLayout(r_cx)

        # 3. Gemini 行（保留 self.ag_on 属性名兼容外部与测试）
        r_ag = QHBoxLayout()
        r_ag.setSpacing(6)
        self.ag_on = QCheckBox("Gemini")
        self.ag_on.setIcon(brand_icons.brand_qicon("gemini", 15))
        self.ag_on.setIconSize(QSize(15, 15))
        self.ag_on.toggled.connect(self._toggle_antigravity)
        r_ag.addWidget(self.ag_on)
        r_ag.addStretch(1)
        self.ag_status_lab = make_label("", "tiny")
        r_ag.addWidget(self.ag_status_lab)
        ag_cfg = QPushButton("配置")
        ag_cfg.setObjectName("smallBtn")
        ag_cfg.setCursor(Qt.PointingHandCursor)
        ag_cfg.clicked.connect(lambda: self.ag_box.set_expanded(True))
        r_ag.addWidget(ag_cfg)
        mb.addLayout(r_ag)

        # 4. DeepSeek 行（保留 self.ds_on 属性名兼容外部与测试）
        r_ds = QHBoxLayout()
        r_ds.setSpacing(6)
        self.ds_on = QCheckBox("DeepSeek")
        self.ds_on.setIcon(brand_icons.brand_qicon("deepseek", 15))
        self.ds_on.setIconSize(QSize(15, 15))
        self.ds_on.toggled.connect(self._toggle_deepseek)
        r_ds.addWidget(self.ds_on)
        r_ds.addStretch(1)
        self.ds_status_lab = make_label("", "tiny")
        r_ds.addWidget(self.ds_status_lab)
        ds_cfg = QPushButton("配密钥")
        ds_cfg.setObjectName("smallBtn")
        ds_cfg.setCursor(Qt.PointingHandCursor)
        ds_cfg.clicked.connect(self._focus_ds_input)
        r_ds.addWidget(ds_cfg)
        mb.addLayout(r_ds)

        # 5. GitHub Copilot 行（零配置自动读取本机登录，也支持粘贴 GitHub Token）
        r_cp = QHBoxLayout()
        r_cp.setSpacing(6)
        self.cp_on = QCheckBox("Copilot")
        self.cp_on.setIcon(brand_icons.brand_qicon("copilot", 15))
        self.cp_on.setIconSize(QSize(15, 15))
        self.cp_on.toggled.connect(self._toggle_copilot)
        r_cp.addWidget(self.cp_on)
        r_cp.addStretch(1)
        self.cp_status_lab = make_label("", "tiny")
        r_cp.addWidget(self.cp_status_lab)
        cp_cfg = QPushButton("配置")
        cp_cfg.setObjectName("smallBtn")
        cp_cfg.setCursor(Qt.PointingHandCursor)
        cp_cfg.clicked.connect(self._focus_cp_input)
        r_cp.addWidget(cp_cfg)
        mb.addLayout(r_cp)

        # 6. 已添加的自定义接口列表（动态渲染）
        self.custom_list_wrap = QWidget()
        self.custom_list_wrap.setAutoFillBackground(False)
        self.custom_list_lay = QVBoxLayout(self.custom_list_wrap)
        self.custom_list_lay.setContentsMargins(0, 4, 0, 0)
        self.custom_list_lay.setSpacing(4)
        self.custom_list_wrap.hide()
        mb.addWidget(self.custom_list_wrap)
        lay.addWidget(self.master_box)

        self._sig = None
        self._focus = ""
        self._wide = False

        # ---- DeepSeek 密钥与低额配置 ----
        self.ds_box = CollapsibleBox("DeepSeek 密钥与提醒", expanded=False, icon=brand_icons.brand_qicon("deepseek", 14))
        b = self.ds_box.body_lay
        row = QHBoxLayout()
        row.setSpacing(5)
        self.ds_key = QLineEdit()
        self.ds_key.setEchoMode(QLineEdit.Password)
        self.ds_key.setPlaceholderText("粘贴新 API Key（sk-…），回车直接保存")
        self.ds_key.returnPressed.connect(self._save_key)
        row.addWidget(self.ds_key, 1)
        self.ds_eye_btn = QPushButton("显示")
        self.ds_eye_btn.setObjectName("smallBtn")
        self.ds_eye_btn.setCheckable(True)
        self.ds_eye_btn.setCursor(Qt.PointingHandCursor)
        self.ds_eye_btn.setToolTip("显示 / 隐藏当前输入的密钥")
        self.ds_eye_btn.toggled.connect(self._toggle_ds_echo)
        row.addWidget(self.ds_eye_btn)
        b.addLayout(row)

        act = QHBoxLayout()
        act.setSpacing(6)
        self.ds_save_btn = QPushButton("保存并测试")
        self.ds_save_btn.setObjectName("primary")
        self.ds_save_btn.setCursor(Qt.PointingHandCursor)
        self.ds_save_btn.clicked.connect(self._save_key)
        act.addWidget(self.ds_save_btn)
        self.ds_del_btn = QPushButton("清除密钥")
        self.ds_del_btn.setObjectName("smallBtn")
        self.ds_del_btn.setCursor(Qt.PointingHandCursor)
        self.ds_del_btn.clicked.connect(self._drop_key)
        act.addWidget(self.ds_del_btn)
        act.addStretch(1)
        b.addLayout(act)

        self.ds_where = make_label("", "tiny", wrap=True)
        b.addWidget(self.ds_where)
        self.ds_msg = make_label("", "tiny", wrap=True)
        self.ds_msg.hide()
        b.addWidget(self.ds_msg)

        row = QHBoxLayout()
        row.setSpacing(6)
        row.addWidget(make_label("低额提醒", "sub"))
        self.ds_low = QDoubleSpinBox()
        self.ds_low.setButtonSymbols(QAbstractSpinBox.NoButtons)
        self.ds_low.setRange(0, 100000)
        self.ds_low.setDecimals(2)
        self.ds_low.setMinimumWidth(92)
        self.ds_low.setValue(self._float(pet.settings.value("deepseek_low", 10.0), 10.0))
        self.ds_low.valueChanged.connect(self._set_low)
        row.addWidget(self.ds_low)
        row.addWidget(make_label("元以下提醒（0=关闭）", "tiny"))
        row.addStretch(1)
        b.addLayout(row)
        lay.addWidget(self.ds_box)

        # ---- Gemini / Antigravity 配置 ----
        self.ag_box = CollapsibleBox("Gemini 来源配置", expanded=False, icon=brand_icons.brand_qicon("gemini", 14))
        b = self.ag_box.body_lay
        row = QHBoxLayout()
        row.setSpacing(6)
        row.addWidget(make_label("读取方式", "sub"))
        self.ag_mode = QComboBox()
        self.ag_mode.setMinimumWidth(0)
        from .providers.antigravity import MODES as AG_MODES
        for k, v in AG_MODES.items():
            self.ag_mode.addItem(v, k)
        saved_mode = str(pet.settings.value("antigravity_mode", "auto") or "auto")
        idx = self.ag_mode.findData(saved_mode)
        if idx >= 0:
            self.ag_mode.setCurrentIndex(idx)
        self.ag_mode.currentIndexChanged.connect(self._set_ag_mode)
        row.addWidget(self.ag_mode, 1)
        b.addLayout(row)
        row = QHBoxLayout()
        row.setSpacing(6)
        self.ag_login_btn = QPushButton("登录 Google")
        self.ag_login_btn.setObjectName("soft")
        self.ag_login_btn.setCursor(Qt.PointingHandCursor)
        self.ag_login_btn.clicked.connect(self._start_ag_oauth)
        row.addWidget(self.ag_login_btn)
        self.ag_drop_btn = QPushButton("断开账号")
        self.ag_drop_btn.setObjectName("smallBtn")
        self.ag_drop_btn.setCursor(Qt.PointingHandCursor)
        self.ag_drop_btn.clicked.connect(self._drop_ag_oauth)
        row.addWidget(self.ag_drop_btn)
        row.addStretch(1)
        b.addLayout(row)
        self.ag_info = make_label("", "tiny", wrap=True)
        b.addWidget(self.ag_info)
        lay.addWidget(self.ag_box)

        # ---- GitHub Copilot 配置 ----
        self.cp_box = CollapsibleBox("GitHub Copilot 配置", expanded=False, icon=brand_icons.brand_qicon("copilot", 14))
        b = self.cp_box.body_lay
        self.cp_info = make_label("自动扫描本机 Copilot 登录（apps.json / hosts.json / gh CLI）", "tiny", wrap=True)
        b.addWidget(self.cp_info)
        cp_row = QHBoxLayout()
        cp_row.setSpacing(5)
        self.cp_key = QLineEdit()
        self.cp_key.setEchoMode(QLineEdit.Password)
        self.cp_key.setPlaceholderText("自动读取本机登录；也可粘贴 GitHub Token")
        self.cp_key.returnPressed.connect(self._save_copilot_token)
        cp_row.addWidget(self.cp_key, 1)
        self.cp_eye_btn = QPushButton("显示")
        self.cp_eye_btn.setObjectName("smallBtn")
        self.cp_eye_btn.setCheckable(True)
        self.cp_eye_btn.setCursor(Qt.PointingHandCursor)
        self.cp_eye_btn.toggled.connect(self._toggle_cp_echo)
        cp_row.addWidget(self.cp_eye_btn)
        b.addLayout(cp_row)

        cp_act = QHBoxLayout()
        cp_act.setSpacing(6)
        self.cp_save_btn = QPushButton("保存并测试")
        self.cp_save_btn.setObjectName("primary")
        self.cp_save_btn.setCursor(Qt.PointingHandCursor)
        self.cp_save_btn.clicked.connect(self._save_copilot_token)
        cp_act.addWidget(self.cp_save_btn)
        self.cp_del_btn = QPushButton("清除")
        self.cp_del_btn.setObjectName("smallBtn")
        self.cp_del_btn.setCursor(Qt.PointingHandCursor)
        self.cp_del_btn.clicked.connect(self._drop_copilot_token)
        cp_act.addWidget(self.cp_del_btn)
        cp_act.addStretch(1)
        b.addLayout(cp_act)

        self.cp_msg = make_label("", "tiny", wrap=True)
        self.cp_msg.hide()
        b.addWidget(self.cp_msg)
        lay.addWidget(self.cp_box)

        # ---- 添加自定义接口（极简 3 步 + 高级参数折叠） ----
        self.cu_preset = QComboBox()
        self.cu_preset.setMinimumWidth(0)
        from .providers.custom import METHODS, MODES, PRESETS
        for key, label, _ in PRESETS:
            self.cu_preset.addItem(label, key)
        self.cu_preset.currentIndexChanged.connect(self._apply_preset)
        self.cu_box = CollapsibleBox("▣ 添加自定义接口", expanded=False, right_widget=self.cu_preset)
        b = self.cu_box.body_lay

        # 常用预设快捷按钮（点一下自动填网址和解析路径，只需粘 Key）
        quick_row = QHBoxLayout()
        quick_row.setSpacing(4)
        for pkey, plab in (("openrouter", "OpenRouter"), ("siliconflow", "硅基流动"),
                           ("kimi", "Kimi"), ("newapi", "中转站")):
            pb = QPushButton(plab)
            pb.setObjectName("miniPill")
            pb.setCursor(Qt.PointingHandCursor)
            pb.clicked.connect(lambda _=False, k=pkey: self._select_preset_key(k))
            quick_row.addWidget(pb)
        quick_row.addStretch(1)
        b.addLayout(quick_row)

        # 核心必填 3 项：名称 / 网址 / API Key
        basic_grid = QGridLayout()
        basic_grid.setHorizontalSpacing(8)
        basic_grid.setVerticalSpacing(6)
        self.cu_name = QLineEdit()
        self.cu_name.setPlaceholderText("显示名称，如 OpenRouter")
        self.cu_url = QLineEdit()
        self.cu_url.setPlaceholderText("https://…")

        key_row = QHBoxLayout()
        key_row.setContentsMargins(0, 0, 0, 0)
        key_row.setSpacing(4)
        self.cu_key = QLineEdit()
        self.cu_key.setEchoMode(QLineEdit.Password)
        self.cu_key.setPlaceholderText("粘贴 API Key（自动填进请求头）")
        key_row.addWidget(self.cu_key, 1)
        self.cu_eye_btn = QPushButton("显示")
        self.cu_eye_btn.setObjectName("smallBtn")
        self.cu_eye_btn.setCheckable(True)
        self.cu_eye_btn.setCursor(Qt.PointingHandCursor)
        self.cu_eye_btn.toggled.connect(self._toggle_cu_echo)
        key_row.addWidget(self.cu_eye_btn)

        basic_grid.addWidget(make_label("名称", "sub"), 0, 0)
        basic_grid.addWidget(self.cu_name, 0, 1)
        basic_grid.addWidget(make_label("网址", "sub"), 1, 0)
        basic_grid.addWidget(self.cu_url, 1, 1)
        basic_grid.addWidget(make_label("密钥", "sub"), 2, 0)
        basic_grid.addLayout(key_row, 2, 1)
        basic_grid.setColumnStretch(1, 1)
        b.addLayout(basic_grid)

        # 技术参数默认折叠：普通用户选完预设直接粘密钥即可，无需看请求头和 JSON 路径
        self.cu_adv_box = CollapsibleBox("高级参数（路径 / 请求头 / 类型）", expanded=False)
        adv_grid = QGridLayout()
        adv_grid.setHorizontalSpacing(8)
        adv_grid.setVerticalSpacing(5)
        self.cu_path = QLineEdit()
        self.cu_path.setPlaceholderText("如 data.balance、data.total_credits - data.total_usage 或 data.quota / 500000")
        self.cu_path.setToolTip("支持纯路径或安全四则公式（+ - * /），例如 OpenRouter 剩余额度或 NewAPI 美元换算")
        self.cu_mode = QComboBox()
        self.cu_mode.setMinimumWidth(0)
        for k, v in MODES.items():
            self.cu_mode.addItem(v, k)
        self.cu_unit = QLineEdit()
        self.cu_unit.setPlaceholderText("USD / CNY / 次")
        self.cu_full = QDoubleSpinBox()
        self.cu_full.setButtonSymbols(QAbstractSpinBox.NoButtons)
        self.cu_full.setRange(0, 10000000)
        self.cu_full.setDecimals(2)
        self.cu_full.setToolTip("余额进度条满格值（0=仅判断是否大于0）")
        self.cu_method = QComboBox()
        self.cu_method.setMinimumWidth(0)
        for m in METHODS:
            self.cu_method.addItem(m, m)
        self.cu_method.currentIndexChanged.connect(self._sync_custom_method)
        self.cu_reset_path = QLineEdit()
        self.cu_reset_path.setPlaceholderText("可选，如 data.resets_at")
        self.cu_headers = QPlainTextEdit()
        self.cu_headers.setPlaceholderText("其它请求头，每行一个（如 X-Org: 123）")
        self.cu_headers.setFixedHeight(44)
        self.cu_body = QPlainTextEdit()
        self.cu_body.setPlaceholderText('{"key": "value"}')
        self.cu_body.setFixedHeight(40)
        self.cu_body_lab = make_label("请求体", "sub")

        adv_rows = (
            ("JSON 路径", self.cu_path),
            ("数值类型", self.cu_mode),
            ("单位", self.cu_unit),
            ("满格值", self.cu_full),
            ("请求方式", self.cu_method),
            ("重置路径", self.cu_reset_path),
            ("请求头", self.cu_headers),
            (self.cu_body_lab, self.cu_body),
        )
        for r, (title, w) in enumerate(adv_rows):
            lab = title if isinstance(title, QLabel) else make_label(title, "sub")
            adv_grid.addWidget(lab, r, 0)
            adv_grid.addWidget(w, r, 1)
        adv_grid.setColumnStretch(1, 1)
        self.cu_adv_box.body_lay.addLayout(adv_grid)
        b.addWidget(self.cu_adv_box)
        self._sync_custom_method()

        row = QHBoxLayout()
        row.setSpacing(6)
        self.cu_msg = make_label("", "tiny", wrap=True)
        row.addWidget(self.cu_msg, 1)
        self.cu_test_btn = QPushButton("测试连接")
        self.cu_test_btn.setObjectName("smallBtn")
        self.cu_test_btn.setCursor(Qt.PointingHandCursor)
        self.cu_test_btn.clicked.connect(self._test_custom)
        row.addWidget(self.cu_test_btn)
        self.cu_cancel_btn = QPushButton("取消")
        self.cu_cancel_btn.setObjectName("smallBtn")
        self.cu_cancel_btn.setCursor(Qt.PointingHandCursor)
        self.cu_cancel_btn.hide()
        self.cu_cancel_btn.clicked.connect(self._cancel_edit_custom)
        row.addWidget(self.cu_cancel_btn)
        self.cu_save_btn = QPushButton("添加")
        self.cu_save_btn.setObjectName("primary")
        self.cu_save_btn.setCursor(Qt.PointingHandCursor)
        self.cu_save_btn.clicked.connect(self._add_custom)
        row.addWidget(self.cu_save_btn)
        b.addLayout(row)
        lay.addWidget(self.cu_box)

        # ---- 通用 Agent 自助接入（任意 Agent 一键/复制即可联动桌宠与统计） ----
        from .agent_stats import AGENT_TEMPLATES
        self.agent_box = CollapsibleBox("🔌 通用 Agent 自助接入", expanded=False)
        ab = self.agent_box.body_lay
        ab.addWidget(make_label("支持 Gemini CLI / Cursor / OpenCode / Windsurf / 任意脚本，自助接入即可联动状态与用量", "tiny", wrap=True))
        arow = QHBoxLayout()
        arow.setSpacing(6)
        arow.addWidget(make_label("接入方式", "sub"))
        self.agent_kind = QComboBox()
        self.agent_kind.setMinimumWidth(0)
        for ak, alabel in AGENT_TEMPLATES:
            self.agent_kind.addItem(alabel, ak)
        self.agent_kind.currentIndexChanged.connect(self._refresh_agent_box)
        arow.addWidget(self.agent_kind, 1)
        ab.addLayout(arow)

        self.agent_snippet = QPlainTextEdit()
        self.agent_snippet.setReadOnly(True)
        self.agent_snippet.setFixedHeight(96)
        ab.addWidget(self.agent_snippet)

        abtn = QHBoxLayout()
        abtn.setSpacing(6)
        self.agent_copy_btn = QPushButton("复制")
        self.agent_copy_btn.setObjectName("primary")
        self.agent_copy_btn.setCursor(Qt.PointingHandCursor)
        self.agent_copy_btn.clicked.connect(self._copy_agent_snippet)
        abtn.addWidget(self.agent_copy_btn)
        self.agent_gemini_btn = QPushButton("一键接入 Gemini")
        self.agent_gemini_btn.setObjectName("soft")
        self.agent_gemini_btn.setCursor(Qt.PointingHandCursor)
        self.agent_gemini_btn.clicked.connect(self._toggle_gemini_hooks)
        abtn.addWidget(self.agent_gemini_btn)
        self.agent_test_btn = QPushButton("测试联动")
        self.agent_test_btn.setObjectName("smallBtn")
        self.agent_test_btn.setCursor(Qt.PointingHandCursor)
        self.agent_test_btn.clicked.connect(self._test_agent_event)
        abtn.addWidget(self.agent_test_btn)
        abtn.addStretch(1)
        ab.addLayout(abtn)

        self.agent_msg = make_label("", "tiny", wrap=True)
        ab.addWidget(self.agent_msg)
        lay.addWidget(self.agent_box)
        self._refresh_agent_box()

        # ---- 网络代理 & 低额提醒 ----
        self.net_box = CollapsibleBox("🌐 网络代理与通用阈值", expanded=False)
        b = self.net_box.body_lay
        row = QHBoxLayout()
        row.setSpacing(5)
        self.proxy_edit = QLineEdit()
        self.proxy_edit.setPlaceholderText("http://127.0.0.1:7890（留空用系统网络）")
        self.proxy_edit.setText(str(pet.settings.value("proxy_url", "") or ""))
        self.proxy_edit.returnPressed.connect(self._save_proxy)
        row.addWidget(self.proxy_edit, 1)
        btn = QPushButton("保存")
        btn.setObjectName("smallBtn")
        btn.setCursor(Qt.PointingHandCursor)
        btn.clicked.connect(self._save_proxy)
        row.addWidget(btn)
        btn = QPushButton("清除")
        btn.setObjectName("smallBtn")
        btn.setCursor(Qt.PointingHandCursor)
        btn.clicked.connect(self._clear_proxy)
        row.addWidget(btn)
        b.addLayout(row)
        self.proxy_msg = make_label("", "tiny", wrap=True)
        b.addWidget(self.proxy_msg)
        row = QHBoxLayout()
        row.setSpacing(6)
        row.addWidget(make_label("低额提醒", "sub"))
        self.low_pct_spin = QDoubleSpinBox()
        self.low_pct_spin.setButtonSymbols(QAbstractSpinBox.NoButtons)
        self.low_pct_spin.setRange(0, 95)
        self.low_pct_spin.setDecimals(0)
        self.low_pct_spin.setSuffix("%")
        self.low_pct_spin.setMinimumWidth(72)
        self.low_pct_spin.setValue(self._float(pet.settings.value("quota_alert_low_pct", 20.0), 20.0))
        self.low_pct_spin.valueChanged.connect(self._save_alert_prefs)
        row.addWidget(self.low_pct_spin)
        self.refill_cb = QCheckBox("回满提醒")
        raw_refill = pet.settings.value("quota_refill_alerts", True)
        self.refill_cb.setChecked(raw_refill.lower() in ("1", "true", "yes") if isinstance(raw_refill, str) else bool(raw_refill))
        self.refill_cb.toggled.connect(self._save_alert_prefs)
        row.addWidget(self.refill_cb)
        row.addStretch(1)
        b.addLayout(row)
        row = QHBoxLayout()
        row.setSpacing(6)
        row.addWidget(make_label("单独设置", "sub"))
        self.low_pct_by_kind = {}
        for kind, name in (("claude", "Claude"), ("codex", "Codex")):
            row.addWidget(make_label(name, "sub"))
            spin = QDoubleSpinBox()
            spin.setButtonSymbols(QAbstractSpinBox.NoButtons)
            spin.setRange(-1, 95)
            spin.setDecimals(0)
            spin.setSuffix("%")
            spin.setSpecialValueText("跟随")
            spin.setMinimumWidth(66)
            spin.setToolTip("剩多少时提醒；0 = 不提醒，-1 = 跟随上面的低额提醒")
            spin.setValue(self._float(pet.settings.value(f"quota_alert_low_pct_{kind}", -1.0), -1.0))
            spin.valueChanged.connect(self._save_alert_prefs)
            row.addWidget(spin)
            self.low_pct_by_kind[kind] = spin
        row.addStretch(1)
        b.addLayout(row)

        brow = QHBoxLayout()
        brow.setSpacing(6)
        brow.addWidget(make_label("每日花费提醒", "sub"))
        self.budget_spin = QDoubleSpinBox()
        self.budget_spin.setButtonSymbols(QAbstractSpinBox.NoButtons)
        self.budget_spin.setRange(0, 10000)
        self.budget_spin.setDecimals(1)
        self.budget_spin.setPrefix("$")
        self.budget_spin.setMinimumWidth(82)
        self.budget_spin.setValue(self._float(pet.settings.value("daily_budget_usd", 0.0), 0.0))
        self.budget_spin.valueChanged.connect(self._save_daily_budget)
        brow.addWidget(self.budget_spin)
        brow.addWidget(make_label("美元/天（0=关闭）", "tiny"))
        brow.addStretch(1)
        b.addLayout(brow)

        mbrow = QHBoxLayout()
        mbrow.setSpacing(6)
        mbrow.addWidget(make_label("每月花费提醒", "sub"))
        self.monthly_budget_spin = QDoubleSpinBox()
        self.monthly_budget_spin.setButtonSymbols(QAbstractSpinBox.NoButtons)
        self.monthly_budget_spin.setRange(0, 100000)
        self.monthly_budget_spin.setDecimals(1)
        self.monthly_budget_spin.setPrefix("$")
        self.monthly_budget_spin.setMinimumWidth(82)
        self.monthly_budget_spin.setValue(self._float(pet.settings.value("monthly_budget_usd", 0.0), 0.0))
        self.monthly_budget_spin.valueChanged.connect(self._save_monthly_budget)
        mbrow.addWidget(self.monthly_budget_spin)
        mbrow.addWidget(make_label("美元/月（0=关闭）", "tiny"))
        mbrow.addStretch(1)
        b.addLayout(mbrow)
        lay.addWidget(self.net_box)
        lay.addStretch(1)

    @staticmethod
    def _float(v, default):
        try:
            return float(v)
        except (TypeError, ValueError):
            return default

    # ---------------- 总开关与密钥动作 ----------------

    def _confs(self):
        return self.pet.provider_configs()

    def _focus_ds_input(self):
        self.ds_box.set_expanded(True)
        win = self.window()
        if win is not None:
            win.activateWindow()
        self.ds_key.setFocus()

    def _toggle_ds_echo(self, show):
        self.ds_key.setEchoMode(QLineEdit.Normal if show else QLineEdit.Password)
        self.ds_eye_btn.setText("隐藏" if show else "显示")

    def _toggle_cu_echo(self, show):
        self.cu_key.setEchoMode(QLineEdit.Normal if show else QLineEdit.Password)
        self.cu_eye_btn.setText("隐藏" if show else "显示")

    def _toggle_claude_conn(self):
        fn = getattr(self.pet, "disconnect_claude_hooks" if self._claude_connected else "connect_claude_hooks", None)
        if callable(fn):
            fn()
        self._sig = None
        self.refresh()

    def _toggle_codex(self, on):
        fn = getattr(self.pet, "_toggle", None)
        if callable(fn):
            fn("codex_on", "codex", bool(on))
        else:
            setattr(self.pet, "codex_on", bool(on))
        self._sig = None
        self.refresh()

    def _toggle_antigravity(self, on):
        conf = [c for c in self._confs() if c["kind"] != "antigravity"]
        if on:
            mode = str(self.ag_mode.currentData() or "auto")
            conf.append({"id": "antigravity", "kind": "antigravity", "name": "Gemini (AG)", "mode": mode})
        if [c["id"] for c in conf] != [c["id"] for c in self._confs()]:
            was_focused = (self._focus == "antigravity" and not on)
            self.pet.save_provider_configs(conf)
            self._sig = None
            if was_focused and callable(self._on_focus_lost):
                self._on_focus_lost()
                return
            self.refresh()

    def _set_ag_mode(self):
        mode = str(self.ag_mode.currentData() or "auto")
        self.pet.settings.setValue("antigravity_mode", mode)
        conf = self._confs()
        changed = False
        for c in conf:
            if c.get("kind") == "antigravity":
                c["mode"] = mode
                changed = True
        if changed:
            self.pet.save_provider_configs(conf)
        p = self.pet.providers.get("antigravity")
        if p is not None and hasattr(p, "set_mode"):
            p.set_mode(mode)
        self._sig = None
        self.refresh()

    def _start_ag_oauth(self):
        if self._oauth_busy:
            return
        self._oauth_busy = True
        self.ag_login_btn.setEnabled(False)
        self.ag_info.setText("正在打开浏览器授权 Google 账号……")

        def worker():
            from . import antigravity as ag
            try:
                cred = ag.start_oauth_login()
                self._async_done.emit("ag_oauth", {"ok": True, "cred": cred})
            except Exception as err:
                self._async_done.emit("ag_oauth", {"ok": False, "error": str(err)})

        threading.Thread(target=worker, daemon=True, name="ag-oauth-login").start()

    def _drop_ag_oauth(self):
        from .providers.antigravity import SECRET_NAME
        self.pet.secrets.remove(SECRET_NAME)
        p = self.pet.providers.get("antigravity")
        if p is not None:
            p.account_email = ""
            p.refresh(force=True)
        self._sig = None
        self.refresh()

    def _save_proxy(self):
        url = self.pet.set_proxy_url(self.proxy_edit.text())
        self.proxy_edit.setText(url)
        self.proxy_msg.setText(f"已启用：{url}" if url else "已切回系统默认网络")

    def _clear_proxy(self):
        self.proxy_edit.clear()
        self._save_proxy()

    def _save_alert_prefs(self):
        self.pet.set_alert_prefs(self.low_pct_spin.value(), self.refill_cb.isChecked(),
                                 {k: s.value() for k, s in self.low_pct_by_kind.items()})

    def _toggle_deepseek(self, on):
        conf = [c for c in self._confs() if c["kind"] != "deepseek"]
        if on:
            conf.append({"id": "deepseek", "kind": "deepseek"})
        if [c["id"] for c in conf] != [c["id"] for c in self._confs()]:
            was_focused = (self._focus == "deepseek" and not on)
            self.pet.save_provider_configs(conf)
            self._sig = None
            if was_focused and callable(self._on_focus_lost):
                self._on_focus_lost()
                return
            self.refresh()

    def _set_ds_msg(self, text, role="tiny"):
        if not text:
            self.ds_msg.hide()
            self.ds_msg.setText("")
            return
        set_role(self.ds_msg, role)
        self.ds_msg.setText(text)
        self.ds_msg.show()

    def _save_key(self):
        from .providers import clean_api_key, mask_api_key
        from .providers.deepseek import SECRET_NAME
        key = clean_api_key(self.ds_key.text())
        if not key:
            self._set_ds_msg("请先粘贴 DeepSeek API Key（sk- 开头）", "warn")
            self.ds_key.setFocus()
            return
        self.pet.secrets.set(SECRET_NAME, key)
        self.ds_key.clear()
        self.ds_eye_btn.setChecked(False)
        self._ds_verifying = True
        self._set_ds_msg(f"已保存 {mask_api_key(key)}，正在立即验证…", "sub")
        if not self.ds_on.isChecked():
            self.ds_on.setChecked(True)
        p = self.pet.providers.get("deepseek")
        if p is not None:
            p.refresh(force=True)
        self._sig = None
        self.refresh()

    def _drop_key(self):
        from .providers.deepseek import SECRET_NAME
        self.pet.secrets.remove(SECRET_NAME)
        self.ds_key.clear()
        self._ds_verifying = False
        self._set_ds_msg("已清除密钥，可粘贴新的 API Key", "sub")
        p = self.pet.providers.get("deepseek")
        if p is not None:
            p.refresh(force=True)
        self._sig = None
        self.refresh()

    def _set_low(self, value):
        self.pet.settings.setValue("deepseek_low", float(value))
        p = self.pet.providers.get("deepseek")
        if p is not None:
            p.set_low(value)

    def _focus_cp_input(self):
        self.cp_box.set_expanded(True)
        win = self.window()
        if win is not None:
            win.activateWindow()
        self.cp_key.setFocus()

    def _toggle_cp_echo(self, show):
        self.cp_key.setEchoMode(QLineEdit.Normal if show else QLineEdit.Password)
        self.cp_eye_btn.setText("隐藏" if show else "显示")

    def _toggle_copilot(self, on):
        conf = [c for c in self._confs() if c["kind"] != "copilot"]
        if on:
            conf.append({"id": "copilot", "kind": "copilot", "name": "Copilot"})
        if [c["id"] for c in conf] != [c["id"] for c in self._confs()]:
            was_focused = (self._focus == "copilot" and not on)
            self.pet.save_provider_configs(conf)
            self._sig = None
            if was_focused and callable(self._on_focus_lost):
                self._on_focus_lost()
                return
            self.refresh()

    def _set_cp_msg(self, text, role="tiny"):
        if not text:
            self.cp_msg.hide()
            self.cp_msg.setText("")
            return
        set_role(self.cp_msg, role)
        self.cp_msg.setText(text)
        self.cp_msg.show()

    def _save_copilot_token(self):
        from .providers import clean_api_key, mask_api_key
        from .providers.copilot import SECRET_NAME
        tok = clean_api_key(self.cp_key.text())
        if tok:
            self.pet.secrets.set(SECRET_NAME, tok)
            self.cp_key.clear()
            self.cp_eye_btn.setChecked(False)
            self._set_cp_msg(f"已保存 {mask_api_key(tok)}，正在验证…", "sub")
        else:
            self._set_cp_msg("将自动尝试读取本机 Copilot 登录并测试…", "sub")
        self._cp_verifying = True
        if not self.cp_on.isChecked():
            self.cp_on.setChecked(True)
        p = self.pet.providers.get("copilot")
        if p is not None:
            p.refresh(force=True)
        self._sig = None
        self.refresh()

    def _drop_copilot_token(self):
        from .providers.copilot import SECRET_NAME
        self.pet.secrets.remove(SECRET_NAME)
        self.cp_key.clear()
        self._cp_verifying = False
        self._set_cp_msg("已清除手动 Token，将回退到本机自动读取", "sub")
        p = self.pet.providers.get("copilot")
        if p is not None:
            p.refresh(force=True)
        self._sig = None
        self.refresh()

    def _sync_custom_method(self):
        is_post = str(self.cu_method.currentData() or "GET").upper() == "POST"
        self.cu_body_lab.setVisible(is_post)
        self.cu_body.setVisible(is_post)

    def _select_preset_key(self, key):
        idx = self.cu_preset.findData(key)
        if idx >= 0:
            if self.cu_preset.currentIndex() == idx:
                self._apply_preset()
            else:
                self.cu_preset.setCurrentIndex(idx)

    def _effective_custom_headers(self):
        from .providers.custom import apply_bearer_key, parse_headers
        hdrs = parse_headers(self.cu_headers.toPlainText())
        raw_key = self.cu_key.text().strip()
        if raw_key:
            hdrs = apply_bearer_key(hdrs, raw_key)
        return hdrs

    def _apply_preset(self):
        from .providers.custom import PRESETS
        key = self.cu_preset.currentData()
        preset = next((d for k, _, d in PRESETS if k == key), None)
        if not preset:
            if key == "custom":
                self.cu_adv_box.set_expanded(True)
            return
        self.cu_box.set_expanded(True)
        self.cu_name.setText(preset.get("name", ""))
        midx = self.cu_method.findData(preset.get("method", "GET"))
        if midx >= 0:
            self.cu_method.setCurrentIndex(midx)
        self.cu_url.setText(preset.get("url", ""))
        self.cu_key.clear()
        self.cu_headers.setPlainText(preset.get("headers", ""))
        self.cu_body.setPlainText(preset.get("body", ""))
        self.cu_path.setText(preset.get("path", ""))
        self.cu_reset_path.setText(preset.get("reset_path", ""))
        self.cu_unit.setText(preset.get("unit", ""))
        self.cu_full.setValue(float(preset.get("full") or 0))
        mode_idx = self.cu_mode.findData(preset.get("mode", "balance"))
        if mode_idx >= 0:
            self.cu_mode.setCurrentIndex(mode_idx)
        # 选预设后默认折叠技术参数，只让用户填密钥（中转站再顺手改一下域名）
        self.cu_adv_box.set_expanded(False)
        set_role(self.cu_msg, "sub")
        self.cu_msg.setText("已填入模板：粘贴 API Key 后点「测试连接」或「添加」")
        self.cu_key.setFocus()
        _sync_parent_scroll(self)

    def _test_custom(self):
        from .providers.custom import diagnose_custom_error, fetch_custom_window
        url = self.cu_url.text().strip()
        path = self.cu_path.text().strip()
        if not url or not path:
            set_role(self.cu_msg, "warn")
            self.cu_msg.setText("请先填网址和 JSON 路径（或在右上角选预设）")
            if not path:
                self.cu_adv_box.set_expanded(True)
            return
        headers = self._effective_custom_headers()
        method = str(self.cu_method.currentData() or "GET")
        body = self.cu_body.toPlainText()
        mode = str(self.cu_mode.currentData() or "balance")
        unit = self.cu_unit.text().strip()
        reset_path = self.cu_reset_path.text().strip()
        full = self.cu_full.value()
        self.cu_test_btn.setEnabled(False)
        set_role(self.cu_msg, "sub")
        self.cu_msg.setText("正在测试连接…")

        def worker():
            try:
                win = fetch_custom_window(url, headers, path, mode=mode, unit=unit,
                                          reset_path=reset_path, full=full, method=method, body=body)
                self._async_done.emit("custom_test", {"ok": True, "win": win})
            except Exception as err:
                self._async_done.emit("custom_test", {"ok": False, "error": diagnose_custom_error(err)})

        threading.Thread(target=worker, daemon=True, name="custom-test").start()

    def _on_async_done(self, kind, payload):
        if kind == "ag_oauth":
            self._oauth_busy = False
            self.ag_login_btn.setEnabled(True)
            if payload.get("ok"):
                from .providers.antigravity import SECRET_NAME
                cred = payload["cred"]
                self.pet.secrets.set_json(SECRET_NAME, cred)
                if not self.ag_on.isChecked():
                    self.ag_on.setChecked(True)
                p = self.pet.providers.get("antigravity")
                if p is not None:
                    p.refresh(force=True)
                email = cred.get("email") or "已连接"
                self.ag_info.setText(f"已登录（{email}），正在刷新…")
                self._sig = None
                self.refresh()
            else:
                self.ag_info.setText("登录失败：" + str(payload.get("error") or "未知错误"))
        elif kind == "custom_test":
            self.cu_test_btn.setEnabled(True)
            if payload.get("ok"):
                from .providers import win_value_text
                win = payload["win"]
                extra = " · 已识别重置时间" if win.get("resets_at") else ""
                set_role(self.cu_msg, "good")
                self.cu_msg.setText(f"✓ 连接成功：{win.get('label', '')} {win_value_text(win)}{extra}")
            else:
                set_role(self.cu_msg, "warn")
                self.cu_msg.setText("✗ 连接失败：" + str(payload.get("error") or "未知错误"))

    def _edit_custom(self, pid):
        from .providers.custom import extract_bearer_key, format_headers
        conf = next((c for c in self._confs() if c.get("id") == pid and c.get("kind") == "custom"), None)
        if conf is None:
            return
        sec = self.pet.secrets.get_json("custom_" + pid, {}) or {}
        self._editing_custom = pid
        self.cu_box.set_title(f"▣ 编辑接口：{conf.get('name') or pid}")
        self.cu_box.set_expanded(True)
        self.cu_save_btn.setText("保存")
        self.cu_cancel_btn.show()
        self.cu_name.setText(conf.get("name") or "")
        midx = self.cu_method.findData(str(conf.get("method") or "GET").upper())
        if midx >= 0:
            self.cu_method.setCurrentIndex(midx)
        self.cu_url.setText(sec.get("url") or "")
        hdrs = sec.get("headers") or {}
        self.cu_key.setText(extract_bearer_key(hdrs))
        self.cu_headers.setPlainText(format_headers(hdrs))
        self.cu_body.setPlainText(sec.get("body") or "")
        self.cu_path.setText(conf.get("path") or "")
        self.cu_reset_path.setText(conf.get("reset_path") or "")
        self.cu_unit.setText(conf.get("unit") or "")
        self.cu_full.setValue(float(conf.get("full") or 0))
        mode_idx = self.cu_mode.findData(conf.get("mode") or "balance")
        if mode_idx >= 0:
            self.cu_mode.setCurrentIndex(mode_idx)
        set_role(self.cu_msg, "sub")
        self.cu_msg.setText("修改后点「保存」生效")
        _sync_parent_scroll(self)

    def _cancel_edit_custom(self):
        self._editing_custom = ""
        self.cu_box.set_title("▣ 添加自定义接口")
        self.cu_save_btn.setText("添加")
        self.cu_cancel_btn.hide()
        for w in (self.cu_name, self.cu_url, self.cu_key, self.cu_path, self.cu_reset_path, self.cu_unit):
            w.clear()
        self.cu_eye_btn.setChecked(False)
        self.cu_headers.clear()
        self.cu_body.clear()
        self.cu_full.setValue(0)
        self.cu_method.setCurrentIndex(0)
        self.cu_msg.setText("")

    def _add_custom(self):
        name = self.cu_name.text().strip()
        url = self.cu_url.text().strip()
        path = self.cu_path.text().strip()
        if not name or not path or not url.lower().startswith(("https://", "http://")):
            set_role(self.cu_msg, "warn")
            self.cu_msg.setText("名称、有效网址和 JSON 路径必填")
            if not path:
                self.cu_adv_box.set_expanded(True)
            return
        method = str(self.cu_method.currentData() or "GET").upper()
        item = {
            "kind": "custom",
            "name": name,
            "method": method,
            "path": path,
            "reset_path": self.cu_reset_path.text().strip(),
            "unit": self.cu_unit.text().strip(),
            "full": float(self.cu_full.value()),
            "mode": self.cu_mode.currentData(),
        }
        confs = self._confs()
        if self._editing_custom:
            pid = self._editing_custom
            item["id"] = pid
            confs = [item if c["id"] == pid else c for c in confs]
            msg = f"✓ 已更新「{name}」"
        else:
            ids = {c["id"] for c in confs}
            n = 1
            while f"custom{n}" in ids:
                n += 1
            pid = f"custom{n}"
            item["id"] = pid
            confs = confs + [item]
            msg = f"✓ 已添加「{name}」"
        self.pet.secrets.set_json("custom_" + pid, {
            "url": url,
            "headers": self._effective_custom_headers(),
            "body": self.cu_body.toPlainText() if method == "POST" else "",
        })
        self.pet.save_provider_configs(confs)
        self._cancel_edit_custom()
        set_role(self.cu_msg, "good")
        self.cu_msg.setText(msg)
        self._sig = None
        self.refresh()

    def _remove(self, pid):
        was_focused = (self._focus == pid)
        if self._editing_custom == pid:
            self._cancel_edit_custom()
        conf = [c for c in self._confs() if c["id"] != pid]
        if pid.startswith("custom"):
            self.pet.secrets.remove("custom_" + pid)
        self.pet.save_provider_configs(conf)
        self._sig = None
        if was_focused and callable(self._on_focus_lost):
            self._on_focus_lost()
            return
        self.refresh()

    # ---------------- 显示 ----------------

    def focus(self, pid):
        self._focus = pid or ""
        self._sig = None

    def set_wide(self, wide):
        w = bool(wide)
        if w != self._wide:
            self._wide = w
            self._sig = None
            if self.isVisible():
                self.refresh()

    def _box(self, st):
        from . import brand_icons
        from .providers import win_value_text
        box, b = make_box()
        head = QHBoxLayout()
        head.setSpacing(6)
        title = st["name"].replace(" (AG)", "")
        ico = QLabel()
        ico.setFixedSize(16, 16)
        ico.setPixmap(brand_icons.brand_pixmap(st.get("kind") or st["id"], 16, name=title))
        head.addWidget(ico)
        head.addWidget(make_label(title, "h"))
        head.addStretch(1)
        if st["kind"] not in ("claude", "codex"):
            btn = QPushButton("刷新")
            btn.setObjectName("smallBtn")
            btn.setCursor(Qt.PointingHandCursor)
            btn.clicked.connect(lambda _=False, i=st["id"]: (
                self.pet.providers[i].refresh(force=True) if i in self.pet.providers else None
            ))
            head.addWidget(btn)
        if st["kind"] in ("antigravity", "deepseek", "copilot"):
            off_btn = QPushButton("停用")
            off_btn.setObjectName("smallBtn")
            off_btn.setCursor(Qt.PointingHandCursor)
            off_btn.setToolTip("停用此平台（可在「AI 平台」总开关里随时重新勾选）")
            if st["kind"] == "antigravity":
                off_btn.clicked.connect(lambda: self.ag_on.setChecked(False))
            elif st["kind"] == "copilot":
                off_btn.clicked.connect(lambda: self.cp_on.setChecked(False))
            else:
                off_btn.clicked.connect(lambda: self.ds_on.setChecked(False))
            head.addWidget(off_btn)
        elif st["kind"] == "custom":
            edit_btn = QPushButton("编辑")
            edit_btn.setObjectName("smallBtn")
            edit_btn.setCursor(Qt.PointingHandCursor)
            edit_btn.clicked.connect(lambda _=False, i=st["id"]: self._edit_custom(i))
            head.addWidget(edit_btn)
            btn = QPushButton("删除")
            btn.setObjectName("smallBtn")
            btn.setCursor(Qt.PointingHandCursor)
            btn.clicked.connect(lambda _=False, i=st["id"]: self._remove(i))
            head.addWidget(btn)
        b.addLayout(head)
        if not st["windows"]:
            b.addWidget(make_label(st["error"] or "等待数据…", "warn" if st["error_kind"] in ("key", "login", "expired", "verify") else "sub"))
            if st["error_text"] and st["error_text"] != st["error"]:
                b.addWidget(make_label(st["error_text"], "tiny", wrap=True))
        now = time.time()
        wins = st["windows"] or []

        def _build_win_card(w):
            cell = QFrame()
            cell.setObjectName("row")
            cl = QVBoxLayout(cell)
            cl.setContentsMargins(10, 8, 10, 8)
            cl.setSpacing(5)
            row = QHBoxLayout()
            row.addWidget(make_label(w.get("label") or "", "sub"))
            row.addStretch(1)
            val_lab = make_label(win_value_text(w), "h")
            rgb_txt = {"good": GOOD, "warn": WARN, "bad": BAD}.get(w.get("level"))
            if rgb_txt is not None:
                val_lab.setStyleSheet("color: rgb(%d, %d, %d); font-weight: 700;" % rgb_txt)
            row.addWidget(val_lab)
            cl.addLayout(row)
            bar = Bar(7, pad=2)
            rgb = {"good": GOOD, "warn": WARN, "bad": BAD}.get(w.get("level"), (220, 205, 212))
            bar.set(w.get("frac") or 0.0, rgb)
            bar.set_mark(pace.mark(w, now))
            cl.addWidget(bar)
            extra = []
            if w.get("resets_at") and w["resets_at"] > now:
                extra.append(f"⏱ {fmt_clock(w['resets_at'])} · {fmt_span(w['resets_at'] - now)}")
            if w.get("detail"):
                extra.append(w["detail"])
            if extra:
                cl.addWidget(make_label(" · ".join(extra), "tiny", wrap=True))
            cl.addStretch(1)
            return cell

        if self._wide and len(wins) >= 2:
            # 宽窗多窗口（如 Gemini 多模型 / Copilot 双配额）采用双列卡片网格，进度条比例自然利落
            grid = QGridLayout()
            grid.setContentsMargins(0, 2, 0, 2)
            grid.setHorizontalSpacing(10)
            grid.setVerticalSpacing(8)
            for idx, w in enumerate(wins):
                grid.addWidget(_build_win_card(w), idx // 2, idx % 2)
            grid.setColumnStretch(0, 1)
            grid.setColumnStretch(1, 1)
            b.addLayout(grid)
        elif self._wide and len(wins) == 1:
            # 宽窗单窗口（如 DeepSeek 余额）：左大数字 + 右适中进度条，避免整行拉成 850px 超长细条
            w = wins[0]
            hrow = QHBoxLayout()
            hrow.setSpacing(14)
            left_col = QVBoxLayout()
            left_col.setSpacing(2)
            left_col.addWidget(make_label(w.get("label") or "", "sub"))
            big_val = make_label(win_value_text(w), "big")
            rgb_txt = {"good": GOOD, "warn": WARN, "bad": BAD}.get(w.get("level"))
            if rgb_txt is not None:
                big_val.setStyleSheet("color: rgb(%d, %d, %d);" % rgb_txt)
            left_col.addWidget(big_val)
            hrow.addLayout(left_col)

            right_col = QVBoxLayout()
            right_col.setSpacing(4)
            right_col.addStretch(1)
            if w.get("frac") is not None:
                bar = Bar(8, pad=2)
                bar.setMaximumWidth(360)
                rgb = {"good": GOOD, "warn": WARN, "bad": BAD}.get(w.get("level"), (220, 205, 212))
                bar.set(w.get("frac") or 0.0, rgb)
                bar.set_mark(pace.mark(w, now))
                right_col.addWidget(bar)
            extra = []
            if w.get("resets_at") and w["resets_at"] > now:
                extra.append(f"⏱ {fmt_clock(w['resets_at'])} · {fmt_span(w['resets_at'] - now)}")
            if w.get("detail"):
                extra.append(w["detail"])
            if extra:
                right_col.addWidget(make_label(" · ".join(extra), "tiny", wrap=True))
            right_col.addStretch(1)
            hrow.addLayout(right_col, 1)
            b.addLayout(hrow)
        else:
            for w in wins:
                row = QHBoxLayout()
                row.addWidget(make_label(w.get("label") or "", "sub"))
                row.addStretch(1)
                row.addWidget(make_label(win_value_text(w), "h"))
                b.addLayout(row)
                bar = Bar(6, pad=2)
                rgb = {"good": GOOD, "warn": WARN, "bad": BAD}.get(w.get("level"), (220, 205, 212))
                bar.set(w.get("frac") or 0.0, rgb)
                bar.set_mark(pace.mark(w, now))
                b.addWidget(bar)
                extra = []
                if w.get("resets_at") and w["resets_at"] > now:
                    extra.append(f"⏱ {fmt_clock(w['resets_at'])} · {fmt_span(w['resets_at'] - now)}")
                if w.get("detail"):
                    extra.append(w["detail"])
                if extra:
                    b.addWidget(make_label(" · ".join(extra), "tiny", wrap=True))
        if st["windows"] and st.get("age") is not None:
            b.addWidget(make_label(f"{fmt_span(st['age'])}前" if st["age"] >= 60 else "刚刚更新", "tiny"))
        if getattr(self.pet, "peak_hours_bar_on", True):
            from . import peak_hours
            p_rule = peak_hours.detect_peak_rule(st)
            if p_rule:
                pw = make_peak_hours_widget(p_rule)
                if pw is not None:
                    b.addWidget(pw)
        return box

    def _agent_port(self):
        return int(getattr(self.pet, "port", 0) or getattr(getattr(self.pet, "server", None), "port", 47828) or 47828)

    def _refresh_agent_box(self):
        from .agent_stats import build_agent_snippet, cursor_hooks_status, gemini_hooks_status
        kind = str(self.agent_kind.currentData() or "gemini_cli")
        self.agent_snippet.setPlainText(build_agent_snippet(kind, port=self._agent_port()))
        if kind == "gemini_cli":
            self.agent_gemini_btn.setVisible(True)
            st = gemini_hooks_status()
            self._gemini_hooks_installed = bool(st.get("installed"))
            self.agent_gemini_btn.setText("断开 Gemini" if self._gemini_hooks_installed else "一键接入 Gemini")
            if self._gemini_hooks_installed:
                set_role(self.agent_msg, "good")
                self.agent_msg.setText(f"✓ Gemini CLI 钩子已写入 {st.get('path')}")
            else:
                set_role(self.agent_msg, "tiny")
                self.agent_msg.setText("点击「一键接入」自动写入 ~/.gemini/settings.json，无需手动改文件")
        elif kind == "cursor":
            self.agent_gemini_btn.setVisible(True)
            st = cursor_hooks_status()
            self._cursor_hooks_installed = bool(st.get("installed"))
            self.agent_gemini_btn.setText("断开 Cursor" if self._cursor_hooks_installed else "一键接入 Cursor")
            if self._cursor_hooks_installed:
                set_role(self.agent_msg, "good")
                self.agent_msg.setText(f"✓ Cursor 钩子已写入 {st.get('path')}")
            else:
                set_role(self.agent_msg, "tiny")
                self.agent_msg.setText("点击「一键接入」自动写入 ~/.cursor/hooks.json，保存后重启 Cursor 即可联动")
        else:
            self.agent_gemini_btn.setVisible(False)
            set_role(self.agent_msg, "tiny")
            self.agent_msg.setText(f"本地接收地址：http://127.0.0.1:{self._agent_port()}/agent/event（仅限本机）")

    def _copy_agent_snippet(self):
        from PySide6.QtWidgets import QApplication
        QApplication.clipboard().setText(self.agent_snippet.toPlainText())
        set_role(self.agent_msg, "good")
        self.agent_msg.setText("✓ 已复制配置到剪贴板")

    def _toggle_gemini_hooks(self):
        if str(self.agent_kind.currentData() or "gemini_cli") == "cursor":
            installed = getattr(self, "_cursor_hooks_installed", False)
            fn_name = "uninstall_cursor_hooks" if installed else "install_cursor_hooks"
        else:
            installed = getattr(self, "_gemini_hooks_installed", False)
            fn_name = "uninstall_gemini_cli_hooks" if installed else "install_gemini_cli_hooks"
        fn = getattr(self.pet, fn_name, None)
        ok, detail = fn() if callable(fn) else (False, "")
        self._refresh_agent_box()
        if not ok:                       # 放在刷新后面，否则失败原因会被默认提示盖掉
            set_role(self.agent_msg, "warn")
            self.agent_msg.setText(("移除失败" if installed else "写入失败") + (f"：{detail}" if detail else ""))

    def _test_agent_event(self):
        kind = str(self.agent_kind.currentData() or "gemini_cli")
        fn = getattr(self.pet, "send_test_agent_event", None)
        if callable(fn):
            fn(kind)
            set_role(self.agent_msg, "good")
            self.agent_msg.setText("✓ 已发送测试事件，看看桌宠 Hanaki 的反应吧~")

    def _save_daily_budget(self, val):
        fn = getattr(self.pet, "set_daily_budget", None)
        if callable(fn):
            fn(float(val))
        else:
            self.pet.settings.setValue("daily_budget_usd", float(val))

    def _save_monthly_budget(self, val):
        fn = getattr(self.pet, "set_monthly_budget", None)
        if callable(fn):
            fn(float(val))
        else:
            self.pet.settings.setValue("monthly_budget_usd", float(val))

    def _sync_drawer_visibility(self, focused_state):
        """单来源模式只显示该来源的卡片与设置；管理模式显示统一总开关与全部配置抽屉。"""
        if focused_state is None:
            self.master_box.setVisible(True)
            self.list_wrap.setVisible(False)
            self.ag_box.setVisible(True)
            self.cp_box.setVisible(True)
            self.ds_box.setVisible(True)
            self.cu_box.setVisible(True)
            self.agent_box.setVisible(True)
            self.net_box.setVisible(True)
            return
        self.master_box.setVisible(False)
        self.list_wrap.setVisible(True)
        kind = focused_state.get("kind")
        self.ag_box.setVisible(kind == "antigravity")
        self.cp_box.setVisible(kind == "copilot")
        self.ds_box.setVisible(kind == "deepseek")
        self.cu_box.setVisible(kind == "custom")
        self.agent_box.setVisible(False)
        self.net_box.setVisible(False)
        # 若 DeepSeek 密钥有错或未填，自动展开密钥框方便直接覆盖粘贴
        if kind == "deepseek" and focused_state.get("error_kind") in ("key", "nokey"):
            if not self.ds_box._expanded:
                self.ds_box.set_expanded(True)
        elif kind == "copilot" and focused_state.get("error_kind") in ("key", "nokey", "login"):
            if not self.cp_box._expanded:
                self.cp_box.set_expanded(True)

    @staticmethod
    def _short_state_badge(st):
        from .providers import win_value_text
        if not st:
            return "未启用", "tiny"
        if st.get("windows"):
            return win_value_text(st["windows"][0]), "good"
        kind = st.get("error_kind") or ""
        err = st.get("error") or "等待中"
        if kind in ("key", "nokey", "login", "expired", "verify"):
            return err, "warn"
        return err, "tiny"

    def _refresh_master_rows(self, all_states):
        from . import install_hooks
        try:
            st = install_hooks.hooks_status()
        except Exception:
            st = {"installed": False, "path_matches": False}
        connected = bool(st.get("installed")) and bool(st.get("path_matches", True))
        self._claude_connected = bool(st.get("installed"))
        if connected:
            self.claude_status_lab.setText("已连接")
            set_role(self.claude_status_lab, "good")
            self.claude_conn_btn.setText("断开")
        else:
            self.claude_status_lab.setText("未连接")
            set_role(self.claude_status_lab, "tiny")
            self.claude_conn_btn.setText("连接")

        codex_on = bool(getattr(self.pet, "codex_on", True))
        if self.codex_on.isChecked() != codex_on:
            self.codex_on.blockSignals(True)
            self.codex_on.setChecked(codex_on)
            self.codex_on.blockSignals(False)
        self.codex_status_lab.setText("已开启" if codex_on else "未启用")
        set_role(self.codex_status_lab, "good" if codex_on else "tiny")

        by_id = {s["id"]: s for s in all_states}
        ag_txt, ag_role = self._short_state_badge(by_id.get("antigravity"))
        self.ag_status_lab.setText(ag_txt)
        set_role(self.ag_status_lab, ag_role)
        ds_txt, ds_role = self._short_state_badge(by_id.get("deepseek"))
        self.ds_status_lab.setText(ds_txt)
        set_role(self.ds_status_lab, ds_role)
        cp_txt, cp_role = self._short_state_badge(by_id.get("copilot"))
        self.cp_status_lab.setText(cp_txt)
        set_role(self.cp_status_lab, cp_role)

        custom_confs = [c for c in self._confs() if c.get("kind") == "custom"]
        c_sig = tuple((c["id"], c.get("name", ""), self._short_state_badge(by_id.get(c["id"]))) for c in custom_confs)
        if c_sig != self._custom_list_sig:
            self._custom_list_sig = c_sig
            clear_layout(self.custom_list_lay)
            self.custom_list_wrap.setVisible(bool(custom_confs))
            if custom_confs:
                self.custom_list_lay.addWidget(make_label("已添加的自定义接口", "tiny"))
            from . import brand_icons
            for c in custom_confs:
                pid = c["id"]
                cname = c.get("name") or pid
                row = QHBoxLayout()
                row.setContentsMargins(0, 0, 0, 0)
                row.setSpacing(5)
                c_ico = QLabel()
                c_ico.setFixedSize(14, 14)
                c_ico.setPixmap(brand_icons.brand_pixmap("custom", 14, name=cname))
                row.addWidget(c_ico)
                row.addWidget(make_label(clip(cname, 14), "sub"))
                row.addStretch(1)
                txt, role = self._short_state_badge(by_id.get(pid))
                row.addWidget(make_label(txt, role))
                eb = QPushButton("编辑")
                eb.setObjectName("smallBtn")
                eb.setCursor(Qt.PointingHandCursor)
                eb.clicked.connect(lambda _=False, i=pid: self._edit_custom(i))
                row.addWidget(eb)
                db = QPushButton("删除")
                db.setObjectName("smallBtn")
                db.setCursor(Qt.PointingHandCursor)
                db.clicked.connect(lambda _=False, i=pid: self._remove(i))
                row.addWidget(db)
                self.custom_list_lay.addLayout(row)
            _sync_parent_scroll(self)

    def refresh(self):
        from .providers import mask_api_key, win_value_text
        from .providers.antigravity import SECRET_NAME as AG_SECRET
        from .providers.copilot import SECRET_NAME as CP_SECRET
        from .providers.deepseek import SECRET_NAME
        from .secret_store import WHERE_TEXT
        pet = self.pet
        all_states = [p.state() for p in pet.providers.values() if p.kind not in ("claude", "codex")]
        focused = next((s for s in all_states if s["id"] == self._focus), None) if self._focus else None
        if self._focus and focused is None:
            self._focus = ""
        shown_states = [focused] if focused is not None else []
        prev_master_vis = self.master_box.isVisible()
        self._sync_drawer_visibility(focused)

        from . import peak_hours as _peak_hours
        peak_on = bool(getattr(pet, "peak_hours_bar_on", True))
        has_peak_card = any(_peak_hours.detect_peak_rule(s) for s in shown_states)
        peak_sig = f"|peak={peak_on}:{int(time.time() // 60)}" if has_peak_card else ""
        sig = repr([(s["id"], s["error"], s["error_text"],
                     [(w.get("balance"), w.get("used"), w.get("detail")) for w in s["windows"]],
                     int((s.get("age") or 0) // 60)) for s in shown_states]) + "|" + self._focus + peak_sig
        layout_changed = (prev_master_vis != self.master_box.isVisible())
        if sig != self._sig:
            self._sig = sig
            clear_layout(self.list_lay)
            for st in shown_states:
                self.list_lay.addWidget(self._box(st))
            layout_changed = True

        has_ag = any(c["kind"] == "antigravity" for c in self._confs())
        if self.ag_on.isChecked() != has_ag:
            self.ag_on.blockSignals(True)
            self.ag_on.setChecked(has_ag)
            self.ag_on.blockSignals(False)
        if not self._oauth_busy:
            ag_cred = pet.secrets.get_json(AG_SECRET)
            ag_p = pet.providers.get("antigravity")
            if isinstance(ag_cred, dict) and ag_cred.get("access_token"):
                email = (ag_p.account_email if ag_p else "") or ag_cred.get("email") or "已登录"
                plan = f" · {ag_p.account_plan}" if ag_p and ag_p.account_plan else ""
                src = f" · {ag_p.last_source}" if ag_p and ag_p.last_source else ""
                self.ag_info.setText(f"{email}{plan}{src}")
                self.ag_drop_btn.setEnabled(True)
            else:
                src = ag_p.last_source if ag_p and ag_p.last_source else "本机自动读取 · 可选 Google 登录"
                self.ag_info.setText(src)
                self.ag_drop_btn.setEnabled(False)

        has_cp = any(c["kind"] == "copilot" for c in self._confs())
        if self.cp_on.isChecked() != has_cp:
            self.cp_on.blockSignals(True)
            self.cp_on.setChecked(has_cp)
            self.cp_on.blockSignals(False)
        raw_cp_tok = pet.secrets.get(CP_SECRET)
        cp_saved = bool(raw_cp_tok)
        cp_p = pet.providers.get("copilot")
        cp_bits = []
        if cp_saved:
            cp_bits.append(f"手动 Token：{mask_api_key(raw_cp_tok)}")
        elif cp_p and getattr(cp_p, "last_source", ""):
            cp_bits.append(cp_p.last_source)
        else:
            cp_bits.append("自动扫描本机登录（apps.json / hosts.json / gh CLI）")
        if cp_p and getattr(cp_p, "account_plan", ""):
            cp_bits.append(cp_p.account_plan)
        self.cp_info.setText(" · ".join(cp_bits))
        self.cp_del_btn.setEnabled(cp_saved)

        cp_st = next((s for s in all_states if s["id"] == "copilot"), None)
        if self._cp_verifying and cp_st is not None:
            if cp_st.get("ok") and cp_st.get("windows"):
                self._cp_verifying = False
                self._set_cp_msg(f"✓ 已连接 · {win_value_text(cp_st['windows'][0])}", "good")
            elif cp_st.get("error_kind") in ("key", "login", "net", "server", "rate", "parse"):
                self._cp_verifying = False
                err_detail = cp_st.get("error_text") or cp_st.get("error") or "连接失败"
                self._set_cp_msg(f"✗ {err_detail}", "warn")

        has_ds = any(c["kind"] == "deepseek" for c in self._confs())
        if self.ds_on.isChecked() != has_ds:
            self.ds_on.blockSignals(True)
            self.ds_on.setChecked(has_ds)
            self.ds_on.blockSignals(False)
        raw_ds_key = pet.secrets.get(SECRET_NAME)
        saved = bool(raw_ds_key)
        where = WHERE_TEXT.get(pet.secrets.last_where if saved else "", "")
        preview = mask_api_key(raw_ds_key) if saved else ""
        self.ds_where.setText((f"当前密钥：{preview} · {where}") if saved else "未保存密钥（粘贴后点「保存并测试」）")
        self.ds_del_btn.setEnabled(saved)

        # 验证反馈状态自动收口
        ds_st = next((s for s in all_states if s["id"] == "deepseek"), None)
        if self._ds_verifying and ds_st is not None:
            if ds_st.get("ok") and ds_st.get("windows"):
                self._ds_verifying = False
                self._set_ds_msg(f"✓ 验证通过 · 余额 {win_value_text(ds_st['windows'][0])}", "good")
            elif ds_st.get("error_kind") in ("key", "net", "server", "rate", "parse"):
                self._ds_verifying = False
                err_detail = ds_st.get("error_text") or ds_st.get("error") or "验证失败"
                self._set_ds_msg(f"✗ {err_detail}（直接粘贴新密钥即可覆盖）", "warn")

        self._refresh_master_rows(all_states)
        if layout_changed:
            _sync_parent_scroll(self)


class _FitScrollArea(QScrollArea):
    """始终把内容区宽度锁定在视口内，防止切换 QSS 主题或滚动条出现后子控件被右边界截断。"""

    def sync_width(self):
        if getattr(self, "_syncing_width", False):
            return
        w = self.widget()
        vw = self.viewport().width()
        if w is None or vw <= 0:
            return
        self._syncing_width = True
        try:
            w.setMaximumWidth(vw)
            lay = w.layout()
            if lay is not None:
                lay.invalidate()
                lay.activate()
            w.resize(vw, max(w.sizeHint().height(), self.viewport().height()))
        finally:
            self._syncing_width = False

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.sync_width()

    def viewportEvent(self, event):
        res = super().viewportEvent(event)
        if event.type() == QEvent.Resize:
            self.sync_width()
        return res


def _clean_name(name):
    return str(name or "").replace(" (AG)", "").strip()


def _clean_window_label(win):
    return str(win.get("label") or "").replace(" · 全部模型", "").strip()


class _QuotaRow(QFrame):
    """清单里的一家：图标、名字、一个大数字；点一下在原地展开明细。拖动它可以挪整个面板。"""

    def __init__(self, pid, st, expanded, on_toggle, forecast="", action=None, links=(), notice=""):
        super().__init__()
        self.pid = pid
        self._on_toggle = on_toggle
        self._press = None
        self._drag_from = None
        self.setObjectName("quotaRow")
        self.setProperty("expanded", bool(expanded))
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)
        from . import brand_icons
        from .strip import _pick_secondary_window, low_state, short_win_value

        wins = st.get("windows") or []
        main = wins[0] if wins else None
        name = _clean_name(st.get("name") or pid)
        self.setAccessibleName(name)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(10, 10, 10, 10)
        lay.setSpacing(8)

        head = QHBoxLayout()
        head.setSpacing(10)
        icon = QLabel()
        icon.setFixedSize(24, 24)
        icon.setPixmap(brand_icons.brand_pixmap(st.get("kind") or pid, 24, name=name))
        head.addWidget(icon)
        left = QVBoxLayout()
        left.setSpacing(1)
        left.addWidget(make_label(name, "h"))
        left.addWidget(make_label(self._subtitle(st, main), "sub", wrap=main is None))
        head.addLayout(left, 1)
        right = QVBoxLayout()
        right.setSpacing(1)
        low = ""
        if main is not None:
            low = low_state(main.get("frac"), main.get("level") or "none")
            value = win_value = short_win_value(main)
            if main.get("balance") is not None:
                from .providers import win_value_text
                value = win_value_text(main)
            self.value_label = self._value(value, "rowNum", low)
            self.value_label.setToolTip("" if main.get("balance") is not None else f"还剩 {win_value}")
            right.addWidget(self.value_label, 0, Qt.AlignRight)
            sec = _pick_secondary_window(wins)
            if sec is not None and sec.get("frac") is not None:
                right.addWidget(self._value(f"{_clean_window_label(sec)} {short_win_value(sec)}", "sub",
                                            low_state(sec["frac"], "")), 0, Qt.AlignRight)
        head.addLayout(right)
        lay.addLayout(head)

        if main is not None and main.get("frac") is not None:
            from .strip import low_rgb
            bar = Bar(4, pad=3)
            bar.set(main["frac"], low_rgb(low) if low else palette()["muted"])
            bar.set_mark(pace.mark(main, time.time()))
            lay.addWidget(bar)
        if notice:
            row = QHBoxLayout()
            row.setContentsMargins(34, 0, 0, 0)
            row.addWidget(make_label(notice, "warn" if notice.startswith("官方状态页：") else "sub", wrap=True))
            lay.addLayout(row)
        if action is not None:
            row = QHBoxLayout()
            row.setContentsMargins(34, 0, 0, 0)
            row.addWidget(self._button(action[0], action[1], "smallBtn"))
            row.addStretch(1)
            lay.addLayout(row)
        if expanded:
            lay.addLayout(self._detail(st, wins, forecast, links))

    @staticmethod
    def _value(text, role, low=""):
        lab = make_label(text, role)
        if low:
            from .strip import low_rgb
            lab.setStyleSheet("color: rgb(%d, %d, %d);" % low_rgb(low))
        return lab

    @staticmethod
    def _button(text, slot, name="linkBtn"):
        b = QPushButton(text)
        b.setObjectName(name)
        b.setCursor(Qt.PointingHandCursor)
        b.clicked.connect(lambda _=False: slot())
        return b

    @staticmethod
    def _subtitle(st, main):
        if main is None:
            return str(st.get("error") or "等数据")
        now = time.time()
        if main.get("balance") is not None:
            text = "账户余额"
        elif main.get("resets_at") and main["resets_at"] > now:
            text = f"{fmt_span(main['resets_at'] - now)}后重置"
        else:
            text = _clean_window_label(main) or "剩余额度"
        age = st.get("age")
        if age is not None and age > 30 * 60:       # 数字太旧要直接说，免得当成现在的
            text += f" · {fmt_span(age)}前的数据"
        return text

    def _detail(self, st, wins, forecast, links):
        from .providers import win_value_text
        from .strip import age_text, low_state
        now = time.time()
        box = QVBoxLayout()
        box.setContentsMargins(34, 2, 0, 0)
        box.setSpacing(6)
        grid = QGridLayout()
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(6)
        grid.setColumnStretch(2, 1)
        for i, w in enumerate(wins):
            grid.addWidget(make_label(_clean_window_label(w), "sub"), i, 0)
            grid.addWidget(self._value(win_value_text(w), "h", low_state(w.get("frac"), w.get("level") or "none")), i, 1)
            note = str(w.get("detail") or "")
            if w.get("resets_at") and w["resets_at"] > now:
                note = f"{fmt_clock(w['resets_at'])} 重置"
            grid.addWidget(make_label(note, "sub"), i, 2, Qt.AlignRight)
        box.addLayout(grid)
        rhythm = pace.note(wins[0], now) if wins else ""
        if rhythm:
            box.addWidget(make_label(f"{_clean_window_label(wins[0])}：{rhythm}", "sub", wrap=True))
        if forecast:
            box.addWidget(make_label(forecast, "sub", wrap=True))
        if wins and st.get("error"):
            box.addWidget(make_label(str(st["error"]), "warn", wrap=True))
        foot = QHBoxLayout()
        foot.setSpacing(12)
        for text, slot in links:
            foot.addWidget(self._button(text, slot))
        foot.addStretch(1)
        age = age_text(st.get("age"))
        if age:
            foot.addWidget(make_label(age, "tiny"))
        box.addLayout(foot)
        return box

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._press = event.globalPosition().toPoint()
            self._drag_from = None
            event.accept()

    def mouseMoveEvent(self, event):
        if self._press is None:
            return
        pos = event.globalPosition().toPoint()
        if self._drag_from is None and (pos - self._press).manhattanLength() >= 6:
            self._drag_from = self.window().pos()
        if self._drag_from is not None:
            self.window().move(self._drag_from + pos - self._press)
        event.accept()

    def mouseReleaseEvent(self, event):
        if self._press is None or event.button() != Qt.LeftButton:
            return
        dragged, self._press, self._drag_from = self._drag_from is not None, None, None
        event.accept()
        if dragged:
            done = getattr(self.window(), "finish_drag", None)
            if callable(done):
                done()
        elif self.rect().contains(event.position().toPoint()):
            self._on_toggle(self.pid)

    def _mark_focus(self, on):
        """焦点框只在用键盘走到这一行时画，刚打开面板或鼠标点的时候不画。"""
        self.setProperty("keyFocus", bool(on))
        self.style().unpolish(self)
        self.style().polish(self)

    def focusInEvent(self, event):
        super().focusInEvent(event)
        self._mark_focus(event.reason() in (Qt.TabFocusReason, Qt.BacktabFocusReason))

    def focusOutEvent(self, event):
        super().focusOutEvent(event)
        self._mark_focus(False)

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space):
            self._on_toggle(self.pid)
        else:
            super().keyPressEvent(event)


class OverviewPage(QWidget):
    """面板首页：一张清单，每家一行一个数字，点哪家就在原地展开哪家。"""

    layout_changed = Signal()       # 行数或展开状态变了，窗口高度要跟着变

    def __init__(self, pet, on_open, on_manage=None):
        super().__init__()
        self.pet = pet
        self._on_open = on_open
        self._on_manage = on_manage
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.expanded_pid = ""
        self._sig = None
        self._meta_at = 0.0
        self._meta_own = {}
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        self.list_lay = QVBoxLayout()
        self.list_lay.setContentsMargins(0, 0, 0, 0)
        self.list_lay.setSpacing(2)
        lay.addLayout(self.list_lay)
        lay.addStretch(1)

    def meta(self):
        """今日用量和耗尽预测。顶部条开着就用它算好的，关着才自己算，十秒一次。"""
        strip = getattr(self.pet, "strip", None)
        if strip is not None and strip.isVisible():
            return strip._meta or {}
        fn = getattr(self.pet, "_strip_stats_snapshot", None)
        if callable(fn) and time.time() - self._meta_at > 10:
            self._meta_at = time.time()
            self._meta_own = fn() or {}
        return self._meta_own

    def today_text(self):
        meta = self.meta()
        tokens, cost = int(meta.get("today_tokens") or 0), float(meta.get("today_cost") or 0.0)
        if tokens <= 0 and cost <= 0:
            return "今天还没有用量"
        text = f"今天 {fmt_tokens(tokens)} tokens"
        return text + (f"，约 {fmt_money(cost)}" if cost > 0 else "")

    def _ordered_states(self):
        """和顶部条同样的顺序；在设置里关掉的平台不列。"""
        now = time.time()
        provs = getattr(self.pet, "providers", {}) or {}
        active = {}
        for pid, p in provs.items():
            st = p.state(now)
            if st.get("error_kind") == "off":
                continue
            active[pid] = (p, st)
        strip = getattr(self.pet, "strip", None)
        ids = strip.prefs.visible(list(active)) if strip is not None else list(active)
        return [(pid, active[pid][0], active[pid][1]) for pid in ids if pid in active]

    def _action_for(self, pid, p, st):
        kind = getattr(p, "kind", "")
        if kind == "claude":
            try:
                from . import install_hooks
                if not install_hooks.is_hooks_installed():
                    return ("连接 Claude Code", lambda: getattr(self.pet, "connect_claude_hooks", lambda: None)())
            except Exception:
                pass
            return ("刷新", lambda: p.refresh(force=True))
        if kind in ("deepseek", "antigravity", "custom") or (
                kind == "copilot" and st.get("error_kind") in ("login", "nokey", "key")):
            return ("去配置", lambda: self._on_open(pid, "providers"))
        return ("刷新", lambda: p.refresh(force=True))

    def _links_for(self, pid, p, st):
        kind = st.get("panel") or (p.kind if p.kind in ("claude", "codex") else "providers")
        text = "会话与统计 ›" if kind in ("claude", "codex") else "平台设置 ›"
        return ((text, lambda: self._on_open(pid, kind)), ("刷新", lambda: p.refresh(force=True)))

    def toggle(self, pid):
        self.expanded_pid = "" if self.expanded_pid == pid else pid
        self.refresh()

    def expand(self, pid):
        self.expanded_pid = pid or ""
        self.refresh()

    @staticmethod
    def _state_sig(st):
        return (
            st.get("error"), st.get("name"),
            tuple((w.get("label"), w.get("used"), w.get("balance"), w.get("unit"), w.get("level"), w.get("resets_at"),
                   w.get("detail")) for w in (st.get("windows") or [])),
        )

    def refresh(self):
        items = self._ordered_states()
        forecasts = self.meta().get("forecasts") or {}
        status = getattr(self.pet, "service_status", None)
        notices = {pid: status.explain(p.kind, st.get("error_kind")) for pid, p, st in items} if status is not None else {}
        sig = (
            int(time.time() // 60),       # 倒计时和"几分钟前"要跟着走，额度没变也得一分钟重画一次
            self.expanded_pid,
            tuple((pid, self._state_sig(st), forecasts.get(pid), notices.get(pid)) for pid, _p, st in items),
        )
        if sig == self._sig:
            return
        self._sig = sig
        focused, by_key = next(((r.pid, r.property("keyFocus")) for r in self.rows() if r.hasFocus()), ("", False))
        clear_layout(self.list_lay)
        if not items:
            box = self._empty_box()
            self.list_lay.addWidget(box)
            box.show()
        for pid, p, st in items:
            act = self._action_for(pid, p, st) if not (st.get("windows") or []) else None
            row = _QuotaRow(pid, st, pid == self.expanded_pid, self.toggle, forecast=forecasts.get(pid) or "",
                            action=act, links=self._links_for(pid, p, st), notice=notices.get(pid) or "")
            self.list_lay.addWidget(row)
            row.show()              # 还没显示的控件不算进排版高度，窗口会算矮
            if pid == focused:
                row.setFocus(Qt.TabFocusReason if by_key else Qt.MouseFocusReason)
        self.layout_changed.emit()

    def rows(self):
        out = [self.list_lay.itemAt(i).widget() for i in range(self.list_lay.count())]
        return [w for w in out if isinstance(w, _QuotaRow)]

    def _empty_box(self):
        box = QWidget()
        bl = QVBoxLayout(box)
        bl.setContentsMargins(10, 10, 10, 10)
        bl.addWidget(make_label("还没有要显示的 AI 平台", "h"))
        bl.addWidget(make_label("在设置里打开平台，或添加密钥。", "sub", wrap=True))
        if self._on_manage:
            btn = QPushButton("管理平台")
            btn.setObjectName("primary")
            btn.setCursor(Qt.PointingHandCursor)
            btn.clicked.connect(lambda _=False: self._on_manage())
            bl.addWidget(btn, 0, Qt.AlignLeft)
        return box


class _NoWheelFilter(QObject):
    """屏蔽滚动设置页内下拉框/滑块的鼠标滚轮误触，让滚轮直接滚动页面。"""

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Wheel:
            event.ignore()
            return True
        return super().eventFilter(obj, event)


class DraggableOrderList(QListWidget):
    """支持直接上下拖拽重排 + 勾选显隐的平台排序列表。"""
    order_changed = Signal(list)
    visibility_toggled = Signal(str, bool)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("orderList")
        self.setDragEnabled(True)
        self.setAcceptDrops(True)
        self.setDropIndicatorShown(True)
        self.setDragDropMode(QAbstractItemView.InternalMove)
        self.setDefaultDropAction(Qt.MoveAction)
        self.setSelectionMode(QAbstractItemView.SingleSelection)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setSpacing(2)
        self.setIconSize(QSize(16, 16))
        self.setCursor(Qt.OpenHandCursor)
        self._populating = False
        self.itemChanged.connect(self._on_item_changed)

    def populate(self, items):
        """items: [(pid, label, icon_or_none, visible), ...]"""
        self._populating = True
        try:
            self.clear()
            for pid, label, icon, vis in items:
                it = QListWidgetItem(label)
                it.setData(Qt.UserRole, pid)
                # 故意不加 ItemIsDropEnabled，防止拖拽时把某一项嵌套进另一项
                it.setFlags(
                    Qt.ItemIsEnabled
                    | Qt.ItemIsSelectable
                    | Qt.ItemIsDragEnabled
                    | Qt.ItemIsUserCheckable
                )
                it.setCheckState(Qt.Checked if vis else Qt.Unchecked)
                if icon is not None and not icon.isNull():
                    it.setIcon(icon)
                it.setToolTip("按住上下拖动调整顺序，点击左侧勾选框控制显示/隐藏")
                self.addItem(it)
            self.sync_height()
        finally:
            self._populating = False

    def current_order(self):
        return [
            str(self.item(i).data(Qt.UserRole) or "")
            for i in range(self.count())
            if self.item(i) is not None and self.item(i).data(Qt.UserRole)
        ]

    def sync_height(self):
        n = self.count()
        if n <= 0:
            self.setFixedHeight(0)
            return
        row_h = max(34, self.sizeHintForRow(0) + self.spacing() * 2 + 2)
        self.setFixedHeight(n * row_h + 6)

    def _on_item_changed(self, item):
        if self._populating or item is None:
            return
        pid = str(item.data(Qt.UserRole) or "")
        if pid:
            self.visibility_toggled.emit(pid, item.checkState() == Qt.Checked)

    def dropEvent(self, event):
        super().dropEvent(event)
        order = self.current_order()
        if order:
            self.order_changed.emit(order)


class _SectionStack(QWidget):
    """一次只显示一个分区，高度也只跟它走。

    QStackedWidget 遇到会换行的文字时按最高的那个分区算高度，短的分区下面会空出一大段。
    """

    def __init__(self):
        super().__init__()
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self._pages = []
        self._lay = QVBoxLayout(self)
        self._lay.setContentsMargins(0, 0, 0, 0)
        self._lay.setSpacing(0)

    def addWidget(self, page):
        page.setVisible(False)
        self._lay.addWidget(page)
        self._pages.append(page)
        return len(self._pages) - 1

    def setCurrentIndex(self, index):
        for i, page in enumerate(self._pages):  # 先藏后显，中间不会两个分区叠着算高度
            if i != index:
                page.setVisible(False)
        self._pages[index].setVisible(True)


class SettingsPage(QWidget):
    """分组清晰的统一设置工作区：支持小卡片（顶部胶囊导航）与大窗口（左侧固定栏导航）无缝切换。"""

    SECTIONS = (
        ("home",     "⚙ 常用设置", "⚙ 常用"),
        ("look",     "🎨 外观与皮肤", "🎨 外观"),
        ("wellness", "🌿 日常与健康", "🌿 日常"),
        ("pet",      "🐾 行为与动作", "🐾 行为"),
        ("strip",    "📊 顶部余额栏", "📊 顶栏"),
        ("ai",       "🤖 AI 与审批",  "🤖 AI"),
        ("health",   "🩺 连接健康",   "🩺 连接"),
        ("alerts",   "🔔 提醒与热键", "🔔 提醒"),
        ("system",   "💾 备份与更新", "💾 系统"),
        ("news",     "✨ 新功能",     "✨ 新功能"),
    )

    # 小窗里一次只看一组：从「更多」点进来，组内的分区用胶囊切换
    GROUPS = (("look", "pet"), ("strip", "ai", "health"), ("wellness",), ("alerts", "system", "news"))
    AI_SECTIONS = ("strip", "ai", "health")

    _PREVIEW_STATES = (
        ("idle", "待机"),
        ("thinking", "思考"),
        ("working", "干活"),
        ("waiting", "等确认"),
        ("done", "完成"),
        ("failed", "报错"),
        ("sleeping", "打盹"),
    )

    section_changed = Signal(str)

    def __init__(self, pet, on_toggle_mode=None, on_open_providers=None, on_open_page=None):
        super().__init__()
        self.pet = pet
        self._on_toggle_mode = on_toggle_mode
        self._on_open_page = on_open_page
        self._on_open_providers = on_open_providers
        self.setAcceptDrops(True)
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Expanding)
        self._strip_order_sig = None
        self._slot_sig = None
        self._claude_connected = False
        self._wide = False
        self._current_section = "home"
        self._setting_targets = {}
        self._flash_timer = None
        self._flash_widget = None
        self._flash_prev_ss = ""

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(8)

        # ---- 窄屏顶部分区胶囊栏 ----
        self.pill_wrap = QWidget()
        self.pill_wrap.setAutoFillBackground(False)
        pill_grid = QGridLayout(self.pill_wrap)
        pill_grid.setContentsMargins(0, 0, 0, 0)
        pill_grid.setHorizontalSpacing(4)
        pill_grid.setVerticalSpacing(4)
        self._pill_btns = {}
        for idx, (key, full_label, short_label) in enumerate(self.SECTIONS):
            pb = QPushButton(short_label)
            pb.setObjectName("navPill")
            pb.setCheckable(True)
            pb.setToolTip(full_label)
            pb.setCursor(Qt.PointingHandCursor)
            pb.clicked.connect(lambda _=False, k=key: self.select_section(k))
            self._pill_btns[key] = pb
            pill_grid.addWidget(pb, 0 if key == "home" else (idx - 1) // 4, 0 if key == "home" else (idx - 1) % 4)
        root.addWidget(self.pill_wrap)

        # ---- 主体行：宽屏左侧固定导航 + 右侧独立滚动内容区 ----
        body_row = QHBoxLayout()
        body_row.setContentsMargins(0, 0, 0, 0)
        body_row.setSpacing(10)

        self.nav_side = QFrame()
        self.nav_side.setObjectName("navSide")
        self.nav_side.setFixedWidth(164)
        side_lay = QVBoxLayout(self.nav_side)
        side_lay.setContentsMargins(8, 10, 8, 10)
        side_lay.setSpacing(4)
        side_lay.addWidget(make_label("设置分类", "tiny"))
        self._side_btns = {}
        for key, full_label, _short in self.SECTIONS:
            sb = QPushButton(full_label)
            sb.setObjectName("navBtn")
            sb.setCheckable(True)
            sb.setCursor(Qt.PointingHandCursor)
            sb.clicked.connect(lambda _=False, k=key: self.select_section(k))
            self._side_btns[key] = sb
            side_lay.addWidget(sb)
        side_lay.addStretch(1)
        self.side_mode_btn = self._btn("切回小窗", lambda: self._set_panel_mode("compact"))
        side_lay.addWidget(self.side_mode_btn)
        self.nav_side.hide()
        body_row.addWidget(self.nav_side)

        self.content_scroll = _FitScrollArea()
        self.content_scroll.setWidgetResizable(True)
        self.content_scroll.setFrameShape(QFrame.NoFrame)
        self.content_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.content_scroll.viewport().setAutoFillBackground(False)
        self.content_scroll.viewport().setStyleSheet("QWidget#qt_scrollarea_viewport { background: transparent; }")

        holder = QWidget()
        holder.setObjectName("holder")
        holder.setAutoFillBackground(False)
        holder.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        hl = QVBoxLayout(holder)
        hl.setContentsMargins(0, 0, 4, 0)
        hl.setSpacing(0)

        self.section_stack = _SectionStack()
        hl.addWidget(self.section_stack)
        self.content_scroll.setWidget(holder)
        holder.setAutoFillBackground(False)
        body_row.addWidget(self.content_scroll, 1)
        root.addLayout(body_row, 1)

        self._section_index = {}
        self._build_home_section()
        self._build_look_section()
        self._build_wellness_section()
        self._build_pet_section()
        self._build_strip_section()
        self._build_ai_section()
        self._build_health_section()
        self._build_alerts_section()
        self._build_system_section()
        self._build_news_section()
        self._register_setting_targets()
        self._no_wheel = _NoWheelFilter(self)
        for cls in (QComboBox, QSlider, QAbstractSpinBox):
            for ctrl in self.findChildren(cls):
                ctrl.setFocusPolicy(Qt.StrongFocus)
                ctrl.installEventFilter(self._no_wheel)
        self.select_section("home")

    def _add_section_page(self, key):
        page = QWidget()
        page.setAutoFillBackground(False)
        page.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)
        idx = self.section_stack.addWidget(page)
        self._section_index[key] = idx
        return lay

    def _choice_btn(self, label, fn):
        b = QPushButton(label)
        b.setObjectName("choicePill")
        b.setCheckable(True)
        b.setCursor(Qt.PointingHandCursor)
        b.clicked.connect(lambda _=False: fn())
        return b

    # ---- 首页：一页放下常用的，其余收进「更多」 ----
    def _build_home_section(self):
        lay = self._add_section_page("home")
        lay.setSpacing(12)

        def group(title):
            box = QVBoxLayout()
            box.setSpacing(8)
            box.addWidget(make_label(title, "h"))
            lay.addLayout(box)
            return box

        def choices(parent, label, items):
            row = QHBoxLayout()
            row.setSpacing(6)
            row.addWidget(make_label(label, "sub"))
            row.addStretch(1)
            btns = {}
            for key, text, slot in items:
                btns[key] = self._choice_btn(text, slot)
                row.addWidget(btns[key])
            parent.addLayout(row)
            return btns

        show = group("显示")
        self.home_show_wrap = QWidget()
        self.home_show_wrap.setAutoFillBackground(False)
        show_lay = QVBoxLayout(self.home_show_wrap)
        show_lay.setContentsMargins(0, 0, 0, 0)
        self.home_show_btns = choices(show_lay, "在桌面上放", [
            (k, text, lambda k=k: self._call("set_desktop_show", k))
            for k, text in (("strip", "顶部条"), ("pet", "桌宠"), ("both", "都要"))])
        show.addWidget(self.home_show_wrap)
        self.home_theme_btns = choices(show, "主题", [
            ("auto", "跟随系统", lambda: self._call("set_theme_auto", True)),
            ("light", "浅色", lambda: self._set_light_dark(False)),
            ("dark", "深色", lambda: self._set_light_dark(True))])

        self.home_ai_title = group("AI 平台")
        self.home_provider_lay = QVBoxLayout()
        self.home_provider_lay.setSpacing(8)
        self.home_ai_title.addLayout(self.home_provider_lay)
        self._home_provider_sig = None

        alerts = group("提醒")
        self.chk_home_quota = self._toggle_chk("额度快用完时提醒我", "quota_alerts_on", "quota_alerts")
        self.chk_home_pace = self._toggle_chk("额度用得比时间快时提醒我", "pace_alerts_on", "pace_alerts")
        self.chk_home_pace.setToolTip("比如 5 小时过了 40%，已经用了 70%。同一个窗口只提醒一次")
        self.chk_home_task = self._toggle_chk("任务做完或等我确认时提醒我", "task_alerts_on", "task_alerts")
        alerts.addWidget(self.chk_home_quota)
        alerts.addWidget(self.chk_home_pace)
        alerts.addWidget(self.chk_home_task)

        more = group("更多")
        more.setSpacing(2)
        self.home_more_btns = {}
        for key, text, slot in (
            ("look", "桌宠与皮肤", lambda: self.select_section("look")),
            ("strip", "顶部条、密钥与连接", lambda: self.select_section("strip")),
            ("wellness", "喝水、久坐与专注", lambda: self._open_page("wellness")),
            ("dashboard", "统计、同步与电脑状态", lambda: self._open_page("dashboard")),
            ("alerts", "快捷键、备份与更新", lambda: self.select_section("alerts")),
        ):
            b = QPushButton(text)
            b.setObjectName("linkRow")
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda _=False, fn=slot: fn())
            bl = QHBoxLayout(b)
            bl.setContentsMargins(2, 0, 4, 0)
            bl.addStretch(1)
            arrow = make_label("›", "sub")
            arrow.setAttribute(Qt.WA_TransparentForMouseEvents, True)
            bl.addWidget(arrow)
            self.home_more_btns[key] = b
            more.addWidget(b)
        lay.addStretch(1)

    def set_home_badge(self, on):
        """有新版本或没看过的新功能时，「更多」里对应那一行带个点。"""
        self._set_text(self.home_more_btns["alerts"], "快捷键、备份与更新" + (" •" if on else ""))

    def _set_light_dark(self, dark):
        """浅色 / 深色；用着玻璃主题的留在玻璃里换深浅。"""
        glass = is_glass_theme(get_theme())
        self._set_theme(("glass_dark" if dark else "glass_light") if glass else ("dark" if dark else "light"))

    def _open_page(self, key):
        if callable(self._on_open_page):
            self._on_open_page(key)

    def _toggle_home_provider(self, pid, on):
        strip = getattr(self.pet, "strip", None)
        if strip is not None:
            strip._toggle_provider(pid, on)
        self._last_refresh_snap = None
        self.refresh()

    def _refresh_home(self):
        pet = self.pet
        ai_on = bool(getattr(pet, "ai_mode_on", True))
        strip = getattr(pet, "strip", None)
        self.home_show_wrap.setVisible(ai_on and strip is not None)
        where = pet.desktop_show() if callable(getattr(pet, "desktop_show", None)) else ""
        for key, btn in self.home_show_btns.items():
            self._set_checked(btn, key == where)
        auto, dark = bool(getattr(pet, "theme_auto", False)), is_dark_theme(get_theme())
        self._set_checked(self.home_theme_btns["auto"], auto)
        self._set_checked(self.home_theme_btns["light"], not auto and not dark)
        self._set_checked(self.home_theme_btns["dark"], not auto and dark)
        low_fn = getattr(pet, "alert_low_pct", None)
        low = float(low_fn("claude")) if callable(low_fn) else 20.0
        self._set_text(self.chk_home_quota, f"额度低于 {low:.0f}% 时提醒我" if low > 0 else "额度快用完时提醒我")
        self.chk_home_quota.setVisible(ai_on)
        self.chk_home_pace.setVisible(ai_on)
        self._sync_chk(self.chk_home_pace, getattr(pet, "pace_alerts_on", True))
        self.chk_home_task.setVisible(ai_on)
        self._sync_chk(self.chk_home_quota, getattr(pet, "quota_alerts_on", True))
        self._sync_chk(self.chk_home_task, getattr(pet, "task_alerts_on", True))
        self.home_more_btns["strip"].setVisible(ai_on)
        self._set_text(self.home_more_btns["dashboard"], "统计、同步与电脑状态" if ai_on else "电脑状态")

        items = strip.ordered_active_providers() if (ai_on and hasattr(strip, "ordered_active_providers")) else []
        sig = (ai_on, dark, tuple((pid, p.name, bool(vis)) for pid, p, vis in items))
        if sig == self._home_provider_sig:
            return
        self._home_provider_sig = sig
        clear_layout(self.home_provider_lay)
        if not ai_on:
            self.home_provider_lay.addWidget(make_label("现在是纯桌宠模式，不查 AI 额度。", "sub", wrap=True))
            self.home_provider_lay.addWidget(self._btn("打开 AI 额度", lambda: self._call("set_ai_mode", True)),
                                             0, Qt.AlignLeft)
            return
        from . import brand_icons
        for pid, p, vis in items:
            name = _clean_name(p.name)
            c = QCheckBox(name)
            c.setIcon(brand_icons.brand_qicon(getattr(p, "kind", "") or pid, 16, name=name, dark=dark))
            c.setChecked(bool(vis))
            c.toggled.connect(lambda on, i=pid: self._toggle_home_provider(i, bool(on)))
            self.home_provider_lay.addWidget(c)
        link = QPushButton("添加平台或密钥 ›")
        link.setObjectName("linkBtn")
        link.setCursor(Qt.PointingHandCursor)
        link.clicked.connect(lambda _=False: self._open_providers_page())
        self.home_provider_lay.addWidget(link, 0, Qt.AlignLeft)

    # ---- 分区 1：外观与皮肤 ----
    def _build_look_section(self):
        lay = self._add_section_page("look")

        theme_box, tb = make_box()
        tb.addWidget(make_label("主题与玻璃风格", "h"))
        tg = QGridLayout()
        tg.setContentsMargins(0, 2, 0, 2)
        tg.setHorizontalSpacing(6)
        tg.setVerticalSpacing(6)

        self.theme_light = self._choice_btn("☀ 浅粉", lambda: self._set_theme("light"))
        self.theme_dark = self._choice_btn("☾ 暗夜粉", lambda: self._set_theme("dark"))
        self.theme_glass_dark = self._choice_btn("◈ 玻璃深", lambda: self._set_theme("glass_dark"))
        self.theme_glass_light = self._choice_btn("◇ 玻璃浅", lambda: self._set_theme("glass_light"))
        self.theme_glass_dark.setToolTip("Apple iOS / macOS 磨砂液态玻璃（深色半透明）")
        self.theme_glass_light.setToolTip("Apple iOS / macOS 磨砂液态玻璃（浅色半透明）")
        tg.addWidget(self.theme_light, 0, 0)
        tg.addWidget(self.theme_dark, 0, 1)
        tg.addWidget(self.theme_glass_dark, 1, 0)
        tg.addWidget(self.theme_glass_light, 1, 1)
        tb.addLayout(tg)

        # 名字和按钮一行、色块另起一行：挤在一行里，小窗拉到最窄时文字会被裁
        accent_head = QHBoxLayout()
        accent_head.setContentsMargins(0, 4, 0, 0)
        accent_head.addWidget(make_label("主题配色", "sub"), 1)
        accent_row = QHBoxLayout()
        accent_row.setContentsMargins(0, 0, 0, 2)
        accent_row.setSpacing(6)
        self._accent_swatch_btns = {}
        for hex_col, cname in ACCENT_PRESETS:
            sw = QPushButton("")
            sw.setFixedSize(22, 22)
            sw.setCursor(Qt.PointingHandCursor)
            sw.setToolTip(f"{cname}（{hex_col}）" + (" · 默认" if hex_col == ACCENT_DEFAULT else ""))
            sw.clicked.connect(lambda _=False, c=hex_col: self._set_accent_color(c))
            self._accent_swatch_btns[hex_col] = sw
            accent_row.addWidget(sw)
        accent_row.addStretch(1)
        self.accent_custom_btn = self._btn("🎨 自定义", self._pick_custom_accent)
        self.accent_custom_btn.setToolTip("打开取色器，自由选择任意主题强调色")
        accent_head.addWidget(self.accent_custom_btn)
        tb.addLayout(accent_head)
        tb.addLayout(accent_row)

        self.glass_opacity_wrap = QWidget()
        self.glass_opacity_wrap.setAutoFillBackground(False)
        go_row = QHBoxLayout(self.glass_opacity_wrap)
        go_row.setContentsMargins(0, 2, 0, 2)
        go_row.setSpacing(8)
        go_row.addWidget(make_label("玻璃不透明度", "sub"))
        self.glass_opacity_slider = QSlider(Qt.Horizontal)
        self.glass_opacity_slider.setRange(GLASS_OPACITY_MIN, GLASS_OPACITY_MAX)
        self.glass_opacity_slider.setSingleStep(1)
        self.glass_opacity_slider.setPageStep(5)
        self.glass_opacity_slider.setValue(get_glass_opacity())
        self.glass_opacity_slider.setCursor(Qt.PointingHandCursor)
        self.glass_opacity_slider.setToolTip("调节「玻璃深 / 玻璃浅」下所有浮窗的磨砂不透明度（5%~95%，越小越清透，建议 15%~45%）")
        self.glass_opacity_slider.valueChanged.connect(self._on_glass_opacity)
        go_row.addWidget(self.glass_opacity_slider, 1)
        self.glass_opacity_lab = make_label(f"{get_glass_opacity()}%", "tiny")
        self.glass_opacity_lab.setMinimumWidth(40)
        self.glass_opacity_lab.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        go_row.addWidget(self.glass_opacity_lab)
        tb.addWidget(self.glass_opacity_wrap)

        row_mode = QHBoxLayout()
        row_mode.setSpacing(6)
        row_mode.addWidget(make_label("窗口", "sub"))
        self.mode_compact_btn = self._choice_btn("小卡片", lambda: self._set_panel_mode("compact"))
        self.mode_wide_btn = self._choice_btn("大窗口", lambda: self._set_panel_mode("wide"))
        row_mode.addWidget(self.mode_compact_btn)
        row_mode.addWidget(self.mode_wide_btn)
        row_mode.addStretch(1)
        row_mode.addWidget(make_label("缩放", "sub"))
        self.scale_cb = QComboBox()
        self.scale_cb.setMinimumWidth(0)
        for s in (0.35, 0.5, 0.7, 0.9, 1.15):
            self.scale_cb.addItem(f"{int(s * 100)}%", s)
        self.scale_cb.currentIndexChanged.connect(self._on_scale)
        row_mode.addWidget(self.scale_cb)
        tb.addLayout(row_mode)

        self.chk_sharp = self._chk("像素锐利缩放（像素画更清晰）", lambda on: self._call("set_pixel_sharp", on))
        self.chk_sharp.setToolTip("邻近插值缩放，像素画不发糊")
        tb.addWidget(self.chk_sharp)
        lay.addWidget(theme_box)

        skin_box, sb = make_box()
        sb.addWidget(make_label("角色皮肤与动作素材", "h"))
        self.skin_cards_grid = QGridLayout()
        self.skin_cards_grid.setContentsMargins(0, 2, 0, 4)
        self.skin_cards_grid.setHorizontalSpacing(6)
        self.skin_cards_grid.setVerticalSpacing(6)
        self._skin_cards_sig = None
        self._skin_card_btns = {}
        sb.addLayout(self.skin_cards_grid)
        skin_row = QHBoxLayout()
        skin_row.setSpacing(6)
        self.skin_preview = QLabel()
        self.skin_preview.setFixedSize(44, 44)
        self.skin_preview.setAlignment(Qt.AlignCenter)
        self.skin_preview.setToolTip("当前选中角色的实时缩略图预览")
        skin_row.addWidget(self.skin_preview)
        skin_row.addWidget(make_label("皮肤", "sub"))
        self.skin_cb = QComboBox()
        self.skin_cb.setMinimumWidth(0)
        self.skin_cb.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        self.skin_cb.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.skin_cb.currentIndexChanged.connect(self._on_skin)
        skin_row.addWidget(self.skin_cb, 1)
        self.rename_skin_btn = self._btn("改名", lambda: self._call("rename_current_skin", self.skin_cb.currentData()))
        self.rename_skin_btn.setToolTip("重命名当前皮肤（内置皮肤将另存为自定义皮肤）")
        skin_row.addWidget(self.rename_skin_btn)
        self.del_skin_btn = self._btn("删除", lambda: self._call("delete_skin", self.skin_cb.currentData()))
        self.del_skin_btn.setToolTip("删除当前自定义皮肤")
        skin_row.addWidget(self.del_skin_btn)
        sb.addLayout(skin_row)

        sb.addWidget(make_label("点下方动作图直接替换，或将精灵表 / GIF / 皮肤文件夹拖入窗口", "tiny", wrap=True))
        from .animator import SKIN_SLOTS
        self.skin_slot_btns = {}
        slot_grid = QGridLayout()
        slot_grid.setContentsMargins(0, 2, 0, 2)
        slot_grid.setHorizontalSpacing(6)
        slot_grid.setVerticalSpacing(6)
        for idx, (fname, label, tip) in enumerate(SKIN_SLOTS):
            btn = QToolButton()
            btn.setObjectName("slotBtn")
            btn.setToolButtonStyle(Qt.ToolButtonTextUnderIcon)
            btn.setIconSize(QSize(40, 40))
            btn.setText(label)
            btn.setToolTip(f"{label}：{tip}\n点击直接选择图片替换")
            btn.setCursor(Qt.PointingHandCursor)
            btn.setMinimumWidth(0)
            btn.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
            btn.setMinimumHeight(72)
            btn.clicked.connect(lambda _=False, f=fname, lb=label: self._call("replace_skin_slot_interactive", f, lb))
            self.skin_slot_btns[fname] = btn
            slot_grid.addWidget(btn, idx // 3, idx % 3)
        sb.addLayout(slot_grid)

        art_grid = QGridLayout()
        art_grid.setContentsMargins(0, 2, 0, 0)
        art_grid.setHorizontalSpacing(6)
        art_grid.setVerticalSpacing(6)
        reload_btn = self._btn("↻ 重新加载", lambda: self._call("reload_assets"))
        reload_btn.setToolTip("重新加载素材")
        for idx, b in enumerate((
            self._btn("📦 导出皮肤包", lambda: self._call("export_skin_package_interactive", self.skin_cb.currentData())),
            self._btn("📥 导入皮肤包", lambda: self._call("import_skin_package_interactive")),
            self._btn("✨ 切精灵表", lambda: self._call("import_sprite_sheet")),
            self._btn("📁 导入文件夹", lambda: self._call("import_skin_folder")),
            self._btn("📂 素材目录", lambda: self._call("open_assets_dir")),
            reload_btn,
        )):
            art_grid.addWidget(b, idx // 2, idx % 2)
        sb.addLayout(art_grid)
        lay.addWidget(skin_box)
        lay.addStretch(1)

    # ---- 分区 1.5：日常与健康陪伴（含纯桌宠模式总开关） ----
    def _build_wellness_section(self):
        lay = self._add_section_page("wellness")

        # 1. 使用模式切换（AI 额度 + 桌宠 vs 纯桌宠模式）
        mode_box, mb = make_box()
        mb.addWidget(make_label("🐾 使用模式（随时可切换，不丢配置）", "h"))
        mb.addWidget(make_label("不写代码或不想开 AI 额度监控时，切到「纯桌宠模式」自动停用全部 AI 轮询与顶栏，界面更轻更安静。", "tiny", wrap=True))
        mrow = QHBoxLayout()
        mrow.setSpacing(6)
        self.ai_mode_full_btn = self._choice_btn("🤖 AI 额度 + 桌宠", lambda: self._call("set_ai_mode", True))
        self.ai_mode_pure_btn = self._choice_btn("🐾 纯桌宠陪伴模式", lambda: self._call("set_ai_mode", False))
        mrow.addWidget(self.ai_mode_full_btn, 1)
        mrow.addWidget(self.ai_mode_pure_btn, 1)
        mb.addLayout(mrow)
        lay.addWidget(mode_box)

        def _spin(lo, hi, val, suffix, key):
            sp = QSpinBox()
            sp.setRange(lo, hi)
            sp.setValue(val)
            sp.setSuffix(suffix)
            sp.valueChanged.connect(lambda v, k=key: self._call("update_wellness_pref", **{k: int(v)}))
            return sp

        # 2. 久坐提醒 & 站立倒计时
        sit_box, sb = make_box()
        sb.addWidget(make_label("🧍 久坐提醒与站立倒计时", "h"))
        self.chk_w_sit = self._chk("开启久坐提醒", lambda on: self._call("update_wellness_pref", sit_enabled=on))
        sb.addWidget(self.chk_w_sit)
        s_row = QHBoxLayout()
        s_row.setSpacing(6)
        s_row.addWidget(make_label("连续坐满", "sub"))
        self.spin_sit_interval = _spin(10, 180, 50, " 分钟", "sit_interval_min")
        s_row.addWidget(self.spin_sit_interval)
        s_row.addWidget(make_label("目标站立", "sub"))
        self.spin_stand_target = _spin(1, 30, 5, " 分钟", "stand_target_min")
        s_row.addWidget(self.spin_stand_target)
        s_row.addStretch(1)
        sb.addLayout(s_row)
        lay.addWidget(sit_box)

        # 3. 喝水提醒与每日目标
        wat_box, wb = make_box()
        wb.addWidget(make_label("💧 喝水提醒与打卡目标", "h"))
        self.chk_w_water = self._chk("开启喝水提醒", lambda on: self._call("update_wellness_pref", water_enabled=on))
        wb.addWidget(self.chk_w_water)
        w_row1 = QHBoxLayout()
        w_row1.setSpacing(6)
        w_row1.addWidget(make_label("提醒间隔", "sub"))
        self.spin_water_interval = _spin(10, 240, 60, " 分钟", "water_interval_min")
        w_row1.addWidget(self.spin_water_interval)
        w_row1.addWidget(make_label("每日目标", "sub"))
        self.spin_water_goal = _spin(1, 20, 8, " 杯", "water_goal_cups")
        w_row1.addWidget(self.spin_water_goal)
        w_row1.addStretch(1)
        wb.addLayout(w_row1)
        w_row2 = QHBoxLayout()
        w_row2.setSpacing(6)
        w_row2.addWidget(make_label("每杯容量", "sub"))
        self.spin_water_ml = _spin(50, 1000, 250, " ml", "water_cup_ml")
        self.spin_water_ml.setSingleStep(50)
        w_row2.addWidget(self.spin_water_ml)
        w_row2.addStretch(1)
        wb.addLayout(w_row2)
        lay.addWidget(wat_box)

        # 4. 20-20-20 护眼 & 下班倒计时
        eye_box, eb = make_box()
        eb.addWidget(make_label("👀 护眼提醒 & 🌇 下班倒计时", "h"))
        self.chk_w_eye = self._chk("开启 20-20-20 护眼提醒", lambda on: self._call("update_wellness_pref", eye_enabled=on))
        eb.addWidget(self.chk_w_eye)
        e_row = QHBoxLayout()
        e_row.setSpacing(6)
        e_row.addWidget(make_label("每隔", "sub"))
        self.spin_eye_interval = _spin(10, 120, 20, " 分钟", "eye_interval_min")
        e_row.addWidget(self.spin_eye_interval)
        e_row.addWidget(make_label("远眺", "sub"))
        self.spin_eye_rest = _spin(10, 120, 20, " 秒", "eye_rest_sec")
        e_row.addWidget(self.spin_eye_rest)
        e_row.addStretch(1)
        eb.addLayout(e_row)

        ow_row = QHBoxLayout()
        ow_row.setSpacing(6)
        self.chk_w_offwork = self._chk("下班倒计时", lambda on: self._call("update_wellness_pref", offwork_enabled=on))
        ow_row.addWidget(self.chk_w_offwork)
        self.offwork_time_edit = QLineEdit("18:00")
        self.offwork_time_edit.setFixedWidth(72)
        self.offwork_time_edit.setPlaceholderText("18:00")
        self.offwork_time_edit.editingFinished.connect(
            lambda: self._call("update_wellness_pref", offwork_time=self.offwork_time_edit.text())
        )
        ow_row.addWidget(self.offwork_time_edit)
        ow_row.addWidget(self._btn("保存", lambda: self._call("update_wellness_pref", offwork_time=self.offwork_time_edit.text())))
        ow_row.addStretch(1)
        eb.addLayout(ow_row)
        lay.addWidget(eye_box)

        # 5. 互动与悬浮展示开关
        int_box, ib = make_box()
        ib.addWidget(make_label("💖 陪伴互动与桌面提示", "h"))
        self.chk_w_bond = self._chk("开启亲密度等级、投喂小点心与头顶飘心特效", lambda on: self._call("update_wellness_pref", bond_enabled=on))
        self.chk_w_card = self._chk("提醒到点时在桌宠旁弹出轻量操作卡片（一键站立 / 喝水）", lambda on: self._call("update_wellness_pref", reminder_card_enabled=on))
        self.chk_w_pill = self._chk("站立 / 护眼 / 专注进行时在桌宠头顶显示极简倒计时胶囊", lambda on: self._call("update_wellness_pref", mini_pill_enabled=on))
        for c in (self.chk_w_bond, self.chk_w_card, self.chk_w_pill):
            ib.addWidget(c)
        lay.addWidget(int_box)
        lay.addStretch(1)

    # ---- 分区 2：行为与动作 ----
    def _build_pet_section(self):
        lay = self._add_section_page("pet")

        act_box, ab = make_box()
        ah = QHBoxLayout()
        ah.setSpacing(6)
        ah.addWidget(make_label("🎬 实时动作状态与试看", "h"))
        ah.addStretch(1)
        self.live_state_chip = make_label("待机", "chip")
        ah.addWidget(self.live_state_chip)
        ab.addLayout(ah)
        ab.addWidget(make_label("有 Claude Code / Codex 会话运行时自动切到对应动作；点下面按钮可随时试看每个表情", "tiny", wrap=True))
        pg = QGridLayout()
        pg.setContentsMargins(0, 2, 0, 0)
        pg.setHorizontalSpacing(5)
        pg.setVerticalSpacing(5)
        for idx, (st_key, st_label) in enumerate(self._PREVIEW_STATES):
            b = self._btn(st_label, lambda k=st_key: self._call("preview_state", k))
            b.setToolTip(f"立即试看「{st_label}」动作（3 秒后自动恢复）")
            pg.addWidget(b, idx // 4, idx % 4)
        ab.addLayout(pg)
        lay.addWidget(act_box)

        beh_box, bb = make_box()
        bb.addWidget(make_label("🐾 桌面显示与移动", "h"))
        bg = QGridLayout()
        bg.setContentsMargins(0, 2, 0, 2)
        bg.setHorizontalSpacing(10)
        bg.setVerticalSpacing(6)
        self.chk_on_top = self._toggle_chk("总在最前", "on_top", "on_top")
        self.chk_bubble = self._toggle_chk("显示气泡", "bubble_on", "bubble")
        self.chk_hud = self._toggle_chk("悬停血条", "hud_on", "hud")
        self.chk_walk_art = self._toggle_chk("跑步动画", "use_walk_art", "walk_art")
        self.chk_wander = self._toggle_chk("自己溜达", "wander_on", "wander")
        self.chk_follow = self._toggle_chk("跟随鼠标", "follow_on", "follow")
        self.chk_physics = self._toggle_chk("可抛掷", "physics_on", "physics")
        self.chk_click_through = self._chk("鼠标穿透（不拦点击）", lambda on: self._call("set_click_through", on))
        self.chk_click_through.setToolTip("开启后桌宠可见但鼠标点击直接穿透到底层代码/游戏（托盘或快捷键可关闭）")
        yield_key = "⌥" if sys.platform == "darwin" else "Ctrl"
        self.chk_yield_ctrl = self._chk(f"悬停按 {yield_key} 临时让开", lambda on: self._call("set_yield_ctrl", on))
        self.chk_yield_ctrl.setToolTip(
            f"鼠标停在桌宠身上时轻按一下 {yield_key}，桌宠变半透明并穿透鼠标；"
            f"松开 {yield_key} 也能正常点背后按钮，鼠标移开桌宠自动恢复"
        )
        for idx, cb in enumerate((
            self.chk_on_top, self.chk_bubble,
            self.chk_hud, self.chk_walk_art,
            self.chk_wander, self.chk_follow,
            self.chk_physics, self.chk_click_through,
            self.chk_yield_ctrl,
        )):
            bg.addWidget(cb, idx // 2, idx % 2)
        bb.addLayout(bg)
        pos_row = QHBoxLayout()
        pos_row.setSpacing(6)
        pos_row.addWidget(self._btn("↘ 桌宠归位", lambda: self._call("reset_position")))
        reset_all_btn = self._btn("🧭 重置全部窗口位置", lambda: self._call("reset_all_positions"))
        reset_all_btn.setToolTip("外接副屏拔掉导致找不到桌宠/面板/顶部条时，一键全部拉回主屏")
        pos_row.addWidget(reset_all_btn)
        pos_row.addWidget(self._btn("今日摘要", lambda: self._call("show_stats")))
        pos_row.addStretch(1)
        bb.addLayout(pos_row)
        lay.addWidget(beh_box)

        foc_box, fb = make_box()
        fb.addWidget(make_label("⏱ 番茄专注计时", "h"))
        focus_row = QHBoxLayout()
        focus_row.setSpacing(6)
        focus_row.addWidget(make_label("专注时长", "sub"))
        self.focus_cb = QComboBox()
        self.focus_cb.setMinimumWidth(0)
        self.focus_cb.addItem("关闭", 0)
        for m in (15, 25, 45, 60):
            self.focus_cb.addItem(f"{m} 分钟", m)
        self.focus_cb.currentIndexChanged.connect(self._on_focus)
        focus_row.addWidget(self.focus_cb)
        self.focus_status = make_label("", "tiny")
        focus_row.addWidget(self.focus_status, 1)
        fb.addLayout(focus_row)
        lay.addWidget(foc_box)
        lay.addStretch(1)

    # ---- 分区 3：顶部余额栏 ----
    def _build_strip_section(self):
        lay = self._add_section_page("strip")

        sw_box, sb = make_box()
        sb.addWidget(make_label("📊 顶部 / 边缘额度栏", "h"))
        sg = QGridLayout()
        sg.setContentsMargins(0, 2, 0, 2)
        sg.setHorizontalSpacing(10)
        sg.setVerticalSpacing(6)
        self.chk_strip = self._chk("开启额度栏", lambda on: self._call("set_strip_on", on))
        self.chk_strip_hide = self._chk("贴边自动收起", self._on_strip_auto_hide)
        self.chk_strip_cd = self._chk("显示重置时间", self._on_strip_countdown)
        self.chk_strip_cd.setToolTip("在圆环旁与详情浮层中显示下次重置倒计时和具体时刻（如 ↻ 2:10 · 15:30）")
        self.chk_strip_names = self._chk("显示平台名", self._on_strip_names)
        self.chk_strip_names.setToolTip("在数字旁同时显示短平台名称（如 Claude 80%）")
        self.chk_strip_today = self._chk("今日用量", self._on_strip_today)
        self.chk_strip_sess = self._chk("活跃会话", self._on_strip_sessions)
        sg.addWidget(self.chk_strip, 0, 0)
        sg.addWidget(self.chk_strip_hide, 0, 1)
        sg.addWidget(self.chk_strip_cd, 1, 0)
        sg.addWidget(self.chk_strip_names, 1, 1)
        sg.addWidget(self.chk_strip_today, 2, 0)
        sg.addWidget(self.chk_strip_sess, 2, 1)
        sb.addLayout(sg)

        style_row = QHBoxLayout()
        style_row.setSpacing(6)
        style_row.addWidget(make_label("样式", "sub"))
        self.strip_simple_btn = self._choice_btn("简洁", lambda: self._on_strip_style("simple"))
        self.strip_simple_btn.setToolTip("每家只显示一个数字，快用完时变色并显示倒计时")
        style_row.addWidget(self.strip_simple_btn)
        self.strip_ring_btn = self._choice_btn("◎ 灵动圆环", lambda: self._on_strip_style("ring"))
        self.strip_classic_btn = self._choice_btn("▬ 经典细条", lambda: self._on_strip_style("classic"))
        style_row.addWidget(self.strip_ring_btn)
        style_row.addWidget(self.strip_classic_btn)
        style_row.addStretch(1)
        sb.addLayout(style_row)

        dock_row = QHBoxLayout()
        dock_row.setSpacing(6)
        dock_row.addWidget(make_label("停靠", "sub"))
        self.strip_dock_top = self._choice_btn("顶部", lambda: self._on_strip_dock("top"))
        self.strip_dock_right = self._choice_btn("右侧边缘", lambda: self._on_strip_dock("right"))
        self.strip_dock_left = self._choice_btn("左侧边缘", lambda: self._on_strip_dock("left"))
        dock_row.addWidget(self.strip_dock_top)
        dock_row.addWidget(self.strip_dock_right)
        dock_row.addWidget(self.strip_dock_left)
        dock_row.addStretch(1)
        sb.addLayout(dock_row)

        size_row = QHBoxLayout()
        size_row.setSpacing(6)
        size_row.addWidget(make_label("尺寸", "sub"))
        self.strip_size_sm = self._choice_btn("小 · 扁平", lambda: self._on_strip_size("sm"))
        self.strip_size_md = self._choice_btn("中 · 标准", lambda: self._on_strip_size("md"))
        self.strip_size_lg = self._choice_btn("大 · 醒目", lambda: self._on_strip_size("lg"))
        size_row.addWidget(self.strip_size_sm)
        size_row.addWidget(self.strip_size_md)
        size_row.addWidget(self.strip_size_lg)
        size_row.addStretch(1)
        sb.addLayout(size_row)
        lay.addWidget(sw_box)

        ord_box, ob = make_box()
        ob.addWidget(make_label("↕ 拖拽排序与显隐", "h"))
        self.strip_order_hint = make_label("按住 ⠿ 上下拖动调整顶部栏顺序，勾选控制显示 / 隐藏", "tiny", wrap=True)
        ob.addWidget(self.strip_order_hint)
        self.strip_order_wrap = QWidget()
        self.strip_order_wrap.setAutoFillBackground(False)
        so_lay = QVBoxLayout(self.strip_order_wrap)
        so_lay.setContentsMargins(0, 2, 0, 2)
        so_lay.setSpacing(4)
        self.strip_order_list = DraggableOrderList()
        self.strip_order_list.order_changed.connect(self._on_strip_order_dropped)
        self.strip_order_list.visibility_toggled.connect(self._on_strip_item_toggled)
        so_lay.addWidget(self.strip_order_list)
        self.strip_order_wrap.hide()
        ob.addWidget(self.strip_order_wrap)
        self.strip_off_note = make_label("请先开启上方的「开启额度栏」，即可在这里直接拖拽排序。", "sub", wrap=True)
        ob.addWidget(self.strip_off_note)
        lay.addWidget(ord_box)
        lay.addStretch(1)

    # ---- 分区 4：AI 与审批 ----
    def _build_ai_section(self):
        lay = self._add_section_page("ai")

        conn_box, cb = make_box()
        cb.addWidget(make_label("AI 助手连接与平台管理", "h"))
        conn_row = QHBoxLayout()
        conn_row.setSpacing(6)
        self.claude_conn_label = make_label("⚪ Claude Code 未连接", "sub")
        conn_row.addWidget(self.claude_conn_label, 1)
        self.claude_conn_btn = self._btn("⚡ 一键连接", self._on_claude_conn)
        conn_row.addWidget(self.claude_conn_btn)
        cb.addLayout(conn_row)

        ag = QGridLayout()
        ag.setContentsMargins(0, 4, 0, 0)
        ag.setHorizontalSpacing(10)
        ag.setVerticalSpacing(6)
        self.chk_codex = self._toggle_chk("跟随 Codex 会话", "codex_on", "codex")
        self.chk_autowake = self._chk("会话自动唤醒桌宠", lambda on: self._call("set_autowake", on))
        self.chk_peak_hours_bar = self._chk(
            "峰谷时段条（DeepSeek / GLM）",
            lambda on: self._call("set_peak_hours_bar_on", on),
        )
        self.chk_peak_hours_bar.setToolTip("在 DeepSeek 与智谱 GLM 卡片下方按北京时间展示 24h 红/绿峰谷时段与半价切换倒计时")
        ag.addWidget(self.chk_codex, 0, 0)
        ag.addWidget(self.chk_autowake, 0, 1)
        ag.addWidget(self.chk_peak_hours_bar, 1, 0, 1, 2)
        cb.addLayout(ag)

        self.open_providers_btn = self._btn("管理全部 AI 平台与 API 密钥（总开关）→", self._open_providers_page)
        cb.addWidget(self.open_providers_btn)
        lay.addWidget(conn_box)

        ap_box, ab = make_box()
        ab.addWidget(make_label("🛡 桌宠审批与会话管理", "h"))
        self.chk_approvals = self._toggle_chk("桌宠直接弹出审批卡片", "approvals_on", "approvals")
        self.chk_approvals.setToolTip("允许直接在桌宠卡片上点允许 / 拒绝 Claude Code 权限请求")
        ab.addWidget(self.chk_approvals)
        t_grid = QGridLayout()
        t_grid.setContentsMargins(0, 2, 0, 0)
        t_grid.setHorizontalSpacing(8)
        t_grid.setVerticalSpacing(6)
        t_grid.addWidget(make_label("审批超时", "sub"), 0, 0)
        self.wait_cb = QComboBox()
        self.wait_cb.setMinimumWidth(0)
        for sec, label in ((60, "1 分钟"), (120, "2 分钟"), (300, "5 分钟"), (0, "不取消")):
            self.wait_cb.addItem(label, sec)
        self.wait_cb.currentIndexChanged.connect(self._on_wait)
        t_grid.addWidget(self.wait_cb, 0, 1)
        t_grid.addWidget(make_label("闲置收起", "sub"), 1, 0)
        self.clean_cb = QComboBox()
        self.clean_cb.setMinimumWidth(0)
        for mins, label in ((15, "15 分"), (30, "30 分"), (60, "1 小时"), (0, "不收起")):
            self.clean_cb.addItem(label, mins)
        self.clean_cb.currentIndexChanged.connect(self._on_clean)
        t_grid.addWidget(self.clean_cb, 1, 1)
        t_grid.setColumnStretch(1, 1)
        ab.addLayout(t_grid)
        lay.addWidget(ap_box)

        # 默认折叠的底层进阶选项
        self.advanced_box = CollapsibleBox("🔧 底层抓取与进阶选项", expanded=False)
        adv = self.advanced_box.body_lay
        adv_g = QGridLayout()
        adv_g.setContentsMargins(0, 0, 0, 2)
        adv_g.setHorizontalSpacing(10)
        adv_g.setVerticalSpacing(6)
        self.chk_fetch = self._toggle_chk("官方额度抓取", "fetch_quota_on", "fetch_quota")
        self.chk_cli_fb = self._toggle_chk("CLI 兜底读取", "cli_fallback_on", "cli_fallback")
        self.chk_sync = self._chk("主电脑同步中心", lambda on: self._call("set_sync_hub", on))
        adv_g.addWidget(self.chk_fetch, 0, 0)
        adv_g.addWidget(self.chk_cli_fb, 0, 1)
        adv_g.addWidget(self.chk_sync, 1, 0)
        adv.addLayout(adv_g)

        sync_grid = QGridLayout()
        sync_grid.setContentsMargins(0, 2, 0, 0)
        sync_grid.setHorizontalSpacing(6)
        sync_grid.setVerticalSpacing(6)
        self.sync_info_btn = self._btn("🔑 地址密钥", lambda: self._call("show_sync_info"))
        self.sync_rot_btn = self._btn("↻ 重置密钥", lambda: self._call("rotate_sync_secret"))
        sync_grid.addWidget(self.sync_info_btn, 0, 0)
        sync_grid.addWidget(self.sync_rot_btn, 0, 1)
        sync_grid.addWidget(self._btn("📂 外部目录", lambda: self._call("add_extra_root")), 1, 0)
        adv.addLayout(sync_grid)
        lay.addWidget(self.advanced_box)
        lay.addStretch(1)

    # ---- 连接健康 ----
    def _build_health_section(self):
        lay = self._add_section_page("health")
        box, b = make_box()
        head = QHBoxLayout()
        self.health_title = make_label("连接健康", "h")
        head.addWidget(self.health_title, 1)
        self.health_fix_btn = self._btn("🔧 一键修复", self._on_health_fix_all)
        self.health_fix_btn.setToolTip("重新查询没更新的来源，把接入脚本改到现在的位置和端口")
        head.addWidget(self.health_fix_btn)
        b.addLayout(head)
        self.health_msg = make_label("", "tiny", wrap=True)
        self.health_msg.hide()
        b.addWidget(self.health_msg)
        self.health_rows_lay = QVBoxLayout()
        self.health_rows_lay.setSpacing(8)
        b.addLayout(self.health_rows_lay)
        self.chk_service_status = self._chk("查看各平台官方状态页", lambda on: self._call("set_service_status", on))
        self.chk_service_status.setToolTip("每 10 分钟读一次 Claude、OpenAI、GitHub 的公开状态页，不带任何个人信息")
        b.addWidget(self.chk_service_status)
        lay.addWidget(box)
        lay.addStretch(1)
        self._health_rows = []
        self._health_sig = None

    def _refresh_health(self):
        from . import health
        now = time.time()
        try:
            rows = health.collect(self.pet, now)
        except AttributeError:          # 界面单独打开、没有完整桌宠时
            rows = []
        self._health_rows = rows
        self._sync_chk(self.chk_service_status, bool(getattr(self.pet, "service_status_on", True)))
        sig = [(r["id"], r["level"], r["text"], r["fix"], fmt_ago(r["at"]) if r["at"] else "") for r in rows]
        if sig == self._health_sig:
            return
        self._health_sig = sig
        broken = sum(r["level"] in ("warn", "bad") for r in rows)
        self._set_text(self.health_title, f"连接健康 · {broken} 项要留意" if broken else "连接健康 · 都正常")
        clear_layout(self.health_rows_lay)
        icons = {"good": "🟢", "warn": "🟡", "bad": "🔴", "off": "⚪"}
        for r in rows:
            row = QHBoxLayout()
            row.setSpacing(6)
            col = QVBoxLayout()
            col.setSpacing(1)
            col.addWidget(make_label(f"{icons[r['level']]} {r['name']}", "sub"))
            note = r["text"] + (f" · 最近成功 {fmt_ago(r['at'])}" if r["at"] else "")
            col.addWidget(make_label(note, "warn" if r["level"] == "bad" else "tiny", wrap=True))
            row.addLayout(col, 1)
            if r["fix"]:
                row.addWidget(self._btn(r["fix"], lambda rid=r["id"], fix=r["fix"]: self._on_health_fix(rid, fix)))
            self.health_rows_lay.addLayout(row)
        self.content_scroll.sync_width()

    def _show_health_msg(self, text):
        self.health_msg.setText(text)
        self.health_msg.setVisible(bool(text))
        self._health_sig = None
        self._refresh_health()

    def _on_health_fix(self, rid, label):
        from . import health
        if label == "重启桌宠":
            self._call("restart_app")
        elif label == "去配置":
            self._call("open_provider_page", "providers", rid[len("provider:"):])
        elif label == "看状态页":
            from .service_status import SERVICES
            QDesktopServices.openUrl(QUrl(SERVICES[rid[len("status:"):]][1]))
        else:
            self._show_health_msg(health.fix(self.pet, rid)[1])

    def _on_health_fix_all(self):
        from . import health
        self._show_health_msg(health.fix_all(self.pet, self._health_rows))

    # ---- 分区 5：提醒与热键 ----
    def _build_alerts_section(self):
        lay = self._add_section_page("alerts")

        al_box, ab = make_box()
        ab.addWidget(make_label("🔔 提醒、感知与隐私", "h"))
        ag = QGridLayout()
        ag.setContentsMargins(0, 2, 0, 2)
        ag.setHorizontalSpacing(10)
        ag.setVerticalSpacing(6)
        self.chk_dnd = self._toggle_chk("勿扰模式", "dnd", "dnd")
        self.chk_privacy = self._toggle_chk("隐私模式", "privacy", "privacy")
        self.chk_privacy.setToolTip("气泡和面板中隐藏具体命令、文件名和回复内容")
        self.chk_qalert = self._toggle_chk("额度提醒", "quota_alerts_on", "quota_alerts")
        self.chk_qalert.setToolTip("额度低额或回满时发出气泡提醒")
        self.chk_ambient = self._toggle_chk("本地感知", "ambient_on", "ambient")
        self.chk_ambient.setToolTip("感知电脑 CPU 忙碌或离开自动打盹")
        self.chk_sit = self._chk("久坐提醒", lambda on: self._call("update_wellness_pref", sit_enabled=on))
        self.chk_sound = self._toggle_chk("提示音", "sound_on", "sound")
        self.chk_sound.setToolTip("任务完成或等待确认时播放轻提示音")
        self.chk_toast = self._chk("系统托盘通知", lambda on: self._call("set_toast_notify", on))
        self.chk_toast.setToolTip("等待审批、额度告急或预算超支时弹出系统右下角原生通知")
        for idx, cb in enumerate((
            self.chk_dnd, self.chk_privacy,
            self.chk_qalert, self.chk_ambient,
            self.chk_sit, self.chk_sound,
            self.chk_toast,
        )):
            ag.addWidget(cb, idx // 2, idx % 2)
        ab.addLayout(ag)

        # 定时静音时段（Quiet Hours）
        qh_row = QHBoxLayout()
        qh_row.setSpacing(6)
        self.chk_quiet_hours = self._chk("🌙 定时静音", lambda on: self._call("set_quiet_hours", on, None, None))
        self.chk_quiet_hours.setToolTip("设定免打扰时段（如 23:00–08:00），期间自动静音并暂停久坐/深夜气泡")
        qh_row.addWidget(self.chk_quiet_hours)
        self.quiet_start_cb = QComboBox()
        self.quiet_start_cb.setMinimumWidth(0)
        self.quiet_end_cb = QComboBox()
        self.quiet_end_cb.setMinimumWidth(0)
        for h in range(24):
            self.quiet_start_cb.addItem(f"{h:02d}:00", h)
            self.quiet_end_cb.addItem(f"{h:02d}:00", h)
        self.quiet_start_cb.currentIndexChanged.connect(self._on_quiet_hours)
        self.quiet_end_cb.currentIndexChanged.connect(self._on_quiet_hours)
        qh_row.addWidget(self.quiet_start_cb)
        qh_row.addWidget(make_label("至", "tiny"))
        qh_row.addWidget(self.quiet_end_cb)
        qh_row.addStretch(1)
        ab.addLayout(qh_row)

        # 外部 Webhook 推送（飞书 / 企业微信 / 钉钉 / Discord / Slack / 通用 JSON）
        wh_head = QHBoxLayout()
        wh_head.setSpacing(6)
        self.chk_webhook = self._chk("📨 Webhook 推送", lambda on: self._call("set_webhook_notify", on, None))
        self.chk_webhook.setToolTip("自动识别飞书 / 企微 / 钉钉 / Discord / Slack 机器人地址，挂机跑任务时手机实时收提醒")
        wh_head.addWidget(self.chk_webhook)
        wh_head.addStretch(1)
        wh_head.addWidget(self._btn("保存", self._save_webhook))
        wh_head.addWidget(self._btn("测试推送", self._test_webhook))
        ab.addLayout(wh_head)
        self.webhook_url_edit = QLineEdit()
        self.webhook_url_edit.setPlaceholderText("粘贴飞书 / 企微 / 钉钉 / Discord / Slack Webhook URL…")
        self.webhook_url_edit.editingFinished.connect(self._save_webhook)
        ab.addWidget(self.webhook_url_edit)
        self.webhook_status_lab = make_label("挂机跑长任务时，等待确认 / 额度告急 / 预算超支可自动推到手机", "tiny", wrap=True)
        ab.addWidget(self.webhook_status_lab)
        lay.addWidget(al_box)

        # 台词性格与自定义提示音
        dl_box, db = make_box()
        db.addWidget(make_label("💬 台词性格与自定义音效", "h"))
        from .dialogue import BUILTIN_PACKS
        drow = QHBoxLayout()
        drow.setSpacing(6)
        drow.addWidget(make_label("台词风格", "sub"))
        self.dialogue_cb = QComboBox()
        self.dialogue_cb.setMinimumWidth(0)
        for pk, plab in BUILTIN_PACKS:
            self.dialogue_cb.addItem(plab, pk)
        self.dialogue_cb.currentIndexChanged.connect(self._on_dialogue_pack)
        drow.addWidget(self.dialogue_cb, 1)
        db.addLayout(drow)

        dact = QHBoxLayout()
        dact.setSpacing(6)
        dact.addWidget(self._btn("📥 导入台词 JSON", lambda: self._call("import_dialogue_pack_interactive")))
        dact.addWidget(self._btn("📄 导出模板", lambda: self._call("export_dialogue_template_interactive")))
        dact.addStretch(1)
        db.addLayout(dact)

        sd_row = QHBoxLayout()
        sd_row.setSpacing(5)
        sd_row.addWidget(make_label("完成音", "sub"))
        self.sound_done_lab = make_label("系统默认", "tiny")
        sd_row.addWidget(self.sound_done_lab, 1)
        sd_row.addWidget(self._btn("选 WAV", lambda: self._call("choose_custom_sound", "done")))
        sd_row.addWidget(self._btn("试听", lambda: self._call("test_sound", "done")))
        sd_row.addWidget(self._btn("默认", lambda: self._call("clear_custom_sound", "done")))
        db.addLayout(sd_row)

        sw_row = QHBoxLayout()
        sw_row.setSpacing(5)
        sw_row.addWidget(make_label("等待音", "sub"))
        self.sound_wait_lab = make_label("系统默认", "tiny")
        sw_row.addWidget(self.sound_wait_lab, 1)
        sw_row.addWidget(self._btn("选 WAV", lambda: self._call("choose_custom_sound", "waiting")))
        sw_row.addWidget(self._btn("试听", lambda: self._call("test_sound", "waiting")))
        sw_row.addWidget(self._btn("默认", lambda: self._call("clear_custom_sound", "waiting")))
        db.addLayout(sw_row)
        lay.addWidget(dl_box)

        hk_box, hb = make_box()
        hb.addWidget(make_label("⌨ 全局快捷键（老板键）", "h"))
        from .hotkeys import (BOSS_KEY_CHOICES, CLICK_THROUGH_KEY_CHOICES, DND_KEY_CHOICES,
                              PET_HIDE_KEY_CHOICES, THEME_KEY_CHOICES)
        boss_row = QHBoxLayout()
        boss_row.setSpacing(6)
        boss_row.addWidget(make_label("隐藏 / 呼出", "sub"))
        self.boss_key_cb = QComboBox()
        self.boss_key_cb.setMinimumWidth(0)
        for spec, label in BOSS_KEY_CHOICES:
            self.boss_key_cb.addItem(label, spec)
        self.boss_key_cb.currentIndexChanged.connect(lambda _=0: self._on_hotkey("boss", self.boss_key_cb))
        boss_row.addWidget(self.boss_key_cb, 1)
        boss_row.addWidget(self._btn("测试", lambda: self._call("toggle_boss_hide")))
        hb.addLayout(boss_row)

        dnd_row = QHBoxLayout()
        dnd_row.setSpacing(6)
        dnd_row.addWidget(make_label("快捷勿扰", "sub"))
        self.dnd_key_cb = QComboBox()
        self.dnd_key_cb.setMinimumWidth(0)
        for spec, label in DND_KEY_CHOICES:
            self.dnd_key_cb.addItem(label, spec)
        self.dnd_key_cb.currentIndexChanged.connect(lambda _=0: self._on_hotkey("dnd", self.dnd_key_cb))
        dnd_row.addWidget(self.dnd_key_cb, 1)
        hb.addLayout(dnd_row)

        ph_row = QHBoxLayout()
        ph_row.setSpacing(6)
        ph_row.addWidget(make_label("仅藏桌宠", "sub"))
        self.pet_hide_key_cb = QComboBox()
        self.pet_hide_key_cb.setMinimumWidth(0)
        for spec, label in PET_HIDE_KEY_CHOICES:
            self.pet_hide_key_cb.addItem(label, spec)
        self.pet_hide_key_cb.currentIndexChanged.connect(lambda _=0: self._on_hotkey("pet_hide", self.pet_hide_key_cb))
        ph_row.addWidget(self.pet_hide_key_cb, 1)
        hb.addLayout(ph_row)

        th_row = QHBoxLayout()
        th_row.setSpacing(6)
        th_row.addWidget(make_label("切换主题", "sub"))
        self.theme_key_cb = QComboBox()
        self.theme_key_cb.setMinimumWidth(0)
        for spec, label in THEME_KEY_CHOICES:
            self.theme_key_cb.addItem(label, spec)
        self.theme_key_cb.currentIndexChanged.connect(lambda _=0: self._on_hotkey("theme", self.theme_key_cb))
        th_row.addWidget(self.theme_key_cb, 1)
        hb.addLayout(th_row)

        ct_row = QHBoxLayout()
        ct_row.setSpacing(6)
        ct_row.addWidget(make_label("鼠标穿透", "sub"))
        self.click_through_key_cb = QComboBox()
        self.click_through_key_cb.setMinimumWidth(0)
        for spec, label in CLICK_THROUGH_KEY_CHOICES:
            self.click_through_key_cb.addItem(label, spec)
        self.click_through_key_cb.currentIndexChanged.connect(lambda _=0: self._on_hotkey("click_through", self.click_through_key_cb))
        ct_row.addWidget(self.click_through_key_cb, 1)
        hb.addLayout(ct_row)

        self.hotkey_status_label = make_label("共享屏幕或开会时按老板键可一键隐藏桌宠与顶部栏", "tiny", wrap=True)
        hb.addWidget(self.hotkey_status_label)
        lay.addWidget(hk_box)
        lay.addStretch(1)

    # ---- 分区 6：备份与更新 ----
    def _build_system_section(self):
        lay = self._add_section_page("system")

        upd_box, ub = make_box()
        ub.addWidget(make_label("⬆ 版本与自动更新", "h"))
        upd_row = QHBoxLayout()
        upd_row.setSpacing(6)
        mode_text = "便携版" if getattr(sys, "frozen", False) else "源码版"
        upd_row.addWidget(make_label(f"v{APP_VERSION} · {mode_text}", "chip"))
        upd_row.addStretch(1)
        self.update_btn = self._btn("⬆ 检查更新", lambda: self._call("check_updates"))
        upd_row.addWidget(self.update_btn)
        ub.addLayout(upd_row)
        self.update_status = make_label("每天静默检查，更新自动校验 SHA256 并保留数据与皮肤", "tiny", wrap=True)
        ub.addWidget(self.update_status)
        lay.addWidget(upd_box)

        bk_box, bb = make_box()
        bb.addWidget(make_label("📦 配置与皮肤一键备份", "h"))
        bb.addWidget(make_label("一键导出所有设置、统计数据与自定义皮肤为 .zip，换电脑可直接导入恢复。", "tiny", wrap=True))
        self.chk_backup_secrets = QCheckBox("导出包含密钥（默认脱敏）")
        self.chk_backup_secrets.setToolTip("勾选后备份包将包含同步密钥和凭据，请妥善保管")
        bb.addWidget(self.chk_backup_secrets)
        bk_row = QHBoxLayout()
        bk_row.setSpacing(6)
        bk_row.addWidget(self._btn("📦 导出备份", lambda: self._call("export_backup_interactive", self.chk_backup_secrets.isChecked())))
        bk_row.addWidget(self._btn("📥 导入恢复", lambda: self._call("import_backup_interactive")))
        bk_row.addStretch(1)
        bb.addLayout(bk_row)
        bb.addWidget(make_label("只想让两台电脑设置一样：搬外观、提醒、平台这些选项，不带统计、皮肤和密钥。", "tiny", wrap=True))
        st_row = QHBoxLayout()
        st_row.setSpacing(6)
        st_row.addWidget(self._btn("只导出设置", lambda: self._call("export_settings_interactive")))
        st_row.addWidget(self._btn("导入设置", lambda: self._call("import_settings_interactive")))
        st_row.addStretch(1)
        bb.addLayout(st_row)
        lay.addWidget(bk_box)

        sys_box, sb = make_box()
        sb.addWidget(make_label("🛠 系统与常用工具", "h"))
        self.chk_boot = self._chk("Windows 开机自动启动", lambda on: self._call("set_autostart", on))
        sb.addWidget(self.chk_boot)
        t_grid = QGridLayout()
        t_grid.setContentsMargins(0, 4, 0, 0)
        t_grid.setHorizontalSpacing(6)
        t_grid.setVerticalSpacing(6)
        self.self_check_btn = self._btn("🩺 一键体检", lambda: self._call("run_self_check_gui"))
        self.self_check_btn.setToolTip("检查素材、Claude Code 连接与本地端口状态")
        self.copy_diag_btn = self._btn("📋 复制诊断", lambda: self._call("copy_diagnostic_report"))
        self.copy_diag_btn.setToolTip("一键复制已脱敏的系统与平台状态诊断信息，方便反馈排障")
        self.diag_cat_btn = QPushButton("🩺 分类诊断 ▾")
        self.diag_cat_btn.setObjectName("smallBtn")
        self.diag_cat_btn.setCursor(Qt.PointingHandCursor)
        self.diag_cat_btn.setToolTip("按具体故障类型（AI 没反应 / 额度不对 / 显示异常）复制精准脱敏排障报告")
        diag_menu = QMenu(self.diag_cat_btn)
        from . import ledger as _ledger
        for cat_id, cat_label in _ledger.DIAG_CATEGORIES:
            act = diag_menu.addAction(cat_label)
            act.triggered.connect(lambda _=False, c=cat_id: self._call("copy_diagnostic_report", c))
        self.diag_cat_btn.setMenu(diag_menu)
        self.sync_nav_btn = self._btn("⇄ 多设备同步", lambda: self._call("open_devices_page"))
        tool_btns = (
            self.self_check_btn,
            self.copy_diag_btn,
            self.diag_cat_btn,
            self.sync_nav_btn,
            self._btn("👋 新手引导", lambda: self._call("show_welcome_dialog")),
            self._btn("📂 数据目录", lambda: self._call("open_data_dir")),
            self._btn("↻ 重启桌宠", lambda: self._call("restart_app")),
        )
        for idx, b in enumerate(tool_btns):
            t_grid.addWidget(b, idx // 2, idx % 2)
        sb.addLayout(t_grid)
        lay.addWidget(sys_box)

        about_box, ab = make_box()
        ab.addWidget(make_label("ℹ 关于与免责声明", "h"))
        self.about_meta_label = make_label(
            f"Usage Pet v{APP_VERSION} · MIT 开源协议 · 100% 本地运行零遥测",
            "tiny",
            wrap=True,
        )
        ab.addWidget(self.about_meta_label)
        self.about_disclaimer_label = make_label(
            "独立第三方开源工具，与 Anthropic / OpenAI / Google / DeepSeek / GitHub 等平台无官方隶属关系；"
            "额度与费用估算仅供参考，请始终以官方账单为准。",
            "tiny",
            wrap=True,
        )
        ab.addWidget(self.about_disclaimer_label)
        repo_url = f"https://github.com/{GITHUB_REPO}"
        link_row = QHBoxLayout()
        link_row.setSpacing(6)
        link_row.addWidget(self._btn("🌐 项目主页", lambda u=repo_url: QDesktopServices.openUrl(QUrl(u))))
        link_row.addWidget(self._btn("🐛 反馈问题", lambda u=f"{repo_url}/issues": QDesktopServices.openUrl(QUrl(u))))
        link_row.addWidget(self._btn("📄 版权与致谢", lambda u=f"{repo_url}/blob/main/CREDITS.md": QDesktopServices.openUrl(QUrl(u))))
        link_row.addStretch(1)
        ab.addLayout(link_row)
        lay.addWidget(about_box)
        lay.addStretch(1)

    # ---- 分区 7：新功能 ----
    def _build_news_section(self):
        from . import whats_new
        lay = self._add_section_page("news")
        rels = whats_new.recent_releases(limit=5, current_version=APP_VERSION)
        self._news_jump_btns = []

        for idx, rel in enumerate(rels):
            ver = str(rel.get("version") or "")
            items = rel.get("items") or ()
            if idx == 0:
                box, bl = make_box()
                hdr = QHBoxLayout()
                hdr.setSpacing(6)
                hdr.addWidget(make_label(f"✨ v{ver} 新功能", "h"))
                hdr.addWidget(make_label("当前版本", "chip"))
                hdr.addStretch(1)
                bl.addLayout(hdr)
                self._populate_news_items(bl, items)
                lay.addWidget(box)
            else:
                first_title = str((items[0] or {}).get("title") or "") if items else ""
                title = f"v{ver} · {first_title}" if first_title else f"v{ver}"
                cbox = CollapsibleBox(title, expanded=False)
                self._populate_news_items(cbox.body_lay, items)
                lay.addWidget(cbox)

        foot_row = QHBoxLayout()
        foot_row.setSpacing(6)
        releases_url = f"https://github.com/{GITHUB_REPO}/releases"
        foot_row.addWidget(self._btn("📜 更早的更新记录 ›", lambda u=releases_url: QDesktopServices.openUrl(QUrl(u))))
        foot_row.addStretch(1)
        lay.addLayout(foot_row)
        lay.addStretch(1)

    def _populate_news_items(self, parent_lay, items):
        for item in items:
            row_card = QFrame()
            row_card.setObjectName("row")
            rl = QVBoxLayout(row_card)
            rl.setContentsMargins(10, 8, 10, 8)
            rl.setSpacing(4)

            top = QHBoxLayout()
            top.setSpacing(6)
            icon = str(item.get("icon") or "✨")
            title = str(item.get("title") or "")
            top.addWidget(make_label(f"{icon} {title}", "h"), 1)
            go = item.get("go")
            if isinstance(go, (tuple, list)) and len(go) == 2:
                sec_key, target_key = str(go[0]), str(go[1])
                btn = self._btn("去设置 ›", lambda s=sec_key, k=target_key: self.jump_to_setting(s, k))
                top.addWidget(btn)
                self._news_jump_btns.append((sec_key, target_key, btn))
            rl.addLayout(top)
            desc = str(item.get("text") or "")
            if desc:
                rl.addWidget(make_label(desc, "tiny", wrap=True))
            parent_lay.addWidget(row_card)

    def _register_setting_targets(self):
        self._setting_targets = {
            "yield_ctrl": getattr(self, "chk_yield_ctrl", None),
            "peak_hours_bar": getattr(self, "chk_peak_hours_bar", None),
            "codex_toggle": getattr(self, "chk_codex", None),
            "copy_diag": getattr(self, "copy_diag_btn", None),
            "ai_mode": getattr(self, "ai_mode_full_btn", None),
            "skin_grid": getattr(self, "skin_cb", None),
            "strip_order": getattr(self, "strip_order_list", None),
            "webhook": getattr(self, "chk_webhook", None),
            "health_fix": getattr(self, "health_fix_btn", None),
        }

    def jump_to_setting(self, section_key, target_key=""):
        """从「新功能」条目直达对应设置分区，滚动定位并闪烁高亮目标开关。"""
        ai_on = bool(getattr(self.pet, "ai_mode_on", True))
        if not ai_on and section_key in self.AI_SECTIONS:
            section_key = "wellness"
            target_key = "ai_mode"
        self.select_section(section_key)
        widget = self._setting_targets.get(target_key)
        if widget is None:
            return
        QTimer.singleShot(0, lambda w=widget: self._scroll_and_flash(w))

    def _scroll_and_flash(self, widget):
        if widget is None:
            return
        try:
            self.content_scroll.ensureWidgetVisible(widget, 24, 56)
        except Exception:
            pass
        self._clear_flash()
        ap = accent_palette(dark=is_dark_theme(get_theme()), color=get_accent_color())
        sr, sg, sb = ap["solid"]
        self._flash_widget = widget
        self._flash_prev_ss = widget.styleSheet()
        flash_ss = (
            f"background: rgba({sr}, {sg}, {sb}, 44); "
            f"border: 1.5px solid rgb({sr}, {sg}, {sb}); border-radius: 7px;"
        )
        widget.setStyleSheet((self._flash_prev_ss + "\n" + flash_ss) if self._flash_prev_ss else flash_ss)
        if self._flash_timer is None:
            self._flash_timer = QTimer(self)
            self._flash_timer.setSingleShot(True)
            self._flash_timer.timeout.connect(self._clear_flash)
        self._flash_timer.start(1600)

    def _clear_flash(self):
        if self._flash_timer is not None and self._flash_timer.isActive():
            self._flash_timer.stop()
        w = self._flash_widget
        self._flash_widget = None
        if w is not None:
            try:
                w.setStyleSheet(self._flash_prev_ss)
            except RuntimeError:
                pass
        self._flash_prev_ss = ""

    def select_section(self, key):
        if key not in self._section_index:
            return
        self._current_section = key
        self.section_stack.setCurrentIndex(self._section_index[key])
        for k, b in self._pill_btns.items():
            b.setChecked(k == key)
        for k, b in self._side_btns.items():
            b.setChecked(k == key)
        if key == "health":
            self._refresh_health()
        if key == "news":
            self._call("mark_whats_new_seen")
            self._sync_news_badge(False)
        self._sync_pills()
        self.content_scroll.verticalScrollBar().setValue(0)
        self.content_scroll.sync_width()
        self.section_changed.emit(key)

    def _sync_pills(self):
        """小窗的胶囊只列当前这一组；一组只有一个分区时整行不显示。"""
        group = next((g for g in self.GROUPS if self._current_section in g), ())
        ai_on = bool(getattr(self.pet, "ai_mode_on", True))
        shown = [k for k in group if ai_on or k not in self.AI_SECTIONS]
        grid = self.pill_wrap.layout()
        for key, btn in self._pill_btns.items():
            btn.setVisible(key in shown)
            if key in shown:                    # 从第一格重新排起，不给没显示的分区留空位
                grid.removeWidget(btn)
                grid.addWidget(btn, shown.index(key) // 4, shown.index(key) % 4)
        for key, btn in self._side_btns.items():
            btn.setVisible(ai_on or key not in self.AI_SECTIONS)
        self.pill_wrap.setVisible(not self._wide and len(shown) > 1)

    def _sync_news_badge(self, unseen):
        has_dot = bool(unseen)
        pb = self._pill_btns.get("news")
        if pb is not None:
            self._set_text(pb, "✨ 新功能•" if has_dot else "✨ 新功能")
        sb = self._side_btns.get("news")
        if sb is not None:
            self._set_text(sb, "✨ 新功能•" if has_dot else "✨ 新功能")

    def set_wide(self, wide):
        w = bool(wide)
        self._wide = w
        self.nav_side.setVisible(w)
        self._sync_pills()
        self.mode_compact_btn.setChecked(not w)
        self.mode_wide_btn.setChecked(w)
        self.content_scroll.sync_width()

    def _set_panel_mode(self, mode):
        if callable(self._on_toggle_mode):
            self._on_toggle_mode(mode)
        self.refresh()

    def _open_providers_page(self):
        if callable(self._on_open_providers):
            self._on_open_providers()
            return
        panel = getattr(self.pet, "panel", None)
        if panel is not None and hasattr(panel, "show_providers"):
            panel.show_providers("")

    def _on_hotkey(self, kind, cb):
        spec = cb.currentData()
        if spec is None:
            return
        fn = getattr(self.pet, "set_hotkey", None)
        if callable(fn):
            fn(kind, str(spec))
        self.refresh()

    def _on_dialogue_pack(self, _idx=0):
        pid = self.dialogue_cb.currentData()
        if pid:
            self._call("set_dialogue_pack", str(pid))

    def _on_quiet_hours(self, _idx=0):
        sh = self.quiet_start_cb.currentData()
        eh = self.quiet_end_cb.currentData()
        if sh is not None and eh is not None:
            self._call("set_quiet_hours", None, int(sh), int(eh))

    def _save_webhook(self):
        url = self.webhook_url_edit.text().strip()
        self._call("set_webhook_notify", None, url)
        if url:
            set_role(self.webhook_status_lab, "good")
            self.webhook_status_lab.setText("✓ 已保存 Webhook 地址，点「测试推送」验证连通性")
        else:
            set_role(self.webhook_status_lab, "tiny")
            self.webhook_status_lab.setText("已清空 Webhook 地址")

    def _test_webhook(self):
        url = self.webhook_url_edit.text().strip()
        self._call("set_webhook_notify", None, url)
        set_role(self.webhook_status_lab, "sub")
        self.webhook_status_lab.setText("正在发送测试推送…")
        fn = getattr(self.pet, "test_webhook", None)
        if callable(fn):
            def _done(ok, detail):
                set_role(self.webhook_status_lab, "good" if ok else "warn")
                self.webhook_status_lab.setText(("✓ " if ok else "✕ ") + str(detail))
            fn(url, on_done=_done)
        else:
            set_role(self.webhook_status_lab, "warn")
            self.webhook_status_lab.setText("当前环境暂不支持测试推送")

    def _btn(self, text, slot):
        b = QPushButton(text)
        b.setObjectName("smallBtn")
        b.setCursor(Qt.PointingHandCursor)
        b.clicked.connect(lambda _=False: slot())
        return b

    def _chk(self, text, slot):
        c = QCheckBox(text)
        c.toggled.connect(lambda on: slot(bool(on)))
        return c

    def _toggle_chk(self, text, attr, key):
        return self._chk(text, lambda on, a=attr, k=key: self._call("_toggle", a, k, on))

    def _call(self, name, *args, **kwargs):
        fn = getattr(self.pet, name, None)
        if callable(fn):
            fn(*args, **kwargs)
        self._last_refresh_snap = None
        self.refresh()

    def _on_claude_conn(self):
        if self._claude_connected:
            self._call("disconnect_claude_hooks")
        else:
            self._call("connect_claude_hooks")

    def _set_theme(self, mode):
        self._call("set_theme_mode", mode)

    def _set_accent_color(self, hex_color):
        norm = normalize_hex_color(hex_color, ACCENT_DEFAULT)
        fn = getattr(self.pet, "set_accent_color", None)
        if callable(fn):
            fn(norm)
        else:
            set_accent_color(norm)
            win = self.window()
            if win is not None and hasattr(win, "apply_theme"):
                win.apply_theme(get_theme())
        self.refresh()

    def _pick_custom_accent(self):
        cur = QColor(get_accent_color())
        dlg = getattr(self, "_color_dlg", None)
        if dlg is not None:
            try:
                dlg.setCurrentColor(cur)
                dlg.show()
                dlg.raise_()
                dlg.activateWindow()
                winutil.bring_to_front(dlg)
                return
            except RuntimeError:
                self._color_dlg = None
        dlg = QColorDialog(cur, self)
        dlg.setWindowTitle("选择主题配色 · Usage Pet")
        dlg.setOption(QColorDialog.DontUseNativeDialog, False)
        dlg.setWindowModality(Qt.NonModal)
        dlg.setWindowFlag(Qt.WindowStaysOnTopHint, True)
        dlg.setAttribute(Qt.WA_DeleteOnClose, True)
        dlg.colorSelected.connect(lambda c: self._set_accent_color(c.name()) if c.isValid() else None)
        dlg.destroyed.connect(lambda *_: setattr(self, "_color_dlg", None))
        self._color_dlg = dlg
        dlg.show()
        dlg.raise_()
        dlg.activateWindow()
        winutil.bring_to_front(dlg)

    def _refresh_accent_swatches(self):
        cur = normalize_hex_color(get_accent_color(), ACCENT_DEFAULT)
        dark = is_dark_theme(get_theme())
        sig = (cur, dark)
        if getattr(self, "_accent_swatch_sig", None) == sig:
            return
        self._accent_swatch_sig = sig
        ring_col = "rgb(255, 255, 255)" if dark else "rgb(48, 36, 44)"
        preset_hexes = set()
        for hex_col, btn in getattr(self, "_accent_swatch_btns", {}).items():
            norm = normalize_hex_color(hex_col, ACCENT_DEFAULT)
            preset_hexes.add(norm)
            active = (norm == cur)
            ap = accent_palette(dark=dark, color=norm)
            ir, ig, ib = ap["ink_on_solid"]
            btn.setText("✓" if active else "")
            border = f"2.5px solid {ring_col}" if active else "1px solid rgba(128, 128, 128, 95)"
            btn.setStyleSheet(
                f"QPushButton {{ background: {norm}; color: rgb({ir}, {ig}, {ib}); "
                f"border: {border}; border-radius: 11px; padding: 0px; font-size: 12px; font-weight: 800; }}"
                f"QPushButton:hover {{ border: 2px solid {ring_col}; }}"
            )
        custom_btn = getattr(self, "accent_custom_btn", None)
        if custom_btn is not None:
            is_custom = cur not in preset_hexes
            if is_custom:
                ap = accent_palette(dark=dark, color=cur)
                sr, sg, sb = ap["solid"]
                ir, ig, ib = ap["ink_on_solid"]
                custom_btn.setText(f"● {cur.upper()}")
                custom_btn.setStyleSheet(
                    f"QPushButton {{ background: rgb({sr}, {sg}, {sb}); color: rgb({ir}, {ig}, {ib}); "
                    f"border: 1.5px solid rgb({sr}, {sg}, {sb}); border-radius: 8px; padding: 3px 9px; font-size: 11px; font-weight: 700; }}"
                )
            else:
                custom_btn.setText("🎨 自定义")
                custom_btn.setStyleSheet("")

    def _on_glass_opacity(self, val):
        pct = int(val)
        t = get_theme()
        self.glass_opacity_lab.setText(f"{pct}%" if is_glass_theme(t) else f"{pct}%·玻璃")
        fn = getattr(self.pet, "set_glass_opacity", None)
        if callable(fn):
            fn(pct)
        else:
            set_glass_opacity(pct)
            win = self.window()
            if win is not None and hasattr(win, "apply_theme"):
                win.apply_theme(t)

    def _on_skin(self, _idx):
        sid = self.skin_cb.currentData()
        if sid:
            self._call("set_skin", str(sid))

    def _on_scale(self, _idx):
        val = self.scale_cb.currentData()
        if val is not None:
            self._call("set_scale", float(val))

    def _on_strip_auto_hide(self, on):
        strip = getattr(self.pet, "strip", None)
        if strip is not None:
            strip._toggle_auto_hide(on)

    def _on_strip_countdown(self, on):
        strip = getattr(self.pet, "strip", None)
        if strip is not None:
            strip._toggle_countdown(on)

    def _on_strip_names(self, on):
        strip = getattr(self.pet, "strip", None)
        if strip is not None and hasattr(strip, "_toggle_show_names"):
            strip._toggle_show_names(on)

    def _on_strip_today(self, on):
        strip = getattr(self.pet, "strip", None)
        if strip is not None and hasattr(strip, "_toggle_show_today"):
            strip._toggle_show_today(on)

    def _refresh_skin_cards(self, skins, cur_skin):
        """渲染皮肤缩略图快捷卡片，点击卡片一键切换桌宠形象。"""
        grid = getattr(self, "skin_cards_grid", None)
        if grid is None:
            return
        sharp = bool(getattr(self.pet, "pixel_sharp", True))
        cards_sig = (sharp, tuple((s.get("id"), s.get("label"), s.get("dir", ""), s.get("count", 0)) for s in skins))
        if cards_sig != self._skin_cards_sig:
            self._skin_cards_sig = cards_sig
            clear_layout(grid)
            self._skin_card_btns = {}
            mode = Qt.FastTransformation if sharp else Qt.SmoothTransformation
            cols = 3
            for idx, s in enumerate(skins):
                sid = str(s.get("id") or "default")
                label = str(s.get("label") or sid)
                sdir = str(s.get("dir") or "")
                btn = QToolButton()
                btn.setObjectName("skinCard")
                btn.setCheckable(True)
                btn.setToolButtonStyle(Qt.ToolButtonTextUnderIcon)
                btn.setIconSize(QSize(40, 40))
                btn.setText(clip(label, 8))
                btn.setToolTip(f"切换到皮肤：{label}（{s.get('count', 0)} 个动作）")
                btn.setCursor(Qt.PointingHandCursor)
                btn.setMinimumWidth(0)
                btn.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
                btn.setMinimumHeight(74)
                if sdir and os.path.isdir(sdir):
                    thumb = os.path.join(sdir, "06_idle.gif")
                    if not os.path.isfile(thumb):
                        for cand in sorted(os.listdir(sdir)):
                            if cand.lower().endswith((".gif", ".png", ".webp")):
                                thumb = os.path.join(sdir, cand)
                                break
                    if os.path.isfile(thumb):
                        pm = QPixmap(thumb)
                        if not pm.isNull():
                            btn.setIcon(QIcon(pm.scaled(40, 40, Qt.KeepAspectRatio, mode)))
                btn.clicked.connect(lambda _=False, k=sid: self._call("set_skin", k))
                self._skin_card_btns[sid] = btn
                grid.addWidget(btn, idx // cols, idx % cols)
        for sid, btn in self._skin_card_btns.items():
            btn.setChecked(sid == cur_skin)

    def _on_strip_sessions(self, on):
        strip = getattr(self.pet, "strip", None)
        if strip is not None and hasattr(strip, "_toggle_show_sessions"):
            strip._toggle_show_sessions(on)

    def _on_strip_style(self, style):
        strip = getattr(self.pet, "strip", None)
        if strip is not None and hasattr(strip, "set_style"):
            strip.set_style(style)
        self.refresh()

    def _on_strip_dock(self, dock):
        strip = getattr(self.pet, "strip", None)
        if strip is not None and hasattr(strip, "set_dock"):
            strip.set_dock(dock)
        self.refresh()

    def _on_strip_size(self, size):
        strip = getattr(self.pet, "strip", None)
        if strip is not None and hasattr(strip, "set_size"):
            strip.set_size(size)
        self.refresh()

    def _on_strip_order_dropped(self, order):
        strip = getattr(self.pet, "strip", None)
        if strip is not None and hasattr(strip, "set_order"):
            strip.set_order(order)
            self._strip_order_sig = None
        self.refresh()

    def _on_strip_item_toggled(self, pid, visible):
        strip = getattr(self.pet, "strip", None)
        if strip is not None and hasattr(strip, "_toggle_provider"):
            strip._toggle_provider(pid, bool(visible))
            self._strip_order_sig = None
        self.refresh()

    def _on_focus(self, _idx):
        mins = int(self.focus_cb.currentData() or 0)
        if mins <= 0:
            self._call("stop_focus")
        else:
            self._call("start_focus", mins)

    def _on_wait(self, _idx):
        val = self.wait_cb.currentData()
        if val is not None:
            self._call("set_approval_wait", int(val))

    def _on_clean(self, _idx):
        val = self.clean_cb.currentData()
        if val is not None:
            self._call("set_idle_cleanup", int(val))

    @staticmethod
    def _sync_chk(cb, checked):
        if cb.isChecked() != bool(checked):
            cb.blockSignals(True)
            cb.setChecked(bool(checked))
            cb.blockSignals(False)

    @staticmethod
    def _sync_combo(cb, value):
        idx = cb.findData(value)
        if idx >= 0 and cb.currentIndex() != idx:
            cb.blockSignals(True)
            cb.setCurrentIndex(idx)
            cb.blockSignals(False)

    @staticmethod
    def _set_text(widget, text):
        if widget.text() != text:
            widget.setText(text)

    @staticmethod
    def _set_checked(btn, want):
        w = bool(want)
        if btn.isChecked() != w:
            btn.setChecked(w)

    @staticmethod
    def _set_enabled(w, want):
        b = bool(want)
        if w.isEnabled() != b:
            w.setEnabled(b)

    def set_update_status(self, text, busy=False):
        self._set_text(self.update_status, text)
        self._set_enabled(self.update_btn, not busy)

    def _refresh_claude_status(self):
        from . import install_hooks
        try:
            st = install_hooks.hooks_status()
        except Exception:
            st = {"installed": False, "path_matches": False}
        connected = bool(st.get("installed"))
        path_ok = bool(st.get("path_matches", True))
        sig = (connected, path_ok)
        if getattr(self, "_claude_status_sig", None) == sig:
            return
        self._claude_status_sig = sig
        self._claude_connected = connected
        if connected and path_ok:
            self._set_text(self.claude_conn_label, "🟢 Claude Code 已连接")
            set_role(self.claude_conn_label, "good")
            self._set_text(self.claude_conn_btn, "断开")
        elif connected:
            self._set_text(self.claude_conn_label, "🟡 已连接（路径变动，建议重连）")
            set_role(self.claude_conn_label, "warn")
            self._set_text(self.claude_conn_btn, "重新连接")
            self._claude_connected = False
        else:
            self._set_text(self.claude_conn_label, "⚪ Claude Code 未连接")
            set_role(self.claude_conn_label, "sub")
            self._set_text(self.claude_conn_btn, "⚡ 一键连接")

    def refresh(self):
        pet = self.pet
        t = get_theme()
        acc = get_accent_color()
        op = get_glass_opacity()
        anim = getattr(pet, "anim", None)
        strip = getattr(pet, "strip", None)
        w = getattr(pet, "wellness", None)
        if self._current_section == "health":
            self._refresh_health()
        sp = strip.prefs if strip is not None else None
        wp = w.prefs if w is not None else None
        avail = getattr(pet, "_available_update", None)
        upd_busy = bool(getattr(pet, "_updater", None) and pet._updater.is_busy())
        focus_on = bool(getattr(pet, "focus_on", False))
        left_fn = getattr(pet, "focus_left_text", None)
        focus_left = left_fn() if (focus_on and callable(left_fn)) else ""
        sync_running = bool(getattr(pet, "sync", None) and pet.sync.running)

        news_unseen = bool(getattr(pet, "has_unseen_whats_new", lambda: False)()) if callable(getattr(pet, "has_unseen_whats_new", None)) else False
        snap = (
            t, acc, op, self._wide, self._current_section,
            getattr(pet, "scale", 0.7), bool(getattr(pet, "pixel_sharp", True)),
            anim.active_skin_id() if (anim and hasattr(anim, "active_skin_id")) else "default",
            getattr(pet, "state", "idle"), getattr(pet, "base_state", "idle"),
            bool(getattr(pet, "on_top", True)), bool(getattr(pet, "bubble_on", True)),
            bool(getattr(pet, "hud_on", True)), bool(getattr(pet, "use_walk_art", True)),
            bool(getattr(pet, "privacy", False)), bool(getattr(pet, "ai_mode_on", True)),
            bool(getattr(pet, "wander_on", True)), bool(getattr(pet, "follow_on", False)),
            bool(getattr(pet, "physics_on", True)), bool(getattr(pet, "click_through_on", False)),
            bool(getattr(pet, "yield_ctrl_on", True)), bool(getattr(pet, "peak_hours_bar_on", True)),
            news_unseen,
            bool(getattr(pet, "quota_alerts_on", True)), bool(getattr(pet, "ambient_on", True)),
            bool(getattr(pet, "pace_alerts_on", True)),
            bool(getattr(pet, "sit_reminder_on", True)), bool(getattr(pet, "sound_on", False)),
            bool(getattr(pet, "toast_on", False)), bool(getattr(pet, "webhook_on", False)),
            getattr(pet, "webhook_url", ""), bool(getattr(pet, "dnd", False)),
            bool(getattr(pet, "quiet_hours_on", False)),
            getattr(pet, "quiet_start_hour", 23), getattr(pet, "quiet_end_hour", 8),
            getattr(pet, "dialogue_pack", "default"),
            getattr(pet, "sound_done_path", ""), getattr(pet, "sound_waiting_path", ""),
            getattr(pet, "boss_key", ""), getattr(pet, "dnd_key", ""),
            getattr(pet, "pet_hide_key", ""), getattr(pet, "theme_key", ""),
            getattr(pet, "click_through_key", ""),
            focus_on, getattr(pet, "focus_minutes", 25), focus_left,
            bool(getattr(pet, "codex_on", True)), bool(getattr(pet, "approvals_on", True)),
            bool(getattr(pet, "fetch_quota_on", True)), bool(getattr(pet, "cli_fallback_on", True)),
            sync_running, getattr(pet, "approval_wait", 120), getattr(pet, "idle_cleanup_min", 30),
            bool(avail and avail.get("has_update")), (avail.get("tag") if avail else None),
            getattr(pet, "_update_status_text", ""), upd_busy,
            (sp.enabled, sp.auto_hide, sp.countdown, getattr(sp, "show_names", False),
             getattr(sp, "show_today", True), getattr(sp, "show_sessions", True),
             getattr(sp, "style", "ring"), getattr(sp, "dock", "top"), getattr(sp, "size", "sm"),
             tuple(sp.order), len(sp.hidden)) if sp is not None else None,
            tuple(wp.items()) if wp is not None else None,
        )
        self._refresh_home()
        if getattr(self, "_last_refresh_snap", None) == snap:
            if self._current_section == "ai":
                self._refresh_claude_status()
            return
        self._last_refresh_snap = snap

        self._set_checked(self.theme_light, t == "light")
        self._set_checked(self.theme_dark, t == "dark")
        self._set_checked(self.theme_glass_dark, t == "glass_dark")
        self._set_checked(self.theme_glass_light, t == "glass_light")
        self._refresh_accent_swatches()
        if self.glass_opacity_slider.value() != op:
            self.glass_opacity_slider.blockSignals(True)
            self.glass_opacity_slider.setValue(op)
            self.glass_opacity_slider.blockSignals(False)
        self._set_text(self.glass_opacity_lab, f"{op}%" if is_glass_theme(t) else f"{op}%·玻璃")
        self._set_checked(self.mode_compact_btn, not self._wide)
        self._set_checked(self.mode_wide_btn, self._wide)

        scale = float(getattr(pet, "scale", 0.7))
        best_s = min((0.35, 0.5, 0.7, 0.9, 1.15), key=lambda s: abs(s - scale))
        self._sync_combo(self.scale_cb, best_s)
        sharp = bool(getattr(pet, "pixel_sharp", True))
        self._sync_chk(self.chk_sharp, sharp)

        skins = anim.available_skins() if (anim and hasattr(anim, "available_skins")) else [
            {"id": "default", "label": "Hanaki", "count": 9}
        ]
        cur_skin = anim.active_skin_id() if (anim and hasattr(anim, "active_skin_id")) else "default"
        sig = [(s["id"], f"{s['label']}（{s['count']}）") for s in skins]
        if getattr(self, "_skin_cb_sig", None) != sig:
            self._skin_cb_sig = sig
            self.skin_cb.blockSignals(True)
            self.skin_cb.clear()
            for sid, label in sig:
                self.skin_cb.addItem(label, sid)
            self.skin_cb.blockSignals(False)
        self._sync_combo(self.skin_cb, cur_skin)
        self._refresh_skin_cards(skins, cur_skin)
        is_custom_skin = str(cur_skin).startswith("skins/")
        self._set_enabled(self.del_skin_btn, is_custom_skin)
        self._set_text(self.rename_skin_btn, "改名" if is_custom_skin else "另存")
        self._refresh_skin_slots(anim, cur_skin)
        if getattr(self, "skin_preview", None) is not None and anim is not None and hasattr(anim, "resolve_path"):
            p0 = anim.resolve_path("06_idle.gif")
            if p0:
                try:
                    pm_key = (p0, os.path.getmtime(p0), sharp)
                except OSError:
                    pm_key = (p0, 0, sharp)
                if getattr(self, "_skin_preview_sig", None) != pm_key:
                    self._skin_preview_sig = pm_key
                    pm = QPixmap(p0)
                    if not pm.isNull():
                        mode = Qt.FastTransformation if sharp else Qt.SmoothTransformation
                        self.skin_preview.setPixmap(pm.scaled(42, 42, Qt.KeepAspectRatio, mode))

        # 实时动作状态标签
        from .states import STATES as _STATES
        cur_st = str(getattr(pet, "state", "idle") or "idle")
        base_st = str(getattr(pet, "base_state", "idle") or "idle")
        cur_lb = _STATES.get(cur_st, {}).get("label", cur_st)
        base_lb = _STATES.get(base_st, {}).get("label", base_st)
        self._set_text(self.live_state_chip, f"{cur_lb}" if cur_st == base_st else f"{cur_lb}（常驻：{base_lb}）")

        self._refresh_claude_status()

        self._sync_chk(self.chk_on_top, getattr(pet, "on_top", True))
        self._sync_chk(self.chk_bubble, getattr(pet, "bubble_on", True))
        self._sync_chk(self.chk_hud, getattr(pet, "hud_on", True))
        self._sync_chk(self.chk_walk_art, getattr(pet, "use_walk_art", True))
        self._sync_chk(self.chk_privacy, getattr(pet, "privacy", False))

        strip = getattr(pet, "strip", None)
        if strip is not None:
            self._sync_chk(self.chk_strip, strip.prefs.enabled)
            self._sync_chk(self.chk_strip_hide, strip.prefs.auto_hide)
            self._sync_chk(self.chk_strip_cd, strip.prefs.countdown)
            self._sync_chk(self.chk_strip_names, getattr(strip.prefs, "show_names", False))
            self._sync_chk(self.chk_strip_today, getattr(strip.prefs, "show_today", True))
            self._sync_chk(self.chk_strip_sess, getattr(strip.prefs, "show_sessions", True))
            st_style = getattr(strip.prefs, "style", "ring")
            st_dock = getattr(strip.prefs, "dock", "top")
            self._set_enabled(self.strip_ring_btn, True)
            self._set_enabled(self.strip_classic_btn, True)
            self._set_checked(self.strip_simple_btn, st_style == "simple")
            self._set_checked(self.strip_ring_btn, st_style == "ring")
            self._set_checked(self.strip_classic_btn, st_style == "classic")
            is_simple = st_style == "simple"
            self._set_enabled(self.chk_strip_today, not is_simple)
            self._set_enabled(self.chk_strip_sess, not is_simple)
            can_dock = is_simple or st_style == "ring"
            self._set_enabled(self.strip_dock_top, can_dock)
            self._set_enabled(self.strip_dock_right, can_dock)
            self._set_enabled(self.strip_dock_left, can_dock)
            self._set_checked(self.strip_dock_top, st_dock == "top")
            self._set_checked(self.strip_dock_right, st_dock == "right")
            self._set_checked(self.strip_dock_left, st_dock == "left")
            st_size = getattr(strip.prefs, "size", "sm")
            is_top_or_classic = is_simple or not can_dock or st_dock == "top"
            self._set_enabled(self.strip_size_sm, is_top_or_classic)
            self._set_enabled(self.strip_size_md, is_top_or_classic)
            self._set_enabled(self.strip_size_lg, is_top_or_classic)
            self._set_checked(self.strip_size_sm, st_size == "sm")
            self._set_checked(self.strip_size_md, st_size == "md")
            self._set_checked(self.strip_size_lg, st_size == "lg")
        self._refresh_strip_order(strip)

        ai_on = bool(getattr(pet, "ai_mode_on", True))
        self._set_checked(self.ai_mode_full_btn, ai_on)
        self._set_checked(self.ai_mode_pure_btn, not ai_on)
        if getattr(self, "_ai_nav_vis", None) != ai_on:
            self._ai_nav_vis = ai_on
            self._sync_pills()
            if hasattr(self, "sync_nav_btn"):
                self.sync_nav_btn.setVisible(ai_on)
        if not ai_on and self._current_section in self.AI_SECTIONS:
            self.select_section("wellness")

        w = getattr(pet, "wellness", None)
        if w is not None:
            wp = w.prefs
            self._sync_chk(self.chk_w_sit, wp["sit_enabled"])
            self._sync_chk(self.chk_w_water, wp["water_enabled"])
            self._sync_chk(self.chk_w_eye, wp["eye_enabled"])
            self._sync_chk(self.chk_w_offwork, wp["offwork_enabled"])
            self._sync_chk(self.chk_w_bond, wp["bond_enabled"])
            self._sync_chk(self.chk_w_card, wp["reminder_card_enabled"])
            self._sync_chk(self.chk_w_pill, wp["mini_pill_enabled"])
            for sp, val in (
                (self.spin_sit_interval, wp["sit_interval_min"]),
                (self.spin_stand_target, wp["stand_target_min"]),
                (self.spin_water_interval, wp["water_interval_min"]),
                (self.spin_water_goal, wp["water_goal_cups"]),
                (self.spin_water_ml, wp["water_cup_ml"]),
                (self.spin_eye_interval, wp["eye_interval_min"]),
                (self.spin_eye_rest, wp["eye_rest_sec"]),
            ):
                if not sp.hasFocus() and sp.value() != int(val):
                    sp.blockSignals(True)
                    sp.setValue(int(val))
                    sp.blockSignals(False)
            if not self.offwork_time_edit.hasFocus() and self.offwork_time_edit.text() != wp["offwork_time"]:
                self.offwork_time_edit.setText(wp["offwork_time"])

        self._sync_chk(self.chk_wander, getattr(pet, "wander_on", True))
        self._sync_chk(self.chk_follow, getattr(pet, "follow_on", False))
        self._sync_chk(self.chk_physics, getattr(pet, "physics_on", True))
        self._sync_chk(self.chk_click_through, getattr(pet, "click_through_on", False))
        self._sync_chk(self.chk_yield_ctrl, getattr(pet, "yield_ctrl_on", True))
        self._sync_chk(self.chk_peak_hours_bar, getattr(pet, "peak_hours_bar_on", True))
        self._sync_news_badge(news_unseen)
        self._sync_chk(self.chk_qalert, getattr(pet, "quota_alerts_on", True))
        self._sync_chk(self.chk_ambient, getattr(pet, "ambient_on", True))
        sit_on = bool(w.prefs["sit_enabled"]) if w is not None else bool(getattr(pet, "sit_reminder_on", True))
        self._sync_chk(self.chk_sit, sit_on)
        self._sync_chk(self.chk_sound, getattr(pet, "sound_on", False))
        self._sync_chk(self.chk_toast, getattr(pet, "toast_on", False))
        self._sync_chk(self.chk_webhook, getattr(pet, "webhook_on", False))
        wh_url = str(getattr(pet, "webhook_url", "") or "")
        if not self.webhook_url_edit.hasFocus() and self.webhook_url_edit.text() != wh_url:
            self.webhook_url_edit.setText(wh_url)
        self._sync_chk(self.chk_dnd, getattr(pet, "dnd", False))
        self._sync_chk(self.chk_quiet_hours, getattr(pet, "quiet_hours_on", False))
        self._sync_combo(self.quiet_start_cb, int(getattr(pet, "quiet_start_hour", 23)) % 24)
        self._sync_combo(self.quiet_end_cb, int(getattr(pet, "quiet_end_hour", 8)) % 24)
        self._sync_combo(self.dialogue_cb, str(getattr(pet, "dialogue_pack", "default") or "default"))
        sd = str(getattr(pet, "sound_done_path", "") or "")
        sw = str(getattr(pet, "sound_waiting_path", "") or "")
        self._set_text(self.sound_done_lab, clip(os.path.basename(sd), 16) if sd else "系统默认")
        self._set_text(self.sound_wait_lab, clip(os.path.basename(sw), 16) if sw else "系统默认")

        # 快捷键状态同步
        self._sync_combo(self.boss_key_cb, str(getattr(pet, "boss_key", "") or ""))
        self._sync_combo(self.dnd_key_cb, str(getattr(pet, "dnd_key", "") or ""))
        self._sync_combo(self.pet_hide_key_cb, str(getattr(pet, "pet_hide_key", "") or ""))
        self._sync_combo(self.theme_key_cb, str(getattr(pet, "theme_key", "") or ""))
        self._sync_combo(self.click_through_key_cb, str(getattr(pet, "click_through_key", "") or ""))
        hk_fn = getattr(pet, "hotkey_status", None)
        if callable(hk_fn):
            notes = []
            for label, kind in (("老板键", "boss"), ("勿扰键", "dnd"), ("仅藏桌宠", "pet_hide"),
                                ("切主题", "theme"), ("鼠标穿透", "click_through")):
                info = hk_fn(kind)
                if not info.get("spec"):
                    continue
                if info.get("ok"):
                    notes.append(f"🟢 {label} {info['spec']} 已生效")
                elif info.get("error"):
                    notes.append(f"⚠ {label} {info['spec']}：{info['error']}")
            self._set_text(
                self.hotkey_status_label,
                " · ".join(notes) if notes else "快捷键当前已关闭；下拉选择组合键即可立即生效",
            )

        focus_on = bool(getattr(pet, "focus_on", False))
        self._sync_combo(self.focus_cb, int(getattr(pet, "focus_minutes", 25)) if focus_on else 0)
        left_fn = getattr(pet, "focus_left_text", None)
        self._set_text(self.focus_status, left_fn().strip("（）") if (focus_on and callable(left_fn)) else "")

        self._sync_chk(self.chk_codex, getattr(pet, "codex_on", True))
        self._sync_chk(self.chk_approvals, getattr(pet, "approvals_on", True))
        aw_fn = getattr(pet, "autowake_enabled", None)
        self._sync_chk(self.chk_autowake, aw_fn() if callable(aw_fn) else True)
        self._sync_chk(self.chk_fetch, getattr(pet, "fetch_quota_on", True))
        self._sync_chk(self.chk_cli_fb, getattr(pet, "cli_fallback_on", True))
        sync_running = bool(getattr(pet, "sync", None) and pet.sync.running)
        self._sync_chk(self.chk_sync, sync_running)
        self._set_enabled(self.sync_info_btn, sync_running)
        self._set_enabled(self.sync_rot_btn, sync_running)
        self._sync_combo(self.wait_cb, int(getattr(pet, "approval_wait", 120)))
        self._sync_combo(self.clean_cb, int(getattr(pet, "idle_cleanup_min", 30)))

        boot_fn = getattr(pet, "autostart_enabled", None)
        self._sync_chk(self.chk_boot, boot_fn() if callable(boot_fn) else False)

        avail = getattr(pet, "_available_update", None)
        if avail and avail.get("has_update"):
            tag = avail.get("tag") or f"v{avail.get('latest', '')}"
            self._set_text(self.update_btn, f"⬆ 更新 {tag}")
            if self.update_btn.objectName() != "primary":
                self.update_btn.setObjectName("primary")
                self.update_btn.style().unpolish(self.update_btn)
                self.update_btn.style().polish(self.update_btn)
        else:
            self._set_text(self.update_btn, "⬆ 检查更新")
            if self.update_btn.objectName() != "smallBtn":
                self.update_btn.setObjectName("smallBtn")
                self.update_btn.style().unpolish(self.update_btn)
                self.update_btn.style().polish(self.update_btn)

        upd_msg = getattr(pet, "_update_status_text", "")
        upd_busy = bool(getattr(pet, "_updater", None) and pet._updater.is_busy())
        if upd_msg:
            self.set_update_status(upd_msg, busy=upd_busy)

    def _refresh_strip_order(self, strip):
        """渲染顶部余额栏的可视化拖拽排序与显隐列表。"""
        if strip is None or not hasattr(strip, "ordered_active_providers"):
            self.strip_order_wrap.hide()
            self.strip_off_note.show()
            return
        items = strip.ordered_active_providers()
        show_box = bool(strip.prefs.enabled and items)
        self.strip_order_wrap.setVisible(show_box)
        self.strip_off_note.setVisible(not show_box)
        if not show_box:
            return
        dark = is_dark_theme(get_theme())
        sig = (dark, tuple((pid, getattr(p, "kind", ""), getattr(p, "name", pid), bool(vis)) for pid, p, vis in items))
        if sig == self._strip_order_sig:
            return
        self._strip_order_sig = sig
        from . import brand_icons
        rows = []
        for pid, p, vis in items:
            short = (getattr(p, "name", "") or pid).replace(" (AG)", "").strip()
            kind = getattr(p, "kind", "") or pid
            icon = brand_icons.brand_qicon(kind=kind, size=16, name=short, dark=dark)
            label = f"⠿  {clip(short, 18)}"
            rows.append((pid, label, icon, bool(vis)))
        self.strip_order_list.populate(rows)
        _sync_parent_scroll(self.strip_order_wrap)

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            for url in event.mimeData().urls():
                if url.isLocalFile():
                    event.acceptProposedAction()
                    return
        super().dragEnterEvent(event)

    def dropEvent(self, event):
        if event.mimeData().hasUrls():
            fn = getattr(self.pet, "import_dropped_path", None)
            if callable(fn):
                for url in event.mimeData().urls():
                    if url.isLocalFile():
                        fn(url.toLocalFile())
                        self.refresh()
                        event.acceptProposedAction()
                        return
        super().dropEvent(event)

    def _refresh_skin_slots(self, anim, cur_skin):
        """把当前皮肤的 9 个动作缩略图画到 3×3 按钮上（按文件 mtime 缓存，无多余磁盘 IO）。"""
        if not anim or not hasattr(anim, "resolve_path"):
            return
        import os
        sharp = bool(getattr(self.pet, "pixel_sharp", True))
        paths = {}
        mtimes = []
        for fname in self.skin_slot_btns:
            p = anim.resolve_path(fname)
            paths[fname] = p
            try:
                mt = os.path.getmtime(p) if p else 0
            except OSError:
                mt = 0
            mtimes.append((fname, p, mt))
        sig = (cur_skin, sharp, tuple(mtimes))
        if sig == self._slot_sig:
            return
        self._slot_sig = sig
        mode = Qt.FastTransformation if sharp else Qt.SmoothTransformation
        for fname, btn in self.skin_slot_btns.items():
            p = paths.get(fname)
            if not p:
                btn.setIcon(QIcon())
                continue
            pix = QPixmap(p)
            if not pix.isNull():
                thumb = pix.scaled(40, 40, Qt.KeepAspectRatio, mode)
                btn.setIcon(QIcon(thumb))


class UsagePanel(QWidget):
    def __init__(self, hub, pet):
        super().__init__(None)
        self.hub = hub
        self.pet = pet
        self._bound_providers = []
        self._moved_manually = False
        self._provider_pid = ""          # 外部来源单页模式下当前选中的 pid
        self._home_pos = None            # 首页想待的位置；内容变高被屏幕边挤开后，变矮了还能回来
        self._from_settings = False      # 这一页是从设置点进来的，返回时回设置
        self._scroll_areas = []
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.Tool | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setWindowTitle("Usage Pet · AI 用量面板")
        self.setStyleSheet(panel_qss())
        self.setMinimumSize(360, 480)
        self.info = SysInfo(cpu_fallback=lambda: getattr(pet.ambient, "cpu_percent", None))
        self.provider = str(pet.settings.value('panel_provider', 'claude'))
        if self.provider not in ('claude', 'codex'):
            self.provider = 'claude'
        self.sections = {p: str(pet.settings.value('panel_section_' + p, 'quota')) for p in ('claude', 'codex')}
        self.section = 'quota'

        outer = QVBoxLayout(self)
        if is_glass_theme():
            outer.setContentsMargins(0, 0, 0, 0)
        else:
            outer.setContentsMargins(14, 14, 14, 14)
        self._outer_lay = outer
        card = QFrame()
        card.setObjectName("card")
        outer.addWidget(card)
        self.card = card          # 阴影在 paintEvent 里自己画：阴影特效套在滚动区外面会把背景画成黑的
        lay = QVBoxLayout(card)
        lay.setContentsMargins(16, 12, 10, 12)
        lay.setSpacing(8)

        self.head_wrap = QWidget()
        self.head_wrap.setAutoFillBackground(False)
        top = QHBoxLayout(self.head_wrap)
        top.setContentsMargins(0, 0, 0, 0)
        top.setSpacing(2)
        self.back_button = self._icon_button("‹ 返回", "返回上一页", self.go_back)
        top.addWidget(self.back_button)
        self.title_label = make_label("", "title")
        top.addWidget(self.title_label)
        self.plan = make_label("", "chip")
        self.plan.hide()
        top.addWidget(self.plan)
        top.addStretch(1)
        self.settings_button = self._icon_button("⚙", "设置", self.show_settings)
        top.addWidget(self.settings_button)
        self.mode_button = self._icon_button("大窗", "切换大窗口 / 小卡片", self.toggle_panel_mode)
        top.addWidget(self.mode_button)
        top.addWidget(self._icon_button("↻", "刷新", self._refresh_now))
        top.addWidget(self._icon_button("×", "关闭（Esc）", self.hide))
        lay.addWidget(self.head_wrap)

        # ---- 统计 / 同步 / 电脑：设置「更多」里的同一项，进来以后横着切 ----
        self.nav_wrap = QWidget()
        self.nav_wrap.setAutoFillBackground(False)
        nav_row = QHBoxLayout(self.nav_wrap)
        nav_row.setContentsMargins(0, 0, 0, 0)
        nav_row.setSpacing(4)

        def _nav_chip(label, slot):
            b = QPushButton(label)
            b.setObjectName("navChip")
            b.setCheckable(True)
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda _=False: self._keep_back(slot))
            nav_row.addWidget(b, 1)
            return b

        self.dashboard_button = _nav_chip("统计", self.show_dashboard)
        self.devices_button = _nav_chip("同步", self.show_devices)
        self.system_button = _nav_chip("电脑", self.show_system)
        lay.addWidget(self.nav_wrap)

        self.tabs_bar = QWidget()
        self.tabs_bar.setAutoFillBackground(False)
        tabs = QHBoxLayout(self.tabs_bar)
        tabs.setContentsMargins(0, 0, 0, 0)
        tabs.setSpacing(4)
        self.tabs = QButtonGroup(self)
        for i, text in enumerate(("额度", "会话", "统计")):
            btn = QPushButton(text)
            btn.setObjectName("tab")
            btn.setCheckable(True)
            btn.setChecked(i == 0)
            btn.setCursor(Qt.PointingHandCursor)
            self.tabs.addButton(btn, i)
            tabs.addWidget(btn, 1)
        self.tabs.idClicked.connect(self._switch)
        lay.addWidget(self.tabs_bar)

        self.stack = QStackedWidget()
        self.page_keys = [('claude', 'quota'), ('claude', 'sessions'), ('claude', 'stats'),
                          ('codex', 'quota'), ('codex', 'sessions'), ('codex', 'stats'), ('system', 'system'),
                          ('devices', 'devices'), ('providers', 'providers'), ('settings', 'settings'),
                          ('overview', 'overview'), ('dashboard', 'dashboard'), ('wellness', 'wellness')]
        self.settings_page = SettingsPage(
            pet, on_toggle_mode=self.set_panel_mode,
            on_open_providers=lambda: self._open_from_settings(lambda: self.show_providers("")),
            on_open_page=self._open_settings_page,
        )
        self.settings_page.section_changed.connect(self._sync_chrome)
        self.devices_page = DevicesPage(hub, pet)
        self.overview_page = OverviewPage(
            pet, self.open_provider_from_overview,
            on_manage=lambda: self.show_providers(""),
        )
        self.overview_page.layout_changed.connect(self._fit_home)
        self.dashboard_page = UnifiedStatsPage(hub, pet)
        self.providers_page = ProvidersPage(pet, on_focus_lost=lambda: self._keep_back(lambda: self.show_providers("")))
        self.wellness_page = WellnessPage(
            pet,
            on_open_settings=lambda: (self.show_settings(), self.settings_page.select_section("wellness")),
        )
        self.pages = [QuotaPage(hub, pet), SessionsPage(pet, 'claude'), StatsPage(hub, pet),
                      CodexPage(pet), SessionsPage(pet, 'codex'), CodexStatsPage(pet.codex, pet), SystemPage(self.info),
                      self.devices_page, self.providers_page, self.settings_page, self.overview_page,
                      self.dashboard_page, self.wellness_page]
        for page in self.pages:
            if page is self.settings_page:
                # SettingsPage 自带左侧固定导航/顶部胶囊 + 右侧独立滚动区，直接放进 stack 避免双层滚动条
                page.setAutoFillBackground(False)
                self._scroll_areas.append(page.content_scroll)
                page.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored)
                self.stack.addWidget(page)
                continue
            scroll = _FitScrollArea()
            scroll.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored)     # 别的页再高也不撑大首页
            scroll.setWidgetResizable(True)
            scroll.setFrameShape(QFrame.NoFrame)
            scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
            scroll.viewport().setAutoFillBackground(False)
            page.setAutoFillBackground(False)
            holder = QWidget()
            holder.setObjectName("holder")
            holder.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
            hl = QVBoxLayout(holder)
            hl.setContentsMargins(0, 0, 6, 0)
            hl.addWidget(page)
            scroll.setWidget(holder)
            # setWidget 会强制给内容涂底色，透明窗口里就成了一块黑，这里关掉
            holder.setAutoFillBackground(False)
            scroll.viewport().setAutoFillBackground(False)
            scroll.viewport().setStyleSheet("QWidget#qt_scrollarea_viewport { background: transparent; }")
            self._scroll_areas.append(scroll)
            self.stack.addWidget(scroll)
        lay.addWidget(self.stack, 1)

        # Windows 上 Qt.Tool 无边框窗口从浏览器切回时，点子输入框可能不自动激活键盘焦点：显式激活窗口
        for cls in (QLineEdit, QPlainTextEdit, QDoubleSpinBox, QSpinBox):
            for inp in self.findChildren(cls):
                inp.installEventFilter(self)

        self.home_foot = QWidget()
        self.home_foot.setAutoFillBackground(False)
        home_row = QHBoxLayout(self.home_foot)
        home_row.setContentsMargins(10, 0, 0, 0)
        home_row.setSpacing(2)
        self.today_button = QPushButton("")
        self.today_button.setObjectName("linkBtn")
        self.today_button.setToolTip("打开统计")
        self.today_button.setCursor(Qt.PointingHandCursor)
        self.today_button.clicked.connect(lambda _=False: self.show_dashboard())
        home_row.addWidget(self.today_button)
        home_row.addStretch(1)
        self.home_settings_button = self._icon_button("⚙", "设置", self.show_settings)
        home_row.addWidget(self.home_settings_button)
        home_row.addWidget(self._icon_button("×", "关闭（Esc）", self.hide))
        lay.addWidget(self.home_foot)

        self.foot_wrap = QWidget()
        self.foot_wrap.setAutoFillBackground(False)
        foot = QHBoxLayout(self.foot_wrap)
        foot.setContentsMargins(0, 0, 0, 0)
        foot.setSpacing(4)
        self.status = make_label("", "tiny", wrap=True)
        foot.addWidget(self.status, 1)
        grip = QSizeGrip(card)
        grip.setFixedSize(14, 14)
        grip.setToolTip("拖动调整面板大小")
        foot.addWidget(grip, 0, Qt.AlignRight | Qt.AlignBottom)
        lay.addWidget(self.foot_wrap)

        self._switching_mode = False
        saved_mode = str(pet.settings.value("panel_mode", "compact") or "compact")
        self.panel_mode = "wide" if saved_mode == "wide" else "compact"
        self._was_home = None
        self._auto_size = QSize()
        self._drag = None
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.refresh)
        hub.quota_changed.connect(self._on_data)
        if hasattr(hub, "prices_changed"):
            hub.prices_changed.connect(self._on_data)
        hub.local_changed.connect(self._on_data)
        hub.remote_changed.connect(self._on_data)
        pet.codex.quota_changed.connect(self._on_data)
        pet.codex.status_changed.connect(self._on_data)
        pet.codex.stats_changed.connect(self._on_data)
        self.bind_providers()
        self.show_home()
        avail = getattr(pet, "_available_update", None)
        if avail and avail.get("has_update"):
            self.set_update_badge(True, avail.get("tag") or f"v{avail.get('latest', '')}")

    def eventFilter(self, obj, event):
        if event.type() == QEvent.MouseButtonPress and not self.isActiveWindow():
            self.activateWindow()
            self.raise_()
        return super().eventFilter(obj, event)

    def _screen_area(self):
        screen = QGuiApplication.screenAt(self.frameGeometry().center()) or QGuiApplication.primaryScreen()
        return screen.availableGeometry() if screen is not None else QRect(0, 0, 1280, 800)

    def _wide_bounds(self, area):
        max_w = max(780, min(1600, area.width() - 40))
        max_h = max(560, min(900, area.height() - 40))
        def_w = max(780, min(1120, int(area.width() * 0.80), max_w))
        def_h = max(560, min(720, int(area.height() * 0.82), max_h))
        return def_w, def_h, max_w, max_h

    def _is_home(self):
        return self.section == "overview"

    @staticmethod
    def _area_at(pos):
        """面板左上角放在 pos 时落在哪块屏幕，返回那块屏的可用区域；都不在就取最近的。"""
        pt = pos + QPoint(HOME_W // 2, 20)

        def distance(screen):
            g = screen.geometry()
            return (max(g.left() - pt.x(), 0, pt.x() - g.right()) + max(g.top() - pt.y(), 0, pt.y() - g.bottom()))

        return min(QGuiApplication.screens(), key=distance).availableGeometry()

    def _move_inside(self, pos):
        """挪到 pos，卡片超出屏幕的部分收回来。四周的阴影可以出屏，换主题时卡片才不会跳。"""
        pad = self._outer_lay.contentsMargins().left()
        area = self._area_at(pos).adjusted(-pad, -pad, pad, pad)
        x = max(area.left(), min(pos.x(), area.right() - self.width()))
        y = max(area.top(), min(pos.y(), area.bottom() - self.height()))
        self.move(int(x), int(y))

    def _resize_auto(self, w, h):
        """程序自己改的大小，不当成用户拖出来的去保存（Windows 上尺寸事件可能晚到）。"""
        self._auto_size = QSize(int(w), int(h))
        self.resize(self._auto_size)

    def _shadow_trim(self):
        """小窗大小按带阴影的主题来记；玻璃主题四周不留白，窗口要小这么多，卡片才一样大。"""
        return 28 - 2 * self._outer_lay.contentsMargins().left()

    def _fit_home(self):
        """首页的窗口跟着清单走：有几行就多高，超过屏幕才出滚动条。"""
        if not self._is_home():
            return
        lay = self.card.layout()
        outer, inner = self._outer_lay.contentsMargins(), lay.contentsMargins()
        frame = self.card.height() - self.card.contentsRect().height()
        page = self.overview_page
        width = HOME_W - frame - inner.left() - inner.right() - 6
        plan = page.layout()
        plan.activate()
        body = plan.heightForWidth(width) if plan.hasHeightForWidth() else plan.sizeHint().height()
        height = (body + self.home_foot.sizeHint().height() + lay.spacing() + frame
                  + inner.top() + inner.bottom() + outer.top() + outer.bottom())
        area = self._area_at(self._home_pos) if self._home_pos is not None else self._screen_area()
        height = min(height, area.height() - 40)
        self._switching_mode = True
        try:
            self.setMinimumSize(300, 100)
            self._resize_auto(HOME_W + outer.left() + outer.right(), int(height))
        finally:
            self._switching_mode = False
        if self._home_pos is not None:
            self._move_inside(self._home_pos)

    def _apply_mode_size(self, reposition=False):
        if self._is_home():
            self._fit_home()
            self._sync_responsive()
            return
        area = self._screen_area()
        self._switching_mode = True
        try:
            if self.panel_mode == "wide":
                def_w, def_h, max_w, max_h = self._wide_bounds(area)
                w = int(self.pet.settings.value("panel_wide_w", def_w) or def_w)
                h = int(self.pet.settings.value("panel_wide_h", def_h) or def_h)
                w = max(780, min(w, max_w))
                h = max(560, min(h, max_h))
                self._resize_auto(w, h)
                self.mode_button.setText("小窗")
                self.mode_button.setToolTip("切回小卡片模式")
                if reposition:
                    sx = self.pet.settings.value("panel_wide_x", None)
                    sy = self.pet.settings.value("panel_wide_y", None)
                    placed = False
                    if sx is not None and sy is not None:
                        try:
                            px, py = int(sx), int(sy)
                            scr = QGuiApplication.screenAt(QPoint(px + 40, py + 40))
                            if scr is not None:
                                sa = scr.availableGeometry()
                                px = max(sa.left(), min(px, sa.right() - w))
                                py = max(sa.top(), min(py, sa.bottom() - h))
                                self.move(px, py)
                                placed = True
                        except (TypeError, ValueError):
                            pass
                    if not placed:
                        cx = area.left() + max(0, (area.width() - w) // 2)
                        cy = area.top() + max(0, (area.height() - h) // 2)
                        self.move(int(cx), int(cy))
            else:
                trim = self._shadow_trim()
                pw = max(360, min(640, int(self.pet.settings.value("panel_w", 412) or 412))) - trim
                ph = max(480, min(area.height() - 20, int(self.pet.settings.value("panel_h", 640) or 640))) - trim
                self.setMinimumSize(300, 100)
                self._resize_auto(pw, ph)
                if self._home_pos is not None:
                    self._move_inside(self._home_pos)
                self.mode_button.setText("大窗")
                self.mode_button.setToolTip("切换大窗口")
                if reposition:
                    sx = self.pet.settings.value("panel_x", None)
                    sy = self.pet.settings.value("panel_y", None)
                    if sx is not None and sy is not None:
                        try:
                            px, py = int(sx), int(sy)
                            scr = QGuiApplication.screenAt(QPoint(px + 40, py + 40))
                            if scr is not None:
                                sa = scr.availableGeometry()
                                self.move(max(sa.left(), min(px, sa.right() - pw)),
                                          max(sa.top(), min(py, sa.bottom() - ph)))
                        except (TypeError, ValueError):
                            pass
            trim = 0 if self.panel_mode == "wide" else self._shadow_trim()
            self.setMinimumSize(360 - trim, 480 - trim)     # 放在改大小之后，免得先被撑到最小尺寸又被记下来
        finally:
            self._switching_mode = False
        self._sync_responsive()

    def _sync_responsive(self):
        trim = 0 if self.panel_mode == "wide" else self._shadow_trim()
        wide = self.width() + trim >= 640       # 按卡片大小判断，换到玻璃主题布局不变
        for page in getattr(self, "pages", ()):
            fn = getattr(page, "set_wide", None)
            if callable(fn):
                fn(wide)
        if hasattr(self, "settings_page"):
            self.settings_page.set_wide(wide)
        if hasattr(self, "dashboard_page"):
            self.dashboard_page.set_wide(wide)
        self._sync_scroll_widths()

    def set_panel_mode(self, mode):
        target = "wide" if str(mode) == "wide" else "compact"
        if target == self.panel_mode:
            return
        self.panel_mode = target
        self.pet.settings.setValue("panel_mode", target)
        self._apply_mode_size(reposition=True)
        self.refresh()
        QTimer.singleShot(0, self._sync_scroll_widths)

    def toggle_panel_mode(self):
        self.set_panel_mode("compact" if self.panel_mode == "wide" else "wide")

    def _sync_scroll_widths(self):
        for sc in self._scroll_areas:
            sc.sync_width()

    def set_update_badge(self, has_update, tag="", has_news=False):
        show_dot = bool(has_update or has_news)
        if has_update and tag:
            tip = f"发现新版本 {tag} · 点击查看并更新"
        elif has_news:
            tip = "有未读新功能亮点 · 点击查看"
        else:
            tip = "设置"
        for btn in (self.settings_button, self.home_settings_button):
            btn.setText("⚙•" if show_dot else "⚙")
            btn.setToolTip(tip)
            btn.setProperty("hasUpdate", show_dot)
            btn.style().unpolish(btn)
            btn.style().polish(btn)
        self.settings_page.set_home_badge(show_dot)

    def _sync_outer_margin(self, glass):
        """玻璃主题不画阴影，四周不留白。记着的位置跟着挪，卡片本身在屏幕上不动。"""
        new, old = 0 if glass else 14, self._outer_lay.contentsMargins().left()
        if new == old:
            return
        self._outer_lay.setContentsMargins(new, new, new, new)
        shift = QPoint(old - new, old - new)
        if self._home_pos is not None:
            self._home_pos += shift
        if self._auto_size.isValid() and self.panel_mode != "wide" and not self._is_home():
            if self._home_pos is None:
                self._home_pos = self.pos() + shift
            self._apply_mode_size()             # 停在设置等小窗页时，窗口也跟着挪、跟着改大小

    def _sync_win_glass(self):
        t = get_theme()
        glass = is_glass_theme(t)
        self._sync_outer_margin(glass)
        if not self.isVisible():
            return
        try:
            if glass:
                dpr = self.devicePixelRatioF() or 1.0
                rect = (0, 0, int(self.width() * dpr), int(self.height() * dpr))
                winutil.apply_glass_effect(int(self.winId()), t, rect=rect, radius=int(8 * dpr))
            else:
                winutil.apply_glass_effect(int(self.winId()), "none")
        except Exception:
            pass

    def apply_theme(self, theme=None):
        t = theme or get_theme()
        self._sync_outer_margin(is_glass_theme(t))
        self.setStyleSheet(panel_qss(t))
        # 主题切换时刷新单色官方图标（OpenAI / Copilot / Cursor / Kimi 在深色下用反白版、浅色下用深黑版）
        from . import brand_icons
        if hasattr(self, "providers_page"):
            pp = self.providers_page
            pp.codex_on.setIcon(brand_icons.brand_qicon("codex", 15))
            pp.ag_on.setIcon(brand_icons.brand_qicon("gemini", 15))
            pp.ds_on.setIcon(brand_icons.brand_qicon("deepseek", 15))
            pp.cp_on.setIcon(brand_icons.brand_qicon("copilot", 15))
            pp.cp_box.toggle_btn.setIcon(brand_icons.brand_qicon("copilot", 14))
            pp._sig = None
            pp._custom_list_sig = None
            if self.section == "providers":
                pp.refresh()
        if hasattr(self, "overview_page"):
            self.overview_page._sig = None
            if self.section == "overview":
                self.overview_page.refresh()
        if hasattr(self, "settings_page"):
            self.settings_page.refresh()
        if hasattr(self, "dashboard_page"):
            self.dashboard_page._sig = None
            if self.section == "dashboard":
                self.dashboard_page.refresh()
        self._sync_scroll_widths()
        QTimer.singleShot(0, self._sync_scroll_widths)
        self._sync_win_glass()
        QTimer.singleShot(0, self._sync_win_glass)
        self.update()

    def bind_providers(self):
        for p in self._bound_providers:
            try:
                p.changed.disconnect(self._on_data)
            except (RuntimeError, TypeError):
                pass
        self._bound_providers = []
        for p in getattr(self.pet, "providers", {}).values():
            if p.kind in ("claude", "codex"):
                continue
            try:
                p.changed.connect(self._on_data)
                self._bound_providers.append(p)
            except Exception:
                pass

    def _icon_button(self, text, tip, slot):
        btn = QPushButton(text)
        btn.setObjectName("icon")
        btn.setToolTip(tip)
        btn.setCursor(Qt.PointingHandCursor)
        btn.clicked.connect(lambda _=False: slot())
        return btn

    def _refresh_now(self):
        if self.section == "settings":
            self.settings_page.refresh()
            self.status.setText("设置已同步")
            return
        if self.section == "wellness":
            if hasattr(self, "wellness_page"):
                self.wellness_page.refresh()
            self.status.setText("日常数据已刷新")
            return
        if self.section == "system":
            if hasattr(self, "info") and hasattr(self.info, "sample"):
                try:
                    self.info.sample()
                except Exception:
                    pass
            self.refresh()
            self.status.setText("硬件状态已刷新")
            return
        if self.section == "devices":
            self.refresh()
            self.status.setText("同步状态已刷新")
            return
        if not bool(getattr(self.pet, "ai_mode_on", True)):
            self.refresh()
            self.status.setText("已刷新")
            return
        if self.section == "dashboard":
            self.dashboard_page._sig = None
            self.dashboard_page.refresh()
            self.status.setText("统计已刷新")
            return
        if self.section == "overview":
            for p in getattr(self.pet, "providers", {}).values():
                try:
                    p.refresh(force=True)
                except Exception:
                    pass
            self.overview_page._sig = None
            self.overview_page.refresh()
            self.status.setText("正在刷新全部 AI 额度…")
            return
        if self.section == "providers":
            if self._provider_pid and self._provider_pid in getattr(self.pet, "providers", {}):
                self.pet.providers[self._provider_pid].refresh(force=True)
                self.status.setText("正在刷新…")
                return
            count = 0
            for p in getattr(self.pet, "providers", {}).values():
                if p.kind not in ("claude", "codex"):
                    p.refresh(force=True)
                    count += 1
            self.status.setText(f"正在刷新 {count} 个来源…" if count else "暂无其它来源")
            return
        (self.pet.codex if self.provider == 'codex' else self.hub).refresh_quota(force=True)
        self.status.setText("正在刷新…")

    def _switch(self, idx):
        self.navigate(self.provider, ('quota', 'sessions', 'stats')[idx])

    def select_provider(self, provider):
        if provider == 'codex' and not bool(getattr(self.pet, "codex_on", True)):
            provider = 'claude'
        section = self.sections.get(provider, 'quota')
        self.navigate(provider, section if section in ('quota', 'sessions', 'stats') else 'quota')

    def navigate(self, provider, section):
        if (provider, section) not in self.page_keys:
            return
        self.provider, self.section = provider, section
        self._provider_pid = ""
        self.sections[provider] = section
        self.pet.settings.setValue('panel_provider', provider)
        self.pet.settings.setValue('panel_section_' + provider, section)
        self.tabs.button(('quota', 'sessions', 'stats').index(section)).setChecked(True)
        self.stack.setCurrentIndex(self.page_keys.index((provider, section)))
        self._from_settings = False
        self._sync_chrome()
        self.info.set_active(False)
        self.refresh()

    _TITLES = {"dashboard": "统计", "wellness": "日常", "system": "电脑", "devices": "同步",
               "providers": "AI 平台", "settings": "设置"}
    _NAV_SECTIONS = ("dashboard", "devices", "system")

    def _title(self):
        if self.section in ('quota', 'sessions', 'stats'):
            return self.provider.capitalize()
        if self.section == "providers" and self._provider_pid:
            p = getattr(self.pet, "providers", {}).get(self._provider_pid)
            if p is not None:
                return _clean_name(getattr(p, "name", "") or self._provider_pid)
        if self.section == "settings":
            key = self.settings_page._current_section
            if key != "home":
                full = next((label for k, label, _short in self.settings_page.SECTIONS if k == key), "")
                return full.split(" ", 1)[-1] or "设置"
        return self._TITLES.get(self.section, "")

    def _root_section(self):
        """返回的尽头：平时是额度清单，纯桌宠模式是「日常」。"""
        return "overview" if bool(getattr(self.pet, "ai_mode_on", True)) else "wellness"

    def _sync_chrome(self, _=None):
        """按当前页决定显示哪些外框：首页只有清单和页脚，其余页有返回、标题和自己的标签。"""
        home, ai_on = self._is_home(), self._root_section() == "overview"
        root = self.section == self._root_section()
        self.head_wrap.setVisible(not home)
        self.foot_wrap.setVisible(not home)
        self.home_foot.setVisible(home)
        self.back_button.setVisible(not root)
        self.settings_button.setVisible(root and not home)
        self.title_label.setText(self._title())
        self.tabs_bar.setVisible(self.section in ('quota', 'sessions', 'stats'))
        self.nav_wrap.setVisible(ai_on and self.section in self._NAV_SECTIONS)
        for key, btn in (("dashboard", self.dashboard_button), ("devices", self.devices_button),
                         ("system", self.system_button)):
            btn.setChecked(self.section == key)
        if self._was_home != home:
            self._was_home = home
            self._apply_mode_size(reposition=self.panel_mode == "wide" and self.isVisible())

    def go_back(self):
        if self.section == "settings" and self.settings_page._current_section != "home":
            self.settings_page.select_section("home")
        elif self._from_settings and self.section != "settings":
            self._show_extra("settings")
        else:
            self.show_home()

    def _open_from_settings(self, slot):
        slot()
        self._from_settings = True

    def _keep_back(self, slot):
        """同一组里横着切换时，返回的去处不变。"""
        back = self._from_settings
        slot()
        self._from_settings = back

    def _open_settings_page(self, key):
        if key == "dashboard" and self._root_section() != "overview":
            key = "system"
        self._open_from_settings({"wellness": self.show_wellness, "system": self.show_system}.get(
            key, self.show_dashboard))

    def sync_ai_mode(self):
        """AI 额度模式开关变了：首页在额度清单和「日常」之间换。"""
        ai_on = bool(getattr(self.pet, "ai_mode_on", True))
        if (ai_on and self.section == "wellness") or (not ai_on and self.section not in ("wellness", "system", "settings")):
            self.show_home()
        if hasattr(self, "settings_page"):
            self.settings_page.refresh()
        self._sync_chrome()

    def _show_extra(self, key):
        self.section = key
        self.tabs.setExclusive(False)
        for b in self.tabs.buttons():
            b.setChecked(False)
        self.tabs.setExclusive(True)
        self.stack.setCurrentIndex(self.page_keys.index((key, key)))
        self._from_settings = False
        self._sync_chrome()
        self.info.set_active(self.isVisible() and key == 'system')
        self.refresh()
        QTimer.singleShot(0, self._sync_scroll_widths)

    def show_home(self, expand=None):
        """回到首页。expand 是要展开的那一家，None 表示保持原样。"""
        if self._root_section() == "wellness":
            self.show_wellness()
            return
        self.show_overview()
        if expand is not None:
            self.overview_page.expand(expand)

    def is_showing_provider(self, pid):
        return self._is_home() and self.overview_page.expanded_pid == pid

    def show_overview(self):
        self._provider_pid = ""
        self.overview_page._sig = None
        self._show_extra('overview')
        self.overview_page.refresh()

    def show_dashboard(self):
        self._provider_pid = ""
        self.dashboard_page._sig = None
        self._show_extra('dashboard')

    def show_wellness(self):
        self._provider_pid = ""
        self._show_extra('wellness')

    def open_provider_from_overview(self, pid, panel_kind):
        if panel_kind in ("claude", "codex"):
            self.navigate(panel_kind, "quota")
        else:
            self.show_providers(pid)

    def show_system(self):
        self._provider_pid = ""
        self._show_extra('system')

    def show_devices(self):
        self._provider_pid = ""
        self._show_extra('devices')

    def show_providers(self, pid=""):
        self._provider_pid = pid or ""
        page = self.pages[self.page_keys.index(('providers', 'providers'))]
        page.focus(self._provider_pid)
        self._show_extra('providers')

    def show_settings(self, section=None):
        self._provider_pid = ""
        self.settings_page.select_section(section or "home")
        self._show_extra('settings')

    def show_tab(self, idx):
        # 保留老版本命令行里 pet.bat panel <数字> 的页码，也支持字符串名（如 'settings' / 'overview' / 'dashboard' / 'wellness'）。
        routes = {0: ('claude', 'quota'), 1: ('claude', 'stats'), 2: ('claude', 'sessions'),
                  4: ('codex', 'quota'), 5: ('codex', 'sessions'), 6: ('codex', 'stats')}
        if idx in (3, 'system'):
            self.show_system()
        elif idx in (7, 'devices'):
            self.show_devices()
        elif idx in (8, 'providers'):
            self.show_providers()
        elif idx in (9, 'settings'):
            self.show_settings()
        elif idx in (10, 'overview'):
            self.show_overview()
        elif idx in (11, 'dashboard', 'all_stats'):
            self.show_dashboard()
        elif idx in (12, 'wellness', 'daily'):
            self.show_wellness()
        elif idx in routes:
            self.navigate(*routes[idx])

    def _on_data(self):
        if self.isVisible():
            self.refresh()

    def refresh(self):
        if not self.isVisible():
            return
        ai_on = bool(getattr(self.pet, "ai_mode_on", True))
        codex_on = bool(getattr(self.pet, "codex_on", True))
        if ai_on:
            if not codex_on and self.provider == 'codex' and self.section in ('quota', 'sessions', 'stats'):
                self.navigate('claude', self.section)
                return
        elif self.section not in ('wellness', 'system', 'settings'):
            self.show_wellness()
            return
        q = (self.pet.codex.quota if self.provider == 'codex' else self.hub.quota) or {}
        plan = str(q.get("plan") or "").strip()
        self.plan.setText(plan.capitalize())
        self.plan.setVisible(ai_on and bool(plan) and self.section not in ('overview', 'dashboard', 'wellness', 'system', 'devices', 'providers', 'settings'))
        # 改文字时排版要分几步才稳定，中间那几帧卡片是压扁的，先不画，等排好再画
        self.stack.setUpdatesEnabled(False)
        try:
            self.pages[self.stack.currentIndex()].refresh()
        finally:
            QTimer.singleShot(SETTLE_MS, self._resume_painting)
        self.status.setText(self._status_text())
        if self._is_home():
            self.today_button.setText(self.overview_page.today_text())

    def _resume_painting(self):
        self.stack.setUpdatesEnabled(True)

    def _status_text(self):
        if self.section == 'wellness':
            return '纯本地健康记录 · 喝水 / 站立 / 专注 / 护眼 / 待办'
        if self.section == 'dashboard':
            return '全平台额度与用量整合 · Claude / Codex / Gemini / DeepSeek / 自定义'
        if self.section=='system':
            return '实时硬件监控'
        if self.section=='devices':
            return '局域网 / Tailscale 同步'
        if self.section=='providers':
            return '密钥仅存本机'
        if self.section=='settings':
            return f'v{APP_VERSION} · 改动即时生效'
        if self.provider == 'codex':
            local=self.pet.codex.local or {}
            return self.pet.codex.error or (self.pet.codex.quota_status() +
                                           ' · 统计 ' + fmt_ago(local.get('at')))
        bits = []
        q = self.hub.quota
        if q:
            src = str(self.hub.source_text() or "Anthropic").split("（")[0].strip()
            bits.append(f"{src} · {fmt_ago(q.get('fetched_at'))}")
        if self.hub.quota_error:
            bits.append(f"{self.hub.error_short()}：{self.hub.quota_error}")
        loc = self.hub.local or {}
        if loc.get("ready"):
            bits.append(f"记录 {fmt_ago(loc.get('at'))}")
        return " · ".join(bits)

    def show_beside(self, rect, side="top"):
        """贴着顶部条（或左右竖条）上的那一格打开，不记成用户自己摆的位置。"""
        self.overview_page.refresh()
        pad = self._outer_lay.contentsMargins().left()      # 四周留给阴影的空白不算距离
        width = HOME_W + 2 * pad
        if side == "left":
            pos = QPoint(rect.right() + 8 - pad, rect.top() - pad)
        elif side == "right":
            pos = QPoint(rect.left() - 8 + pad - width, rect.top() - pad)
        else:
            pos = QPoint(rect.center().x() - width // 2, rect.bottom() + 8 - pad)
        self._home_pos = pos            # 先定位置再算高度，高度要按条所在的那块屏来限
        self._fit_home()
        self._present()

    def show_near(self, rect):
        if self._is_home():
            self.overview_page.refresh()
            self._fit_home()
        is_wide = self.panel_mode == "wide" and not self._is_home()
        xk, yk = ("panel_wide_x", "panel_wide_y") if is_wide else ("panel_x", "panel_y")
        saved_x = self.pet.settings.value(xk, None)
        saved_y = self.pet.settings.value(yk, None)
        placed = False
        if saved_x is not None and saved_y is not None:
            try:
                sx, sy = int(saved_x), int(saved_y)
                scr = QGuiApplication.screenAt(QPoint(sx + 40, sy + 40))
                if scr is not None:
                    sa = scr.availableGeometry()
                    w, h = self.width(), self.height()
                    sx = max(sa.left(), min(sx, sa.right() - w))
                    sy = max(sa.top(), min(sy, sa.bottom() - h))
                    self.move(int(sx), int(sy))
                    placed = True
            except (TypeError, ValueError):
                pass
        if not placed:
            screen = QGuiApplication.screenAt(rect.center()) or QGuiApplication.primaryScreen()
            area = screen.availableGeometry() if screen is not None else self._screen_area()
            w, h = self.width(), self.height()
            if is_wide:
                x = area.left() + max(0, (area.width() - w) // 2)
                y = area.top() + max(0, (area.height() - h) // 2)
            else:
                x = rect.left() - w + 30
                if x < area.left():
                    x = rect.right() - 30
                x = max(area.left(), min(x, area.right() - w))
                y = max(area.top(), min(rect.bottom() - h + 20, area.bottom() - h))
            self.move(int(x), int(y))
        if not is_wide:
            self._home_pos = self.pos()
            self._fit_home()
        self._present()

    def _present(self):
        self.show()
        self.raise_()
        self.activateWindow()
        self.info.set_active(self.section == 'system')
        self._sync_responsive()
        self._sync_win_glass()
        QTimer.singleShot(0, self._sync_win_glass)
        self.refresh()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if not (getattr(self, "_switching_mode", False) or self._is_home() or event.size() == self._auto_size):
            if self.panel_mode == "wide":
                self.pet.settings.setValue("panel_wide_w", self.width())
                self.pet.settings.setValue("panel_wide_h", self.height())
            else:
                trim = self._shadow_trim()
                self.pet.settings.setValue("panel_w", self.width() + trim)
                self.pet.settings.setValue("panel_h", self.height() + trim)
        self._sync_responsive()
        self._sync_win_glass()

    def showEvent(self, event):
        super().showEvent(event)
        if not self.timer.isActive():
            self.timer.start(1000)

    def hideEvent(self, event):
        self._drag = None
        self.timer.stop()
        self.info.set_active(False)
        super().hideEvent(event)

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        p.setPen(Qt.NoPen)
        r = QRectF(self.card.geometry())
        pal = palette()
        rad = 8 if (pal.get("glass") and sys.platform.startswith("win")) else 18
        card_path = QPainterPath()
        card_path.addRoundedRect(r, rad, rad)

        # 关键：阴影只画在卡片外圈（严格镂空卡片内部），避免 12 层阴影叠加在半透明玻璃背后把玻璃涂成不透明黑底
        if not pal.get("glass"):
            outer_clip = QPainterPath()
            outer_clip.addRect(QRectF(self.rect()))
            p.save()
            p.setClipPath(outer_clip.subtracted(card_path))
            sh = pal["shadow"]
            for i in range(12, 0, -1):
                p.setBrush(QColor(*sh))
                p.drawRoundedRect(r.adjusted(-i, -i + 4, i, i + 4), 18 + i, 18 + i)
            p.restore()
        else:
            # iOS 液态玻璃通透折射高光 + 顶部镜面亮边
            p.save()
            p.setClipPath(card_path)
            sheen = QLinearGradient(r.topLeft(), QPoint(int(r.left() + r.width() * 0.45), int(r.top() + min(180, r.height() * 0.4))))
            if pal.get("dark"):
                sheen.setColorAt(0.0, QColor(170, 214, 255, 36))
                sheen.setColorAt(0.45, QColor(255, 255, 255, 14))
                sheen.setColorAt(1.0, QColor(255, 255, 255, 0))
            else:
                sheen.setColorAt(0.0, QColor(255, 255, 255, 118))
                sheen.setColorAt(1.0, QColor(255, 255, 255, 0))
            p.fillRect(r, sheen)
            p.restore()
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor(*pal["border_hi"]), 1.1))
            p.drawLine(QPoint(int(r.left() + rad), int(r.top() + 1)), QPoint(int(r.right() - rad), int(r.top() + 1)))

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton and (event.position().y() < 64 or self._is_home()):
            self._drag = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            event.accept()

    def mouseMoveEvent(self, event):
        if self._drag is not None:
            if not (event.buttons() & Qt.LeftButton):
                self._drag = None
                return
            self.move(event.globalPosition().toPoint() - self._drag)
            self._moved_manually = True
            event.accept()

    def mouseReleaseEvent(self, _event):
        if self._drag is not None and self._moved_manually:
            self.finish_drag()
        self._drag = None

    def finish_drag(self):
        """用户把面板拖到了这里，记住。"""
        self._moved_manually = True
        wide = self.panel_mode == "wide" and not self._is_home()
        self.pet.settings.setValue("panel_wide_x" if wide else "panel_x", self.x())
        self.pet.settings.setValue("panel_wide_y" if wide else "panel_y", self.y())
        if not wide:
            self._home_pos = self.pos()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            self.hide()
        else:
            super().keyPressEvent(event)
