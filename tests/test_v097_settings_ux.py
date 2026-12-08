# -*- coding: utf-8 -*-
"""v0.9.7 设置界面体验升级回归测试：
1. 默认樱花粉 + 自定义主题强调色（四套主题全覆盖）
2. 勾选框自定义主题色样式（告别 Windows 原生蓝）
3. 所有选项按钮高亮清晰选中态（不再把当前选中项置灰禁用）
4. AI 平台拖拽排序与显隐（DraggableOrderList + QuotaStrip.set_order）
"""
import os
import sys
import tempfile
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))

from PySide6.QtCore import QObject, QSettings, Qt, Signal
from PySide6.QtWidgets import QAbstractItemView, QApplication

from petapp import approval, common
from petapp.panel import DraggableOrderList, SettingsPage, _checkmark_icon_url, panel_qss
from petapp.strip import QuotaStrip

APP = QApplication.instance() or QApplication([])


class DummyProvider(QObject):
    changed = Signal()

    def __init__(self, pid, kind, name, enabled=True):
        super().__init__()
        self.id = pid
        self.kind = kind
        self.name = name
        self.icon = "◈"
        self.enabled = enabled
        self._st = {"id": pid, "name": name, "kind": kind, "windows": [{"label": "5h", "remain": 80}]}

    def state(self, now=None):
        return dict(self._st)


class AccentColorTests(unittest.TestCase):
    def setUp(self):
        self._old_theme = common.get_theme()
        self._old_accent = common.get_accent_color()

    def tearDown(self):
        common.set_theme(self._old_theme)
        common.set_accent_color(self._old_accent)

    def test_default_accent_is_pink_and_normalizes_cleanly(self):
        self.assertEqual(common.ACCENT_DEFAULT, "#d65c8c")
        self.assertEqual(common.ACCENT_PRESETS[0][0], "#d65c8c")
        self.assertEqual(common.normalize_hex_color("#F0A"), "#ff00aa")
        self.assertEqual(common.normalize_hex_color((46, 184, 134)), "#2eb886")
        self.assertEqual(common.normalize_hex_color("not-a-color"), common.ACCENT_DEFAULT)

    def test_palette_and_qss_follow_accent_across_all_four_themes(self):
        common.set_accent_color(common.ACCENT_DEFAULT)
        # 玻璃主题默认也使用樱花粉而非硬编码蓝色
        for theme in common.THEME_ORDER:
            common.set_theme(theme)
            pal = common.palette(theme)
            self.assertEqual(pal["accent_solid"], common.accent_palette(dark=pal["dark"])["solid"])
            qss = panel_qss(theme)
            self.assertIn("QCheckBox::indicator:checked", qss)
            self.assertIn("QListWidget::indicator:checked", qss)
            self.assertIn("QPushButton#choicePill:checked", qss)
            self.assertIn("QListWidget#orderList::item", qss)
            self.assertIn("214, 92, 140", qss)
            aqss = approval.theme_qss(theme)
            self.assertIn("214, 92, 140", aqss)

        # 切换到薄荷绿后四套主题 QSS 与 palette 同步变色
        common.set_accent_color("#2eb886")
        for theme in common.THEME_ORDER:
            common.set_theme(theme)
            qss = panel_qss(theme)
            self.assertIn("46, 184, 134", qss)
            self.assertIn("#2eb886", qss)

    def test_checkmark_png_icon_generated(self):
        url_light = _checkmark_icon_url(dark_ink=False)
        url_dark = _checkmark_icon_url(dark_ink=True)
        self.assertTrue(url_light and os.path.isfile(url_light))
        self.assertTrue(url_dark and os.path.isfile(url_dark))


