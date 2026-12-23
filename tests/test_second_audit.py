# -*- coding: utf-8 -*-
"""第二轮检修修掉的问题：每条都先有一个会失败的场景。"""

import json
import os
import shutil
import tempfile
import threading
import time
import unittest
from datetime import date
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from petapp import agent_stats, antigravity, dashboard, panel, sync_hub, unified_stats, usage, usage_cli
from petapp.codex_stats import CodexStats
from petapp.providers import PollingProvider, ProviderError
from petapp.providers.copilot import parse_copilot_user

RESET = "2099-01-01T00:00:00Z"


class TempCase(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.dir, True)

    def lines(self, name, rows):
        path = self.dir / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
        return path


class ClaudeModelWeekTests(unittest.TestCase):
    def scoped(self, name, percent, reset=RESET):
        return {"kind": "weekly_scoped", "group": "weekly", "percent": percent, "resets_at": reset,
                "scope": {"model": {"display_name": name}}}

    def test_model_weekly_limit_comes_from_the_limits_list(self):
        data = {"five_hour": {"utilization": 10, "resets_at": RESET}, "seven_day": {"utilization": 20, "resets_at": RESET},
                "seven_day_opus": {"utilization": 30, "resets_at": RESET},
                "limits": [self.scoped("Fable", 88), self.scoped("Opus", 31), self.scoped("All models", 20),
                           self.scoped("Haiku", 0, None), self.scoped("Bad", "9"), None, {"kind": "weekly_scoped"}]}
        wins = {w["key"]: (w["label"], w["used"]) for w in usage.parse_quota(data)["windows"]}
        self.assertEqual(wins, {"five_hour": ("5 小时", 10.0), "seven_day": ("本周 · 全部模型", 20.0),
                                "seven_day_opus": ("本周 · Opus", 30.0),
                                "seven_day_model_fable": ("本周 · Fable", 88.0)})

    def test_limits_only_answer_still_works(self):
        data = {"limits": [{"kind": "session", "percent": 5}, {"kind": "weekly_all", "percent": 6}, self.scoped("Fable", 7)]}
        self.assertEqual([w["key"] for w in usage.parse_quota(data)["windows"]],
                         ["five_hour", "seven_day", "seven_day_model_fable"])

    def test_command_line_fallback_reads_the_same_row(self):
        text = "Current session: 10% used\nCurrent week (all models): 20% used\nCurrent week (Fable): 88% used\n" \
               "Current week (Sonnet only): 3% used\n"
        with mock.patch.object(usage_cli, "run_usage", return_value=text):
            wins = {w["key"]: (w["label"], w["used"]) for w in usage_cli.fetch()["windows"]}
        self.assertEqual(wins["seven_day_model_fable"], ("本周 · Fable", 88.0))
        self.assertEqual(wins["seven_day_sonnet"], ("本周 · Sonnet", 3.0))
        self.assertEqual(wins["seven_day"][1], 20.0)


class GeminiChatTests(TempCase):
    def test_both_chat_formats_are_counted_once(self):
        def msg(i, tokens=None):
            return {"id": i, "type": "gemini", "timestamp": "2026-12-20T10:00:00Z", "model": "gemini-3-pro",
                    **({"tokens": {"input": tokens, "output": 1, "total": tokens + 1}} if tokens else {})}

        old = self.dir / ".gemini/tmp/web/chats/session-a.json"
        old.parent.mkdir(parents=True)
        old.write_text(json.dumps({"sessionId": "s1", "messages": [msg("m1", 10)]}), encoding="utf-8")
        self.lines(".gemini/tmp/web/chats/session-a.jsonl", [
            {"sessionId": "s1", "startTime": "2026-12-20T10:00:00Z"},
            {"id": "u1", "type": "user", "content": [{"text": "修一下登录"}]},
            msg("m1", 10), msg("m2"), msg("m2", 20), {"$set": {"lastUpdated": "x"}}, {"$rewindTo": "m1"}])
        self.lines(".gemini/tmp/web/chats/s1/helper.jsonl", [{"sessionId": "s2"}, msg("m1", 5)])
        out = agent_stats.scan_gemini_cli_stats(home_dir=self.dir)
        day = out["days"]["2026-12-20"]
        self.assertEqual((day["tokens"], day["msgs"]), (11 + 21 + 6, 3))
        self.assertEqual(list(day["projects"]), ["web"])


