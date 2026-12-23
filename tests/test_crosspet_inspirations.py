# -*- coding: utf-8 -*-
"""针对新落地 5 项体验与工程增强的完整单元测试：
1. Codex 优雅退出（防 Windows git.exe 0xc0000142）与 WSL 运行中发行版兜底查询
2. 悬停按 Ctrl（macOS 为 ⌥）临时半透明穿透让开（YieldRule）
3. DeepSeek / 智谱 GLM 北京时间 24h 峰谷时段计算与 PeakHoursBar 绘制
4. 升级后「新功能」发现卡片、设置页「✨ 新功能」标签与「去设置 ›」高亮直达
5. 隐私安全双端滚动事件流水账（ledger）与分类脱敏诊断报告
"""

import datetime
import json
import os
import subprocess
import tempfile
import unittest
from types import SimpleNamespace
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPoint, QRect, QSettings, Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QApplication

from petapp import codex, codex_rpc, common, ledger, peak_hours, whats_new
from petapp.bubble import WhatsNewCard
from petapp.panel import PeakHoursBar, SettingsPage, make_peak_hours_widget
from petapp.window import yield_next


def _qapp():
    return QApplication.instance() or QApplication([])


class CodexGracefulAndWslTests(unittest.TestCase):
    def setUp(self):
        codex_rpc.clear_wsl_cache()

    def tearDown(self):
        codex_rpc.clear_wsl_cache()

    def test_stop_process_closes_stdin_and_avoids_force_kill_on_graceful_exit(self):
        proc = mock.MagicMock()
        proc.pid = 99999
        proc.poll.return_value = None
        proc.wait.return_value = 0

        with mock.patch.object(codex_rpc.psutil, "Process") as mock_ps:
            graceful = codex_rpc.stop_process(proc, grace_s=1.0)

        self.assertTrue(graceful)
        proc.stdin.close.assert_called_once()
        proc.wait.assert_called_once_with(timeout=1.0)
        mock_ps.assert_not_called()

    def test_stop_process_falls_back_to_kill_when_grace_times_out(self):
        proc = mock.MagicMock()
        proc.pid = 88888
        proc.poll.return_value = None
        proc.wait.side_effect = subprocess.TimeoutExpired(cmd="codex", timeout=0.01)

        fake_parent = mock.MagicMock()
        fake_child = mock.MagicMock()
        fake_parent.children.return_value = [fake_child]

        with mock.patch.object(codex_rpc.psutil, "Process", return_value=fake_parent), \
             mock.patch.object(codex_rpc.psutil, "wait_procs", return_value=([], [fake_parent])):
            graceful = codex_rpc.stop_process(proc, grace_s=0.01)

        self.assertFalse(graceful)
        proc.stdin.close.assert_called_once()
        fake_child.terminate.assert_called_once()
        fake_parent.terminate.assert_called_once()
        fake_parent.kill.assert_called_once()

    def test_wsl_running_distros_decodes_utf16le_and_filters_docker(self):
        utf16 = "\ufeffdocker-desktop\r\nUbuntu-24.04\r\ndocker-desktop-data\r\nDebian\r\n".encode("utf-16-le")
        runner = mock.Mock(return_value=SimpleNamespace(returncode=0, stdout=utf16))
        distros = codex_rpc.wsl_running_distros(runner=runner, is_win=True)
        self.assertEqual(distros, ["Ubuntu-24.04", "Debian"])
        # 非 Windows 绝不调用 wsl.exe
        runner2 = mock.Mock()
        self.assertEqual(codex_rpc.wsl_running_distros(runner=runner2, is_win=False), [])
        runner2.assert_not_called()

    def test_find_wsl_codex_caches_path_and_never_boots_stopped_wsl(self):
        calls = []

        def fake_run(cmd, **_kw):
            calls.append(cmd)
            if "--running" in cmd:
                return SimpleNamespace(returncode=0, stdout="Ubuntu\n".encode("utf-16-le"))
            return SimpleNamespace(returncode=0, stdout=b"/home/dev/.local/bin/codex\n")

        first = codex_rpc.find_wsl_codex(runner=fake_run, now=100.0, is_win=True)
        second = codex_rpc.find_wsl_codex(runner=fake_run, now=200.0, is_win=True)
        self.assertEqual(first, ("Ubuntu", "/home/dev/.local/bin/codex"))
        self.assertEqual(second, ("Ubuntu", "/home/dev/.local/bin/codex"))
        # 第二次命中缓存，不再进发行版执行 sh 探测
        self.assertEqual(len([c for c in calls if "sh" in c]), 1)

        # 如果 WSL 未运行，直接返回 None 且不启动任何发行版
        empty_calls = []

        def fake_stopped(cmd, **_kw):
            empty_calls.append(cmd)
            return SimpleNamespace(returncode=0, stdout=b"")

        self.assertIsNone(codex_rpc.find_wsl_codex(runner=fake_stopped, now=250.0, is_win=True))
        self.assertEqual(len(empty_calls), 1)

    def test_codex_monitor_falls_back_to_wsl_and_clears_refreshing_flag(self):
        _qapp()
        with tempfile.TemporaryDirectory() as tmp:
            mon = codex.CodexMonitor(root=tmp)
            mon.quota = None
            sample_raw = {
                "rateLimits": {
                    "limitId": "codex",
                    "primary": {"usedPercent": 24, "windowDurationMins": 300, "resetsAt": 1999999999},
                }
            }

            class FakeTransport:
                def __init__(self, _emit):
                    self.closed = False

                def read_rate_limits(self, _cwd, *, wsl_target=None):
                    if wsl_target is None:
                        raise RuntimeError("没找到 codex 命令")
                    return sample_raw

                def close(self, async_wait=False):
                    self.closed = True

            with mock.patch.object(codex_rpc, "CodexTransport", FakeTransport), \
                 mock.patch.object(codex_rpc, "find_wsl_codex", return_value=("Ubuntu", "/usr/local/bin/codex")), \
                 mock.patch.object(codex, "save_json"):
                ok = mon._fetch_quota()

            self.assertTrue(ok)
            self.assertFalse(mon.quota_refreshing)
            self.assertEqual(mon.quota["source"], "codex_wsl")
            self.assertIn("WSL 账户额度", mon.quota_status())
            self.assertEqual(mon.wsl_note, "WSL (Ubuntu)")


