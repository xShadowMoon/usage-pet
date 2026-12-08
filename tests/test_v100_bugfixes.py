# -*- coding: utf-8 -*-
"""v1.0.0 回归测试：鼠标悬停躲避(卡拖拽)彻底修复、顶部条与面板防卡拖拽、穿透模式隐藏 HUD 与双击动作保护。"""

import os
import tempfile
import time
import unittest
from types import SimpleNamespace
from unittest import mock

from PySide6.QtCore import QEvent, QObject, QPoint, QPointF, QRect, QSettings, Qt, Signal
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import QApplication

from petapp.panel import UsagePanel
from petapp.strip import QuotaStrip
from petapp.window import Pet

APP = QApplication.instance() or QApplication([])


def _fake_pet_for_drag():
    pet = Pet.__new__(Pet)
    pet.ax = 400.0
    pet.ay = 400.0
    pet._pw = 96
    pet._ph = 96
    pet.base_state = "idle"
    pet.state = "idle"
    pet._press_screen = None
    pet._press_anchor = (400.0, 400.0)
    pet._dragging = False
    pet._drag_samples = []
    pet._overlay_until = 0.0
    pet._last_touch_at = 0.0
    pet.physics_on = False
    pet.flying = False
    pet.vx = 0.0
    pet.vy = 0.0
    pet.walk_target = None
    pet.rest_until = 0.0
    pet.hud_on = True
    pet.click_through_on = False
    pet._menu_open = False
    pet._hud_hover_until = 0.0
    pet.applied_states = []
    pet.played_once = []
    pet.saved_count = 0
    pet.synced_geom = 0
    pet.tick_rate_synced = 0
    pet.hopped = 0
    pet._apply_state = lambda s: (setattr(pet, "state", s), pet.applied_states.append(s))
    pet.play_once = lambda s, *a, **kw: pet.played_once.append(s)
    pet.say = lambda *a, **kw: None
    pet._save_position = lambda: setattr(pet, "saved_count", pet.saved_count + 1)
    pet._sync_geometry = lambda: setattr(pet, "synced_geom", pet.synced_geom + 1)
    pet._sync_tick_rate = lambda: setattr(pet, "tick_rate_synced", pet.tick_rate_synced + 1)
    pet._hop = lambda: setattr(pet, "hopped", pet.hopped + 1)
    pet._virtual_desktop_rect = lambda: QRect(0, 0, 1920, 1080)
    pet._safe_screen_rect = lambda pt=None: QRect(0, 0, 1920, 1080)
    return pet