class SettingsUxAndDragReorderTests(unittest.TestCase):
    def setUp(self):
        self._old_theme = common.get_theme()
        self._old_accent = common.get_accent_color()
        common.set_theme("light")
        common.set_accent_color(common.ACCENT_DEFAULT)
        self._tmp = tempfile.TemporaryDirectory()
        self._prefs_path = os.path.join(self._tmp.name, "strip.ini")

    def tearDown(self):
        common.set_theme(self._old_theme)
        common.set_accent_color(self._old_accent)
        self._tmp.cleanup()

    def _make_strip_and_settings(self):
        provs = {
            "claude": DummyProvider("claude", "claude", "Claude"),
            "codex": DummyProvider("codex", "codex", "Codex"),
            "deepseek": DummyProvider("deepseek", "deepseek", "DeepSeek"),
        }
        st = QSettings(self._prefs_path, QSettings.IniFormat)
        strip = QuotaStrip(lambda: provs, st)
        strip.prefs.enabled = True
        strip.prefs.style = "ring"
        strip.prefs.dock = "top"
        strip.prefs.size = "md"
        strip.prefs.order = ["claude", "codex", "deepseek"]
        strip.prefs.save()

        class DummyPet:
            def __init__(self):
                self.strip = strip
                self.scale = 0.7
                self.pixel_sharp = True
                self.state = "idle"
                self.base_state = "idle"
                self.accent_color = common.get_accent_color()
                self._available_update = None
                self._update_status_text = ""
                self._updater = None

            def set_accent_color(self, color):
                self.accent_color = common.set_accent_color(color)
                return self.accent_color

        pet = DummyPet()
        page = SettingsPage(pet)
        page.refresh()
        APP.processEvents()
        return strip, pet, page

    def test_choice_buttons_are_checkable_and_selected_not_disabled(self):
        strip, _pet, page = self._make_strip_and_settings()
        try:
            for btn in (
                page.theme_light, page.theme_dark, page.theme_glass_dark, page.theme_glass_light,
                page.mode_compact_btn, page.mode_wide_btn,
                page.strip_ring_btn, page.strip_classic_btn,
                page.strip_dock_top, page.strip_dock_right, page.strip_dock_left,
                page.strip_size_sm, page.strip_size_md, page.strip_size_lg,
            ):
                self.assertTrue(btn.isCheckable(), f"{btn.text()} should be checkable")

            # 当前选中的项必须高亮选中且保持可点击（不再被 setEnabled(False) 置灰）
            self.assertTrue(page.strip_ring_btn.isChecked())
            self.assertTrue(page.strip_ring_btn.isEnabled())
            self.assertFalse(page.strip_classic_btn.isChecked())

            self.assertTrue(page.strip_dock_top.isChecked())
            self.assertTrue(page.strip_dock_top.isEnabled())
            self.assertTrue(page.strip_size_md.isChecked())
            self.assertTrue(page.strip_size_md.isEnabled())

            # 切到经典细条时，经典细条选中且可用；停靠按钮因不适用而禁用
            strip.set_style("classic")
            page.refresh()
            self.assertTrue(page.strip_classic_btn.isChecked())
            self.assertTrue(page.strip_classic_btn.isEnabled())
            self.assertFalse(page.strip_dock_top.isEnabled())
        finally:
            page.deleteLater()
            strip.deleteLater()
            APP.processEvents()

    def test_drag_order_list_reorders_and_toggles_visibility(self):
        strip, _pet, page = self._make_strip_and_settings()
        try:
            ol = page.strip_order_list
            self.assertIsInstance(ol, DraggableOrderList)
            self.assertEqual(ol.dragDropMode(), QAbstractItemView.InternalMove)
            self.assertEqual(ol.current_order(), ["claude", "codex", "deepseek"])

            # 每个条目的标志允许拖拽与勾选，但不允许嵌套放进条目内部
            it0 = ol.item(0)
            self.assertTrue(bool(it0.flags() & Qt.ItemIsDragEnabled))
            self.assertTrue(bool(it0.flags() & Qt.ItemIsUserCheckable))
            self.assertFalse(bool(it0.flags() & Qt.ItemIsDropEnabled))

            # 模拟拖拽完成后发出 order_changed 信号
            ol.order_changed.emit(["deepseek", "claude", "codex"])
            APP.processEvents()
            self.assertEqual(strip.prefs.order[:3], ["deepseek", "claude", "codex"])
            self.assertEqual(ol.current_order(), ["deepseek", "claude", "codex"])

            # 取消勾选第一项（deepseek）应将其加入 hidden
            ol.item(0).setCheckState(Qt.Unchecked)
            APP.processEvents()
            self.assertIn("deepseek", strip.prefs.hidden)

            # 重新勾选应移出 hidden
            ol.item(0).setCheckState(Qt.Checked)
            APP.processEvents()
            self.assertNotIn("deepseek", strip.prefs.hidden)
        finally:
            page.deleteLater()
            strip.deleteLater()
            APP.processEvents()

    def test_accent_swatches_and_custom_color_picker_state(self):
        strip, pet, page = self._make_strip_and_settings()
        try:
            # 默认选中樱花粉
            self.assertEqual(page._accent_swatch_btns[common.ACCENT_DEFAULT].text(), "✓")
            self.assertEqual(page.accent_custom_btn.text(), "🎨 自定义")

            # 点击薰衣草色块
            page._accent_swatch_btns["#8b72e8"].click()
            APP.processEvents()
            self.assertEqual(common.get_accent_color(), "#8b72e8")
            self.assertEqual(pet.accent_color, "#8b72e8")
            self.assertEqual(page._accent_swatch_btns["#8b72e8"].text(), "✓")
            self.assertEqual(page._accent_swatch_btns[common.ACCENT_DEFAULT].text(), "")

            # 选择非预设的自定义颜色
            page._set_accent_color("#12ab34")
            APP.processEvents()
            self.assertEqual(common.get_accent_color(), "#12ab34")
            self.assertIn("#12AB34", page.accent_custom_btn.text())
            for btn in page._accent_swatch_btns.values():
                self.assertEqual(btn.text(), "")
        finally:
            page.deleteLater()
            strip.deleteLater()
            APP.processEvents()


class RingResetDisplayTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self._prefs_path = os.path.join(self._tmp.name, "strip_ring.ini")

    def tearDown(self):
        self._tmp.cleanup()

    def test_short_reset_clock_and_cell_model_reset_fields(self):
        import time as _t
        from petapp import strip as S

        now = _t.mktime((2026, 12, 7, 13, 0, 0, 0, 0, -1))
        same_day = now + 2 * 3600 + 15 * 60       # 15:15
        next_day = now + 24 * 3600 + 3600         # 明天 14:00
        three_days = now + 3 * 86400 + 7200       # 周四 15:00
        ten_days = now + 10 * 86400               # 12/17

        self.assertEqual(S.short_reset_clock(same_day, now), "15:15")
        self.assertEqual(S.short_reset_clock(next_day, now), "明14:00")
        self.assertTrue(S.short_reset_clock(three_days, now).startswith("周"))
        self.assertEqual(S.short_reset_clock(ten_days, now), "12/17")

        st = {
            "id": "claude", "kind": "claude", "name": "Claude", "icon": "✦", "panel": "claude",
            "windows": [
                {"key": "5h", "label": "5 小时", "used": 25.0, "frac": 0.75, "level": "good", "resets_at": same_day},
                {"key": "7d", "label": "本周", "used": 40.0, "frac": 0.60, "level": "good", "resets_at": three_days},
            ],
        }
        cell = S.cell_model(st, now=now, countdown=True)
        self.assertEqual(cell["countdown"], "2:15")
        self.assertEqual(cell["reset_clock"], "15:15")
        self.assertTrue(cell["week_countdown"])
        self.assertTrue(cell["week_reset_clock"].startswith("周"))
        self.assertIn("15:15", cell["rows"][0]["reset_short"])
        self.assertIn("2:15", cell["rows"][0]["reset_short"])

        cell_off = S.cell_model(st, now=now, countdown=False)
        self.assertEqual(cell_off["countdown"], "")
        self.assertEqual(cell_off["reset_clock"], "")
        self.assertEqual(cell_off["week_countdown"], "")

    def test_ring_pill_and_edge_dock_show_and_size_for_reset_info(self):
        import time as _t
        from petapp import strip as S

        now = _t.time()
        reset_5h = now + 2 * 3600 + 10 * 60
        reset_7d = now + 3 * 86400

        class ResetProvider(QObject):
            changed = Signal()
            def __init__(self):
                super().__init__()
                self.id = "claude"
                self.kind = "claude"
                self.name = "Claude"
                self.icon = "✦"
            def state(self, t=None):
                return {
                    "id": "claude", "kind": "claude", "name": "Claude", "icon": "✦", "panel": "claude",
                    "windows": [
                        {"key": "5h", "label": "5 小时", "used": 20.0, "frac": 0.80, "level": "good", "resets_at": reset_5h},
                        {"key": "7d", "label": "本周", "used": 35.0, "frac": 0.65, "level": "good", "resets_at": reset_7d},
                    ],
                }

        st = QSettings(self._prefs_path, QSettings.IniFormat)
        strip = QuotaStrip(lambda: {"claude": ResetProvider()}, st)
        try:
            strip.prefs.enabled = True
            strip.prefs.style = "ring"
            strip.prefs.dock = "top"
            strip.prefs.countdown = True

            for sz in ("sm", "md", "lg"):
                strip.set_size(sz)
                strip.refresh(force=True)
                cell = strip.cells[0]
                txt = strip._ring_reset_text(cell, stacked=(sz != "sm"), large=(sz == "lg"))
                self.assertIn("↻", txt)
                self.assertIn(cell["reset_clock"], txt)
                w_on = strip._ring_top_cell_width(cell)
                # 正常离屏绘制不报错
                pm = strip.grab()
                self.assertFalse(pm.isNull())

                strip._toggle_countdown(False)
                w_off = strip._ring_top_cell_width(strip.cells[0])
                self.assertLess(w_off, w_on)
                strip._toggle_countdown(True)

            # 左右边缘竖条模式：开启重置时间后单元格高度增加，且离屏绘制正常
            strip.set_dock("right")
            strip.refresh(force=True)
            step_on = strip._edge_cell_step(strip.cells[0])
            self.assertIn("↻", strip._edge_reset_text(strip.cells[0]))
            self.assertFalse(strip.grab().isNull())

            strip._toggle_countdown(False)
            step_off = strip._edge_cell_step(strip.cells[0])
            self.assertLess(step_off, step_on)

            # 展开玻璃浮层也能正常绘制
            strip._toggle_countdown(True)
            strip.set_expanded(True)
            self.assertFalse(strip.grab().isNull())
        finally:
            strip.close()
            strip.deleteLater()
            APP.processEvents()


