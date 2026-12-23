# -*- coding: utf-8 -*-
"""用得偏快的提醒与时间刻度、人不在时少查询、官方状态页、只搬设置、上报器认出分叉会话、余额提醒不重复。"""

import io
import json
import os
import sys
import tempfile
import time
import unittest
import urllib.error
from types import SimpleNamespace
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "src")
if SRC not in sys.path:
    sys.path.insert(0, SRC)

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from petapp import agent, codex, health, pace, portable, presence, service_status, usage
from petapp import providers as P
from petapp.panel import Bar, _QuotaRow
from petapp.providers import custom, deepseek
from petapp.strip import cell_model
from petapp.window import Pet

APP = QApplication.instance() or QApplication([])
NOW = 1_800_000_000.0


def five(used, elapsed, **kw):
    """5 小时窗口：用了 used%，时间过了 elapsed（0~1）。"""
    return {"key": "five_hour", "label": "5 小时", "used": used, "resets_at": NOW + pace.FIVE_H * (1 - elapsed), **kw}


class PaceTests(unittest.TestCase):
    def test_too_fast_only_when_clearly_ahead(self):
        e, left = pace.too_fast(five(70, 0.4), NOW)
        self.assertAlmostEqual(e, 0.4)
        self.assertAlmostEqual(left, 30 * 7200 / 70)
        for used, elapsed in ((50, 0.4), (60, 0.1), (20, 0.02), (82, 0.4), (10, 0.9)):
            self.assertIsNone(pace.too_fast(five(used, elapsed), NOW), (used, elapsed))
        self.assertIsNotNone(pace.too_fast(five(82, 0.4), NOW, low_pct=0))

    def test_windows_that_cannot_be_compared(self):
        for bad in (five(70, 0.4, age=1800), five(70, 0.4, after_reset=True), five(70, 0.4, stale=True),
                    five(70, 0.4, expired=True), dict(five(70, 0.4), key="premium"), dict(five(70, 0.4), resets_at=None),
                    five(70, -0.5), {"balance": 5, "used": None}, None):
            self.assertIsNone(pace.mark(bad, NOW))
            self.assertEqual(pace.note(bad, NOW), "")

    def test_lengths(self):
        self.assertEqual(pace.length_of({"key": "seven_day_model_fable"}), pace.WEEK_S)
        self.assertEqual(pace.length_of({"key": "seven_day", "window_minutes": 43200}), 30 * 86400)
        mar1 = 1772323200                       # 2026-03-01 UTC，往前一个月是 28 天
        self.assertEqual(pace.month_before(mar1), 28 * 86400)

    def pet(self, store=None, **kw):
        store = {} if store is None else store
        pet = SimpleNamespace(settings=SimpleNamespace(value=lambda k, d=None: store.get(k, d), setValue=store.__setitem__),
                              pace_alerts_on=True, dnd=False, _started_at=0, said=[], pushed=[], **kw)
        pet.alert_low_pct = lambda kind: 20.0
        pet.play_once = lambda st, text, **k: pet.said.append(text)
        pet.notify_external = lambda title, text, **k: pet.pushed.append(text)
        return pet

    def check(self, pet, win, now=NOW):
        with mock.patch("petapp.window.time.time", return_value=now):
            Pet._check_pace(pet, "claude", "claude", [("5 小时额度", win)])

    def test_alert_once_per_window_even_after_restart(self):
        store = {}
        pet = self.pet(store)
        self.check(pet, five(70, 0.4))
        self.assertEqual(len(pet.said), 1)
        self.assertIn("时间过了 40%，已经用了 70%", pet.said[0])
        self.assertEqual(pet.pushed, pet.said)
        again = five(75, 0.41)
        again["resets_at"] += 3                 # 接口每次给的重置时间会差几秒
        self.check(pet, again)
        after_restart = self.pet(store)
        self.check(after_restart, five(76, 0.42))
        self.assertEqual((len(pet.said), after_restart.said), (1, []))
        nxt = five(70, 0.4)
        nxt["resets_at"] += pace.FIVE_H
        self.check(pet, nxt, NOW + pace.FIVE_H)
        self.assertEqual(len(pet.said), 2)

    def test_switches(self):
        for off in ({"pace_alerts_on": False}, {"dnd": True}):
            pet = self.pet()
            vars(pet).update(off)
            self.check(pet, five(70, 0.4))
            self.assertEqual(pet.said, [])

    def test_bars_carry_the_time_mark(self):
        now = time.time()
        win = {"key": "five_hour", "label": "5 小时", "used": 70.0, "frac": 0.3, "resets_at": now + pace.FIVE_H * 0.6}
        st = {"id": "claude", "kind": "claude", "name": "Claude", "windows": [win], "age": 1}
        self.assertAlmostEqual(cell_model(st, now)["rows"][0]["mark"], 0.6, places=2)
        row = _QuotaRow("claude", st, True, lambda pid: None)
        bar = row.findChild(Bar)
        self.assertAlmostEqual(bar.mark, 0.6, places=2)
        self.assertTrue(bar.toolTip())
        row.resize(320, row.sizeHint().height())
        img = row.grab()                        # 画一遍，不报错
        self.assertFalse(img.isNull())


