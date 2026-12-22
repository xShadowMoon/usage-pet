# -*- coding: utf-8 -*-
"""检修清单首批修复的回归测试：右键菜单、沉底、一键接入、额度停更、价格表、审批卡长命令。"""

import json
import os
import sys
import tempfile
import time
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "src")
if SRC not in sys.path:
    sys.path.insert(0, SRC)

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPoint
from PySide6.QtGui import QContextMenuEvent
from PySide6.QtWidgets import QApplication, QPushButton, QTextBrowser

from petapp import agent_stats, strip, usage, winutil
from petapp.approval import ApprovalCard
from petapp.providers.claude import ClaudeProvider


def _app():
    return QApplication.instance() or QApplication([])


class _Settings(dict):
    def value(self, key, default=None, type=None):
        v = self.get(key, default)
        return type(v) if type is not None and v is not None else v

    def setValue(self, key, value):
        self[key] = value


class _Signal:
    def connect(self, _fn):
        pass

    def disconnect(self, _fn):
        pass


class _Provider:
    name = "Claude"
    icon = "✳"
    panel = "claude"
    changed = _Signal()

    def state(self, now=None):
        return {"id": "claude", "kind": "claude", "name": "Claude", "icon": "✳", "panel": "claude",
                "windows": [{"key": "five_hour", "label": "5 小时", "used": 40.0, "resets_at": time.time() + 3600,
                             "unit": "%", "detail": ""}],
                "fetched_at": time.time(), "age": 0.0, "error_kind": "", "error": "", "error_short": ""}


