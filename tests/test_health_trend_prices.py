# -*- coding: utf-8 -*-
"""连接健康、最近 24 小时走势、在线价格表。"""

import os
import sys
import tempfile
import time
import unittest
from types import SimpleNamespace
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "src")
if SRC not in sys.path:
    sys.path.insert(0, SRC)

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPointF
from PySide6.QtWidgets import QApplication

from petapp import agent_stats, common, health, install_hooks, ledger, price_feed, usage
from petapp.panel import DayTrack

PAGE = """# Pricing

| Something | Else |
| :-- | :-- |
| a | b |

| Model | Base input tokens | 5m cache writes | 1h cache writes | Cache hits and refreshes | Output tokens |
| :---- | :---- | :---- | :---- | :---- | :---- |
| Claude Fable 5.2 | $8 / MTok | $10 / MTok | $16 / MTok | $0.20 / MTok<sup>1</sup> | $40 / MTok |
| Claude Mythos 5.2 ([limited availability](https://example.test/1)) | $8 / MTok | $10 / MTok | $16 / MTok | $0.20 / MTok | $40 / MTok |
| Claude Opus 6 | $6 / MTok | $7.50 / MTok | $12 / MTok | $0.30 / MTok | $30 / MTok |
| Claude Opus 5.6 | $4 / MTok | $5 / MTok | $8 / MTok | $0.20 / MTok | $20 / MTok |
| Claude Sonnet 5.6 | $1.50 / MTok | $2.50 / MTok | $4 / MTok | $0.10 / MTok | $10 / MTok |
| Claude Haiku 5.5 (for prompts up to 100,000 tokens) | $0.10 / MTok | $0.125 / MTok | $0.20 / MTok | $0.01 / MTok | $0.50 / MTok |
| Claude Haiku 5.5 (for prompts over 100,000 tokens) | $0.50 / MTok | $0.625 / MTok | $1 / MTok | $0.05 / MTok | $2.50 / MTok |

## Batch

| Model | Base input tokens | Cache hits | Output tokens |
| :-- | :-- | :-- | :-- |
| Claude Opus 5.6 | $2 / MTok | $0.10 / MTok | $10 / MTok |
"""


class TempDataCase(unittest.TestCase):
    def setUp(self):
        QApplication.instance() or QApplication([])
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.dir = td.name
        for p in (mock.patch.object(common, "DATA_DIR", td.name), mock.patch.dict(common.SAVE_ERRORS, clear=True)):
            p.start()
            self.addCleanup(p.stop)


class PriceFeedTests(TempDataCase):
    def test_reads_the_model_table_only(self):
        got = price_feed.parse_prices(PAGE)
        self.assertEqual(got["claude-opus-5-6"], (4, 20, 0.2))          # 不能被后面的批量价盖掉
        self.assertEqual(got["claude-opus-6"], (6, 30, 0.3))
        self.assertEqual(got["claude-haiku-5-5"], (0.1, 0.5, 0.01))
        self.assertEqual(len(got), 6)

    def test_unusable_pages_are_refused(self):
        for text in ("<html>moved</html>", "\n".join(PAGE.splitlines()[:10]),
                     PAGE.replace("$20 / MTok", "$2 / MTok"), PAGE.replace("$30 / MTok", "$30000 / MTok")):
            with self.assertRaises(ValueError):
                price_feed.parse_prices(text)

    def update(self, hub, reply):
        resp = mock.MagicMock()
        resp.__enter__.return_value.read.return_value = reply.encode("utf-8")
        with mock.patch.object(price_feed, "make_url_opener", return_value=lambda *_a, **_k: resp):
            hub.update_prices()
            end = time.time() + 5
            while hub.price_busy and time.time() < end:
                time.sleep(0.01)

    def test_update_applies_but_manual_price_wins(self):
        hub = usage.UsageHub(cli_fallback=False)
        hub.set_price("claude-opus-5-6", [1, 2, 0.5])
        self.update(hub, PAGE)
        self.assertEqual(hub.price_status, "已更新，改了 1 个、新增 1 个")
        self.update(hub, PAGE)
        self.assertEqual(hub.price_status, "已是最新，没有变化")
        prices = hub.scanner.overrides
        self.assertEqual(usage.price_for("claude-opus-5-6", prices), (1, 2, 0.5))
        self.assertEqual(usage.price_for("claude-sonnet-5-6-20261101", prices), (1.5, 10, 0.1))
        self.assertEqual(usage.price_for("claude-opus-6", prices), (6, 30, 0.3))
        hub.scanner.model_ids = {"claude-opus-5-6": "Opus 5.6", "claude-sonnet-5-6": "Sonnet 5.6"}
        self.assertEqual([r[3] for r in hub.scanner.price_rows()], [True, False])
        hub.set_price("claude-opus-5-6", None)
        self.assertEqual(usage.price_for("claude-opus-5-6", hub.scanner.overrides), (4, 20, 0.2))
        self.update(hub, "nothing here")
        self.assertIn("继续用原来的价格", hub.price_status)
        self.assertEqual(usage.price_for("claude-opus-6", hub.scanner.overrides), (6, 30, 0.3))