class HudContextMenuTests(unittest.TestCase):
    def test_hud_and_bubble_hidden_while_context_menu_open(self):
        from PySide6.QtCore import QPoint, QRect
        from petapp.window import Pet

        class FakeOverlay:
            def __init__(self):
                self._vis = True
                self.dismissed = False
                self.shown_text = None
            def isVisible(self): return self._vis
            def show(self): self._vis = True
            def hide(self): self._vis = False
            def dismiss(self):
                self._vis = False
                self.dismissed = True
            def say(self, text, duration_ms=5200, sub=None):
                self._vis = True
                self.shown_text = text
            def anchor_to(self, cx, y): pass
            def frameGeometry(self): return QRect(0, 0, 228, 92)

        class FakePet:
            _is_menu_open = Pet._is_menu_open
            _sync_hud_hover = Pet._sync_hud_hover
            say = Pet.say
            def __init__(self):
                self.hud_on = True
                self.bubble_on = True
                self._menu_open = False
                self._boss_hidden = False
                self._pet_only_hidden = False
                self._hud_hover_until = 9999999999.0
                self.hud = FakeOverlay()
                self.bubble = FakeOverlay()
                self.card = type("C", (), {"isVisible": lambda self: False})()
            def isVisible(self): return True
            def frameGeometry(self): return QRect(100, 100, 160, 160)
            def x(self): return 100
            def width(self): return 160
            def _head_top(self): return 100
            def _place_bubble(self): pass

        pet = FakePet()
        # 光标在桌宠上时，正常显示头顶血条
        pet._sync_hud_hover(100.0, position=QPoint(150, 150))
        self.assertTrue(pet.hud.isVisible())

        # 右键菜单打开期间：即使光标仍在桌宠上，头顶血条必须立即隐藏，且气泡不弹出挡住菜单
        pet._menu_open = True
        pet._sync_hud_hover(100.5, position=QPoint(150, 150))
        self.assertFalse(pet.hud.isVisible())
        pet.say("测试气泡")
        self.assertFalse(pet.bubble.isVisible())
        self.assertTrue(pet.bubble.dismissed)

        # 关闭右键菜单后：光标再次悬停桌宠可正常恢复显示
        pet._menu_open = False
        pet._sync_hud_hover(101.0, position=QPoint(150, 150))
        self.assertTrue(pet.hud.isVisible())

    def test_four_part_version_compare(self):
        from petapp import updater
        self.assertEqual(updater.parse_version("v0.9.8"), (0, 9, 8))
        self.assertEqual(updater.parse_version("v0.9.8.0"), (0, 9, 8))
        self.assertEqual(updater.parse_version("v0.9.8.1"), (0, 9, 8, 1))
        self.assertTrue(updater.is_newer("v0.9.8.1", "0.9.8"))
        self.assertTrue(updater.is_newer("v0.9.8.2", "0.9.8.1"))
        self.assertTrue(updater.is_newer("v0.9.9", "0.9.8.9"))
        self.assertFalse(updater.is_newer("v0.9.8.1", "0.9.8.1"))
        self.assertFalse(updater.is_newer("v0.9.8", "0.9.8.1"))


if __name__ == "__main__":
    unittest.main()
