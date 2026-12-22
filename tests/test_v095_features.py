# -*- coding: utf-8 -*-
"""v0.9.5 回归与功能测试：审批卡片重叠/卡死修复、自定义公式、Webhook/官网直达、更新器兼容。"""

import hashlib
import io
import json
import os
import sys
import tempfile
import time
import unittest
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "src")
if SRC not in sys.path:
    sys.path.insert(0, SRC)

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication, QPushButton, QTextBrowser

from petapp import notify, strip, updater
from petapp.approval import ApprovalCard
from petapp.providers import ProviderError
from petapp.providers.custom import PRESETS, eval_path_expr


def _app():
    return QApplication.instance() or QApplication([])


class V095FeatureTests(unittest.TestCase):
    def test_approval_card_no_stale_overlap_and_never_stuck(self):
        """审批卡片切卡不残留旧控件、×按钮永不加锁、过期自动收起、超长命令滚动防撑爆。"""
        _app()
        card = ApprovalCard()
        decisions = []
        card.decided.connect(lambda rid, dec: decisions.append((rid, dec)))
        try:
            long_cmd = "\n".join(f"echo line_{i}" for i in range(25))
            card.present({"rid": "r1", "deadline": time.time() + 60, "payload": {
                "tool_name": "Bash", "tool_input": {"command": long_cmd}
            }})
            _app().processEvents()
            # 超长命令走有界 QTextBrowser，卡片高度受控不撑爆屏幕
            browsers = card.frame.findChildren(QTextBrowser)
            self.assertEqual(len(browsers), 1)
            self.assertLessEqual(card.height(), 460)

            # 600ms 误触锁期间：允许/拒绝按钮被锁，但右上角 × 和「去窗口里处理」始终可点
            btns = card.frame.findChildren(QPushButton)
            close_btns = [b for b in btns if b.property("role") == "close"]
            allow_btns = [b for b in btns if b.property("role") == "allow"]
            link_btns = [b for b in btns if b.property("role") == "link"]
            self.assertEqual(len(close_btns), 1)
            self.assertTrue(close_btns[0].isEnabled())
            self.assertTrue(all(b.isEnabled() for b in link_btns))
            self.assertTrue(all(not b.isEnabled() for b in allow_btns))

            # 快速切到第二张卡：旧控件应已立即 setParent(None) 脱离，按钮数不叠加
            card.present({"rid": "r2", "deadline": time.time() + 60, "payload": {
                "tool_name": "Bash", "tool_input": {"command": "ls"}
            }})
            _app().processEvents()
            btns2 = card.frame.findChildren(QPushButton)
            self.assertEqual(len([b for b in btns2 if b.property("role") == "allow"]), 1)
            self.assertEqual(len([b for b in btns2 if b.property("role") == "close"]), 1)

            # 点右上角 × 立刻收起并交回窗口（即使仍在锁定期内）
            [b for b in btns2 if b.property("role") == "close"][0].click()
            _app().processEvents()
            self.assertFalse(card.isVisible())
            self.assertEqual(decisions[-1], ("r2", None))

            # 兜底解锁 + 超时自动收起（防止死卡在屏幕上）
            card.present({"rid": "r3", "deadline": time.time() - 5.0, "payload": {
                "tool_name": "Bash", "tool_input": {"command": "pwd"}
            }})
            card._locked_until = time.monotonic() - 1.0
            card._on_tick()
            _app().processEvents()
            self.assertFalse(card.isVisible())
            self.assertEqual(decisions[-1], ("r3", None))

            # 幽灵卡片（rid 为 None 但仍可见）点按钮或 _hand_back 必须能直接收起
            card.show()
            card.rid = None
            card._hand_back()
            self.assertFalse(card.isVisible())
        finally:
            card.close()

    def test_custom_path_arithmetic_expressions(self):
        """OpenRouter 减法、NewAPI 除法、括号表达式、连字符路径兼容及注入拒绝。"""
        or_data = {"data": {"total_credits": 50.0, "total_usage": 12.25}}
        self.assertAlmostEqual(eval_path_expr(or_data, "data.total_credits - data.total_usage"), 37.75)

        na_data = {"data": {"quota": 25000000}}
        self.assertAlmostEqual(eval_path_expr(na_data, "data.quota / 500000"), 50.0)

        nested = {"a": 10, "b": {"c": [2, 3]}, "remain-usd": "18.5"}
        self.assertAlmostEqual(eval_path_expr(nested, "(a + b.c[1]) * 2"), 26.0)
        self.assertAlmostEqual(eval_path_expr(nested, "remain-usd"), 18.5)

        with self.assertRaises(ProviderError):
            eval_path_expr({"a": 10, "b": 0}, "a / b")
        with self.assertRaises(ProviderError):
            eval_path_expr({"a": 10}, "__import__('os').system('echo hi')")

        preset_map = {k: cfg for k, _, cfg in PRESETS}
        self.assertIn("-", preset_map["openrouter"]["path"])
        self.assertIn("/ 500000", preset_map["newapi"]["path"])

    def test_notify_billing_urls_and_webhooks(self):
        """官网账单链接解析 + 飞书/企微/钉钉/Discord/Slack Webhook 格式与发送测试。"""
        self.assertIn("claude.ai", notify.billing_url_for("claude"))
        self.assertIn("chatgpt.com", notify.billing_url_for("codex"))
        self.assertIn("deepseek.com", notify.billing_url_for("deepseek"))
        self.assertIn("github.com", notify.billing_url_for("copilot"))
        self.assertIn("openrouter.ai", notify.billing_url_for("custom", "OpenRouter"))
        self.assertEqual(
            notify.billing_url_for("custom", "我的中转站", custom_url="https://api.example.com/v1/user/self"),
            "https://api.example.com/",
        )

        feishu = notify.build_webhook_payload("https://open.feishu.cn/open-apis/bot/v2/hook/abc", "标题", "正文")
        self.assertEqual(feishu["msg_type"], "text")
        self.assertIn("标题", feishu["content"]["text"])

        wecom = notify.build_webhook_payload("https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=1", "标题", "正文")
        self.assertEqual(wecom["msgtype"], "text")

        discord = notify.build_webhook_payload("https://discord.com/api/webhooks/1/2", "标题", "正文")
        self.assertIn("**标题**", discord["content"])

        slack = notify.build_webhook_payload("https://hooks.slack.com/services/A/B/C", "标题", "正文")
        self.assertIn("*标题*", slack["text"])

        sent = {}
        class _Resp:
            status = 200
            def __enter__(self): return self
            def __exit__(self, *a): pass
            def read(self): return b'{"ok":true}'
        def _fake_opener(req, timeout=8):
            sent["url"] = req.full_url
            sent["body"] = json.loads(req.data.decode("utf-8"))
            return _Resp()

        ok, _ = notify.send_webhook("https://example.com/hook", "T", "M", event="quota", opener=_fake_opener)
        self.assertTrue(ok)
        self.assertEqual(sent["body"]["event"], "quota")

    def test_updater_supports_usage_pet_and_claude_pet_zips(self):
        """updater 同时兼容 usage-pet-*.zip 与 claude-pet-*.zip，为 v1.0.0 切换包名铺路。"""
        assets = [
            {"name": "usage-pet-v1.0.0-win-x64.zip", "browser_download_url": "https://example.com/u.zip"},
            {"name": "usage-pet-v1.0.0-win-x64.zip.sha256", "browser_download_url": "https://example.com/u.sha"},
        ]
        zname, zurl, sha = updater._pick_win_assets(assets)
        self.assertEqual(zname, "usage-pet-v1.0.0-win-x64.zip")
        self.assertTrue(zurl and sha)

        # 验证 usage-pet/usage-pet.exe 结构解压定位
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            zf.writestr("usage-pet/usage-pet.exe", b"MZ")
        raw = buf.getvalue()
        sha = hashlib.sha256(raw).hexdigest().encode("ascii")
        old_opener = updater.make_url_opener
        try:
            class _R:
                headers = {"Content-Length": str(len(raw))}
                def __init__(self, data): self._bio = io.BytesIO(data)
                def __enter__(self): return self
                def __exit__(self, *a): pass
                def read(self, n=-1): return self._bio.read(n)
            updater.make_url_opener = lambda: (lambda req, timeout=60: _R(sha if req.full_url.endswith(".sha256") else raw))
            with tempfile.TemporaryDirectory() as tmp:
                stage_root, _ = updater.download_and_stage_zip(
                    "https://example.com/u.zip", updates_dir=tmp, sha256_url="https://example.com/u.zip.sha256")
                self.assertTrue(os.path.isfile(os.path.join(stage_root, "usage-pet.exe")))
        finally:
            updater.make_url_opener = old_opener

    def test_strip_popover_billing_links(self):
        """顶部条展开浮层应为每个平台绘制可点击的官网直达 ↗ 按钮。"""
        _app()
        now = time.time()
        st = {
            "id": "claude", "kind": "claude", "name": "Claude", "icon": "✳",
            "available": True, "age": 5, "error": "",
            "windows": [{"key": "five_hour", "label": "5小时", "used": 20.0, "frac": 0.8, "level": "good", "resets_at": now + 3600}],
        }
        class _P:
            pid = "claude"; kind = "claude"; name = "Claude"; icon = "✳"
            def state(self, _now=None): return st
        with tempfile.TemporaryDirectory() as tmp:
            settings = QSettings(os.path.join(tmp, "s.ini"), QSettings.IniFormat)
            settings.setValue("strip_style", "ring")
            settings.setValue("strip_dock", "top")
            qs = strip.QuotaStrip(lambda: {"claude": _P()}, settings, fullscreen_check=lambda: False)
            try:
                qs.set_expanded(True)
                _app().processEvents()
                self.assertFalse(qs.grab().isNull())
                self.assertEqual(len(qs._link_rects), 1)
                self.assertIn("claude.ai", qs._link_rects[0][1])
            finally:
                qs.close()

    def test_update_dialog_non_modal_topmost_and_reraise(self):
        """更新提示弹窗应为非模态 + 置顶（不锁死桌宠右键菜单），再点检查更新时复用并重新置顶。"""
        _app()
        from PySide6.QtCore import Qt
        from petapp.window import Pet

        raised = []
        applied = []

        class _FakeUpdater:
            def is_busy(self): return False
            def check_async(self, silent=False): pass
            def apply_async(self, info): applied.append(info)

        class _FakePet:
            panel = None
            _update_dialog = None
            _available_update = None
            _updater = _FakeUpdater()
            def _set_update_ui(self, text, busy=False): self._last_ui = (text, busy)
            def say(self, text, ms=3000): pass
            def _raise_dialog_to_front(self, dlg):
                Pet._raise_dialog_to_front(self, dlg)
                raised.append(dlg)

        fp = _FakePet()
        info = {"has_update": True, "tag": "v0.9.6", "latest": "0.9.6", "body": "fix", "html_url": "https://example.com"}
        fp._available_update = dict(info)

        dlg = Pet._prompt_update(fp, info)
        try:
            _app().processEvents()
            self.assertIsNotNone(dlg)
            self.assertEqual(dlg.windowModality(), Qt.NonModal)
            self.assertTrue(bool(dlg.windowFlags() & Qt.WindowStaysOnTopHint))
            self.assertIs(fp._update_dialog, dlg)
            self.assertEqual(len(raised), 1)

            # 再点一次 check_updates()：直接把同一弹窗再次提到最前面，不新建重复弹窗
            Pet.check_updates(fp)
            self.assertIs(fp._update_dialog, dlg)
            self.assertEqual(len(raised), 2)

            # 点「立即更新」触发 apply_async 并释放引用
            now_btn = next(b for b in dlg.buttons() if b.text() == "立即更新")
            now_btn.click()
            _app().processEvents()
            self.assertEqual(len(applied), 1)
            self.assertIsNone(fp._update_dialog)
        finally:
            try:
                dlg.close()
            except RuntimeError:
                pass


if __name__ == "__main__":
    unittest.main()