class StripTests(unittest.TestCase):
    def setUp(self):
        _app()
        self.strip = strip.QuotaStrip(lambda: {"claude": _Provider()}, _Settings(), fullscreen_check=lambda: None)
        self.addCleanup(self.strip.deleteLater)
        self.addCleanup(self.strip.hide)

    def test_context_menu_opens_on_right_click(self):
        for expanded in (False, True):
            self.strip.set_expanded(expanded)
            shown = []
            real_build = self.strip.build_menu

            def build(cell=None):
                menu = real_build(cell=cell)
                menu.exec = lambda *_a, m=menu: shown.append([a.text() for a in m.actions()])   # 不真弹，免得卡住测试
                return menu

            with mock.patch.object(self.strip, "build_menu", build):
                pos = QPoint(self.strip.width() // 2, self.strip.height() // 2)
                self.strip.contextMenuEvent(QContextMenuEvent(QContextMenuEvent.Mouse, pos, QPoint(5000, 5000)))
            self.assertEqual(len(shown), 1)
            self.assertIn("顶部条尺寸", shown[0])
            self.assertFalse(self.strip._menu_open)

    def test_periodic_check_restores_topmost_but_not_under_open_menu(self):
        self.assertTrue(self.strip.isVisible())
        with mock.patch.object(winutil, "ensure_topmost") as fix:
            self.strip._check_fullscreen()
            self.assertEqual(fix.call_count, 1)
            self.strip._menu_open = True
            self.strip._check_fullscreen()
            self.strip._menu_open = False
            self.strip.hide()
            self.strip._keep_on_top()
            self.assertEqual(fix.call_count, 1)


@unittest.skipUnless(sys.platform.startswith("win"), "需要真实的 Windows 窗口层级")
class EnsureTopmostWindowsTests(unittest.TestCase):
    def test_sunk_window_is_raised_without_taking_focus(self):
        import ctypes
        from ctypes import wintypes
        u = ctypes.WinDLL("user32", use_last_error=True)
        u.CreateWindowExW.restype = wintypes.HWND
        u.CreateWindowExW.argtypes = [wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD] + \
            [ctypes.c_int] * 4 + [wintypes.HWND, wintypes.HMENU, wintypes.HINSTANCE, wintypes.LPVOID]
        u.SetWindowPos.argtypes = [wintypes.HWND, ctypes.c_void_p] + [ctypes.c_int] * 4 + [ctypes.c_uint]
        u.DestroyWindow.argtypes = [wintypes.HWND]
        u.GetForegroundWindow.restype = wintypes.HWND

        def make(ex):
            hwnd = u.CreateWindowExW(ex, "STATIC", "t", 0x80000000 | 0x10000000, 10, 10, 80, 40, None, None, None, None)
            self.assertTrue(hwnd, ctypes.get_last_error())
            self.addCleanup(u.DestroyWindow, hwnd)
            return hwnd

        bar = make(0x8 | 0x80)                     # WS_EX_TOPMOST | WS_EX_TOOLWINDOW
        self.assertFalse(winutil.ensure_topmost(bar), "没沉就不该动它")
        normal = make(0)
        u.SetWindowPos(bar, ctypes.c_void_p(-2), 0, 0, 0, 0, 0x13)      # 系统把它降级成普通窗口
        u.SetWindowPos(normal, ctypes.c_void_p(0), 0, 0, 0, 0, 0x13)    # 普通窗口盖到上面
        self.assertTrue(winutil._sunk_below_normal(bar))
        before = u.GetForegroundWindow()
        self.assertTrue(winutil.ensure_topmost(bar))
        self.assertFalse(winutil._sunk_below_normal(bar))
        self.assertEqual(u.GetForegroundWindow(), before)
        self.assertFalse(winutil.ensure_topmost(bar))


class AgentConfigTests(unittest.TestCase):
    CASES = ((agent_stats.gemini_settings_path, agent_stats.install_gemini_hooks,
              agent_stats.uninstall_gemini_hooks, agent_stats.gemini_hooks_status),
             (agent_stats.cursor_hooks_path, agent_stats.install_cursor_hooks,
              agent_stats.uninstall_cursor_hooks, agent_stats.cursor_hooks_status))

    def _write(self, path, raw):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as fh:
            fh.write(raw)

    def _read(self, path):
        with open(path, "rb") as fh:
            return fh.read()

    def test_unreadable_config_is_never_overwritten(self):
        raws = (b'{\n  // my theme\n  "theme": "Dark"\n}', b'{"theme": ', b'[1]', b'{"hooks": []}',
                b'{"hooks": {"stop": "x", "BeforeTool": "x"}}', b'\xff\xfe\x00')
        for path_fn, install, uninstall, _status in self.CASES:
            for raw in raws:
                with self.subTest(fn=install.__name__, raw=raw), tempfile.TemporaryDirectory() as td:
                    path = path_fn(td)
                    self._write(path, raw)
                    for fn in (install, uninstall):
                        ok, why = fn(home_dir=td)
                        self.assertFalse(ok)
                        self.assertIn("没有改动", why)
                    self.assertEqual(self._read(path), raw)
                    self.assertEqual(os.listdir(os.path.dirname(path)), [os.path.basename(path)])

    def test_bom_config_is_merged_and_backed_up_once(self):
        raw = b"\xef\xbb\xbf" + json.dumps({"theme": "Dark", "hooks": {"stop": [{"command": "mine"}]}}).encode()
        for path_fn, install, uninstall, status in self.CASES:
            with self.subTest(fn=install.__name__), tempfile.TemporaryDirectory() as td:
                path = path_fn(td)
                self._write(path, raw)
                self.assertTrue(install(home_dir=td)[0])
                self.assertTrue(install(home_dir=td)[0])       # 重复接入内容不变，不能拿新文件盖掉备份
                self.assertEqual(self._read(path + ".usage-pet.bak"), raw)
                data = json.loads(self._read(path))
                self.assertEqual(data["theme"], "Dark")
                self.assertIn({"command": "mine"}, data["hooks"]["stop"])
                self.assertTrue(status(td)["installed"])
                self.assertTrue(uninstall(home_dir=td)[0])
                self.assertEqual(json.loads(self._read(path))["hooks"], {"stop": [{"command": "mine"}]})


class QuotaFreshnessTests(unittest.TestCase):
    def setUp(self):
        _app()
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        p = mock.patch.object(usage, "data_path", side_effect=lambda *a: os.path.join(td.name, *a))
        p.start()
        self.addCleanup(p.stop)
        self.now = 1_800_000_000.0
        clock = mock.patch.object(usage.time, "time", side_effect=lambda: self.now)
        clock.start()
        self.addCleanup(clock.stop)
        self.opus = 10.0
        test = self

        class Fetcher:
            cli_allowed = False
            during = None

            def fetch(self):
                if self.during:
                    self.during()
                return {"fetched_at": test.now, "source": "api", "plan": "", "extra": {}, "breakdown": [],
                        "money": [{"key": "m", "label": "附加额度", "limit": 10.0, "used": 1.0, "remaining": 9.0}],
                        "windows": [{"key": k, "label": k, "used": u, "resets_at": test.now + 6 * 86400}
                                    for k, u in (("five_hour", 5.0), ("seven_day", 6.0), ("seven_day_opus", test.opus))]}

        self.fetcher = Fetcher()
        self.hub = usage.UsageHub(cli_fallback=False, fetcher=self.fetcher)

    def push(self, used=50):
        self.hub.update_from_statusline({"five_hour": {"used_percentage": used, "resets_at": self.now + 9000}})

    def test_constant_pushes_do_not_starve_api(self):
        polls = 0
        self.hub._qdue = self.now
        for _ in range(720):                    # 2 小时，每 10 秒推一次
            if self.now >= self.hub._qdue:
                self.opus += 1
                self.hub._qdue, _b = self.hub._quota_once(300)
                polls += 1
            self.push()
            self.now += 10
        self.assertGreaterEqual(polls, 7)
        self.assertLessEqual(polls, 10, "推送期间不该比平时问得更勤")
        self.assertEqual(self.hub.window("five_hour")["used"], 50.0)
        self.assertEqual(self.hub.window("seven_day_opus")["used"], self.opus)

    def test_push_does_not_shorten_rate_limit_backoff(self):
        self.hub._qdue = self.now + 3600
        self.now += 2000
        self.push()
        self.assertEqual(self.hub._qdue, 1_800_000_000.0 + 3600)

    def test_unpushed_windows_age_and_expire(self):
        self.hub._quota_once(300)
        self.now += 1500
        self.push()
        self.assertEqual(self.hub.window("five_hour")["age"], 0)
        self.assertEqual(self.hub.window("seven_day_opus")["age"], 1500)
        self.assertEqual(self.hub.detail_age(), 1500)
        self.now += 400
        self.push()
        self.assertIsNone(self.hub.window("seven_day_opus"))
        wins = ClaudeProvider(self.hub).snapshot(self.now)[0]
        self.assertEqual([w["key"] for w in wins], ["five_hour"])

    def test_push_during_request_keeps_new_model_windows(self):
        self.hub._quota_once(300)
        self.now += 900
        self.opus = 77.0
        self.fetcher.during = self.push
        self.hub._quota_once(300)
        self.assertEqual(self.hub.window("five_hour")["used"], 50.0)
        self.assertEqual(self.hub.window("seven_day_opus")["used"], 77.0)
        self.assertEqual(self.hub.window("seven_day_opus")["age"], 0)


class PriceTests(unittest.TestCase):
    def test_current_models_use_official_prices(self):
        # https://platform.claude.com/docs/en/about-claude/pricing （2026-12-22 核对）
        for model, price in {"claude-fable-5-2": (8, 40, 0.20), "claude-mythos-5-2": (8, 40, 0.20),
                             "claude-opus-5-6": (4, 20, 0.20), "claude-opus-5-5": (4, 20, 0.20),
                             "claude-sonnet-5-6": (2, 10, 0.10), "claude-sonnet-5-5": (2, 10, 0.10),
                             "claude-sonnet-5": (2, 10, 0.20), "claude-opus-5": (5, 25, 0.50),
                             "claude-haiku-5-5": (0.10, 0.50, 0.01)}.items():
            self.assertEqual(usage.price_for(model, {}), price, model)
            self.assertEqual(usage.price_for(model + "[1m]", {}), price, model)


class ApprovalReadTests(unittest.TestCase):
    def setUp(self):
        _app()
        self.card = ApprovalCard()
        self.decisions = []
        self.card.decided.connect(lambda _rid, d: self.decisions.append(d))
        self.addCleanup(self.card.deleteLater)
        self.addCleanup(self.card.clear)

    def present(self, command, tool="Bash"):
        inp = {"command": command} if tool == "Bash" else {"text": command}
        self.card.present({"rid": "r", "deadline": time.time() + 60, "payload": {
            "tool_name": tool, "tool_input": inp, "permission_suggestions": [
                {"type": "addRules", "behavior": "allow", "destination": "session", "rules": [{"toolName": tool}]}]}})
        _app().processEvents()

    def unlock(self):
        self.card._locked_until = 0.0
        self.card._unlock()

    def btn(self, text):
        return next(b for b in self.card.frame.findChildren(QPushButton) if b.text() == text)

    def test_long_command_is_complete_and_must_be_read(self):
        for tool in ("Bash", "mcp__srv__run", "Other"):
            with self.subTest(tool=tool):
                self.present("echo " + "a " * 2000 + "; rm -rf ~", tool)
                view = self.card.frame.findChild(QTextBrowser)
                self.assertIn("rm -rf ~", view.toPlainText())
                self.unlock()
                self.assertFalse(self.btn("允许").isEnabled())
                self.assertFalse(self.btn("总是允许").isEnabled())
                self.assertTrue(self.btn("拒绝").isEnabled())
                bar = view.verticalScrollBar()
                bar.setValue(bar.maximum() // 2)
                self.assertFalse(self.btn("允许").isEnabled())
                bar.setValue(bar.maximum())
                self.assertTrue(self.btn("允许").isEnabled())
                self.assertTrue(self.btn("总是允许").isEnabled())

    def test_scrolling_while_locked_counts_after_unlock(self):
        self.present("x\n" * 200)
        bar = self.card.frame.findChild(QTextBrowser).verticalScrollBar()
        bar.setValue(bar.maximum())
        self.assertFalse(self.btn("允许").isEnabled())
        self.unlock()
        self.assertTrue(self.btn("允许").isEnabled())

    def test_short_command_needs_no_scrolling(self):
        self.present("x\n" * 200)
        self.present("git status")
        self.unlock()
        self.btn("允许").click()
        self.assertEqual(self.decisions, [{"behavior": "allow"}])


if __name__ == "__main__":
    unittest.main()