class YieldClickThroughTests(unittest.TestCase):
    def test_yield_next_state_machine(self):
        # 未让开：只有「悬停 + 仅按修饰键」才进入让开
        self.assertFalse(yield_next(False, False, False))
        self.assertFalse(yield_next(False, True, False))
        self.assertFalse(yield_next(False, False, True))
        self.assertTrue(yield_next(False, True, True))
        # 已让开：松开 Ctrl 后只要鼠标还在桌宠上就保持让开，方便普通点击背后按钮
        self.assertTrue(yield_next(True, True, False))
        self.assertTrue(yield_next(True, True, True))
        # 鼠标离开桌宠立即恢复
        self.assertFalse(yield_next(True, False, False))
        self.assertFalse(yield_next(True, False, True))


class PeakHoursTests(unittest.TestCase):
    @staticmethod
    def _bj_ts(year, month, day, hour, minute=0):
        dt = datetime.datetime(year, month, day, hour, minute, tzinfo=peak_hours.BEIJING_TZ)
        return dt.timestamp()

    def test_detect_peak_rule(self):
        self.assertEqual(peak_hours.detect_peak_rule({"kind": "deepseek", "id": "deepseek"}), "deepseek")
        self.assertEqual(peak_hours.detect_peak_rule({"kind": "custom", "name": "智谱 GLM"}), "glm")
        self.assertEqual(
            peak_hours.detect_peak_rule({"kind": "custom", "name": "MyAPI", "url": "https://open.bigmodel.cn/api/v4"}),
            "glm",
        )
        self.assertIsNone(peak_hours.detect_peak_rule({"kind": "custom", "name": "OpenRouter"}))
        self.assertIsNone(peak_hours.detect_peak_rule({"kind": "copilot", "name": "GitHub Copilot"}))

    def test_deepseek_weekday_boundaries_and_weekend(self):
        # 2026-12-14 是周一
        mon_1030 = self._bj_ts(2026, 12, 14, 10, 30)
        info = peak_hours.evaluate_peak_hours("deepseek", ts=mon_1030)
        self.assertTrue(info["is_peak"])
        self.assertIn("12:00", info["next_text"])

        # 左闭右开：12:00 整已经是空闲半价
        mon_1200 = self._bj_ts(2026, 12, 14, 12, 0)
        info2 = peak_hours.evaluate_peak_hours("deepseek", ts=mon_1200)
        self.assertFalse(info2["is_peak"])
        self.assertIn("14:00", info2["next_text"])

        # 周日全天空闲
        sun_1500 = self._bj_ts(2026, 12, 13, 15, 0)
        info3 = peak_hours.evaluate_peak_hours("deepseek", ts=sun_1500)
        self.assertFalse(info3["is_peak"])
        self.assertTrue(info3["is_weekend"])
        self.assertEqual(info3["segments"], [(0, 1440, False)])
        self.assertIn("09:00", info3["next_text"])

    def test_glm_rules_and_qt_widget_render(self):
        _qapp()
        mon_1030 = self._bj_ts(2026, 12, 14, 10, 30)
        mon_1530 = self._bj_ts(2026, 12, 14, 15, 30)
        self.assertFalse(peak_hours.evaluate_peak_hours("glm", ts=mon_1030)["is_peak"])
        self.assertTrue(peak_hours.evaluate_peak_hours("glm", ts=mon_1530)["is_peak"])

        w = make_peak_hours_widget("deepseek", ts=mon_1030)
        self.assertIsNotNone(w)
        bar = w.findChild(PeakHoursBar)
        self.assertIsNotNone(bar)
        bar.resize(320, 28)
        pm = QPixmap(320, 28)
        bar.render(pm)
        self.assertFalse(pm.isNull())