class CodexArchiveTests(TempCase):
    def usage(self, ts, total):
        return {"timestamp": ts, "type": "event_msg", "payload": {"type": "token_count", "info": {
            "total_token_usage": {"input_tokens": total, "output_tokens": 1}}}}

    def test_archiving_an_old_session_does_not_count_it_again(self):
        path = self.lines("sessions/2026/08/01/rollout-a.jsonl", [
            {"type": "session_meta", "payload": {"id": "a", "cwd": "/x"}}, self.usage("2026-08-01T10:00:00Z", 100)])
        stats = CodexStats(self.dir, self.dir / "cache.json")
        stats.scan()
        before = stats.summary_all()["tokens"]
        with mock.patch("petapp.codex_stats.time.time", return_value=time.time() + 90 * 86400):
            stats.save()                                   # 去重用的记录两个月后就清掉了
        self.assertEqual(stats.seen, {})
        (self.dir / "archived_sessions").mkdir()
        path.rename(self.dir / "archived_sessions" / path.name)
        again = CodexStats(self.dir, self.dir / "cache.json")
        again.scan()
        self.assertEqual(again.summary_all()["tokens"], before)

    def test_forked_session_only_counts_its_own_part(self):
        self.lines("sessions/1/rollout-a.jsonl", [{"type": "session_meta", "payload": {"id": "a"}},
                                                  self.usage("2026-12-01T10:00:00Z", 100),
                                                  self.usage("2026-12-01T10:05:00Z", 300)])
        self.lines("sessions/2/rollout-b.jsonl", [
            {"type": "session_meta", "payload": {"id": "b", "forked_from_id": "a"}},
            {"type": "session_meta", "payload": {"id": "a"}},
            self.usage("2026-12-02T09:00:00Z", 100), self.usage("2026-12-02T09:00:00Z", 300),
            self.usage("2026-12-02T09:10:00Z", 350)])
        stats = CodexStats(self.dir)
        stats.scan()
        self.assertEqual(stats.summary_all()["in"], 350)
        self.assertEqual({r[0] for r in stats.summary_all()["sessions"]}, {"a", "b"})


class ProviderTests(unittest.TestCase):
    def test_copilot_is_only_unlimited_when_github_says_so(self):
        with self.assertRaises(ProviderError):
            parse_copilot_user({"copilot_plan": "individual"})
        with self.assertRaises(ProviderError):
            parse_copilot_user({"copilot_plan": "individual", "quota_snapshots": {"chat": {"entitlement": 5}}})
        with self.assertRaisesRegex(ProviderError, "已结束"):
            parse_copilot_user({"copilot_plan": "x", "access_type_sku": "subscription_ended"})
        wins, _ = parse_copilot_user({"quota_snapshots": {"chat": {"unlimited": True}}})
        self.assertIn("无限额", wins[0]["detail"])

    def google(self, calls, bad_token=None, summary_400=False):
        import io
        import urllib.error

        def opener(req, timeout=0):
            url, auth = req.full_url, req.headers.get("Authorization", "")
            calls.append(url)

            def fail(code):
                raise urllib.error.HTTPError(url, code, "x", {}, io.BytesIO(b"{}"))
            if url == antigravity.TOKEN_URL:
                body = {"access_token": "new", "expires_in": 3600}
            elif bad_token and auth.endswith(bad_token):
                fail(401)
            elif "retrieveUserQuotaSummary" in url:
                if summary_400:
                    fail(400)
                body = {"groups": [{"displayName": "Gemini", "buckets": [{"window": "weekly", "remainingFraction": 0.5}]}]}
            elif "fetchAvailableModels" in url:
                body = {"models": {"gemini-3-pro": {"quotaInfo": {"remainingFraction": 0.25}}}}
            else:
                body = {}
            resp = mock.MagicMock()
            resp.__enter__.return_value.read.return_value = json.dumps(body).encode()
            return resp
        return opener

    def cred(self, token):
        return {"access_token": token, "refresh_token": "r", "client_id": "c", "client_secret": "s",
                "expires_at": time.time() + 3000}

    def test_antigravity_renews_a_token_that_was_revoked_early(self):
        saved, calls = [], []
        out = antigravity.fetch_oauth_quota(self.cred("old"), on_renew=saved.append, opener=self.google(calls, "old"))
        self.assertEqual(out["windows"][0]["used"], 50.0)
        self.assertEqual(saved[-1]["access_token"], "new")
        calls.clear()
        with self.assertRaises(antigravity.AntigravityError):
            antigravity.fetch_oauth_quota(self.cred("new"), opener=self.google(calls, "new"))
        self.assertEqual(calls.count(antigravity.TOKEN_URL), 1)

    def test_antigravity_bad_request_falls_through_to_the_next_endpoint(self):
        out = antigravity.fetch_oauth_quota(self.cred("ok"), opener=self.google([], summary_400=True))
        self.assertEqual(out["windows"][0]["used"], 75.0)


class ExtraUsageTests(unittest.TestCase):
    def test_extra_usage_is_only_reported_when_claude_says_so(self):
        base = {"five_hour": {"utilization": 10, "resets_at": RESET}}
        self.assertEqual(usage.parse_quota(base)["extra"], {})
        off = usage.parse_quota({**base, "extra_usage": {"is_enabled": False}})["extra"]
        self.assertIs(off["enabled"], False)
        on = usage.parse_quota({**base, "spend": {"enabled": True}})["extra"]
        self.assertIs(on["enabled"], True)


