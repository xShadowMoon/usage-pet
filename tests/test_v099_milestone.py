# -*- coding: utf-8 -*-
"""v0.9.9 里程碑回归测试：
1. 单实例重复启动自动通过 /wake 唤起已有实例
2. 电脑休眠唤醒检测 + 全平台额度立即刷新
3. Codex 5h 额度重置满血复活提醒 + 外部推送联动
4. 灵动圆环可选显示平台名（show_names）与单环悬停高亮
5. 自定义 API 新增预设模板 + 缺失路径可用字段提示 + 明确排障诊断
6. 设置页角色皮肤可视化缩略图卡片一键切换
"""
import os
import sys
import tempfile
import time
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))

from PySide6.QtCore import QObject, QSettings, Signal
from PySide6.QtWidgets import QApplication

from petapp import common, server
from petapp.animator import Animator
from petapp.panel import SettingsPage
from petapp.providers import ProviderError
from petapp.providers import custom as custom_mod
from petapp.strip import QuotaStrip
from petapp.window import Pet

APP = QApplication.instance() or QApplication([])


class SingleInstanceWakeTests(unittest.TestCase):
    def test_wake_endpoint_and_client(self):
        woke = []
        srv = server.EventServer(port=0)
        # 手动用空闲端口启动测试服务
        from http.server import ThreadingHTTPServer
        import threading
        httpd = ThreadingHTTPServer(("127.0.0.1", 0), server._Handler)
        port = httpd.server_address[1]
        th = threading.Thread(target=httpd.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        th.start()
        cb = lambda: woke.append(True)
        server.BRIDGE.wake.connect(cb)
        try:
            ok = server.wake_running_instance(preferred_port=port, timeout=1.5)
            APP.processEvents()
            self.assertTrue(ok)
            self.assertEqual(len(woke), 1)

            # 旧版本第二实例发的是 b"{}"（可能由 hook 触发）：应答成功，但不能弹面板
            import urllib.request
            opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
            for body in (b"{}", b""):
                req = urllib.request.Request(f"http://127.0.0.1:{port}/wake", method="POST", data=body)
                with opener.open(req, timeout=1.5) as resp:
                    self.assertEqual(resp.status, 200)
                APP.processEvents()
            self.assertEqual(len(woke), 1)
        finally:
            try:
                server.BRIDGE.wake.disconnect(cb)
            except Exception:
                pass
            httpd.shutdown()
            httpd.server_close()


class WakeRefreshAndRecoveryTests(unittest.TestCase):
    def test_refresh_all_quotas_calls_all_sources(self):
        called = []

        class StubUsage:
            def refresh_quota(self, force=False):
                called.append(("claude", force))

        class StubCodex:
            def refresh_quota(self, force=False):
                called.append(("codex", force))

        class StubProv:
            def __init__(self, pid):
                self.pid = pid
            def refresh(self, force=False):
                called.append((self.pid, force))

        class FakePet:
            refresh_all_quotas = Pet.refresh_all_quotas
            def __init__(self):
                self.fetch_quota_on = True
                self.codex_on = True
                self.usage = StubUsage()
                self.codex = StubCodex()
                self.providers = {
                    "claude": StubProv("claude"),
                    "codex": StubProv("codex"),
                    "deepseek": StubProv("deepseek"),
                    "custom_1": StubProv("custom_1"),
                }
                self.strip = type("S", (), {"refresh": lambda self, force=False: called.append(("strip", force))})()
                self.panel = None

        pet = FakePet()
        pet.refresh_all_quotas(force=True)
        self.assertIn(("claude", True), called)
        self.assertIn(("codex", True), called)
        self.assertIn(("deepseek", True), called)
        self.assertIn(("custom_1", True), called)
        self.assertIn(("strip", True), called)

    def test_codex_five_hour_recovery_triggers_cheer_and_notify(self):
        cheers = []
        notifies = []

        class StubCodex:
            def __init__(self):
                self.used = 85.0
                self.reset = time.time() + 1800
                self.quota = {}
                self.error = ""
                self.quota_error = ""
                self.quota_refreshing = False
            def window(self, key):
                if key == "five_hour":
                    return {"key": "five_hour", "label": "5 小时", "used": self.used, "resets_at": self.reset}
                return None
            def quota_age(self): return 5.0
            def tooltip(self): return ""
            def brief(self): return ""
            def quota_status(self): return ""

        class FakePet:
            on_codex_quota = Pet.on_codex_quota
            alert_low_pct = Pet.alert_low_pct
            _refill_alerts_on = Pet._refill_alerts_on
            def __init__(self):
                self.settings = type("S", (), {"value": lambda _s, _k, default=None: default})()
                self.codex = StubCodex()
                self.codex_on = True
                self.quota_alerts_on = True
                self.dnd = False
                self._started_at = time.time() - 120
                self._codex_marks = {}
                self._codex_last_quota = {}
                self.hud = type("H", (), {"set_codex": lambda *a, **kw: None})()
            def play_once(self, st, msg="", hold_ms=0):
                cheers.append((st, msg))
            def say(self, msg, ms=0):
                pass
            def notify_external(self, title, body, event="info"):
                notifies.append((title, body, event))
            def _check_pace(self, *a):
                pass
            def _update_tray(self, force_tip=False):
                pass

        pet = FakePet()
        # 第一次：记底 used=85%
        pet.on_codex_quota()
        self.assertEqual(cheers, [])
        # 第二次：窗口重置回满 used=2%，resets_at 后推 5h
        pet.codex.used = 2.0
        pet.codex.reset += 5 * 3600
        pet.on_codex_quota()
        self.assertEqual(len(cheers), 1)
        self.assertEqual(cheers[0][0], "cheer")
        self.assertIn("满血复活", cheers[0][1])
        self.assertTrue(any(ev == "quota" and "满血复活" in body for _t, body, ev in notifies))


class CustomPresetsAndDiagnosticsTests(unittest.TestCase):
    def test_new_presets_and_available_key_hints(self):
        preset_ids = {pid for pid, _label, _cfg in custom_mod.PRESETS}
        self.assertTrue({"newapi_cny", "deepseek_extra", "openai_sub"}.issubset(preset_ids))

        with self.assertRaises(ProviderError) as ctx:
            custom_mod.json_path({"total_credits": 12.5, "total_usage": 1.2}, "balance")
        err_text = str(ctx.exception)
        self.assertIn("可用字段", err_text)
        self.assertIn("total_credits", err_text)

        self.assertIn("认证失败", custom_mod.diagnose_custom_error(ProviderError("key", "401")))
        self.assertIn("404", custom_mod.diagnose_custom_error(ProviderError("server", "接口返回了 404")))
        self.assertIn("代理", custom_mod.diagnose_custom_error(ProviderError("net", "timeout")))
        self.assertIn("数值路径", custom_mod.diagnose_custom_error(ctx.exception))


class RingNamesAndSkinCardsTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self._ini = os.path.join(self._tmp.name, "v099.ini")

    def tearDown(self):
        self._tmp.cleanup()

    def test_ring_show_names_and_hover_paint(self):
        class P(QObject):
            changed = Signal()
            def __init__(self):
                super().__init__()
                self.id = "claude"
                self.kind = "claude"
                self.name = "Claude"
                self.icon = "✦"
            def state(self, t=None):
                return {
                    "id": "claude", "kind": "claude", "name": "Claude", "icon": "✦", "panel": "claude",
                    "windows": [
                        {"key": "5h", "label": "5 小时", "used": 20.0, "frac": 0.80, "level": "good",
                         "resets_at": time.time() + 3600},
                    ],
                }

        st = QSettings(self._ini, QSettings.IniFormat)
        strip = QuotaStrip(lambda: {"claude": P()}, st)
        try:
            strip.prefs.enabled = True
            strip.prefs.style = "ring"
            strip.prefs.dock = "top"
            strip.set_size("sm")
            self.assertFalse(strip.prefs.show_names)
            w_no_name = strip._ring_top_cell_width(strip.cells[0])

            strip._toggle_show_names(True)
            self.assertTrue(strip.prefs.show_names)
            w_with_name = strip._ring_top_cell_width(strip.cells[0])
            self.assertGreater(w_with_name, w_no_name)

            strip.set_size("md")
            strip._hover_id = "claude"
            self.assertFalse(strip.grab().isNull())

            strip.set_dock("right")
            step_name = strip._edge_cell_step(strip.cells[0])
            self.assertFalse(strip.grab().isNull())
            strip._toggle_show_names(False)
            self.assertLess(strip._edge_cell_step(strip.cells[0]), step_name)
        finally:
            strip.close()
            strip.deleteLater()
            APP.processEvents()

    def test_settings_page_visual_skin_cards(self):
        switched = []
        anim = Animator(common.ASSET_DIR, common.DEFAULT_ASSET_DIR)

        class DummyPet:
            def __init__(self):
                self.anim = anim
                self.scale = 0.7
                self.pixel_sharp = True
                self.state = "idle"
                self.base_state = "idle"
                self.strip = None
                self._available_update = None
                self._update_status_text = ""
                self._updater = None
            def set_skin(self, sid):
                switched.append(sid)
                anim.set_skin(sid)

        pet = DummyPet()
        page = SettingsPage(pet)
        try:
            page.refresh()
            APP.processEvents()
            self.assertGreaterEqual(len(page._skin_card_btns), 1)
            self.assertTrue(page._skin_card_btns["default"].isChecked())
            other_ids = [sid for sid in page._skin_card_btns if sid != "default"]
            if other_ids:
                # 鼠标滚轮滑过皮肤下拉框时绝不能误触切换皮肤
                from PySide6.QtCore import QPoint, QPointF, Qt
                from PySide6.QtGui import QWheelEvent
                before_idx = page.skin_cb.currentIndex()
                ev = QWheelEvent(
                    QPointF(5, 5), QPointF(5, 5), QPoint(0, 0), QPoint(0, -120),
                    Qt.NoButton, Qt.NoModifier, Qt.NoScrollPhase, False,
                )
                APP.sendEvent(page.skin_cb, ev)
                APP.processEvents()
                self.assertEqual(page.skin_cb.currentIndex(), before_idx)
                self.assertEqual(switched, [])

                target = other_ids[0]
                page._skin_card_btns[target].click()
                APP.processEvents()
                self.assertEqual(switched, [target])
            self.assertIn(common.APP_VERSION, page.about_meta_label.text())
            self.assertIn("MIT", page.about_meta_label.text())
            self.assertIn("仅供参考", page.about_disclaimer_label.text())
            for rel in ("LICENSE", "CREDITS.md", "SECURITY.md", "CONTRIBUTING.md",
                        ".github/ISSUE_TEMPLATE/bug_report.yml", ".github/pull_request_template.md"):
                self.assertTrue(os.path.isfile(os.path.join(common.APP_DIR, rel)), f"Missing {rel}")
        finally:
            anim.release()
            page.deleteLater()
            APP.processEvents()


if __name__ == "__main__":
    unittest.main()