class TrackTests(TempDataCase):
    def test_resets_and_gaps_split_the_line(self):
        h = usage.QuotaHistory()
        now, reset = 1_800_100_000, 1_800_500_000
        h.points = [[now - 90000, 50, 10, reset], [now - 9000, 10, 40, reset], [now - 8700, 30, 41, reset],
                    [now - 8400, 1, 41, reset], [now - 8100, 6, 41, reset], [now - 3000, 9, 42, reset],
                    [now - 2700, 9, 0, reset + 7 * 86400]]
        segs, resets = h.track(1, now)
        self.assertEqual([[u for _t, u in s] for s in segs], [[10, 30], [1, 6], [9, 9]])
        self.assertEqual(resets, [now - 8400])
        segs, resets = h.track(2, now)
        self.assertEqual([[u for _t, u in s] for s in segs], [[40, 41, 41, 41], [42], [0]])
        self.assertEqual(resets, [now - 2700])

    def test_hover_finds_the_nearest_point(self):
        w = DayTrack("5 小时")
        w.resize(400, 110)
        now = 1_800_000_000
        w.set_data([[(now - 43200, 20), (now, 60)]], [now - 40000], now)
        plot = w._plot()
        self.assertEqual(w.nearest(plot.right() - 3), (now, 60))
        self.assertIsNone(w.nearest(plot.x() + 5))
        self.assertFalse(w.grab().isNull())
        move = SimpleNamespace(position=lambda: QPointF(plot.right() - 3, 40),
                               globalPosition=lambda: QPointF(0, 0))
        w.mouseMoveEvent(move)
        w.set_data([[(now - 43200, 20), (now + 1, 61)]], [], now + 1)
        self.assertEqual(w._hover, (now + 1, 61), "鼠标没动，刷新后还要标着最近的点")
        w.leaveEvent(None)
        w.set_data([[(now, 60)]], [], now)
        self.assertIsNone(w._hover)


class HealthTests(TempDataCase):
    def setUp(self):
        super().setUp()
        self.now = time.time()
        self.hook = {"installed": True, "path_matches": True, "port_matches": True, "error": ""}
        self.agent = {"installed": False}
        for obj, name, get in ((install_hooks, "hooks_status", lambda: self.hook),
                               (agent_stats, "gemini_hooks_status", lambda: self.agent),
                               (agent_stats, "cursor_hooks_status", lambda: {"installed": False})):
            p = mock.patch.object(obj, name, side_effect=lambda get=get, **_k: get())
            p.start()
            self.addCleanup(p.stop)
        self.pet = SimpleNamespace(
            port=47828, codex_on=True, providers={},
            usage=SimpleNamespace(api_ok_at=self.now - 60, api_error="", fetch_enabled=True, refresh_quota=mock.Mock()),
            codex=SimpleNamespace(quota={"fetched_at": self.now - 60}, quota_error="", refresh_quota=mock.Mock()),
            connect_claude_hooks=mock.Mock(return_value=(True, "ok")))

    def rows(self):
        return {r["id"]: r for r in health.collect(self.pet, self.now)}

    def test_all_good(self):
        ledger.record("hook", src="claude", ev="Stop", result="received", ts=self.now - 30)
        ledger.record("hook", src="server", ev="blocked", result="dropped", ts=self.now)
        rows = self.rows()
        self.assertEqual({r["level"] for r in rows.values()}, {"good", "off"})
        self.assertAlmostEqual(rows["claude_hook"]["at"], self.now - 30, delta=1)
        self.assertIn("都正常", health.fix_all(self.pet, list(rows.values())))

    def test_problems_say_why_and_get_fixed(self):
        self.hook["port_matches"] = False
        self.agent = {"installed": True, "port_matches": False}
        self.pet.usage.api_error = "登录过期"
        self.pet.usage.api_ok_at = self.now - 7200
        self.pet.codex.quota["fetched_at"] = self.now - 3600
        common.SAVE_ERRORS["x.json"] = (self.now, "磁盘满了")
        provider = SimpleNamespace(kind="deepseek", error_kind="key", error_text="密钥不对", refresh=mock.Mock(),
                                   state=lambda now: {"name": "DeepSeek", "fetched_at": None, "ok": False})
        self.pet.providers = {"ds": provider}
        rows = self.rows()
        self.assertEqual({k: (r["level"], r["fix"]) for k, r in rows.items() if r["level"] not in ("good", "off")}, {
            "claude_hook": ("warn", "修复"), "claude_api": ("bad", "重试"), "codex": ("warn", "重试"),
            "gemini_cli": ("warn", "修复"), "provider:ds": ("bad", "去配置"), "save:x.json": ("bad", "")})
        self.assertIn("登录过期", rows["claude_api"]["text"])
        with mock.patch.object(agent_stats, "install_gemini_hooks", return_value=(False, "读不懂")) as gemini:
            self.assertEqual(health.fix_all(self.pet, list(rows.values())), "没修好：Gemini CLI 事件：读不懂")
            gemini.assert_called_once_with(port=47828)
        self.pet.connect_claude_hooks.assert_called_once()
        self.pet.usage.refresh_quota.assert_called_once_with(force=True)
        self.pet.codex.refresh_quota.assert_called_once()
        provider.refresh.assert_not_called()

    def test_not_connected_is_never_changed_by_fix_all(self):
        self.hook["installed"] = False
        self.assertEqual(self.rows()["claude_hook"]["fix"], "连接")
        health.fix_all(self.pet, list(self.rows().values()))
        self.pet.connect_claude_hooks.assert_not_called()

    def test_api_failure_is_remembered_while_the_status_line_keeps_pushing(self):
        fetcher = SimpleNamespace(cli_allowed=False, fetch=mock.Mock(side_effect=usage.QuotaError("login", "没登录")))
        hub = usage.UsageHub(cli_fallback=False, fetcher=fetcher)
        hub._quota_once(300)
        hub.update_from_statusline({"five_hour": {"used_percentage": 5, "resets_at": self.now + 900}})
        self.assertEqual((hub.quota_error, hub.api_error), ("", "没登录"))


if __name__ == "__main__":
    unittest.main()