class PollingTests(unittest.TestCase):
    def test_restart_during_request_leaves_one_thread(self):
        gate, entered = threading.Event(), threading.Event()

        class Slow(PollingProvider):
            kind = "custom"

            def fetch(self):
                entered.set()
                gate.wait(5)
                return []

        prov = Slow("x", "X")
        prov.start()
        old = prov._thread
        self.assertTrue(entered.wait(3))
        prov.stop()
        prov.start()
        gate.set()
        old.join(3)
        self.assertFalse(old.is_alive())
        self.assertTrue(prov._thread.is_alive())
        prov.stop()


class SyncTests(TempCase):
    def test_last_batch_is_saved_and_the_switch_does_not_block(self):
        store = sync_hub.SyncStore(path=str(self.dir / "s.json"))
        hub = sync_hub.SyncHub(store, port=0, host="127.0.0.1")
        with mock.patch.object(sync_hub, "load_secret", return_value="k"):
            self.assertTrue(hub.start())
            port = hub.port
            began = time.time()
            hub.stop()
            self.assertLess(time.time() - began, 0.3)
            self.assertTrue(hub.start(), hub.error)
            self.assertEqual(hub.port, port)
            hub.stop()
        hub._last_save = time.time()
        with mock.patch.object(sync_hub.threading, "Timer") as timer:
            hub.ingest({"device_id": "d", "records": []})
            hub.ingest({"device_id": "d", "records": []})
        self.assertEqual(timer.call_count, 1)
        timer.call_args.args[1]()
        self.assertIn("d", sync_hub.SyncStore(path=store.path).devices)


class UnifiedTests(unittest.TestCase):
    TODAY = date(2026, 12, 20)

    def build(self, **kw):
        return unified_stats.build_unified_stats(range_key="r1", today=self.TODAY, **kw)

    def test_other_agents_are_in_the_model_and_device_lists(self):
        day = {"tokens": 900, "in": 800, "out": 100, "msgs": 1, "models": {"gemini-3-pro": [900, 1]}}
        out = self.build(claude_local={"ready": True, "r1": {"tokens": 100, "cost": 1.0, "models": [["Opus 5", 1.0, 100, 1]]}},
                         gemini_local={"ready": True, "days": {"2026-12-20": day}})
        self.assertEqual(out["kpis"]["top_model"][0], "gemini-3-pro")
        self.assertAlmostEqual(sum(m["share"] for m in out["models"]), 1.0)
        self.assertEqual(out["devices"][0]["tokens"], 1000)

    def test_busy_codex_does_not_hide_claude_sessions(self):
        out = self.build(claude_local={"ready": True, "r1": {"tokens": 5, "sessions": [["c", "小会话", 0.1, 5]]}},
                         codex_local={"ready": True, "r1": {"tokens": 9000, "sessions": [[str(i), "x", 1000, 1] for i in range(9)]}})
        claude = next(s for s in out["platform_sections"] if s["id"] == "claude")
        self.assertEqual([s["title"] for s in claude["sessions"]], ["小会话"])
        self.assertEqual(len(out["sessions"]), 8)


class PanelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_weekly_only_codex_plan_hides_the_empty_window(self):
        week = {"key": "seven_day", "label": "本周", "used": 40.0, "resets_at": None}
        wins = {}
        codex = SimpleNamespace(quota={}, error="", quota_error="", quota_status=lambda: "", window=wins.get)
        page = panel.CodexPage(SimpleNamespace(codex=codex, tracker=SimpleNamespace(ordered=list), privacy=False))
        page.refresh()
        self.assertEqual([b.isHidden() for b in page._win_boxes], [False, False])
        wins["seven_day"] = week
        page.set_wide(True)
        page.refresh()
        self.assertEqual([b.isHidden() for b in page._win_boxes], [True, False])
        self.assertEqual(page.rows["seven_day"][0].text(), "本周额度")

    def test_overview_countdown_keeps_moving(self):
        state = {"id": "x", "name": "X", "windows": [{"label": "5 小时", "used": 10.0, "frac": 0.9,
                                                     "resets_at": time.time() + 7200}]}
        prov = SimpleNamespace(kind="custom", state=lambda now=None: state)
        page = panel.OverviewPage(SimpleNamespace(providers={"x": prov}), lambda *_: None)
        now = time.time()
        with mock.patch.object(panel.time, "time", return_value=now):
            page.refresh()
            first = page.list_lay.itemAt(0).widget()
            page.refresh()
            self.assertIs(page.list_lay.itemAt(0).widget(), first)
        with mock.patch.object(panel.time, "time", return_value=now + 60):
            page.refresh()
        self.assertIsNot(page.list_lay.itemAt(0).widget(), first)

    def test_expanded_row_survives_new_data(self):
        toggled = []
        row = dashboard.ExpandableBreakdownRow("x", "n", (1, 2, 3), 10, 0.5, detail_rows=[("a", "b")],
                                               expanded=True, on_toggle=toggled.append)
        self.assertFalse(row.detail_wrap.isHidden())
        self.assertEqual(row.chev.text(), "▾")


if __name__ == "__main__":
    unittest.main()