class WhatsNewTests(unittest.TestCase):
    def test_version_diff_rules(self):
        # 全新安装不弹窗
        self.assertEqual(whats_new.count_new_items("", "1.1.5"), 0)
        # 同版本或 prerelease 升正式版不弹窗
        self.assertEqual(whats_new.count_new_items("1.1.5", "1.1.5"), 0)
        self.assertEqual(whats_new.count_new_items("1.1.5-beta.2", "1.1.5"), 0)
        # 从 1.1.4 升 1.1.5 -> 看到 1.1.5 的新功能
        self.assertGreaterEqual(whats_new.count_new_items("1.1.4", "1.1.5"), 4)
        self.assertTrue(whats_new.has_unseen("1.1.4", "1.1.5"))
        self.assertFalse(whats_new.has_unseen("1.1.5", "1.1.5"))
        # 跨版本升级合并统计
        self.assertGreater(
            whats_new.count_new_items("0.9.6", "1.1.5"),
            whats_new.count_new_items("1.1.4", "1.1.5"),
        )

    def test_whats_new_card_and_settings_jump_targets(self):
        _qapp()
        opened = []
        card = WhatsNewCard(on_open=lambda: opened.append(True))
        card.show_upgrade(4, version="1.1.5", timeout_ms=0)
        self.assertIn("4 个新功能", card.title_lbl.text())
        card.open_btn.click()
        self.assertEqual(opened, [True])
        self.assertFalse(card.isVisible())

        # SettingsPage 里的「✨ 新功能」分区与全部「去设置 ›」目标必须真实存在且可跳转
        with tempfile.TemporaryDirectory() as tmp:
            settings = QSettings(os.path.join(tmp, "test.ini"), QSettings.IniFormat)
            seen = {"marked": False}

            class StubPet:
                ai_mode_on = True
                yield_ctrl_on = True
                peak_hours_bar_on = True
                click_through_on = False
                settings = None
                providers = {}
                strip = None
                wellness = None
                anim = None

                def has_unseen_whats_new(self):
                    return not seen["marked"]

                def mark_whats_new_seen(self):
                    seen["marked"] = True

            pet = StubPet()
            pet.settings = settings
            page = SettingsPage(pet)
            page.refresh()
            self.assertIn("news", page._section_index)
            self.assertEqual(page._pill_btns["news"].text(), "✨ 新功能•")
            grid = page.pill_wrap.layout()
            self.assertEqual(grid.columnCount(), 4, "一行超过 4 个，小窗拉到最窄时文字会被裁")

            # 校验 RELEASES 中每条 go 链接的目标控件都在 _setting_targets 注册
            for rel in whats_new.RELEASES:
                for item in rel.get("items") or ():
                    go = item.get("go")
                    if go:
                        sec, target = go
                        self.assertIn(sec, page._section_index, f"missing section {sec}")
                        self.assertIsNotNone(page._setting_targets.get(target), f"missing target {target}")

            page.select_section("news")
            self.assertTrue(seen["marked"])
            self.assertEqual(page._pill_btns["news"].text(), "✨ 新功能")

            page.jump_to_setting("pet", "yield_ctrl")
            self.assertEqual(page._current_section, "pet")


