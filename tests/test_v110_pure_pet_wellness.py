# -*- coding: utf-8 -*-
"""v1.1.0 回归测试：纯桌宠模式、久坐站立倒计时、喝水打卡、20-20-20 护眼、快捷闹钟、下班倒计时、待办、亲密度与 UI 组件。"""

import os
import tempfile
import time
import unittest
from types import SimpleNamespace

from PySide6.QtCore import QRect
from PySide6.QtWidgets import QApplication

from petapp import common
from petapp.animator import Animator
from petapp.onboarding import WelcomeDialog
from petapp.panel import SettingsPage
from petapp.wellness import MAX_FEEDS_PER_DAY, WellnessStore, fmt_mmss, parse_hhmm
from petapp.wellness_ui import MiniTimerPill, ReminderCard, WellnessPage

APP = QApplication.instance() or QApplication([])


class WellnessStoreTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self._path = os.path.join(self._tmp.name, "wellness.json")

    def tearDown(self):
        self._tmp.cleanup()

    def test_prefs_persistence_and_clamping(self):
        w = WellnessStore(path=self._path)
        w.update_prefs(
            sit_enabled=False,
            sit_interval_min=999,   # clamped to 180
            stand_target_min=10,
            water_interval_min=45,
            water_goal_cups=10,
            water_cup_ml=300,
            eye_enabled=True,
            eye_interval_min=25,
            eye_rest_sec=30,
            offwork_enabled=True,
            offwork_time="19:30",
            bond_enabled=False,
        )
        w2 = WellnessStore(path=self._path)
        self.assertFalse(w2.prefs["sit_enabled"])
        self.assertEqual(w2.prefs["sit_interval_min"], 180)
        self.assertEqual(w2.prefs["stand_target_min"], 10)
        self.assertEqual(w2.prefs["water_interval_min"], 45)
        self.assertEqual(w2.prefs["water_goal_cups"], 10)
        self.assertEqual(w2.prefs["water_cup_ml"], 300)
        self.assertTrue(w2.prefs["eye_enabled"])
        self.assertEqual(w2.prefs["eye_rest_sec"], 30)
        self.assertTrue(w2.prefs["offwork_enabled"])
        self.assertEqual(w2.prefs["offwork_time"], "19:30")
        self.assertFalse(w2.prefs["bond_enabled"])
        self.assertEqual(parse_hhmm("9：05"), "09:05")
        self.assertEqual(fmt_mmss(3665), "1:01:05")

    def test_stand_countdown_pause_resume_and_tick_completion(self):
        w = WellnessStore(path=self._path)
        t0 = 1_750_000_000.0
        w.start_stand(minutes=5, now=t0)
        self.assertEqual(w.stand_state, "running")
        self.assertEqual(w.stand_remaining_sec(t0 + 60), 240)

        self.assertTrue(w.pause_stand(now=t0 + 60))
        self.assertEqual(w.stand_state, "paused")
        self.assertEqual(w.stand_remaining_sec(t0 + 180), 240)

        self.assertTrue(w.resume_stand(now=t0 + 180))
        self.assertEqual(w.stand_state, "running")
        evs = w.tick(now=t0 + 180 + 241)
        names = [e[0] for e in evs]
        self.assertIn("stand_done", names)
        self.assertEqual(w.stand_state, "idle")
        rec = w.today_record(t0 + 421)
        self.assertEqual(rec["stand_count"], 1)
        self.assertEqual(rec["stand_sec"], 300)

    def test_water_logging_undo_and_goal_hit(self):
        w = WellnessStore(path=self._path)
        w.update_prefs(water_goal_cups=2, water_cup_ml=250)
        t0 = 1_750_000_000.0
        r1 = w.log_water(1, now=t0)
        self.assertEqual(r1["cups"], 1)
        self.assertEqual(r1["ml"], 250)
        self.assertFalse(r1["goal_just_hit"])

        r2 = w.log_water(1, now=t0 + 10)
        self.assertEqual(r2["cups"], 2)
        self.assertTrue(r2["goal_just_hit"])

        r3 = w.log_water(-5, now=t0 + 20)
        self.assertEqual(r3["cups"], 0)
        self.assertEqual(r3["ml"], 0)

    def test_eye_alarm_todo_and_bond_system(self):
        w = WellnessStore(path=self._path)
        t0 = 1_750_000_000.0

        # Eye rest countdown
        w.start_eye(seconds=20, now=t0)
        self.assertEqual(w.eye_state, "running")
        evs = w.tick(now=t0 + 21)
        self.assertIn("eye_done", [e[0] for e in evs])
        self.assertEqual(w.today_record(t0 + 21)["eye_count"], 1)

        # Quick alarm
        w.start_alarm(minutes=5, label="开会", now=t0)
        cd = w.active_countdown(now=t0 + 60)
        self.assertEqual(cd["kind"], "alarm")
        evs2 = w.tick(now=t0 + 301)
        alarm_evs = [p for n, p in evs2 if n == "alarm_done"]
        self.assertEqual(len(alarm_evs), 1)
        self.assertEqual(alarm_evs[0]["label"], "开会")

        # To-do lifecycle
        item = w.add_todo("写完 v1.1.0 测试", now=t0)
        self.assertIsNotNone(item)
        res = w.toggle_todo(item["id"], now=t0)
        self.assertTrue(res["completed"])
        self.assertEqual(w.today_record(t0)["todos_done"], 1)
        self.assertEqual(w.clear_done_todos(), 1)

        # Snack feeding capped at MAX_FEEDS_PER_DAY
        for i in range(MAX_FEEDS_PER_DAY):
            f = w.feed_snack(now=t0 + i)
            self.assertTrue(f["ok"])
        f_over = w.feed_snack(now=t0 + 99)
        self.assertFalse(f_over["ok"])
        self.assertEqual(f_over["remaining"], 0)

        # Streak & recent history
        self.assertGreaterEqual(w.streak_days(now=t0), 1)
        self.assertEqual(len(w.recent_days(7, now=t0)), 7)
        self.assertEqual(len(w.recent_days(30, now=t0)), 30)

        # Bond disabled -> no XP gained
        xp_before = w.bond["xp"]
        w.update_prefs(bond_enabled=False)
        w.add_xp(50)
        self.assertEqual(w.bond["xp"], xp_before)


class PurePetUiTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self._wpath = os.path.join(self._tmp.name, "wellness.json")

    def tearDown(self):
        self._tmp.cleanup()

    def test_mini_pill_and_reminder_card_actions(self):
        pill = MiniTimerPill()
        card = ReminderCard()
        try:
            pill.set_countdown("🧍 站立 04:30", kind="stand", frac=0.9)
            self.assertFalse(pill.grab().isNull())

            called = []
            card.show_reminder(
                "🧍 久坐提醒",
                "已连续坐了 50 分钟",
                "开始站立",
                lambda: called.append("stand"),
                snooze_text="稍后",
                snooze_cb=lambda: called.append("snooze"),
                anchor_rect=QRect(400, 400, 100, 100),
            )
            self.assertTrue(card.isVisible())
            card.primary_btn.click()
            self.assertEqual(called, ["stand"])
            self.assertFalse(card.isVisible())
        finally:
            pill.close()
            pill.deleteLater()
            card.close()
            card.deleteLater()
            APP.processEvents()

    def test_wellness_page_and_settings_pure_pet_mode(self):
        w = WellnessStore(path=self._wpath)
        anim = Animator(common.ASSET_DIR, common.DEFAULT_ASSET_DIR)
        calls = []

        class DummyPet:
            def __init__(self):
                self.wellness = w
                self.anim = anim
                self.ai_mode_on = False
                self.scale = 0.7
                self.pixel_sharp = True
                self.state = "idle"
                self.base_state = "idle"
                self.strip = None
                self.ambient = SimpleNamespace(sitting_minutes=lambda: 18)
                self.focus_on = False
                self.focus_minutes = 25
                self._available_update = None
                self._update_status_text = ""
                self._updater = None

            def log_water(self, delta=1):
                calls.append(("water", delta))
                return w.log_water(delta)

            def start_stand(self, minutes=None):
                calls.append(("stand", minutes))
                return w.start_stand(minutes)

            def set_ai_mode(self, on, announce=True):
                self.ai_mode_on = bool(on)
                calls.append(("ai_mode", self.ai_mode_on))

            def update_wellness_pref(self, **kw):
                return w.update_prefs(**kw)

            def add_todo_item(self, txt):
                return w.add_todo(txt)

            def toggle_todo_item(self, tid):
                return w.toggle_todo(tid)

            def delete_todo_item(self, tid):
                return w.delete_todo(tid)

            def clear_done_todos(self):
                return w.clear_done_todos()

        pet = DummyPet()
        wp = WellnessPage(pet)
        sp = SettingsPage(pet)
        try:
            wp.set_wide(True)
            wp.refresh()
            APP.processEvents()
            wp.water_add_btn.click()
            wp.stand_start_btn.click()
            wp.todo_input.setText("喝完今天的水")
            wp._on_add_todo()
            wp.refresh()
            APP.processEvents()
            self.assertIn(("water", 1), calls)
            self.assertIn(("stand", None), calls)
            self.assertEqual(len(w.todos), 1)
            self.assertFalse(wp.history_chart.grab().isNull())

            # Pure Pet Mode hides AI-only settings sections (strip & ai)
            sp.refresh()
            APP.processEvents()
            self.assertTrue(sp.ai_mode_pure_btn.isChecked())
            self.assertFalse(sp._pill_btns["ai"].isVisibleTo(sp))
            self.assertFalse(sp._pill_btns["strip"].isVisibleTo(sp))

            # Switch back to AI mode restores them
            sp.ai_mode_full_btn.click()
            APP.processEvents()
            self.assertTrue(pet.ai_mode_on)
            self.assertTrue(sp.ai_mode_full_btn.isChecked())
        finally:
            anim.release()
            wp.deleteLater()
            sp.deleteLater()
            APP.processEvents()

    def test_welcome_dialog_pure_pet_mode_skips_ai_hooks(self):
        actions = []

        class StubPet:
            skin = "default"
            ai_mode_on = True
            codex_on = False
            strip = None

            def set_ai_mode(self, on, announce=True):
                self.ai_mode_on = bool(on)
                actions.append(("set_ai_mode", self.ai_mode_on))

            def update_wellness_pref(self, **kw):
                actions.append(("wellness", kw))

            def connect_claude_hooks(self, quiet=True):
                actions.append(("claude_hooks", True))
                return True, "ok"

        pet = StubPet()
        dlg = WelcomeDialog(
            pet,
            detected={
                "claude_installed": True,
                "claude_connected": False,
                "codex_installed": True,
                "antigravity_detected": False,
                "gemini_cli_installed": False,
                "gemini_hooks_installed": False,
                "cursor_installed": False,
                "cursor_hooks_installed": False,
                "copilot_detected": False,
                "opencode_detected": False,
                "is_windows": False,
            },
        )
        try:
            dlg._pick_ai_mode(False)
            self.assertFalse(dlg._ai_mode_on)
            # Step 0 -> Next skips step 1 (AI setup) straight to step 2
            dlg._on_next()
            self.assertEqual(dlg.stack.currentIndex(), 2)
            dlg.chk_w_eye.setChecked(True)
            notes = dlg.apply_selections()
            self.assertIn(("set_ai_mode", False), actions)
            self.assertNotIn(("claude_hooks", True), actions)
            self.assertTrue(any("纯桌宠" in n for n in notes))
        finally:
            dlg.close()
            dlg.deleteLater()
            APP.processEvents()


if __name__ == "__main__":
    unittest.main()