class PresenceTests(unittest.TestCase):
    def setUp(self):
        presence._since, presence._back_at = None, 0.0
        self.addCleanup(lambda: setattr(presence, "_since", None))
        self.addCleanup(lambda: setattr(presence, "_back_at", 0.0))

    def test_leaving_and_coming_back(self):
        self.assertEqual(presence.update(False, 30, False, 100), 0)
        self.assertFalse(presence.away())
        presence.update(True, 0, True, 100)             # 锁了屏，但 AI 还在干活
        self.assertFalse(presence.away())
        presence.update(False, 601, False, 200)
        self.assertTrue(presence.away())
        self.assertTrue(presence.settling(200))
        self.assertEqual(presence.update(False, 1, False, 900), 700)
        self.assertFalse(presence.away())
        self.assertTrue(presence.settling(930))
        self.assertFalse(presence.settling(1100))

    def test_session_lock_flag(self):
        def info(level, flag):
            return b"".join(v.to_bytes(4, "little") for v in (level, 0, 1, 0, flag)) + bytes(40)
        self.assertIs(presence.parse_session_info(info(1, 0)), True)
        self.assertIs(presence.parse_session_info(info(1, 1)), False)
        for raw in (info(1, 0xFFFFFFFF), info(2, 0), b""):
            self.assertIsNone(presence.parse_session_info(raw))
        with mock.patch.object(presence, "IS_WIN", True), \
                mock.patch.object(presence, "_session_lock_flag", side_effect=[True, False]):
            self.assertEqual((presence.screen_locked(), presence.screen_locked()), (True, False))

    @unittest.skipUnless(sys.platform.startswith("win"), "只有 Windows 有这个接口")
    def test_session_lock_flag_can_be_read_on_windows(self):
        self.assertIsInstance(presence.screen_locked(), bool)

    def test_hold(self):
        self.assertFalse(presence.hold(1000, (), 1010))
        presence.update(True, None, False, 1000)
        self.assertTrue(presence.hold(1000, (5000, None), 1300))
        self.assertFalse(presence.hold(1000, (1200,), 1300))        # 中间有窗口重置了
        self.assertFalse(presence.hold(1000, (), 1000 + presence.AWAY_GAP_S))
        self.assertFalse(presence.hold(0, (), 1300000))             # 从没问过，或者用户点了刷新

    def test_provider_loop_waits_while_away(self):
        class Prov(P.PollingProvider):
            calls = 0

            def fetch(self):
                self.calls += 1
                return [{"key": "x", "label": "x", "used": 1.0}]

        p = Prov("x", "X")
        p._last_try, p._due = time.time() - 700, time.time() - 100
        presence.update(True, 0, False)
        p.start()
        time.sleep(0.3)
        self.assertEqual(p.calls, 0)
        p.refresh(force=True)
        for _ in range(40):
            if p.calls:
                break
            time.sleep(0.05)
        p.stop()
        self.assertEqual(p.calls, 1)

    def test_claude_loop_waits_while_away(self):
        hub = usage.UsageHub()
        asked = []
        hub._quota_once = lambda backoff: (asked.append(1), hub._stop.set(), (time.time() + 300, backoff))[-1]
        hub._last_fetch, hub._qdue = time.time() - 400, 0.0
        presence.update(True, 0, False)
        with mock.patch.object(hub._qwake, "wait", side_effect=lambda t: hub._stop.set()):
            hub._quota_loop(hub._stop)
        self.assertEqual(asked, [])
        hub._stop.clear()
        hub.refresh_quota(force=True)
        hub._quota_loop(hub._stop)
        self.assertEqual(asked, [1])

    def test_codex_numbers_stay_while_away(self):
        self.assertEqual(codex.stale_after(), codex.QUOTA_STALE_SECONDS)
        presence.update(True, 0, False)
        self.assertEqual(codex.stale_after(), 1800)