class LedgerPrivacyAndRollingTests(unittest.TestCase):
    def test_ledger_hashes_session_and_rolls_over_limit(self):
        with tempfile.TemporaryDirectory() as tmp:
            raw_sid = "secret-session-uuid-1234567890"
            e = ledger.record(
                "hook",
                src="claude",
                ev="PreToolUse",
                tool="Bash",
                sid=raw_sid,
                result="received",
                detail="ok",
                ts=1700000000.0,
                base_dir=tmp,
            )
            self.assertIsNotNone(e)
            self.assertEqual(len(e["sid"]), 6)
            self.assertNotIn(raw_sid, json.dumps(e))

            # 写入超过 LEDGER_MAX 条，触发自动截断回 LEDGER_KEEP
            for i in range(ledger.LEDGER_MAX + 15):
                ledger.record("pet", src="claude", ev=f"ev_{i}", result="played", ts=1700000000 + i, base_dir=tmp)
            recent = ledger.read_recent("pet", limit=500, base_dir=tmp)
            self.assertLessEqual(len(recent), ledger.LEDGER_MAX)
            self.assertGreaterEqual(len(recent), ledger.LEDGER_KEEP)
            self.assertEqual(recent[-1]["ev"], f"ev_{ledger.LEDGER_MAX + 14}")

            lines = ledger.format_lines("hook", limit=10, base_dir=tmp)
            self.assertEqual(len(lines), 1)
            self.assertIn("PreToolUse", lines[0])
            self.assertIn("tool=Bash", lines[0])
            self.assertIn(f"#{e['sid']}", lines[0])