class DragAndDodgeBugfixTests(unittest.TestCase):
    def test_pet_never_dodges_cursor_after_missed_mouse_release(self):
        """复现并验证：左键按下后若丢失 mouseReleaseEvent，鼠标再移到桌宠上绝不躲避，并立刻清理卡死的拖拽状态。"""
        pet = _fake_pet_for_drag()
        # 模拟一次旧的按下/拖拽未收到 mouseReleaseEvent
        pet._press_screen = QPoint(100, 100)
        pet._press_anchor = (400.0, 400.0)
        pet._dragging = True
        pet._overlay_until = time.time() + 999
        pet.state = "held"

        # 鼠标未按任何按键，直接划过桌宠（setMouseTracking(True) 会触发 mouseMoveEvent）
        ev = QMouseEvent(
            QEvent.MouseMove,
            QPointF(50, 50),
            QPointF(50, 50),
            QPointF(420, 420),
            Qt.NoButton,
            Qt.NoButton,
            Qt.NoModifier,
        )
        Pet.mouseMoveEvent(pet, ev)

        # 绝不能瞬移躲鼠标，且残留拖拽状态全部清空并恢复常驻表情
        self.assertEqual((pet.ax, pet.ay), (400.0, 400.0))
        self.assertIsNone(pet._press_screen)
        self.assertFalse(pet._dragging)
        self.assertEqual(pet._overlay_until, 0.0)
        self.assertEqual(pet.state, "idle")

    def test_pet_genuine_drag_clamps_within_virtual_desktop(self):
        pet = _fake_pet_for_drag()
        pet._press_screen = QPoint(400, 400)
        pet._press_anchor = (400.0, 400.0)
        ev = QMouseEvent(
            QEvent.MouseMove,
            QPointF(50, 50),
            QPointF(50, 50),
            QPointF(99999, -99999),
            Qt.NoButton,
            Qt.LeftButton,
            Qt.NoModifier,
        )
        Pet.mouseMoveEvent(pet, ev)
        self.assertTrue(pet._dragging)
        self.assertLessEqual(pet.ax, 1920)
        self.assertGreaterEqual(pet.ax, 0)
        self.assertGreaterEqual(pet.ay, pet.sprite_h())
        self.assertLessEqual(pet.ay, 1080)

    def test_pet_double_click_not_overwritten_by_spurious_release(self):
        pet = _fake_pet_for_drag()
        dbl = QMouseEvent(
            QEvent.MouseButtonDblClick,
            QPointF(20, 20),
            QPointF(20, 20),
            QPointF(400, 400),
            Qt.LeftButton,
            Qt.LeftButton,
            Qt.NoModifier,
        )
        rel = QMouseEvent(
            QEvent.MouseButtonRelease,
            QPointF(20, 20),
            QPointF(20, 20),
            QPointF(400, 400),
            Qt.LeftButton,
            Qt.NoButton,
            Qt.NoModifier,
        )
        Pet.mouseDoubleClickEvent(pet, dbl)
        Pet.mouseReleaseEvent(pet, rel)
        self.assertEqual(pet.played_once, ["wave"])
        self.assertEqual(pet.hopped, 1)

    def test_hud_stays_hidden_in_click_through_mode(self):
        pet = _fake_pet_for_drag()
        shown = {"v": True}
        pet.hud = SimpleNamespace(
            isVisible=lambda: shown["v"],
            hide=lambda: shown.__setitem__("v", False),
            show=lambda: shown.__setitem__("v", True),
            anchor_to=lambda *a: None,
            frameGeometry=lambda: QRect(350, 280, 100, 30),
        )
        pet.card = SimpleNamespace(isVisible=lambda: False)
        pet.isVisible = lambda: True
        pet.frameGeometry = lambda: QRect(350, 310, 100, 100)
        pet.click_through_on = True

        Pet._sync_hud_hover(pet, time.time(), position=QPoint(400, 360))
        self.assertFalse(shown["v"])

    def test_quota_strip_cancels_stale_drag_and_holds_open_during_menu(self):
        class P(QObject):
            changed = Signal()
            def __init__(self):
                super().__init__()
                self.id = "claude"
                self.kind = "claude"
                self.name = "Claude"
                self.icon = "✦"
            def state(self, t=None):
                return {"id": "claude", "kind": "claude", "name": "Claude", "icon": "✦", "panel": "claude", "windows": []}

        with tempfile.TemporaryDirectory() as tmp:
            st = QSettings(os.path.join(tmp, "s.ini"), QSettings.IniFormat)
            strip = QuotaStrip(lambda: {"claude": P()}, st)
            try:
                strip.move(200, 20)
                orig = strip.pos()
                strip._press = QPoint(10, 10)
                strip._press_pos = orig
                strip._dragged = False

                # 无左键按下的悬停移动绝不能拖飞顶部条
                ev = QMouseEvent(
                    QEvent.MouseMove,
                    QPointF(20, 10),
                    QPointF(20, 10),
                    QPointF(800, 600),
                    Qt.NoButton,
                    Qt.NoButton,
                    Qt.NoModifier,
                )
                strip.mouseMoveEvent(ev)
                self.assertEqual(strip.pos(), orig)
                self.assertIsNone(strip._press)
                self.assertFalse(strip._dragged)

                # 右键菜单打开期间绝不自动收起展开面板
                strip.set_expanded(True)
                strip._menu_open = True
                strip._on_collapse_timeout()
                self.assertTrue(strip.expanded)
                strip._menu_open = False
                strip._on_collapse_timeout()
                self.assertFalse(strip.expanded)
            finally:
                strip.close()
                strip.deleteLater()
                APP.processEvents()

    def test_usage_panel_cancels_stale_drag_without_left_button(self):
        panel = UsagePanel.__new__(UsagePanel)
        panel._drag = QPoint(10, 10)
        panel._moved_manually = False
        moved = []
        panel.move = lambda pt: moved.append(pt)
        ev = QMouseEvent(
            QEvent.MouseMove,
            QPointF(20, 20),
            QPointF(20, 20),
            QPointF(500, 500),
            Qt.NoButton,
            Qt.NoButton,
            Qt.NoModifier,
        )
        UsagePanel.mouseMoveEvent(panel, ev)
        self.assertIsNone(panel._drag)
        self.assertEqual(moved, [])


if __name__ == "__main__":
    unittest.main()
