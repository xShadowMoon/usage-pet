# -*- coding: utf-8 -*-
"""状态与安全：帮手计数、Esc 打断、乱序事件、外部 Agent 等你、备份与原子写、端口、全屏判断、更新回滚。"""

import datetime
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
import unittest
import warnings
from types import SimpleNamespace
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "src")
if SRC not in sys.path:
    sys.path.insert(0, SRC)

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QObject, QRect, Signal
from PySide6.QtWidgets import QApplication

from petapp import (agent_stats, cc_status, codex, common, install_hooks, server, strip, updater, usage, window,
                    winutil)
from petapp.providers.claude import ClaudeProvider
from petapp.providers.codex import CodexProvider
from petapp.sessions import SessionTracker
from petapp.window import Pet

IS_WIN = sys.platform.startswith("win")


def _iso(ts):
    return datetime.datetime.fromtimestamp(ts, datetime.timezone.utc).isoformat().replace("+00:00", "Z")


class TempCase(unittest.TestCase):
    def setUp(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.dir = td.name

    def path(self, *names):
        return os.path.join(self.dir, *names)

    def write(self, name, text):
        os.makedirs(os.path.dirname(self.path(name)), exist_ok=True)
        with open(self.path(name), "w", encoding="utf-8") as fh:
            fh.write(text)
        return self.path(name)

    def read(self, path):
        with open(path, "r", encoding="utf-8") as fh:
            return fh.read()


class SessionStateTests(TempCase):
    def setUp(self):
        super().setUp()
        self.t = SessionTracker()
        self.now = time.time() - 100
        self.send("UserPromptSubmit", prompt="x")
        self.s = self.t.sessions["s"]

    def send(self, ev, dt=0.0, **data):
        self.now += dt
        return self.t.apply(dict(data, hook_event_name=ev, session_id="s"), self.now)

    def test_missed_subagent_stop_does_not_leak_into_next_turn(self):
        self.send("SubagentStart", 1, agent_type="Explore")
        self.send("Stop", 5)
        self.assertEqual(self.s.subagents, 0)
        self.send("SubagentStart", 5, agent_type="Explore")
        self.send("UserPromptSubmit", 5)
        self.assertEqual(self.s.subagents, 0)

    def test_tool_start_arriving_after_stop_is_ignored(self):
        self.send("Stop", 5)
        upd = self.send("PreToolUse", 0.3, tool_name="Read", tool_input={"file_path": "a.py"})
        self.assertTrue(upd["quiet"])
        self.assertEqual((self.s.state, self.s.turn_started_at), ("idle", None))
        self.send("PreToolUse", 0.1, tool_name="Read", tool_input={}, agent_id="bg")     # 后台帮手还在干活
        self.assertEqual(self.s.state, "working")

    def test_tool_start_arriving_after_its_own_end_is_ignored(self):
        self.send("PostToolUse", 1, tool_name="Edit", tool_use_id="t1")
        self.send("PreToolUse", 0.1, tool_name="Edit", tool_use_id="t1", tool_input={"file_path": "a.py"})
        self.assertEqual(self.s.state, "thinking")
        self.assertEqual(self.s.changed, {"a.py"})
        self.send("PreToolUse", 0.1, tool_name="Edit", tool_use_id="t2", tool_input={"file_path": "b.py"})
        self.assertEqual(self.s.state, "working")

    def transcript(self, *rows):
        return self.write("t.jsonl", "".join(json.dumps(r) + "\n" for r in rows))

    def marker(self, ts, text="[Request interrupted by user]"):
        return {"type": "user", "timestamp": _iso(ts), "message": {"role": "user", "content": [
            {"type": "text", "text": text}]}}

    def test_escape_is_noticed_from_the_transcript(self):
        for text in ("[Request interrupted by user]", "[Request interrupted by user for tool use]"):
            self.send("UserPromptSubmit", 5)
            self.s.transcript = self.transcript(self.marker(self.now + 2, text), {"type": "system"})
            self.assertTrue(cc_status.apply_interrupts(self.t, {}, now=self.now + 4))
            self.assertEqual((self.s.state, self.s.turn_started_at), ("idle", None))

    def test_old_interrupt_or_new_activity_keeps_the_session_busy(self):
        self.s.transcript = self.transcript(self.marker(self.now - 30))
        self.assertFalse(cc_status.apply_interrupts(self.t, {}, now=self.now + 4))
        self.s.transcript = self.transcript(self.marker(self.now + 1), {"type": "assistant", "message": {}})
        self.assertFalse(cc_status.apply_interrupts(self.t, {}, now=self.now + 4))
        self.assertEqual(self.s.state, "thinking")

    def test_idle_status_file_ends_the_turn_only_when_newer(self):
        self.assertFalse(cc_status.apply_interrupts(self.t, {"s": {"status": "idle", "at": self.now - 5}},
                                                    now=self.now + 9))
        self.s.state = "waiting"
        fresh = {"s": {"status": "idle", "at": self.now + 5}}
        self.assertFalse(cc_status.apply_interrupts(self.t, fresh, {"s"}, self.now + 9), "卡片还在就不能收回")
        self.assertTrue(cc_status.apply_interrupts(self.t, fresh, (), self.now + 9))
        self.assertEqual(self.s.state, "idle")

    def test_interrupt_hook_ends_the_turn(self):
        self.assertEqual(self.send("Interrupt", 3, source="user")["event"], "interrupted")
        self.assertEqual(self.s.state, "idle")


class PetStateTests(unittest.TestCase):
    def pet(self):
        pet = SimpleNamespace(tracker=SessionTracker(), focus_on=False, focus_phase="work", _agent_states={})
        pet._agent_states_now = lambda: Pet._agent_states_now(pet)
        return pet

    def test_external_agent_waiting_survives_the_sweep(self):
        pet = self.pet()
        pet._agent_states[("gemini_cli", "")] = ("waiting", time.time() - 60)
        self.assertEqual(Pet._derived_base(pet), "waiting")
        pet.tracker.apply({"hook_event_name": "UserPromptSubmit", "session_id": "s"})
        self.assertEqual(Pet._derived_base(pet), "waiting")
        pet._agent_states[("gemini_cli", "")] = ("waiting", time.time() - window.AGENT_STATE_S - 1)
        self.assertEqual(Pet._derived_base(pet), "thinking")
        self.assertEqual(pet._agent_states, {})

    def test_midnight_is_a_valid_quiet_hour(self):
        self.assertEqual([window._hour(v, 23) for v in (0, "0", 24, "7", "", None, "x")], [0, 0, 0, 7, 23, 23, 23])

    def test_budget_alert_mark_is_saved(self):
        store = {}
        pet = SimpleNamespace(settings=SimpleNamespace(setValue=store.__setitem__))
        Pet._mark_budget_alert(pet, "day", "2026-12-22")
        self.assertEqual(pet._budget_alert_day, "2026-12-22")
        self.assertEqual(store, {"budget_alert_day": "2026-12-22"})


class ToggleTests(unittest.TestCase):
    def test_stopped_provider_no_longer_reacts(self):
        class Source(QObject):
            quota_changed = Signal()
            status_changed = Signal()
            quota = None

        for cls in (ClaudeProvider, CodexProvider):
            src = Source()
            seen = []
            with warnings.catch_warnings():
                warnings.simplefilter("error")
                p = cls(src)
                p.changed.connect(lambda: seen.append(1))
                src.quota_changed.emit()
                p.stop()
                p.stop()                        # 切 AI 模式时会停两次，不能再报断不开
            src.quota_changed.emit()
            src.status_changed.emit()
            self.assertEqual(seen, [1], cls.__name__)

    def test_toggling_does_not_send_a_request_each_time(self):
        hub = usage.UsageHub(cli_fallback=False)
        hub._last_fetch = time.time()
        with mock.patch.object(usage.threading, "Thread"):
            hub.start()
        self.assertGreater(hub._qdue, time.time() + 30)

        mon = codex.CodexMonitor(tempfile.gettempdir())
        mon._last_attempt = time.monotonic()
        stop = mock.Mock(is_set=mock.Mock(side_effect=[False, True]))
        with mock.patch.object(mon._quota_wake, "wait") as wait, mock.patch.object(mon, "_fetch_quota") as fetch:
            mon._quota_loop(stop)
        self.assertGreater(wait.call_args[0][0], 30)
        fetch.assert_not_called()


class HookSettingsTests(TempCase):
    def backups(self):
        return sorted(n for n in os.listdir(self.dir) if ".bak-" in n)

    def test_unchanged_settings_are_not_rewritten(self):
        path = self.write("settings.json", '{"model": "opus"}')
        self.assertTrue(install_hooks.install_hooks_api(path=path)[0])
        self.assertEqual(len(self.backups()), 1)
        with mock.patch.object(install_hooks.shutil, "copy2", side_effect=AssertionError("不该再备份")):
            self.assertTrue(install_hooks.install_hooks_api(path=path)[0])

    def test_only_first_and_recent_backups_are_kept(self):
        path = self.write("settings.json", "{}")
        for day in range(1, 9):
            self.write(f"settings.json.bak-2026010{day}-000000", str(day))
        self.write("settings.json.bak-mine", "x")
        install_hooks.write_settings(path, {"a": 1}, quiet=True)
        kept = self.backups()
        self.assertEqual(len(kept), install_hooks.KEEP_BACKUPS + 2)
        self.assertIn("settings.json.bak-20260101-000000", kept)
        self.assertIn("settings.json.bak-mine", kept)

    def test_failed_write_leaves_the_old_file_whole(self):
        path = self.write("settings.json", '{"model": "opus"}')
        with mock.patch.object(install_hooks.os, "replace", side_effect=OSError("disk")):
            self.assertFalse(install_hooks.install_hooks_api(path=path)[0])
        self.assertEqual(self.read(path), '{"model": "opus"}')
        self.assertEqual([n for n in os.listdir(self.dir) if n.startswith(".tmp_")], [])

    @unittest.skipIf(IS_WIN, "Windows 上建软链接要管理员权限")
    def test_symlinked_settings_stay_a_symlink(self):
        real = self.write("dotfiles/settings.json", "{}")
        os.symlink(real, self.path("settings.json"))
        install_hooks.write_settings(self.path("settings.json"), {"a": 1}, quiet=True)
        self.assertTrue(os.path.islink(self.path("settings.json")))
        self.assertEqual(json.loads(self.read(real)), {"a": 1})

    def test_status_reports_a_stale_port(self):
        path = self.write("settings.json", "{}")
        for port in (47828, 47829):
            install_hooks.install_hooks_api(port=port, path=path)
            self.assertTrue(install_hooks.hooks_status(path=path, port=port)["port_matches"])
            self.assertFalse(install_hooks.hooks_status(path=path, port=47830)["port_matches"])
        for name in ("gemini", "cursor"):
            getattr(agent_stats, f"install_{name}_hooks")(port=47829, home_dir=self.dir)
            status = getattr(agent_stats, f"{name}_hooks_status")
            self.assertTrue(status(home_dir=self.dir, port=47829)["port_matches"])
            self.assertFalse(status(home_dir=self.dir, port=47828)["port_matches"])

    def test_startup_repair_follows_a_changed_port(self):
        pet = SimpleNamespace(ai_mode_on=True, port=47829, approvals_on=True)
        ok = {"installed": True, "path_matches": True, "port_matches": False, "error": ""}
        with mock.patch.object(install_hooks, "hooks_status", return_value=ok), \
                mock.patch.object(install_hooks, "install_hooks_api") as claude, \
                mock.patch.object(agent_stats, "gemini_hooks_status", return_value=ok), \
                mock.patch.object(agent_stats, "install_gemini_hooks") as gemini, \
                mock.patch.object(agent_stats, "cursor_hooks_status", return_value={"installed": False}), \
                mock.patch.object(agent_stats, "install_cursor_hooks") as cursor:
            Pet._auto_repair_hooks_path(pet)
            claude.assert_called_once()
            gemini.assert_called_once_with(port=47829)
            cursor.assert_not_called()
            pet.port = None                     # 端口没起来时不能把 None 写进设置
            Pet._auto_repair_hooks_path(pet)
            claude.assert_called_once()

    def test_busy_port_is_skipped(self):
        with socket.socket() as busy:
            busy.bind(("127.0.0.1", 0))
            busy.listen()
            taken = busy.getsockname()[1]
            srv = server.EventServer(port=taken)
            self.addCleanup(srv.stop)
            self.assertNotEqual(srv.start(), taken)


class DataFileTests(TempCase):
    def test_broken_data_file_is_kept_before_it_is_overwritten(self):
        with mock.patch.object(common, "DATA_DIR", self.path("data")):
            mine = self.write("data/prices.json", '{"a": [1, 2')
            other = self.write("claude/settings.json", "{oops")
            self.assertEqual(common.load_json(mine, {}), {})
            self.assertEqual(common.load_json(other, {}), {})
            self.assertTrue(common.save_json(mine, {}))
        self.assertEqual(self.read(mine + ".broken"), '{"a": [1, 2')
        self.assertEqual(os.listdir(self.path("claude")), ["settings.json"])

    def test_failed_save_is_reported(self):
        target = self.path("x.json")
        with mock.patch.object(common.os, "replace", side_effect=OSError("disk full")):
            self.assertFalse(common.save_json(target, {}))
        self.assertIn("disk full", common.SAVE_ERRORS["x.json"][1])
        self.assertTrue(common.save_json(target, {}))
        self.assertNotIn("x.json", common.SAVE_ERRORS)


class FullscreenTests(unittest.TestCase):
    MON = (0, 0, 1920, 1080)

    def test_maximized_window_and_task_switcher_are_not_fullscreen(self):
        check = winutil.is_fullscreen_window
        over = (-8, -8, 1928, 1088)
        self.assertFalse(check("Notepad", 0x15CF0000, True, over, self.MON))
        self.assertFalse(check("Chrome_WidgetWin_1", 0x15040000, True, over, self.MON))
        self.assertFalse(check("XamlExplorerHostIslandWindow", 0x94000000, False, self.MON, self.MON))
        self.assertTrue(check("Chrome_WidgetWin_1", 0x17000000, True, self.MON, self.MON))
        self.assertFalse(check("Windows.UI.Core.CoreWindow", 0x94000000, False, self.MON, self.MON))
        self.assertTrue(check("ApplicationFrameWindow", 0x94000000, False, self.MON, self.MON))
        self.assertTrue(check("UnityWndClass", 0x94000000, False, self.MON, self.MON))
        self.assertFalse(check("UnityWndClass", 0x94000000, False, (0, 0, 1600, 900), self.MON))

    def test_mixed_scaling_matches_the_right_screen(self):
        QApplication.instance() or QApplication([])
        # 主屏 2560x1440 缩放 150%，右边副屏 1920x1080 缩放 100%：Qt 里副屏的左上角仍是 2560
        main, side = (0, 0, 2560, 1440), (2560, 0, 4480, 1080)
        geoms = {main: QRect(0, 0, 1707, 960), side: QRect(2560, 0, 1920, 1080)}
        for bar_on, geom in geoms.items():
            for full in geoms:
                bar = SimpleNamespace(
                    fullscreen_check=lambda full=full: full, _fs_hidden=None, _keep_on_top=lambda: None,
                    apply_visibility=lambda: None, target_screen=lambda geom=geom, on=bar_on: SimpleNamespace(
                        geometry=lambda: geom, devicePixelRatio=lambda: 1.5 if on == main else 1.0))
                strip.QuotaStrip._check_fullscreen(bar)
                self.assertEqual(bar._fs_hidden, full == bar_on, (bar_on, full))


class UpdaterTests(TempCase):
    def remove_when_released(self, path, timeout=15):
        """等别的进程放开文件再删，不然 Windows 上临时目录清不掉。"""
        deadline = time.time() + timeout
        while True:
            try:
                os.remove(path)
                return
            except PermissionError:
                if time.time() > deadline:
                    raise
                time.sleep(0.1)

    def age_installed_files(self):
        """装好的文件总比新下载的旧。robocopy 会跳过大小和时间都一样的文件，几乎同时写出来的 old/new 会被它当成没变。"""
        for folder, _, names in os.walk(self.path("app")):
            for name in names:
                os.utime(os.path.join(folder, name), (time.time() - 3600,) * 2)

    def test_update_without_checksum_is_refused(self):
        with mock.patch.object(updater, "make_url_opener", side_effect=AssertionError("不该下载")):
            with self.assertRaisesRegex(ValueError, "SHA256"):
                updater.download_and_stage_zip("https://example.test/a.zip", updates_dir=self.dir)

    def test_network_errors_are_retried_and_explained(self):
        import socket
        import urllib.error
        calls = []

        def flaky(*_a, **_k):
            calls.append(1)
            if len(calls) < 3:
                raise urllib.error.URLError(socket.gaierror(11001, "getaddrinfo failed"))
            resp = mock.MagicMock()
            resp.__enter__.return_value.read.return_value = b"[]"
            return resp

        with mock.patch.object(updater, "RETRY_WAITS", (0, 0)):
            with mock.patch.object(updater, "make_url_opener", return_value=flaky):
                self.assertFalse(updater.check_latest_release()["has_update"])
            self.assertEqual(len(calls), 3)
            refused = mock.Mock(side_effect=urllib.error.HTTPError("u", 403, "rate limit", {}, None))
            with self.assertRaises(urllib.error.HTTPError):
                updater.with_retry(refused)
            self.assertEqual(refused.call_count, 1)
        text = updater.error_text("检查更新失败", urllib.error.URLError(socket.gaierror(11001, "getaddrinfo failed")))
        self.assertEqual(text, "检查更新失败：连不上 GitHub，请检查网络后重试")
        self.assertIn("SHA256", updater.error_text("更新失败", ValueError("SHA256 不对")))

    def test_truncated_download_is_retried(self):
        import hashlib
        import io
        import zipfile
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            zf.writestr("usage-pet/usage-pet.exe", b"MZ")
        data, sizes = buf.getvalue(), [10, None]

        def fake_open(*_a, **_k):
            resp = mock.MagicMock()
            resp.__enter__.return_value.headers = {"Content-Length": str(len(data))}
            resp.__enter__.return_value.read = io.BytesIO(data[:sizes.pop(0)]).read
            return resp

        with mock.patch.object(updater, "RETRY_WAITS", (0, 0)), \
                mock.patch.object(updater, "make_url_opener", return_value=fake_open), \
                mock.patch.object(updater, "_download_bytes", return_value=hashlib.sha256(data).hexdigest().encode()):
            stage, _ = updater.download_and_stage_zip("https://example.test/a.zip", updates_dir=self.dir,
                                                      sha256_url="https://example.test/a.sha256")
        self.assertTrue(os.path.isfile(os.path.join(stage, "usage-pet.exe")))

    def test_updating_flag_only_counts_while_its_script_runs(self):
        flag = self.path("updating")
        self.assertFalse(updater.update_in_progress(flag))
        self.write("updating", "4321")
        with mock.patch.object(updater.winutil, "pid_alive", return_value=True):
            self.assertTrue(updater.update_in_progress(flag))
        with mock.patch.object(updater.winutil, "pid_alive", return_value=False):
            self.assertFalse(updater.update_in_progress(flag))
        self.assertFalse(os.path.exists(flag), "脚本已经不在了，旧标记要删掉")

    @unittest.skipUnless(IS_WIN, "更新脚本只在 Windows 上跑")
    def test_pet_started_during_update_is_closed_and_flag_removed(self):
        import shutil
        # 拿系统自带的 ping 冒充桌宠：能一直占着文件，新版启动时没有参数会马上退出
        ping = os.path.join(os.environ["SystemRoot"], "System32", "PING.EXE")
        for name in ("app/usage-pet.exe", "stage/usage-pet.exe"):
            self.write(name, "")
            shutil.copyfile(ping, self.path(*name.split("/")))
        self.write("app/_internal/lib.txt", "old")
        self.write("stage/_internal/lib.txt", "new")
        self.write("app/data/no-autowake", "user")
        self.age_installed_files()
        ps1 = updater.write_windows_update_script(self.path("stage"), self.path("app"), pid=999999,
                                                  updates_dir=self.path("updates"))
        flag = self.path("app", "data", "updating")
        stray = subprocess.Popen([self.path("app", "usage-pet.exe"), "-n", "120", "127.0.0.1"],
                                 stdout=subprocess.DEVNULL)
        self.addCleanup(lambda: stray.poll() is None and stray.kill())
        run = subprocess.Popen(["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
                                "-File", ps1], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.addCleanup(lambda: run.poll() is None and run.kill())
        seen, deadline = False, time.time() + 90
        while run.poll() is None and time.time() < deadline:
            seen = seen or updater.update_in_progress(flag)
            time.sleep(0.05)
        log = self.read(self.path("updates", "update.log"))
        self.assertEqual(run.poll(), 0, log)
        self.assertTrue(seen, "更新期间没有看到标记")
        self.assertIsNotNone(stray.poll(), log)
        self.assertIn("Stopping usage-pet", log)
        self.assertEqual(self.read(self.path("app", "_internal", "lib.txt")).lstrip("\ufeff"), "new")
        self.assertFalse(os.path.exists(flag))
        self.assertTrue(os.path.exists(self.path("app", "data", "no-autowake")), "用户自己关的自动叫醒不能动")
        # 脚本最后拉起的假桌宠可能还没退完
        self.remove_when_released(self.path("app", "usage-pet.exe"))

    @unittest.skipUnless(IS_WIN, "钩子脚本只在 Windows 上跑")
    def test_hook_does_not_wake_the_pet_during_update(self):
        import shutil
        import socket
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        os.makedirs(self.path("app", "tools"))
        shutil.copy(os.path.join(root, "scripts", "claude-pet-notify.cmd"), self.path("app", "tools"))
        woke = self.path("woke.txt")
        with open(self.path("app", "wake.vbs"), "w", encoding="utf-16") as fh:
            fh.write(f'CreateObject("Scripting.FileSystemObject").CreateTextFile("{woke}").Close\r\n')
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = str(sock.getsockname()[1])

        def fire(wait):
            subprocess.run(["cmd", "/c", "call", self.path("app", "tools", "claude-pet-notify.cmd"), "hook", port, "wake"],
                           input=b"{}", timeout=30)
            deadline = time.time() + wait
            while time.time() < deadline and not os.path.exists(woke):
                time.sleep(0.1)
            return os.path.exists(woke)

        self.write("app/data/updating", "1")
        self.assertFalse(fire(4))
        os.remove(self.path("app", "data", "updating"))
        self.assertTrue(fire(20))
        # 文件一出现就算叫醒了，这时脚本可能还没关掉它
        self.remove_when_released(woke)

    @unittest.skipUnless(IS_WIN, "更新脚本只在 Windows 上跑")
    def test_failed_update_restores_assets_and_tools(self):
        files = ("run.bat", "_internal/lib.txt", "tools/notify.cmd", "assets/default/a.txt")
        for name in files:
            self.write("app/" + name, "old")
            self.write("stage/" + name, "new")
        self.write("stage/tools/extra.cmd", "new")
        self.write("app/assets/mine.gif", "user")
        self.age_installed_files()
        ps1 = updater.write_windows_update_script(self.path("stage"), self.path("app"), pid=999999,
                                                  updates_dir=self.path("updates"))
        # 故意不放主程序，更新脚本最后启动它时会失败，正好走到回滚
        res = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
                              "-File", ps1], capture_output=True, timeout=90)
        log = self.read(self.path("updates", "update.log"))
        self.assertEqual(res.returncode, 1, log)
        self.assertIn("Rollback completed", log)
        self.assertFalse(os.path.exists(self.path("app", "data", "updating")), log)
        self.assertEqual([self.read(self.path("app", n)).lstrip("\ufeff") for n in files], ["old"] * len(files), log)
        self.assertFalse(os.path.exists(self.path("app", "tools", "extra.cmd")))
        self.assertEqual(self.read(self.path("app", "assets", "mine.gif")), "user")


if __name__ == "__main__":
    unittest.main()