class PetIntegrationTests(unittest.TestCase):
    def test_pet_sync_yield_hover_toggles_passthrough_and_opacity(self):
        _qapp()
        from petapp.window import Pet
        pet = Pet.__new__(Pet)
        pet.yield_ctrl_on = True
        pet.click_through_on = False
        pet._yield_on = False
        pet._effective_passthrough = False
        pet._dragging = False
        pet._menu_open = False
        pet.on_top = True
        pet.hud = SimpleNamespace(isVisible=lambda: False, hide=lambda: None)
        pet.isVisible = lambda: True
        pet.frameGeometry = lambda: QRect(100, 100, 120, 120)
        pet._cancel_drag = lambda **_kw: None
        applied = []
        pet._apply_input_passthrough = lambda: applied.append(pet._yield_on)

        # 悬停但没按 Ctrl -> 不让开
        self.assertFalse(pet._sync_yield_hover(position=QPoint(150, 150), modifier_only=False))
        # 悬停 + 按 Ctrl -> 进入让开
        self.assertTrue(pet._sync_yield_hover(position=QPoint(150, 150), modifier_only=True))
        # 松开 Ctrl 但仍在桌宠上 -> 保持让开
        self.assertTrue(pet._sync_yield_hover(position=QPoint(160, 160), modifier_only=False))
        # 移出桌宠 -> 恢复
        self.assertFalse(pet._sync_yield_hover(position=QPoint(500, 500), modifier_only=False))
        self.assertEqual(applied, [True, False])

    def test_pet_whats_new_fresh_vs_upgrade_and_categorized_diagnostics(self):
        _qapp()
        from petapp.window import Pet
        with tempfile.TemporaryDirectory() as tmp:
            st = QSettings(os.path.join(tmp, "pet.ini"), QSettings.IniFormat)
            pet = Pet.__new__(Pet)
            pet.settings = st
            pet._pending_whats_new = None
            pet.whats_new_card = WhatsNewCard()

            # 1) 全新安装：不弹窗、不亮红点
            pet._init_whats_new_state()
            self.assertIsNone(pet._pending_whats_new)
            self.assertFalse(pet.has_unseen_whats_new())

            # 2) 老用户从 v1.1.4 升级（仅有 onboarded_v1，无 last_run_version）：应触发 v1.1.5 弹卡与红点
            st.remove("last_run_version")
            st.remove("whats_new_seen_version")
            st.setValue("onboarded_v1", True)
            pet._init_whats_new_state()
            self.assertIsNotNone(pet._pending_whats_new)
            self.assertTrue(pet.has_unseen_whats_new())

            # 3) 显式从 1.1.4 升级：标记待弹卡并亮红点
            st.setValue("last_run_version", "1.1.4")
            st.setValue("whats_new_seen_version", "1.1.4")
            pet._init_whats_new_state()
            self.assertIsNotNone(pet._pending_whats_new)
            self.assertTrue(pet.has_unseen_whats_new())

            # 3) 分类诊断报告（action / quota / display）
            pet.anim = SimpleNamespace(active_skin_id=lambda: "default")
            pet.port = 47828
            pet.codex_on = True
            pet.ai_mode_on = True
            pet.state = "idle"
            pet.base_state = "idle"
            pet.tracker = SimpleNamespace(sessions={})
            pet.pending = {}
            pet.codex = SimpleNamespace(quota={"source": "codex_wsl"}, quota_error="", wsl_note="WSL (Ubuntu)")
            pet.providers = {}
            pet.strip = None
            pet.isVisible = lambda: True
            pet.x = lambda: 100
            pet.y = lambda: 200
            pet.width = lambda: 120
            pet.height = lambda: 120
            pet.ax = 160.0
            pet.ay = 320.0
            pet.on_top = True
            pet.yield_ctrl_on = True
            pet._yield_on = False
            pet.click_through_on = False

            with mock.patch.object(common, "DATA_DIR", tmp):
                ledger.record("hook", src="claude", ev="PreToolUse", tool="Read", sid="abc", result="received", base_dir=tmp)
                ledger.record("pet", src="claude", ev="PreToolUse", tool="Read", sid="abc", result="played", detail="state=reading", base_dir=tmp)
                rep_action = pet.build_diagnostic_report("action")
                rep_quota = pet.build_diagnostic_report("quota")
                rep_display = pet.build_diagnostic_report("display")

            self.assertIn("[category=action]", rep_action)
            self.assertIn("Recent hook ledger", rep_action)
            self.assertIn("Recent pet ledger", rep_action)
            self.assertNotIn("Window: visible=", rep_action)

            self.assertIn("[category=quota]", rep_quota)
            self.assertIn("source=codex_wsl", rep_quota)
            self.assertIn("wsl=WSL (Ubuntu)", rep_quota)

            self.assertIn("[category=display]", rep_display)
            self.assertIn("Window: visible=True", rep_display)
            self.assertIn("yield_ctrl=True", rep_display)