def summary(**status):
    return {"status": {"indicator": "none"}, "components": [{"name": n.replace("_", " "), "status": s} for n, s in status.items()]}


class ServiceStatusTests(unittest.TestCase):
    def monitor(self, answers):
        def opener(req, timeout=None):
            self.assertEqual({k.lower() for k in req.headers}, {"accept"})      # 不带任何身份信息
            for part, data in answers.items():
                if part in req.full_url:
                    return io.BytesIO(json.dumps(data).encode("utf-8"))
            raise urllib.error.URLError("no route")
        return service_status.ServiceStatus(lambda: ["claude", "codex", "deepseek"], opener=opener)

    def test_only_related_components_count(self):
        mon = self.monitor({"claude.com": summary(Claude_Code="partial_outage", Claude_for_Government="major_outage"),
                            "openai.com": summary(Codex_on_Web="operational", Sora="major_outage")})
        mon.results = mon.poll_once(NOW)
        self.assertEqual(set(mon.results), {"claude", "codex"})
        self.assertEqual(mon.text("claude", NOW), "官方状态页：Claude Code 部分故障")
        self.assertEqual((mon.level("codex", NOW), mon.text("codex", NOW)), (0, ""))
        self.assertIsNone(mon.level("claude", NOW + service_status.FRESH_S))
        self.assertIn("部分故障", mon.explain("claude", "server", NOW))
        self.assertIn("是桌宠这边没拿到数据", mon.explain("codex", "net", NOW))
        self.assertEqual(mon.explain("codex", "", NOW), "")
        self.assertEqual(mon.explain("deepseek", "net", NOW), "")
        rows = {r["id"]: r for r in health._status_rows(mon, NOW)}
        self.assertEqual((rows["status:claude"]["level"], rows["status:claude"]["fix"]), ("warn", "看状态页"))
        self.assertEqual(rows["status:codex"]["level"], "good")

    def test_unreadable_page_is_unknown_not_fine(self):
        mon = self.monitor({"claude.com": {"components": [{"name": "Something else", "status": "operational"}]}})
        mon.results = mon.poll_once(NOW)
        self.assertIsNone(mon.level("claude", NOW))
        self.assertEqual(mon.explain("claude", "net", NOW), "")
        rows = {r["id"]: r for r in health._status_rows(mon, NOW)}
        self.assertEqual({r["level"] for r in rows.values()}, {"off"})
        self.assertIn("格式变了", rows["status:claude"]["text"])
        self.assertIn("连不上", rows["status:codex"]["text"])


class PortableTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = os.path.join(tmp.name, "s.json")

    def test_round_trip_keeps_local_things_local(self):
        provs = [{"id": "deepseek", "kind": "deepseek"}, {"id": "c1", "kind": "custom", "name": "Kimi"}]
        portable.export(self.path, {
            "scale": "0.9", "on_top": "false", "theme": "dark", "skin": "mine", "webhook_url": "https://hook/secret",
            "proxy_url": "http://u:p@h", "port": 5, "dialogue_pack": "custom",
            "providers": json.dumps(provs), "strip_layout": json.dumps({"order": ["codex"], "offset": [900, 0]}),
        }, {"water_enabled": False})
        with open(self.path, encoding="utf-8") as fh:
            text = fh.read()
        for word in ("secret", "u:p", "900"):
            self.assertNotIn(word, text)
        here = {"strip_layout": json.dumps({"order": [], "offset": [7, 0]}),
                "providers": json.dumps([{"id": "mine", "kind": "custom", "name": "本机"}])}
        values, wellness, notes = portable.plan(self.path, here, {"default"}, lambda c: c["id"] == "deepseek", False)
        self.assertEqual((values["scale"], values["on_top"], values["theme"]), (0.9, False, "dark"))
        self.assertEqual(json.loads(values["strip_layout"]), {"order": ["codex"], "offset": [7, 0]})
        self.assertEqual([c["id"] for c in json.loads(values["providers"])], ["deepseek", "c1", "mine"])
        self.assertEqual(wellness, {"water_enabled": False})
        self.assertNotIn("skin", values)
        self.assertNotIn("dialogue_pack", values)
        self.assertEqual(len(notes), 3)
        self.assertIn("Kimi", notes[-1])
        self.assertNotIn("deepseek", notes[-1])

    def test_bad_files_and_values(self):
        for text in ("not json", "[]", '{"kind": "other", "settings": {}}'):
            with open(self.path, "w", encoding="utf-8") as fh:
                fh.write(text)
            with self.assertRaises(ValueError):
                portable.plan(self.path, {})
            self.assertTrue(os.path.exists(self.path))
        with open(self.path, "w", encoding="utf-8") as fh:
            json.dump({"kind": portable.KIND, "settings": {
                "scale": "huge", "focus_minutes": "25.0", "glass_opacity": 999, "on_top": [], "port": 1, "evil": 1},
                "wellness": {"now": 5, "sit_enabled": True}}, fh)
        values, wellness, _notes = portable.plan(self.path, {})
        self.assertEqual((values, wellness), ({"focus_minutes": 25}, {"sit_enabled": True}))

    def test_untouched_settings_are_exported_too(self):
        out = portable.collect({"quota_alerts": "false"})["settings"]
        self.assertEqual(set(out), set(portable.KEYS))
        self.assertEqual((out["accent_color"], out["quota_alerts"], out["pace_alerts"]), ("#d65c8c", False, False))
        self.assertTrue(portable.collect({})["settings"]["pace_alerts"])

    def test_defaults_match_the_code(self):
        import re
        seen = {}
        for name in ("window.py", "strip.py", "panel.py", "dashboard.py"):
            with open(os.path.join(SRC, "petapp", name), encoding="utf-8") as fh:
                for key, val in re.findall(r"""(?:settings|\bst)\.value\(["']([a-z0-9_]+)["'], ("[^"]*"|-?[0-9.]+|True|False)[,)]""",
                                           fh.read()):
                    seen.setdefault(key, set()).add(val)
        checked = 0
        for key in portable.KEYS & set(seen):
            for text in seen[key]:
                val = {"True": True, "False": False}.get(text, text.strip('"') if text.startswith('"') else None)
                val = float(text) if val is None else val
                if val == "" and key in ("strip_layout", "providers"):
                    continue
                self.assertEqual(portable.DEFAULTS[key], val, key)
                checked += 1
        self.assertGreater(checked, 40)

    def test_every_setting_is_sorted_into_one_of_the_lists(self):
        """新加一项设置时，要想清楚它跟不跟着搬。"""
        import re
        used = set()
        for name in os.listdir(os.path.join(SRC, "petapp")):
            if name.endswith(".py"):
                with open(os.path.join(SRC, "petapp", name), encoding="utf-8") as fh:
                    text = fh.read()
                used |= set(re.findall(r"""(?:settings|\bst|self\.s)\.(?:value|setValue)\(["']([a-z0-9_]+)["']""", text))
                used |= set(re.findall(r"""_toggle_chk\("[^"]+", "[a-z_]+", "([a-z_]+)"\)""", text))
        self.assertGreater(len(used), 60)
        left = {k for k in used - portable.KEYS - portable.LOCAL_KEYS
                if not k.startswith(("panel_section_", "panel_x", "panel_y", "panel_w", "panel_h"))}
        self.assertEqual(left, set())


class AgentForkTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = os.path.join(tmp.name, "sessions")
        os.makedirs(self.dir)
        for p in (mock.patch.object(agent, "claude_roots", return_value=[]),
                  mock.patch.object(agent, "codex_root", return_value=tmp.name)):
            p.start()
            self.addCleanup(p.stop)

    def write(self, name, sid, counts, fork=None, minute=0):
        stamp = time.strftime("%Y-%m-%dT%H:", time.gmtime())
        rows = [{"type": "session_meta", "payload": {"id": sid, "cwd": "/w/pet", **({"forked_from_id": fork} if fork else {})}}]
        if fork:
            rows.append({"type": "session_meta", "payload": {"id": fork, "cwd": "/w/pet"}})
        prev = 0
        for i, total in enumerate(counts):
            rows.append({"type": "event_msg", "timestamp": f"{stamp}{minute:02d}:{i:02d}Z", "payload": {
                "type": "token_count", "info": {"total_token_usage": {"input_tokens": total, "output_tokens": 1},
                                                "last_token_usage": {"input_tokens": total - prev, "output_tokens": 0}}}})
            prev = total
        with open(os.path.join(self.dir, name), "w", encoding="utf-8") as fh:
            fh.write("".join(json.dumps(r) + "\n" for r in rows))

    @staticmethod
    def total(sc):
        return sum(r["t"][0] for r in sc.pending.values())

    def test_forked_part_is_counted_once(self):
        self.write("rollout-2026-01-02-b.jsonl", "fork", [100, 250, 300], fork="orig", minute=30)
        self.write("rollout-2026-01-01-a.jsonl", "orig", [100, 250])
        sc = agent.Scanner({})
        sc.scan()
        self.assertEqual(self.total(sc), 300)
        self.assertEqual({r["sid"] for r in sc.pending.values() if r["t"][0] == 50}, {"fork"})

    def test_state_from_an_older_version_learns_old_totals(self):
        self.write("rollout-2026-01-01-a.jsonl", "orig", [100, 250])
        state = {}
        agent.Scanner(state).scan()
        state["pending"].clear()
        del state["codex_totals"]                   # 旧版的状态文件里没有这一项
        self.write("rollout-2026-01-02-b.jsonl", "fork", [100, 250, 300], fork="orig", minute=30)
        sc = agent.Scanner(json.loads(json.dumps(state)))
        sc.scan()
        self.assertEqual(self.total(sc), 50)

    def test_two_plain_sessions_with_equal_totals_both_count(self):
        self.write("rollout-2026-01-01-a.jsonl", "one", [100])
        self.write("rollout-2026-01-02-b.jsonl", "two", [100], minute=30)
        sc = agent.Scanner({})
        sc.scan()
        self.assertEqual(self.total(sc), 200)


class BalanceTests(unittest.TestCase):
    def test_low_balance_is_not_repeated_after_restart(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        said = []
        balance = {"v": "5"}

        def opener(req, timeout=None):
            return io.BytesIO(json.dumps({"balance_infos": [{"currency": "CNY", "total_balance": balance["v"]}]}).encode())

        def start():
            p = deepseek.DeepSeekProvider(SimpleNamespace(get=lambda k: "sk-x"), low=10, opener=opener,
                                          warned_path=os.path.join(tmp.name, "w.json"))
            p.alert.connect(said.append)
            p.poll_once()
            return p

        start()
        start()
        self.assertEqual(len(said), 1)
        balance["v"] = "50"
        start()
        balance["v"] = "5"
        start().set_low(20)
        self.assertEqual(len(said), 2)
        start()
        self.assertEqual(len(said), 3)

    def test_errors_inside_a_200_reply(self):
        for data, kind in (({"code": 401, "msg": "令牌已过期或验证不正确", "success": False}, "key"),
                           ({"base_resp": {"status_code": 1004, "status_msg": "cookie is missing, log in again"}}, "key"),
                           ({"code": 500, "msg": "busy"}, "server"), ({"code": 200, "data": {}}, "parse")):
            with self.assertRaises(P.ProviderError) as got:
                custom.fetch_custom_window("https://x", {}, "data.availableBalance",
                                           opener=lambda req, timeout=None, d=data: io.BytesIO(json.dumps(d).encode()))
            self.assertEqual(got.exception.kind, kind, data)

    def test_presets_read_the_documented_fields(self):
        presets = {k: c for k, _label, c in custom.PRESETS}
        for key, data in (("zhipu", {"data": {"availableBalance": 12.5}}), ("minimax", {"available_amount": "12.50"})):
            self.assertEqual(custom.eval_path_expr(data, presets[key]["path"]), 12.5)


if __name__ == "__main__":
    unittest.main()
