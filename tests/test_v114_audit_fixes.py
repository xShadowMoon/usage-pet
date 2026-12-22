# -*- coding: utf-8 -*-
"""Comprehensive regression tests for all 26 P0/P1/P2 fixes from the v1.1.4 codebase audit."""

import hashlib
import io
import json
import os
import sys
import tempfile
import threading
import time
import unittest
import zipfile
from unittest import mock

from PySide6.QtWidgets import QApplication, QMenu, QWidget

from petapp import (
    agent,
    agent_stats,
    ambient,
    antigravity as ag_mod,
    approval,
    backup,
    check,
    claude_auth,
    cli_entry,
    codex,
    codex_rpc,
    codex_stats,
    common,
    install_hooks,
    notify,
    panel,
    reports,
    secret_store,
    sprite_slicer,
    states,
    statusline,
    sync_hub,
    sysinfo,
    unified_stats,
    updater,
    usage,
    wellness,
    winutil,
)
from petapp.providers import PollingProvider, ProviderError, antigravity, copilot, custom


def _app():
    return QApplication.instance() or QApplication([])


class TestV114AuditFixes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        _app()

    # 1. Dark & glass theme QSS completeness (dialogs, buttons, menus, progress bars)
    def test_dark_and_glass_qss_completeness(self):
        for theme in ("light", "dark", "glass_dark", "glass_light"):
            qss = panel.panel_qss(theme)
            self.assertIn("QDialog, QMessageBox, QInputDialog", qss)
            self.assertIn("QDialog QPushButton", qss)
            self.assertIn("QProgressBar", qss)
            self.assertIn("QProgressBar::chunk", qss)
            self.assertIn("QMenu {", qss)
            self.assertIn("QMenu::item:disabled", qss)
            self.assertIn("QSpinBox", qss)
        self.assertIn("QMenu {", approval.QSS_DARK)
        self.assertIn("QMenu {", approval.QSS_GLASS_DARK)

    # 2. common.save_json concurrency + common.style_menu recursive submenu styling
    def test_save_json_concurrent_and_style_menu(self):
        with tempfile.TemporaryDirectory() as td:
            target = os.path.join(td, "nested", "state.json")
            errs = []

            def worker(i):
                try:
                    for j in range(10):
                        common.save_json(target, {"i": i, "j": j})
                except Exception as exc:
                    errs.append(exc)

            threads = [threading.Thread(target=worker, args=(k,)) for k in range(4)]
            for t in threads:
                t.start()
            for t in threads:
                t.join(timeout=5)
            self.assertEqual(errs, [])
            loaded = common.load_json(target)
            self.assertIsInstance(loaded, dict)

        m = QMenu()
        sub = m.addMenu("Sub")
        for theme in ("light", "dark", "glass_dark", "glass_light"):
            common.style_menu(m, theme)
            self.assertIn("QMenu", m.styleSheet())
            self.assertIn("QMenu", sub.styleSheet())
        m.deleteLater()

    # 3. PollingProvider stop/restart safety and error-window preservation
    def test_polling_provider_stop_restart_and_error_window(self):
        class DummyProv(PollingProvider):
            kind = "dummy"
            interval = 60

            def __init__(self):
                super().__init__("dummy", "Dummy")
                self.calls = 0

            def fetch(self):
                self.calls += 1
                return [{"key": "w", "label": "W", "used": 42.0, "resets_at": time.time() - 500, "unit": "%"}]

        p = DummyProv()
        emitted = []
        p.changed.connect(lambda: emitted.append(1))
        p.stop()
        # Stopped provider must not emit signals
        p._emit_safe(p.changed)
        self.assertEqual(emitted, [])

        # Must restart cleanly
        p.start()
        p.stop()

        # Expired window + active error should NOT fabricate 0% ("after_reset")
        now = time.time()
        p.windows = [{"key": "w", "label": "W", "used": 80.0, "resets_at": now - 600, "unit": "%"}]
        p.fetched_at = now - 60
        p.error_kind = "net"
        p.error_text = "timeout"
        wins, _, err_kind, _ = p.snapshot(now)
        self.assertEqual(wins, [])
        self.assertEqual(err_kind, "net")

    # 4. Copilot single alert (no duplicate _alerts tracker)
    def test_copilot_single_alert_tracker(self):
        sec = secret_store.SecretStore(primary=False, fallback=secret_store.MemoryStore())
        cp = copilot.CopilotProvider(sec)
        self.assertFalse(hasattr(cp, "_alerts"))
        self.assertIsNotNone(cp.alert_tracker)

    # 5. Antigravity preserves non-offline RPC errors in auto mode
    def test_antigravity_preserves_rate_limit_error(self):
        sec = secret_store.SecretStore(primary=False, fallback=secret_store.MemoryStore())
        ag = antigravity.AntigravityProvider(
            sec, mode="auto",
            rpc_probe=mock.MagicMock(side_effect=ag_mod.AntigravityError("rate", "429 limited")),
        )
        with self.assertRaises(ProviderError) as ctx:
            ag.fetch()
        self.assertEqual(ctx.exception.kind, "rate")

    # 6. CustomProvider scientific notation, non-finite numbers, and reset_path
    def test_custom_provider_expressions_and_reset_path(self):
        for bad in (float("nan"), float("inf"), float("-inf"), True):
            with self.assertRaises(ProviderError):
                custom.to_number(bad)
        val = custom.eval_path_expr({"data": {"quota": 2_500_000}}, "data.quota / 1e6")
        self.assertAlmostEqual(val, 2.5)

        def fake_opener(req, timeout=12):
            body = json.dumps({"bal": 12.5, "reset_ms": "1760000000000", "bad_bool": True}).encode()
            resp = mock.MagicMock()
            resp.read.return_value = body
            resp.__enter__.return_value = resp
            resp.__exit__.return_value = None
            return resp

        win = custom.fetch_custom_window(
            "https://example.test/api", {}, "bal", mode="balance", reset_path="reset_ms", opener=fake_opener
        )
        self.assertAlmostEqual(win["resets_at"], 1760000000.0)
        win_bool = custom.fetch_custom_window(
            "https://example.test/api", {}, "bal", mode="balance", reset_path="bad_bool", opener=fake_opener
        )
        self.assertIsNone(win_bool.get("resets_at"))

    # 7. claude_auth WinCred UTF-16LE blob decoding
    def test_claude_auth_wincred_utf16_decode(self):
        payload = json.dumps({"claudeAiOauth": {"accessToken": "tok-123"}})
        self.assertEqual(claude_auth._decode_wincred_blob(payload.encode("utf-16")), payload)
        self.assertEqual(claude_auth._decode_wincred_blob(payload.encode("utf-16-le")), payload)
        self.assertEqual(claude_auth._decode_wincred_blob(payload.encode("utf-8")), payload)

    # 8. codex normalize_limits zero fallback, ISO/ms resets_at, and window merge
    def test_codex_normalize_limits_and_merge(self):
        raw = {
            "rateLimits": {
                "primary": {"usedPercent": 0, "resetsAt": "2026-12-20T12:00:00Z"},
                "secondary": {"used_percent": 55, "resets_at": 1760000000000},
            }
        }
        q = codex.normalize_limits(raw, at=1760000000.0)
        by_key = {w["key"]: w for w in q["windows"]}
        self.assertEqual(by_key["five_hour"]["used"], 0.0)
        self.assertIsNotNone(by_key["five_hour"]["resets_at"])
        self.assertAlmostEqual(by_key["seven_day"]["resets_at"], 1760000000.0)

        # Partial update should keep previously known seven_day window
        partial = codex.normalize_limits(
            {"rateLimits": {"primary": {"usedPercent": 10, "resetsAt": 1760003600}}},
            at=1760000000.0,
            previous=q,
        )
        self.assertEqual({w["key"] for w in partial["windows"]}, {"five_hour", "seven_day"})

    # 9. codex_rpc Windows codex.cmd discovery
    def test_codex_rpc_cli_path_windows_cmd(self):
        from pathlib import Path
        real_path_cls = type(Path("."))
        with tempfile.TemporaryDirectory() as td:
            npm_cmd = os.path.join(td, "npm", "codex.cmd")
            os.makedirs(os.path.dirname(npm_cmd), exist_ok=True)
            with open(npm_cmd, "w", encoding="utf-8"):
                pass
            with mock.patch.object(codex_rpc.os, "name", "nt"), \
                 mock.patch.object(codex_rpc, "Path", real_path_cls), \
                 mock.patch.object(real_path_cls, "home", return_value=real_path_cls(td)), \
                 mock.patch.object(codex_rpc.shutil, "which", return_value=None), \
                 mock.patch.dict(os.environ, {"APPDATA": td, "LOCALAPPDATA": td}, clear=False):
                found = codex_rpc.cli_path("codex")
                self.assertEqual(found, npm_cmd)

    # 10. codex_stats & agent matching dedup hashes + normalize_hub HTTPS preservation
    def test_codex_stats_and_agent_dedup_hash_alignment(self):
        ts = "2026-12-12T10:00:00Z"
        info_legacy = {"total_token_usage": {"input_tokens": 100, "cached_input_tokens": 20, "output_tokens": 50, "reasoning_output_tokens": 5}}
        with tempfile.TemporaryDirectory() as td:
            sess_dir = os.path.join(td, "sessions")
            os.makedirs(sess_dir, exist_ok=True)
            f = os.path.join(sess_dir, "rollout.jsonl")
            lines = [
                json.dumps({"timestamp": ts, "type": "turn_context", "payload": {"model": "gpt-5", "cwd": td}}),
                json.dumps({"timestamp": ts, "type": "event_msg", "payload": {"type": "token_count", "info": info_legacy}}),
            ]
            with open(f, "w", encoding="utf-8") as fh:
                fh.write("\n".join(lines) + "\n")
            scanner = codex_stats.CodexStats(root=td)
            scanner.scan()
            stat_keys = set(scanner.seen.keys())

            state = {"files": {}, "seen": {}, "titles": {}}
            with mock.patch.object(agent, "claude_roots", return_value=[]), \
                 mock.patch.object(agent, "codex_root", return_value=td):
                ag_scanner = agent.Scanner(state)
                ag_scanner.scan()
            agent_hashes = set(ag_scanner.pending.keys())
            expected_hashes = {sync_hub.id_hash("codex", k) for k in stat_keys}
            self.assertTrue(expected_hashes)
            self.assertEqual(agent_hashes, expected_hashes)

        self.assertEqual(agent.normalize_hub("https://sync.example.com/hub"), "https://sync.example.com/hub")
        self.assertEqual(agent.normalize_hub("192.168.1.5"), f"http://192.168.1.5:{sync_hub.DEFAULT_PORT}")

    # 11. unified_stats does NOT mutate webhook_usage in place
    def test_unified_stats_no_in_place_mutation(self):
        day = common.day_key(time.time())
        wh = {
            "cursor": {
                "days": {
                    day: {
                        "tokens": 1000,
                        "cost": 0.5,
                        "msgs": 2,
                        "models": {"sonnet": [1000, 0.5, 2]},
                        "projects": {"projA": [1000, 0.5, 2]},
                    }
                }
            }
        }
        u1 = unified_stats.build_unified_stats(webhook_usage=wh, range_key="r7")
        u2 = unified_stats.build_unified_stats(webhook_usage=wh, range_key="r7")
        self.assertEqual(u1["kpis"]["tokens"], 1000)
        self.assertEqual(u2["kpis"]["tokens"], 1000)
        self.assertEqual(wh["cursor"]["days"][day]["models"]["sonnet"], [1000, 0.5, 2])

    # 12. usage.load_price_overrides validation + UsageHub statusline preservation
    def test_usage_price_overrides_and_statusline_freshness(self):
        with tempfile.TemporaryDirectory() as td:
            p = os.path.join(td, "prices.json")
            common.save_json(p, {"good": [1, 2, 3], "short": [1, 2], "bad": "oops"})
            with mock.patch.object(usage, "data_path", return_value=p):
                ov = usage.load_price_overrides()
            self.assertIn("good", ov)
            self.assertNotIn("short", ov)
            self.assertNotIn("bad", ov)

        with tempfile.TemporaryDirectory() as td:
            with mock.patch.object(usage, "data_path", side_effect=lambda name: os.path.join(td, name)):
                now = time.time()

                class RacingFailFetcher:
                    def fetch(self):
                        hub.update_from_statusline({
                            "five_hour": {"used_percentage": 17, "resets_at": now + 3600},
                            "seven_day": {"used_percentage": 22, "resets_at": now + 86400},
                        })
                        raise usage.QuotaError("net", "timeout")

                hub = usage.UsageHub(fetch_quota=True, cli_fallback=False, fetcher=RacingFailFetcher())
                hub._quota_once(60)
                self.assertEqual(hub.quota["source"], "statusline")
                self.assertEqual(hub.quota_error, "")
                self.assertEqual(hub.window("five_hour")["used"], 17.0)

                class RacingStaleFetcher:
                    def fetch(self):
                        hub.update_from_statusline({
                            "five_hour": {"used_percentage": 25, "resets_at": now + 3600},
                            "seven_day": {"used_percentage": 30, "resets_at": now + 86400},
                        })
                        return {
                            "fetched_at": now - 5,
                            "source": "api",
                            "windows": [{"key": "five_hour", "label": "5 小时", "used": 10.0, "resets_at": now + 3600}],
                        }

                hub.fetcher = RacingStaleFetcher()
                hub._quota_once(60)
                self.assertEqual(hub.quota["source"], "statusline")
                self.assertEqual(hub.window("five_hour")["used"], 25.0)

    # 13. statusline ISO / ms / bool parsing and non-dict / bad numeric stdin
    def test_statusline_reset_parsing_and_non_dict(self):
        self.assertEqual(statusline._parse_reset_ts(True), 0.0)
        self.assertAlmostEqual(statusline._parse_reset_ts(1760000000000), 1760000000.0)
        self.assertGreater(statusline._parse_reset_ts("2026-12-20T00:00:00Z"), 0.0)
        # Non-dict JSON stdin and bad numeric fields must not crash
        for payload in ("[1, 2, 3]", '{"rate_limits": {"five_hour": {"used_percentage": "bad"}}}'):
            fake_in = io.TextIOWrapper(io.BytesIO(payload.encode("utf-8")), encoding="utf-8")
            fake_out = io.TextIOWrapper(io.BytesIO(), encoding="utf-8")
            with mock.patch.object(sys, "stdin", fake_in), \
                 mock.patch.object(sys, "stdout", fake_out), \
                 mock.patch.object(sys, "argv", ["statusline"]), \
                 mock.patch.object(statusline.urllib.request, "build_opener", side_effect=OSError("offline")):
                statusline.main()

    # 14. cli_entry routes `agent <name> <state>` to pet_cli, `agent --once` to agent
    def test_cli_entry_agent_routing(self):
        seen_argv = []

        def fake_pet():
            seen_argv.append(list(sys.argv))
            return 0

        with mock.patch("petapp.pet_cli.main", side_effect=fake_pet) as m_pet, \
             mock.patch("petapp.agent.main", return_value=0) as m_agent:
            cli_entry.dispatch(["agent", "cursor", "done"])
            m_pet.assert_called_once()
            self.assertEqual(seen_argv[0][1:], ["agent", "cursor", "done"])
            m_agent.assert_not_called()

        seen_agent = []

        def fake_agent():
            seen_agent.append(list(sys.argv))
            return 0

        with mock.patch("petapp.pet_cli.main", return_value=0) as m_pet, \
             mock.patch("petapp.agent.main", side_effect=fake_agent) as m_agent:
            cli_entry.dispatch(["agent", "--once"])
            m_agent.assert_called_once()
            self.assertEqual(seen_agent[0][1:], ["--once"])
            m_pet.assert_not_called()

        # Verify cli_entry.py runs as a standalone top-level script (PyInstaller entrypoint behavior)
        import subprocess
        cli_script = os.path.abspath(cli_entry.__file__)
        proc = subprocess.run(
            [sys.executable, cli_script, "statusline", "1"],
            input='{"model":{"display_name":"Claude"},"rate_limits":{"five_hour":{"used_percentage":12}}}',
            capture_output=True, text=True, encoding="utf-8", timeout=10,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("5h 12%", proc.stdout)

    # 15. install_hooks null JSON fields & UTF-16 wake.vbs with Chinese path
    def test_install_hooks_null_fields_and_chinese_wake(self):
        bad_cfg = {"hooks": None, "statusLine": None}
        cleaned = install_hooks.strip_ours(bad_cfg)
        self.assertIsInstance(cleaned, dict)
        with tempfile.TemporaryDirectory(prefix="桌宠测试_") as td:
            settings_p = os.path.join(td, "settings.json")
            common.save_json(settings_p, {"hooks": {"Stop": None}, "statusLine": None})
            with mock.patch.object(install_hooks, "settings_path", return_value=settings_p):
                st = install_hooks.hooks_status()
                self.assertFalse(st["installed"])
            with mock.patch.object(install_hooks, "APP_DIR", td), \
                 mock.patch.object(install_hooks, "is_windows", return_value=True):
                wp = install_hooks.write_wake_script()
                with open(wp, "rb") as fh:
                    self.assertEqual(fh.read(2), b"\xff\xfe")
                with open(wp, "r", encoding="utf-16") as fh:
                    self.assertIn("桌宠测试_", fh.read())

    # 16. agent_stats Gemini/Cursor hooks (--noproxy + default port) & empty appdata
    def test_agent_stats_hooks_and_empty_appdata(self):
        with tempfile.TemporaryDirectory() as td:
            ok, p = agent_stats.install_gemini_hooks(port=0, home_dir=td)
            self.assertTrue(ok)
            cfg = common.load_json(p)
            cmd = cfg["hooks"]["AfterAgent"][0]["hooks"][0]["command"]
            self.assertIn("--noproxy 127.0.0.1", cmd)
            self.assertIn("127.0.0.1:47828", cmd)

            ok2, p2 = agent_stats.install_cursor_hooks(port=0, home_dir=td)
            self.assertTrue(ok2)
            cfg2 = common.load_json(p2)
            cmd2 = cfg2["hooks"]["stop"][0]["command"]
            self.assertIn("--noproxy 127.0.0.1", cmd2)
            self.assertIn("127.0.0.1:47828", cmd2)

            oc = agent_stats.scan_opencode_stats(home_dir=td, appdata_dir="")
            self.assertFalse(oc["found"])
            cl = agent_stats.scan_cline_stats(home_dir=td, appdata_dir="")
            self.assertFalse(cl["found"])

    # 17. sync_hub malformed payload resilience & reload()
    def test_sync_hub_malformed_payload_and_reload(self):
        with tempfile.TemporaryDirectory() as td:
            path = os.path.join(td, "sync.json")
            store = sync_hub.SyncStore(path=path)
            with self.assertRaises(ValueError):
                store.ingest({
                    "device_id": "d1",
                    "device_name": "PC",
                    "records": "not-a-list",
                })
            res2 = store.ingest({
                "device_id": "d1",
                "device_name": "PC",
                "titles": ["not-a-dict"],
                "records": [
                    {"h": "bad1hash0000", "ts": float("nan"), "t": [10, 0, 0, 0]},
                    {"h": "bad2hash0000", "ts": 1e30, "t": [10, 0, 0, 0]},
                    {"h": "ok1hash00000", "p": "claude", "ts": time.time(), "m": "sonnet", "t": [100, 50, 0, 0]},
                ],
            })
            self.assertEqual(res2["accepted"], 1)
            store.save()
            store2 = sync_hub.SyncStore(path=path)
            store2.devices.clear()
            store2.reload()
            self.assertIn("d1", store2.devices)

    # 18. notify.send_webhook detects HTTP 200 JSON business errors
    def test_notify_webhook_business_error(self):
        for body in (b'{"errcode": 93000, "errmsg": "invalid key"}', b'{"code": 19021, "msg": "sign mismatch"}'):
            resp = mock.MagicMock()
            resp.status = 200
            resp.read.return_value = body
            resp.__enter__.return_value = resp
            resp.__exit__.return_value = None
            with mock.patch.object(notify, "make_url_opener", return_value=lambda req, timeout=8: resp):
                ok, msg = notify.send_webhook("https://open.feishu.cn/open-apis/bot/v2/hook/abc", "T", "M")
                self.assertFalse(ok)
                self.assertTrue(msg)

    # 19. sysinfo isolated metrics when net_io_counters returns None
    def test_sysinfo_none_net_io(self):
        info = sysinfo.SysInfo()
        with mock.patch.object(sysinfo.psutil, "net_io_counters", return_value=None):
            data = info.sample()
        self.assertIsInstance(data, dict)
        self.assertIsNotNone(data.get("cpu"))

    # 20. check.py resets problems list and returns exit code
    def test_check_exit_code_and_reset(self):
        check.problems.append("stale problem")
        with mock.patch.object(check, "check_python"), \
             mock.patch.object(check, "check_assets"), \
             mock.patch.object(check, "check_curl_path"), \
             mock.patch.object(check, "check_hooks"), \
             mock.patch.object(check, "check_usage"), \
             mock.patch.object(check, "check_running"):
            rc = check.main()
        self.assertEqual(rc, 0)
        self.assertEqual(check.problems, [])

    # 21. sprite_slicer narrow image doesn't crash
    def test_sprite_slicer_narrow_image(self):
        img = sprite_slicer.RgbaImage(4, 4, bytearray(4 * 4 * 4))
        lines = sprite_slicer._find_split_lines(img, 3, axis="x")
        self.assertEqual(len(lines), 4)
        self.assertEqual(lines[0], 0)
        self.assertEqual(lines[-1], 4)
        self.assertTrue(all(lines[i] < lines[i + 1] for i in range(len(lines) - 1)))

    # 22. ambient backward clock jump safety
    def test_ambient_backward_clock_jump(self):
        amb = ambient.Ambient()
        amb._last_poll = 2000.0
        with mock.patch.object(amb, "_poll_cpu", return_value=[]), \
             mock.patch.object(amb, "_poll_presence", return_value=[]):
            amb.poll(now=1500.0)
        self.assertLessEqual(amb._last_poll, 1500.0)

    # 23. wellness away-return reset, update_prefs preservation, corrupt bond, focus_total_s
    def test_wellness_away_prefs_bond_and_focus_total(self):
        with tempfile.TemporaryDirectory() as td:
            p = os.path.join(td, "wellness.json")
            common.save_json(p, {"bond": {"xp": "corrupt", "feeds_today": None, "pat_xp_today": "x"}})
            w = wellness.WellnessStore(path=p)
            self.assertIsInstance(w.bond["xp"], int)
            self.assertEqual(w.bond["feeds_today"], 0)
            self.assertEqual(w.bond["pat_xp_today"], 0)

            # Updating unrelated pref must NOT reset sit/water clocks
            orig_sit = w._sit_next_due
            orig_water = w._water_next_due
            w.update_prefs(water_goal_cups=10)
            self.assertEqual(w._sit_next_due, orig_sit)
            self.assertEqual(w._water_next_due, orig_water)

            # Away for 6 minutes then return should reset sit timer without firing reminder storm
            t0 = 10_000.0
            w.reset_reminder_clocks(now=t0 - 4000)
            w.tick(now=t0, away=True)
            evs = w.tick(now=t0 + 400, away=False)
            self.assertFalse(any(ev[0] in ("sit_due", "water_due", "eye_due") for ev in evs))
            self.assertEqual(w._sit_active_since, t0 + 400)

            # focus_total_s forwarded into active_countdown
            cd = w.active_countdown(now=1000.0, focus_on=True, focus_phase="work", focus_end=2500.0, focus_total_s=2700)
            self.assertEqual(cd["total"], 2700)

    # 24. reports.py renders all 4 themes with 5 platforms + Top 3 models + new range titles
    def test_reports_all_themes_and_ranges(self):
        self.assertEqual(reports.range_title("r1"), "今日用量")
        self.assertEqual(reports.range_title("rmonth"), "本月用量")
        self.assertEqual(reports.range_title("rall"), "全部历史用量")
        uni = {
            "kpis": {"tokens": 500_000, "cost": 3.21, "cache_hit": 0.42, "active_days": 5, "streak": 3},
            "platform_sections": [
                {"id": f"p{i}", "kind": k, "name": f"Plat {i}", "tokens": 100_000 - i * 10_000, "cost": 0.5, "share": 0.2}
                for i, k in enumerate(("claude", "codex", "deepseek", "gemini", "copilot"))
            ],
            "models": [
                {"name": "claude-sonnet-4", "tokens": 250_000},
                {"name": "gpt-5", "tokens": 150_000},
                {"name": "deepseek-chat", "tokens": 100_000},
            ],
        }
        for theme in ("light", "dark", "glass_dark", "glass_light"):
            img = reports.render_usage_report_image(uni, range_key="rmonth", theme=theme)
            self.assertFalse(img.isNull())
            self.assertEqual((img.width(), img.height()), (760, 520))

    # 25. backup secret_store round-trip, corrupt agent_config no-leak, skip self-zip
    def test_backup_secrets_and_corrupt_agent_config(self):
        with tempfile.TemporaryDirectory() as td:
            data_dir = os.path.join(td, "data")
            asset_dir = os.path.join(td, "assets")
            os.makedirs(data_dir, exist_ok=True)
            # Corrupt agent_config.json containing plaintext secret
            with open(os.path.join(data_dir, "agent_config.json"), "w", encoding="utf-8") as fh:
                fh.write('{"secret": "SUPER_SECRET_LEAK", broken_json')

            sec1 = secret_store.SecretStore(primary=False, fallback=secret_store.MemoryStore())
            sec1.set("deepseek_api_key", "sk-ds-999")
            sec1.set("custom_myapi", '{"key":"k1"}')

            # Redacted backup placed INSIDE data_dir must skip itself and not leak corrupt agent_config
            redacted_zip = os.path.join(data_dir, "out_redacted.zip")
            backup.export_backup(
                redacted_zip, data_dir=data_dir, asset_dir=asset_dir,
                settings_dict={"webhook_url": "https://hook.test/secret", "proxy_url": "http://u:pw@127.0.0.1:7890"},
                include_secrets=False, secret_store=sec1,
            )
            with zipfile.ZipFile(redacted_zip, "r") as zf:
                names = zf.namelist()
                self.assertNotIn("data/out_redacted.zip", names)
                self.assertNotIn("data/agent_config.json", names)
                self.assertNotIn("secrets_export.json", names)

            # Full backup with secrets round-trips SecretStore
            full_zip = os.path.join(td, "out_full.zip")
            settings_dict = {"providers": json.dumps([{"id": "myapi", "kind": "custom"}])}
            m = backup.export_backup(
                full_zip, data_dir=data_dir, asset_dir=asset_dir,
                settings_dict=settings_dict, include_secrets=True, secret_store=sec1,
            )
            self.assertEqual(m["secrets_count"], 2)

            sec2 = secret_store.SecretStore(primary=False, fallback=secret_store.MemoryStore())
            res = backup.import_backup(full_zip, data_dir=os.path.join(td, "d2"), asset_dir=os.path.join(td, "a2"), secret_store=sec2)
            self.assertEqual(res["secrets_count"], 2)
            self.assertEqual(sec2.get("deepseek_api_key"), "sk-ds-999")
            self.assertEqual(sec2.get("custom_myapi"), '{"key":"k1"}')

    # 26. updater BOM sha256, non-hex rejection, curly quote escaping, and rollback script
    def test_updater_bom_sha256_and_script_hardening(self):
        self.assertEqual(updater._ps_quote("a\u2019b'c"), "'a\u2019\u2019b''c'")
        with tempfile.TemporaryDirectory() as td:
            # Build a tiny valid zip with usage-pet.exe
            buf = io.BytesIO()
            with zipfile.ZipFile(buf, "w") as zf:
                zf.writestr("usage-pet/usage-pet.exe", b"MZ")
            zip_bytes = buf.getvalue()
            good_sha = hashlib.sha256(zip_bytes).hexdigest()

            def fake_open(req, timeout=60):
                r = mock.MagicMock()
                r.headers = {"Content-Length": str(len(zip_bytes))}
                data = io.BytesIO(zip_bytes)
                r.read = data.read
                r.__enter__.return_value = r
                r.__exit__.return_value = None
                return r

            with mock.patch.object(updater, "make_url_opener", return_value=fake_open), \
                 mock.patch.object(updater, "_download_bytes", return_value=(b"\xef\xbb\xbf" + f"{good_sha}  release.zip\n".encode("utf-8"))):
                stage, _ = updater.download_and_stage_zip("https://example.test/r.zip", updates_dir=td, sha256_url="https://example.test/r.sha256")
                self.assertTrue(os.path.isfile(os.path.join(stage, "usage-pet.exe")))

            # Non-hex 64-char sha256 must be rejected
            with mock.patch.object(updater, "make_url_opener", return_value=fake_open), \
                 mock.patch.object(updater, "_download_bytes", return_value=b"z" * 64):
                with self.assertRaises(ValueError):
                    updater.download_and_stage_zip("https://example.test/r.zip", updates_dir=td, sha256_url="https://example.test/r.sha256")

            ps1 = updater.write_windows_update_script(os.path.join(td, "staging", "usage-pet"), app_dir=td, pid=1234, updates_dir=td)
            with open(ps1, "r", encoding="utf-8-sig") as fh:
                text = fh.read()
            self.assertIn("usage-pet-cli.exe", text)
            self.assertIn("[System.IO.Directory]::CreateDirectory", text)
            self.assertIn("$ReleaseZip", text)
            self.assertIn("$rbBin", text)

    # 27. window.py, winutil, packaging ISS BOM, and ASCII-safe cmd
    def test_window_winutil_packaging_invariants(self):
        from petapp import window
        self.assertTrue(hasattr(window, "load_json"))
        self.assertTrue(hasattr(window.Pet, "closeEvent"))
        self.assertIn("wave", states.STATES)
        self.assertNotIn("stretch", states.STATES)

        # winutil.bring_to_front must accept a QWidget without TypeError
        w = QWidget()
        winutil.bring_to_front(w)
        w.deleteLater()

        # packaging/usage-pet.iss must keep UTF-8 BOM and contain AppMutex + _internal cleanup
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        iss_path = os.path.join(root, "packaging", "usage-pet.iss")
        with open(iss_path, "rb") as fh:
            raw_iss = fh.read()
        self.assertTrue(raw_iss.startswith(b"\xef\xbb\xbf"), "usage-pet.iss must have UTF-8 BOM")
        iss_text = raw_iss.decode("utf-8-sig")
        self.assertIn("AppMutex=Local\\ClaudePet.SingleInstance", iss_text)
        self.assertIn("{app}\\_internal", iss_text)
        self.assertIn("[UninstallDelete]", iss_text)

        # scripts/claude-pet-ask.cmd must be pure ASCII for GBK/CP936 cmd.exe
        ask_cmd = os.path.join(root, "scripts", "claude-pet-ask.cmd")
        with open(ask_cmd, "rb") as fh:
            raw_cmd = fh.read()
        raw_cmd.decode("ascii")


if __name__ == "__main__":
    unittest.main()