class SettingsPopupBugfixTests(unittest.TestCase):
    def test_main_autowake_exits_silently_without_waking_panel(self):
        from petapp import main as pet_main, server, winutil
        with mock.patch.object(pet_main, "setup_log"), \
             mock.patch.object(winutil, "single_instance", return_value=False), \
             mock.patch.object(server, "wake_running_instance") as mock_wake, \
             mock.patch("sys.argv", ["usage-pet", "--autowake"]):
            rc = pet_main.main()
        self.assertEqual(rc, 0)
        mock_wake.assert_not_called()

        with mock.patch.object(pet_main, "setup_log"), \
             mock.patch.object(winutil, "single_instance", return_value=False), \
             mock.patch.object(server, "wake_running_instance", return_value=True) as mock_wake, \
             mock.patch.dict(os.environ), \
             mock.patch("sys.argv", ["usage-pet"]):
            os.environ.pop("CLAUDE_PROJECT_DIR", None)
            os.environ.pop("CLAUDECODE", None)
            rc = pet_main.main()
        self.assertEqual(rc, 0)
        mock_wake.assert_called_once()

    def test_stale_launcher_without_flag_stays_silent_inside_hook(self):
        from petapp import main as pet_main, server, winutil
        for name in ("CLAUDE_PROJECT_DIR", "CLAUDECODE"):
            with self.subTest(env=name), \
                 mock.patch.object(pet_main, "setup_log"), \
                 mock.patch.object(winutil, "single_instance", return_value=False), \
                 mock.patch.object(server, "wake_running_instance") as mock_wake, \
                 mock.patch.dict(os.environ, {name: "1"}), \
                 mock.patch("sys.argv", ["usage-pet"]):
                self.assertEqual(pet_main.main(), 0)
                mock_wake.assert_not_called()

    def test_wake_vbs_includes_autowake_flag(self):
        from petapp import install_hooks
        with tempfile.TemporaryDirectory() as tmp:
            open(os.path.join(tmp, "usage-pet.exe"), "wb").close()
            with mock.patch.object(install_hooks, "APP_DIR", tmp), \
                 mock.patch.object(install_hooks, "is_windows", return_value=True):
                wp = install_hooks.write_wake_script()
                with open(wp, "r", encoding="utf-16") as fh:
                    vbs = fh.read()
            self.assertIn("--autowake", vbs)
            self.assertIn("usage-pet.exe", vbs)

    def test_open_panel_exits_sticky_settings_unless_explicit_tab(self):
        _qapp()
        from petapp.window import Pet
        pet = Pet.__new__(Pet)
        pet.ai_mode_on = True
        pet.usage = SimpleNamespace(refresh_quota=mock.Mock())
        pet.frameGeometry = lambda: QRect(100, 100, 120, 120)

        nav_calls = []
        tab_calls = []
        shown = []

        class FakePanel:
            def __init__(self):
                self.section = "settings"
                self.provider = "claude"
                self.sections = {"claude": "quota", "codex": "quota"}
                self._vis = False

            def isVisible(self):
                return self._vis

            def hide(self):
                self._vis = False

            def navigate(self, prov, sec):
                nav_calls.append((prov, sec))
                self.section = sec

            def show_home(self):
                nav_calls.append("home")
                self.section = "overview"

            def show_tab(self, tab):
                tab_calls.append(tab)
                self.section = str(tab)

            def show_near(self, rect):
                shown.append(rect)
                self._vis = True

        pet.panel = FakePanel()
        # 1) 不带 tab 打开面板：应从粘滞的 settings 自动回到首页清单
        pet.open_panel(force_show=True)
        self.assertEqual(nav_calls, ["home"])
        self.assertEqual(pet.panel.section, "overview")

        # 2) 明确带 tab='settings' 打开：应正常进设置页
        pet.panel.hide()
        pet.open_panel(force_show=True, tab="settings")
        self.assertEqual(tab_calls, ["settings"])
        self.assertEqual(pet.panel.section, "settings")

    def test_quota_hud_requires_deliberate_click_release(self):
        _qapp()
        from PySide6.QtCore import QEvent, QPointF
        from PySide6.QtGui import QMouseEvent
        from petapp.hud import QuotaHud

        hud = QuotaHud()
        hud.resize(200, 60)
        clicks = []
        hud.clicked.connect(lambda: clicks.append(True))

        # 仅按下不抬起 -> 不触发
        ev_down = QMouseEvent(QEvent.MouseButtonPress, QPointF(20, 20), QPointF(20, 20), QPointF(120, 120),
                              Qt.LeftButton, Qt.LeftButton, Qt.NoModifier)
        hud.mousePressEvent(ev_down)
        self.assertEqual(clicks, [])

        # 拖动超过 6px 后抬起 -> 不触发
        ev_drag_up = QMouseEvent(QEvent.MouseButtonRelease, QPointF(40, 20), QPointF(40, 20), QPointF(140, 120),
                                 Qt.LeftButton, Qt.NoButton, Qt.NoModifier)
        hud.mouseReleaseEvent(ev_drag_up)
        self.assertEqual(clicks, [])

        # 原地轻点抬起 -> 触发一次
        hud.mousePressEvent(ev_down)
        ev_up = QMouseEvent(QEvent.MouseButtonRelease, QPointF(21, 21), QPointF(21, 21), QPointF(121, 121),
                            Qt.LeftButton, Qt.NoButton, Qt.NoModifier)
        hud.mouseReleaseEvent(ev_up)
        self.assertEqual(clicks, [True])


if __name__ == "__main__":
    unittest.main()
