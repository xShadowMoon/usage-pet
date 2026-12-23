# -*- coding: utf-8 -*-
"""界面简化：简洁顶部条、首页清单、设置首页、6 项右键菜单。"""

import os
import tempfile
import time
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPoint, QRect, QSettings, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

APP = QApplication.instance() or QApplication([])

import petapp.window as W
from petapp import strip as S
from petapp.common import set_theme
from petapp.providers import Provider


def _row(key, label, used, reset):
    return {"key": key, "label": label, "used": used, "resets_at": reset}


class Fixed(Provider):
    def __init__(self, pid, name, windows, panel="providers", error=""):
        super().__init__(pid, name)
        self.kind, self.panel, self.windows, self.error = pid, panel, windows, error

    def snapshot(self, now):
        return self.windows, now, "login" if self.error else "", self.error


def _cell(*wins):
    return S.simple_cell(S.cell_model(Fixed("x", "X", list(wins)).state()))


def _providers(now):
    return {
        "claude": Fixed("claude", "Claude", [_row("five_hour", "5 小时", 28.0, now + 7980),
                                             _row("seven_day", "本周 · 全部模型", 54.0, now + 190000)], "claude"),
        "codex": Fixed("codex", "Codex", [_row("five_hour", "5 小时", 82.0, now + 2700)], "codex"),
        "deepseek": Fixed("deepseek", "DeepSeek", [{"key": "cny", "label": "余额", "balance": 11.07, "unit": "CNY"}]),
        "copilot": Fixed("copilot", "Copilot", [], error="没登录"),
    }


class SimpleCellTests(unittest.TestCase):
    def test_plain_number_until_low(self):
        now = time.time()
        self.assertEqual(_cell(_row("five_hour", "5 小时", 28.0, now + 7980)),
                         {"text": "72%", "low": "", "note": "", "short_note": ""})
        low = _cell(_row("five_hour", "5 小时", 82.0, now + 2650))
        self.assertEqual((low["text"], low["low"], low["note"]), ("18%", "low", "44 分钟后重置"))

    def test_tighter_week_replaces_the_number(self):
        now = time.time()
        it = _cell(_row("five_hour", "5 小时", 10.0, now + 7980), _row("seven_day", "本周", 97.0, now + 90000))
        self.assertEqual((it["text"], it["low"]), ("周 3%", "out"))

    def test_missing_data_is_not_a_number(self):
        cell = S.cell_model(Fixed("x", "X", [], error="没登录").state())
        self.assertEqual(S.simple_cell(cell)["text"], "–")
        self.assertIn("需要登录", S.QuotaStrip._cell_tip(cell))


class SimpleUiTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        path = os.path.join(self.tmp.name, "s.ini")
        real = QSettings
        self.settings = lambda *a, **k: real(path, real.IniFormat)
        self.provs = _providers(time.time())

        def rebuild(pet):
            pet.providers = self.provs

        none = lambda *a, **k: None
        self.patches = [mock.patch.object(W, "QSettings", self.settings),
                        mock.patch.object(W.Pet, "rebuild_providers", rebuild),
                        mock.patch.object(W.Pet, "_strip_stats_snapshot",
                                          lambda s: {"today_tokens": 1400000, "today_cost": 9.8})]
        for owner, names in ((W.Pet, ("_maybe_show_welcome", "_maybe_show_whats_new", "_auto_repair_hooks_path",
                                      "_auto_repair_vbs_paths", "refresh_gemini_local", "_maybe_auto_check_update")),
                             (W.UsageHub, ("start", "refresh_quota")), (W.CodexMonitor, ("start",)),
                             (W.service_status.ServiceStatus, ("start",))):
            self.patches += [mock.patch.object(owner, n, none) for n in names]
        for p in self.patches:
            p.start()
        self.pets = []

    def tearDown(self):
        for pet in self.pets:
            pet._quitting = True
            pet.server.stop()
            pet.hotkeys.stop()
            pet.timer.stop()
            for w in (pet.panel, pet.strip, pet):
                if w is not None:
                    w.hide()
                    w.deleteLater()
        APP.processEvents()
        for p in self.patches:
            p.stop()
        set_theme("light")
        self.tmp.cleanup()

    def _pet(self):
        pet = W.Pet()
        self.pets.append(pet)
        pet.strip.set_enabled(True)
        pet.strip.apply_visibility()
        APP.processEvents()
        return pet

    def test_strip_moves_to_simple_once(self):
        st = self.settings()
        st.setValue("strip_style", "ring")
        st.sync()
        pet = self._pet()
        self.assertEqual(pet.strip.prefs.style, "simple")
        pet.strip.set_style("ring")
        pet.settings.sync()
        self.assertEqual(self._pet().strip.prefs.style, "ring")

    def test_clicking_the_strip_opens_and_closes_the_list(self):
        pet = self._pet()
        strip = pet.strip
        size = strip.size()
        strip.set_expanded(True)
        self.assertEqual(strip.size(), size)            # 悬停不再弹浮层
        rect = next(r for r, c in strip._rects if c["id"] == "codex")
        pos = rect.center().toPoint()
        QTest.mouseClick(strip, Qt.LeftButton, pos=pos)
        panel = pet.panel
        self.assertTrue(panel.isVisible())
        self.assertEqual((panel.section, panel.overview_page.expanded_pid), ("overview", "codex"))
        self.assertGreater(panel.y() + 20, strip.y() + strip.height())
        self.assertIsNone(pet.settings.value("panel_x", None))      # 不当成用户摆的位置
        QTest.mouseClick(strip, Qt.LeftButton, pos=pos)
        self.assertFalse(panel.isVisible())

    def test_home_list_expands_in_place_and_window_follows(self):
        pet = self._pet()
        pet.open_panel(force_show=True)
        panel, page = pet.panel, pet.panel.overview_page
        APP.processEvents()
        self.assertTrue(panel.head_wrap.isHidden())
        self.assertEqual([r.pid for r in page.rows()], ["claude", "codex", "deepseek", "copilot"])
        self.assertEqual(panel.today_button.text(), "今天 1.4M tokens，约 $9.80")
        before = panel.height()
        QTest.mouseClick(page.rows()[0], Qt.LeftButton, pos=QPoint(60, 20))
        APP.processEvents()
        self.assertEqual(page.expanded_pid, "claude")
        self.assertGreater(panel.height(), before + 40)
        scroll = panel._scroll_areas[panel.page_keys.index(("overview", "overview"))]
        self.assertEqual(scroll.verticalScrollBar().maximum(), 0)
        QTest.keyClick(page.rows()[0], Qt.Key_Return)
        APP.processEvents()
        self.assertEqual(page.expanded_pid, "")
        self.assertEqual(panel.height(), before)

    def test_home_size_is_never_saved_as_the_panel_size(self):
        pet = self._pet()
        pet.settings.setValue("panel_w", 430)
        pet.settings.setValue("panel_h", 600)
        pet.open_panel(force_show=True)
        for _ in range(2):
            pet.panel.show_settings()
            APP.processEvents()
            self.assertEqual((pet.panel.width(), pet.panel.height()), (430, 600))
            pet.panel.go_back()
            APP.processEvents()
            self.assertEqual(pet.panel.section, "overview")
        self.assertEqual((int(pet.settings.value("panel_w")), int(pet.settings.value("panel_h"))), (430, 600))

    def test_section_pills_start_from_the_first_slot(self):
        pet = self._pet()
        pet.open_settings()
        page = pet.panel.settings_page
        grid = page.pill_wrap.layout()
        for first, group in (("strip", ("strip", "ai", "health")), ("alerts", ("alerts", "system", "news"))):
            page.select_section(first)
            self.assertEqual([grid.getItemPosition(grid.indexOf(page._pill_btns[k]))[:2] for k in group],
                             [(0, 0), (0, 1), (0, 2)])

    def test_switching_to_glass_keeps_the_card_below_the_strip(self):
        pet = self._pet()
        pet.open_from_strip("codex", "codex")
        card = lambda: pet.panel.mapToGlobal(pet.panel.card.pos())
        APP.processEvents()
        before = card()
        for theme in ("glass_dark", "light"):
            pet.set_theme_mode(theme)
            APP.processEvents()
            self.assertEqual(card(), before)
            self.assertGreater(card().y(), pet.strip.geometry().bottom())

    def test_switching_theme_inside_settings_keeps_the_card_still(self):
        pet = self._pet()
        for size in ((412, 640), (360, 480)):
            pet.settings.setValue("panel_w", size[0])
            pet.settings.setValue("panel_h", size[1])
            pet.open_from_strip("codex", "codex")
            pet.panel.show_settings()
            APP.processEvents()

            def card():
                return QRect(pet.panel.mapToGlobal(pet.panel.card.pos()), pet.panel.card.size())

            before = card()
            for theme in ("glass_dark", "glass_light", "light", "glass_dark", "dark"):
                pet.set_theme_mode(theme)
                APP.processEvents()
                self.assertEqual(card(), before, theme)
            self.assertEqual((int(pet.settings.value("panel_w")), int(pet.settings.value("panel_h"))), size)
            pet.panel.hide()

    def test_switching_theme_at_the_screen_edge_keeps_the_card_still(self):
        pet = self._pet()
        pet.settings.setValue("panel_w", 640)
        pet.open_panel(force_show=True)
        panel = pet.panel
        area = panel._screen_area()
        for side, x in (("left", area.left()), ("right", area.right() - 40)):
            panel.show_home()
            panel.show_beside(QRect(x, area.bottom() - 60, 40, 40), side)
            panel.show_settings()
            APP.processEvents()

            def card():
                return QRect(panel.mapToGlobal(panel.card.pos()), panel.card.size())

            before = card()
            self.assertTrue(area.contains(before))
            for theme in ("glass_dark", "light", "glass_light", "dark"):
                pet.set_theme_mode(theme)
                APP.processEvents()
                self.assertEqual(card(), before, (side, theme))
                self.assertTrue(panel.settings_page._wide, theme)

    def test_short_sections_leave_no_blank_space_below(self):
        pet = self._pet()
        pet.open_settings()
        page = pet.panel.settings_page
        for key, index in page._section_index.items():
            page.select_section(key)
            for _ in range(3):
                APP.processEvents()
            current, view = page.section_stack._pages[index], page.content_scroll.viewport()
            need = max(current.layout().heightForWidth(current.width()), current.minimumSizeHint().height())
            self.assertLessEqual(page.content_scroll.widget().height(), max(need, view.height()) + 2, key)

    def test_list_height_follows_the_screen_it_opens_on(self):
        pet = self._pet()
        self.provs.update({f"p{i}": Fixed(f"p{i}", f"P{i}", [_row("w", "本周", 10.0, time.time() + 9000)])
                           for i in range(16)})
        pet.strip.refresh(force=True)
        pet.open_panel(force_show=True)
        panel = pet.panel

        def area(pos):
            return QRect(0, 0, 1080, 1920) if pos.x() < 1080 else QRect(1080, 0, 1920, 1080)

        with mock.patch.object(panel, "_area_at", side_effect=area):
            for x, screen in ((500, area(QPoint(0, 0))), (2000, area(QPoint(1500, 0))), (500, area(QPoint(0, 0)))):
                panel.show_beside(QRect(x, 0, 60, 26))
                APP.processEvents()
                self.assertLessEqual(panel.geometry().bottom(), screen.bottom())
                self.assertEqual(panel.height() > 1080, screen.height() == 1920)

    def test_settings_home_switches(self):
        pet = self._pet()
        pet.open_settings()
        page = pet.panel.settings_page
        self.assertEqual(page._current_section, "home")

        page.home_show_btns["strip"].click()
        self.assertTrue(pet._pet_only_hidden)
        self.assertTrue(pet.strip.prefs.enabled)
        self.assertEqual(self._pet().desktop_show(), "strip")       # 重启后还是只有顶部条
        page.home_show_btns["pet"].click()
        self.assertFalse(pet._pet_only_hidden)
        self.assertFalse(pet.strip.prefs.enabled)
        page.home_show_btns["both"].click()
        self.assertEqual(pet.desktop_show(), "both")

        page._toggle_home_provider("codex", False)
        self.assertNotIn("codex", [c["id"] for c in pet.strip.cells])
        self.assertNotIn("codex", [i[0] for i in pet.panel.overview_page._ordered_states()])

        page.home_more_btns["dashboard"].click()
        self.assertEqual(pet.panel.section, "dashboard")
        pet.panel.system_button.click()
        pet.panel.go_back()
        self.assertEqual((pet.panel.section, page._current_section), ("settings", "home"))
        page.home_more_btns["look"].click()
        self.assertEqual([k for k, b in page._pill_btns.items() if not b.isHidden()], ["look", "pet"])
        pet.panel.go_back()
        self.assertEqual(page._current_section, "home")

    def test_theme_follows_system_until_picked_by_hand(self):
        pet = self._pet()
        with mock.patch.object(pet, "_system_theme", return_value="dark"):
            pet.set_theme_auto(True)
        self.assertEqual((pet.theme, pet.theme_auto), ("dark", True))
        pet.set_theme_mode("light")
        self.assertFalse(pet.theme_auto)
        self.assertIn(W.Pet._system_theme("glass_dark"), ("glass_dark", "glass_light"))

    def test_task_alert_switch_silences_done_and_waiting(self):
        pet = self._pet()
        with mock.patch.object(pet, "_beep") as beep, mock.patch.object(pet, "say") as say:
            event = {"agent": "gemini_cli", "state": "waiting", "title": "确认一下"}
            pet.on_agent_event(dict(event))
            beep.assert_called_once_with("waiting")
            say.assert_called()
            beep.reset_mock()
            say.reset_mock()
            pet.task_alerts_on = False
            pet.on_agent_event(dict(event))
            beep.assert_not_called()
            say.assert_not_called()

    def test_context_menu_has_six_items(self):
        pet = self._pet()
        texts = lambda: [a.text() for a in pet.build_menu().actions() if not a.isSeparator()]
        self.assertEqual(texts(), ["查看额度", "换皮肤", "勿扰", "隐藏桌宠", "设置", "退出"])
        pet.click_through_on = True             # 穿透时桌宠点不到，菜单里要有出口
        self.assertIn("关闭鼠标穿透", texts())
        pet._pet_only_hidden = True
        self.assertIn("显示桌宠", texts())

    def test_pure_pet_mode_home_is_the_daily_page(self):
        pet = self._pet()
        pet.set_ai_mode(False, announce=False)
        pet.open_panel(force_show=True)
        panel = pet.panel
        self.assertEqual(panel.section, "wellness")
        self.assertTrue(panel.back_button.isHidden())
        self.assertFalse(panel.settings_button.isHidden())
        panel.settings_button.click()
        self.assertTrue(panel.settings_page.home_more_btns["strip"].isHidden())
        panel.go_back()
        self.assertEqual(panel.section, "wellness")


if __name__ == "__main__":
    unittest.main()
