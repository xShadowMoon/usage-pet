# -*- coding: utf-8 -*-
"""额度准确性：走势不丢峰值、Codex 窗口归位、开关后不留旧线程、来源与时间、提醒阈值、本机端口拒绝网页。"""

import http.client
import json
import os
import socket
import sys
import tempfile
import threading
import time
import unittest
from types import SimpleNamespace
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "src")
if SRC not in sys.path:
    sys.path.insert(0, SRC)

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from petapp import codex, server, usage
from petapp.providers import alert_level, win_value_text
from petapp.providers.claude import ClaudeProvider
from petapp.providers.codex import CodexProvider
from petapp.strip import cell_model
from petapp.window import Pet


def _app():
    return QApplication.instance() or QApplication([])


class HubCase(unittest.TestCase):
    def setUp(self):
        _app()
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        for mod in (usage, codex):
            p = mock.patch.object(mod, "data_path", side_effect=lambda *a: os.path.join(td.name, *a))
            p.start()
            self.addCleanup(p.stop)


class HistoryTests(HubCase):
    RESET = 1_800_500_000

    def test_frequent_pushes_keep_points_and_peaks(self):
        h = usage.QuotaHistory()
        t0 = 1_800_000_000
        for i in range(0, 3 * 3600, 20):                 # 3 小时，每 20 秒推一次，周额度不变
            five = 90 if 3600 <= i < 3700 else 10
            h.add(t0 + i, five, 40, self.RESET)
        self.assertGreaterEqual(len(h.points), 40)
        self.assertLessEqual(len(h.points), 60)
        self.assertEqual(max(p[1] for p in h.points), 90)
        self.assertEqual(usage.QuotaHistory().points, h.points)

    def test_alternating_sessions_do_not_flood_history(self):
        h = usage.QuotaHistory()
        for i in range(0, 1200, 5):
            h.add(1_800_000_000 + i, 30, 41 if i % 10 else 40, self.RESET)
        self.assertLess(len(h.points), 10)

    def test_window_reset_starts_a_new_point(self):
        h = usage.QuotaHistory()
        h.add(1000, 95, 60, self.RESET)
        h.add(1060, 1, 60, self.RESET)
        self.assertEqual([p[1] for p in h.points], [95, 1])

    def test_week_prediction_survives_long_plateaus(self):
        h = usage.QuotaHistory()
        now = 1_800_000_000
        for i in range(0, 6 * 3600 + 1, 60):             # 6 小时涨 6%，每小时一级台阶
            h.add(now - 6 * 3600 + i, 10, 40 + i // 3600, self.RESET)
        self.assertAlmostEqual(h.predict_week(46, self.RESET, now), 54 * 3600, delta=600)

    def test_five_hour_prediction_works_with_two_second_pushes(self):
        hub = usage.UsageHub(cli_fallback=False)
        now = [1_800_000_000.0]
        reset = now[0] + 9000
        with mock.patch.object(usage.time, "time", side_effect=lambda: now[0]):
            for i in range(0, 3600, 2):                  # 1 小时从 10% 涨到 40%；另一个会话偶尔推旧数
                used = 10 + i // 120
                if i % 50 == 0:
                    used -= 3
                hub.update_from_statusline({"five_hour": {"used_percentage": used, "resets_at": reset}})
                now[0] += 2
            eta = hub.predict("five_hour")
        self.assertIsNotNone(eta)
        self.assertAlmostEqual(eta, 61 * 120, delta=600)


class ThreadTests(HubCase):
    def test_restart_during_request_leaves_one_quota_thread(self):
        gate, entered, calls = threading.Event(), threading.Event(), []

        class Fetcher:
            cli_allowed = False

            def fetch(self):
                calls.append(threading.current_thread())
                if len(calls) == 1:
                    entered.set()
                    gate.wait(5)
                raise usage.QuotaError("net", "offline")

        hub = usage.UsageHub(cli_fallback=False, fetcher=Fetcher())
        with mock.patch.object(hub.scanner, "scan_all", return_value=False), \
                mock.patch.object(hub.scanner, "save"):
            hub.start()
            old = list(hub._threads)
            self.assertTrue(entered.wait(3))
            t0 = time.monotonic()
            hub.stop(wait=False)
            self.assertLess(time.monotonic() - t0, 0.5, "切换开关不能卡住界面")
            hub.start()
            gate.set()
            for t in old:
                t.join(3)
            self.assertFalse(any(t.is_alive() for t in old))
            self.assertEqual(sum(t.is_alive() for t in hub._threads), 2)
            hub.stop()

    def test_codex_restart_leaves_one_thread_pair(self):
        mon = codex.CodexMonitor(tempfile.gettempdir())
        gate, entered = threading.Event(), threading.Event()

        def fetch(_stop):
            entered.set()
            gate.wait(5)
            return False

        with mock.patch.object(mon, "_fetch_quota_locked", side_effect=fetch), \
                mock.patch.object(mon.reader, "poll", return_value=[]), \
                mock.patch.object(mon.stats, "scan", return_value=False):
            mon.start()
            old = [mon._thread, mon._quota_thread]
            self.assertTrue(entered.wait(3))
            mon.stop(wait=False)
            mon.start()
            gate.set()
            for t in old:
                t.join(3)
            self.assertFalse(any(t.is_alive() for t in old))
            self.assertTrue(mon._thread.is_alive() and mon._quota_thread.is_alive())
            mon.stop()


class CodexWindowTests(HubCase):
    def raw(self, *wins):
        return {"rateLimits": {"limitId": "codex", **{
            f: {"usedPercent": u, "windowDurationMins": m, "resetsAt": time.time() + r}
            for f, (u, m, r) in zip(("primary", "secondary"), wins)}}}

    def monitor(self, *wins, source="codex_account"):
        mon = codex.CodexMonitor(tempfile.gettempdir())
        mon.quota = None
        mon._accept_quota(codex.normalize_limits(self.raw(*wins), time.time() - 1, source=source))
        return mon

    def test_weekly_primary_is_named_by_duration_and_old_window_is_dropped(self):
        mon = self.monitor((20, 300, 900), (80, 10080, 9000))
        mon._accept_quota(codex.normalize_limits(self.raw((5, 10080, 600000)), time.time(),
                                                 source="codex_account", previous=mon.quota))
        self.assertIsNone(mon.window("five_hour"))
        self.assertEqual(mon.window("seven_day")["used"], 5)
        self.assertEqual(mon.brief().count("本周"), 1)

    def test_partial_transcript_moves_weekly_into_weekly_slot(self):
        mon = self.monitor((20, 300, 900), (80, 10080, 9000))
        mon._accept_quota(codex.normalize_limits(self.raw((6, 10080, 600000)), time.time(), previous=mon.quota))
        self.assertEqual(mon.window("five_hour")["used"], 20)
        self.assertEqual(mon.window("seven_day")["used"], 6)

    def test_cache_saved_by_position_is_repaired_on_load(self):
        bad = {"fetched_at": 100, "windows": [
            {"key": "five_hour", "label": "本周", "used": 5, "window_minutes": 10080, "fetched_at": 100},
            {"key": "seven_day", "label": "本周", "used": 80, "window_minutes": 10080, "fetched_at": 50}]}
        with mock.patch.object(codex, "load_json", return_value=bad):
            mon = codex.CodexMonitor(tempfile.gettempdir())
        self.assertEqual([(w["key"], w["used"]) for w in mon.quota["windows"]], [("seven_day", 5)])

    def test_labels_and_two_windows_in_one_slot(self):
        q = codex.normalize_limits(self.raw((1, 60, 9), (2, 300, 9)), 1)
        self.assertEqual([(w["key"], w["label"], w["used"]) for w in q["windows"]],
                         [("five_hour", "1 小时", 1), ("seven_day", "5 小时", 2)])
        q = codex.normalize_limits(self.raw((1, 4320, 9)), 1)
        self.assertEqual(q["windows"][0]["label"], "3 天")

    def test_reset_five_hour_keeps_its_place(self):
        mon = self.monitor((97, 300, -10), (40, 10080, 90000))
        st = CodexProvider(mon).state()
        self.assertEqual(win_value_text(st["windows"][0]), "待刷新")
        cell = cell_model(st)
        self.assertEqual(cell["value"], "待刷新")
        self.assertIsNone(cell["frac"])
        self.assertAlmostEqual(cell["week_frac"], 0.6)

    def test_polls_right_after_a_reset(self):
        mon = self.monitor((97, 300, 30), (40, 10080, 90000))
        self.assertAlmostEqual(mon._next_delay(), 35, delta=2)
        mon.quota = None
        self.assertEqual(mon._next_delay(), codex.QUOTA_REFRESH_SECONDS)


class SourceTests(HubCase):
    def test_each_window_names_its_own_source_and_age(self):
        now = [1_800_000_000.0]

        class Fetcher:
            cli_allowed = False

            def fetch(self):
                return {"fetched_at": now[0], "source": "api", "windows": [
                    {"key": k, "label": k, "used": 30.0, "resets_at": now[0] + 9000}
                    for k in ("five_hour", "seven_day", "seven_day_opus")]}

        hub = usage.UsageHub(cli_fallback=False, fetcher=Fetcher())
        with mock.patch.object(usage.time, "time", side_effect=lambda: now[0]):
            hub._quota_once(300)
            now[0] += 1500
            hub.update_from_statusline({"five_hour": {"used_percentage": 31, "resets_at": now[0] + 9000}})
            self.assertIn("命令行状态栏", hub.window_note("five_hour"))
            self.assertIn("Anthropic 接口", hub.window_note("seven_day"))
            wins = {w["key"]: w for w in ClaudeProvider(hub).state(now[0])["windows"]}
        self.assertEqual(wins["five_hour"]["level"], "good")
        self.assertEqual(wins["seven_day"]["level"], "none")          # 旧数字变灰
        self.assertIn("前的数据", wins["seven_day"]["detail"])


class AlertThresholdTests(unittest.TestCase):
    def test_levels_follow_threshold(self):
        self.assertEqual([alert_level(u, 20, 50) for u in (49, 50, 79, 80, 94, 95, 100)],
                         [0, 50, 50, 80, 80, 95, 100])
        self.assertEqual([alert_level(u, 40, 75) for u in (59, 60, 75)], [0, 60, 60])
        self.assertEqual([alert_level(u, 3) for u in (96, 97, 100)], [0, 97, 100])
        self.assertEqual(alert_level(100, 0, 50), 0)

    def pet(self, **values):
        store = dict(values)
        pet = SimpleNamespace(settings=SimpleNamespace(
            value=lambda k, d=None: store.get(k, d), setValue=store.__setitem__),
            _quota_marks={}, _codex_marks={}, providers={}, _started_at=0, _last_quota={}, _greeted_quota=True,
            quota_alerts_on=True, dnd=False, said=[])
        pet.alert_low_pct = lambda kind: Pet.alert_low_pct(pet, kind)
        pet._refill_alerts_on = lambda: Pet._refill_alerts_on(pet)
        pet._announce_quota = lambda key, win: pet.said.append((key, win["used"]))
        return pet

    def test_shared_setting_with_per_provider_override(self):
        pet = self.pet(quota_alert_low_pct="35")
        self.assertEqual((pet.alert_low_pct("claude"), pet.alert_low_pct("codex")), (35, 35))
        Pet.set_alert_prefs(pet, 30, True, {"claude": 10, "codex": -1})
        self.assertEqual((pet.alert_low_pct("claude"), pet.alert_low_pct("codex")), (10, 30))
        self.assertEqual(self.pet().alert_low_pct("claude"), 20)

    def test_claude_alert_uses_the_custom_threshold_once(self):
        pet = self.pet(quota_alert_low_pct_claude=30.0)
        for used in (55, 69, 70, 71):
            Pet._check_quota_alerts(pet, {"used": used, "resets_at": 9}, None)
        self.assertEqual(pet.said, [("five_hour", 70)])


class LocalServerTests(unittest.TestCase):
    def setUp(self):
        _app()
        self.srv = server.EventServer(port=48911)
        self.port = self.srv.start()
        self.addCleanup(self.srv.stop)
        p = mock.patch.object(server.ledger, "record")
        p.start()
        self.addCleanup(p.stop)
        self.got = []
        server.BRIDGE.statusline.connect(self.got.append)
        self.addCleanup(server.BRIDGE.statusline.disconnect, self.got.append)

    def send(self, path="/statusline", method="POST", **headers):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=3)
        body = json.dumps({"rate_limits": {}, "x": 1}) if method == "POST" else None
        c.request(method, path, body=body, headers={k.replace("_", "-"): v for k, v in headers.items()})
        code = c.getresponse().status
        c.close()
        _app().processEvents()
        return code

    def test_web_pages_are_rejected(self):
        for headers in ({"Origin": "https://evil.example"}, {"Origin": "null"},
                        {"Host": f"evil.example:{self.port}"}, {"Host": "127.0.0.1.evil.example"},
                        {"Sec_Fetch_Site": "cross-site"}):
            for method, path in (("POST", "/statusline"), ("GET", "/sessions"), ("GET", "/wake")):
                with self.subTest(headers=headers, path=path):
                    self.assertEqual(self.send(path, method, **headers), 403)
        self.assertEqual(self.got, [])

    def test_rejecting_reads_the_whole_request_first(self):
        """正文没读完就关连接，系统会直接掐断，对方可能连 403 都收不到。"""
        head = b"POST /statusline HTTP/1.1\r\nHost: 127.0.0.1\r\nOrigin: null\r\nContent-Length: 10\r\n\r\n"
        with socket.create_connection(("127.0.0.1", self.port), timeout=0.5) as c:
            c.sendall(head + b"x" * 5)
            with self.assertRaises(socket.timeout, msg="正文还没发完就回复了"):
                c.recv(4096)
            c.settimeout(5)
            c.sendall(b"x" * 5)
            self.assertIn(b" 403 ", c.recv(4096).split(b"\r\n")[0])

    def test_a_body_that_never_arrives_does_not_hang(self):
        head = b"POST /statusline HTTP/1.1\r\nHost: 127.0.0.1\r\nOrigin: null\r\nContent-Length: 10\r\n\r\n"
        with mock.patch.object(server, "BODY_TIMEOUT", 0.2), \
                socket.create_connection(("127.0.0.1", self.port), timeout=5) as c:
            c.sendall(head)
            self.assertIn(b" 403 ", c.recv(4096).split(b"\r\n")[0])

    def test_hooks_and_local_tools_still_work(self):
        for headers in ({}, {"Host": f"localhost:{self.port}"}, {"Host": f"[::1]:{self.port}"},
                        {"Host": f"host.docker.internal:{self.port}"}, {"Origin": "http://localhost:3000"}):
            with self.subTest(headers=headers):
                self.assertEqual(self.send(**headers), 200)
        end = time.time() + 3                   # 服务端先回复再发信号，信号会晚一点点到
        while len(self.got) < 5 and time.time() < end:
            _app().processEvents()
            time.sleep(0.01)
        self.assertEqual(len(self.got), 5)


if __name__ == "__main__":
    unittest.main()
