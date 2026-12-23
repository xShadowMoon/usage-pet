# -*- coding: utf-8 -*-
"""Property-based & formal invariant verification suite.

Turns every previously fixed bug into a deterministic seeded randomized property
test (100-500 trials per property) and verifies all implicit system invariants
(or catches counterexamples automatically).
"""

import io
import json
import os
import random
import re
import sys
import tempfile
import unittest
import zipfile
from types import SimpleNamespace
from unittest import mock

from PySide6.QtCore import QEvent, QPoint, QPointF, QRect, Qt
from PySide6.QtGui import QMouseEvent, QWheelEvent
from PySide6.QtWidgets import QAbstractSpinBox, QApplication, QComboBox, QSlider

from petapp import animator, approval, backup, common, panel, strip, updater
from petapp.providers import ProviderError, custom
from petapp.wellness import BOND_LEVELS, MAX_FEEDS_PER_DAY, WellnessStore

_APP = QApplication.instance() or QApplication(sys.argv)


# ---------------------------------------------------------------------------
# Property 1 & 2 & 3: Drag Freedom, Mutual Exclusion & Input Priority
# ---------------------------------------------------------------------------

class TestInteractionProperties(unittest.TestCase):
    """Invariant: no mouseMoveEvent without LeftButton may move a widget or keep _drag sticky."""

    def test_stuck_drag_freedom_fuzz_panel_and_strip(self):
        rng = random.Random(20261209)
        from petapp.panel import UsagePanel

        class _DummySettings:
            def __init__(self):
                self._d = {}
            def value(self, k, d=None, type=None):
                return self._d.get(k, d)
            def setValue(self, k, v):
                self._d[k] = v

        class _FakePanel:
            def __init__(self):
                self._drag = None
                self._moved_manually = False
                self.pos_xy = (100, 100)
                self.panel_mode = "compact"
                self.pet = SimpleNamespace(settings=_DummySettings())
            def frameGeometry(self):
                return QRect(self.pos_xy[0], self.pos_xy[1], 380, 540)
            def _is_home(self): return False
            def finish_drag(self): UsagePanel.finish_drag(self)
            def pos(self): return QPoint(*self.pos_xy)
            def x(self): return self.pos_xy[0]
            def y(self): return self.pos_xy[1]
            def move(self, pt):
                self.pos_xy = (pt.x(), pt.y())

        fp = _FakePanel()
        for _ in range(250):
            op = rng.choice(["press_top", "press_body", "move_left", "move_nobtn", "release", "stuck_inject"])
            gx, gy = rng.randint(50, 900), rng.randint(50, 700)
            if op == "press_top":
                ev = QMouseEvent(QEvent.MouseButtonPress, QPointF(20, 20), QPointF(gx, gy),
                                 Qt.LeftButton, Qt.LeftButton, Qt.NoModifier)
                UsagePanel.mousePressEvent(fp, ev)
            elif op == "press_body":
                ev = QMouseEvent(QEvent.MouseButtonPress, QPointF(20, 120), QPointF(gx, gy),
                                 Qt.LeftButton, Qt.LeftButton, Qt.NoModifier)
                UsagePanel.mousePressEvent(fp, ev)
            elif op == "stuck_inject":
                fp._drag = QPoint(15, 15)
            elif op == "move_nobtn":
                before = fp.pos_xy
                ev = QMouseEvent(QEvent.MouseMove, QPointF(20, 20), QPointF(gx, gy),
                                 Qt.NoButton, Qt.NoButton, Qt.NoModifier)
                UsagePanel.mouseMoveEvent(fp, ev)
                self.assertEqual(fp.pos_xy, before)
                self.assertIsNone(fp._drag)
            elif op == "move_left":
                ev = QMouseEvent(QEvent.MouseMove, QPointF(20, 20), QPointF(gx, gy),
                                 Qt.NoButton, Qt.LeftButton, Qt.NoModifier)
                UsagePanel.mouseMoveEvent(fp, ev)
            elif op == "release":
                ev = QMouseEvent(QEvent.MouseButtonRelease, QPointF(20, 20), QPointF(gx, gy),
                                 Qt.LeftButton, Qt.NoButton, Qt.NoModifier)
                UsagePanel.mouseReleaseEvent(fp, ev)
                self.assertIsNone(fp._drag)

    def test_pet_stuck_drag_and_click_through_hud_exclusion(self):
        """Fuzz Pet.mouseMoveEvent across 200 random stuck-drag injections."""
        from petapp.window import Pet

        rng = random.Random(1001)

        class _FakePet:
            def __init__(self):
                self._press_screen = None
                self._press_anchor = (300.0, 300.0)
                self._dragging = False
                self._overlay_until = 0.0
                self._drag_samples = []
                self.ax = 300.0
                self.ay = 300.0
                self.base_state = "idle"
                self._sync_count = 0
                self._cancel_count = 0
            def _cancel_drag(self, restore_state=True):
                self._cancel_count += 1
                Pet._cancel_drag(self, restore_state=restore_state)
            def _apply_state(self, _st): pass
            def _sync_tick_rate(self): pass
            def _save_position(self): pass
            def _sync_geometry(self):
                self._sync_count += 1
            def _virtual_desktop_rect(self):
                return QRect(0, 0, 1920, 1080)
            def sprite_w(self): return 128
            def sprite_h(self): return 128
            def say(self, *_a, **_kw): pass

        pet = _FakePet()
        for _ in range(200):
            if rng.random() < 0.7:
                pet._press_screen = QPoint(rng.randint(10, 800), rng.randint(10, 600))
                pet._dragging = rng.choice([True, False])
            before = (pet.ax, pet.ay, pet._sync_count)
            ev = QMouseEvent(
                QEvent.MouseMove,
                QPointF(rng.randint(0, 120), rng.randint(0, 120)),
                QPointF(rng.randint(0, 1200), rng.randint(0, 800)),
                Qt.NoButton,
                Qt.NoButton,
                Qt.NoModifier,
            )
            Pet.mouseMoveEvent(pet, ev)
            self.assertIsNone(pet._press_screen, "mouseMoveEvent without LeftButton must clear _press_screen")
            self.assertFalse(pet._dragging, "mouseMoveEvent without LeftButton must clear _dragging")
            self.assertEqual((pet.ax, pet.ay, pet._sync_count), before, "pet must never dodge/move without LeftButton")


# ---------------------------------------------------------------------------
# Property 4: Version Strict Weak Ordering & Prerelease Promotion
# ---------------------------------------------------------------------------

class TestVersionOrderingProperties(unittest.TestCase):
    """Invariant: _version_sort_key / is_newer form a strict weak order and promote prereleases."""

    def _rand_ver(self, rng):
        a = rng.randint(0, 5)
        b = rng.randint(0, 20)
        c = rng.randint(0, 20)
        d = rng.choice([0, 0, 0, rng.randint(1, 9)])
        pre = rng.choice(["", "", "", "-alpha", "-beta", "-beta.2", "-rc1"])
        prefix = rng.choice(["", "v"])
        core = f"{a}.{b}.{c}.{d}" if d > 0 else f"{a}.{b}.{c}"
        return f"{prefix}{core}{pre}"

    def test_strict_weak_order_500_triples(self):
        rng = random.Random(42)
        for _ in range(500):
            a, b, c = self._rand_ver(rng), self._rand_ver(rng), self._rand_ver(rng)
            # Irreflexivity
            self.assertFalse(updater.is_newer(a, a), f"irreflexive failed for {a}")
            # Asymmetry
            if updater.is_newer(a, b):
                self.assertFalse(updater.is_newer(b, a), f"asymmetry failed for {a}, {b}")
            # Transitivity
            if updater.is_newer(a, b) and updater.is_newer(b, c):
                self.assertTrue(updater.is_newer(a, c), f"transitivity failed for {a} > {b} > {c}")

    def test_prerelease_promotion_and_4seg_property(self):
        rng = random.Random(43)
        for _ in range(200):
            a, b, c = rng.randint(0, 9), rng.randint(0, 30), rng.randint(0, 30)
            d = rng.randint(1, 9)
            pre = rng.choice(["alpha", "beta", "rc1", "dev.1"])
            stable = f"v{a}.{b}.{c}"
            beta = f"v{a}.{b}.{c}-{pre}"
            hotfix = f"v{a}.{b}.{c}.{d}"
            zero4 = f"v{a}.{b}.{c}.0"

            # Backwards-compat parse_version shape
            self.assertEqual(updater.parse_version(beta), (a, b, c))
            self.assertEqual(updater.parse_version(zero4), (a, b, c))
            self.assertEqual(updater.parse_version(hotfix), (a, b, c, d))

            # Stable ALWAYS strictly newer than same-version prerelease
            self.assertTrue(updater.is_newer(stable, beta), f"{stable} must beat {beta}")
            self.assertFalse(updater.is_newer(beta, stable), f"{beta} must not beat {stable}")

            # Hotfix ALWAYS strictly newer than base stable, and base == .0
            self.assertTrue(updater.is_newer(hotfix, stable))
            self.assertFalse(updater.is_newer(stable, zero4))
            self.assertFalse(updater.is_newer(zero4, stable))


# ---------------------------------------------------------------------------
# Property 5: Cross-Platform Zip-Slip & Atomic Import Rejection
# ---------------------------------------------------------------------------

class TestZipSlipAndAtomicityProperties(unittest.TestCase):
    """Invariant: no malicious ZIP entry escapes target dir, and rejection writes 0 files."""

    def _adversarial_paths(self, rng):
        base = [
            "../evil.exe",
            "..\\evil.exe",
            "a/../../evil.exe",
            "a\\..\\..\\evil.exe",
            "/etc/passwd",
            "\\Windows\\System32\\cmd.exe",
            "C:evil.exe",
            "C:\\evil.exe",
            "D:/evil.exe",
            "~root/evil",
            "data/good\x00.txt",
            "..",
            ".",
            "",
        ]
        out = list(base)
        for _ in range(150):
            depth = rng.randint(1, 4)
            segs = [rng.choice(["a", "dir", "sub", "data"]) for _ in range(depth)]
            sep = rng.choice(["/", "\\"])
            kind = rng.choice(["up", "abs", "drive", "nul", "tilde"])
            if kind == "up":
                out.append(sep.join(segs + [".."] * (depth + 1) + ["pwn.txt"]))
            elif kind == "abs":
                out.append(sep + sep.join(segs + ["pwn.txt"]))
            elif kind == "drive":
                drv = rng.choice("CDEFZ")
                out.append(f"{drv}:{sep}" + sep.join(segs + ["pwn.txt"]))
            elif kind == "nul":
                out.append("data/ok\x00" + sep.join(segs))
            else:
                out.append("~" + sep.join(segs))
        return out

    def test_updater_and_backup_reject_all_adversarial_paths(self):
        rng = random.Random(99)
        for bad in self._adversarial_paths(rng):
            self.assertFalse(updater._is_safe_zip_member(bad), f"updater accepted unsafe path: {bad!r}")
            self.assertFalse(backup._is_safe_arcname(bad), f"backup accepted unsafe path: {bad!r}")

    def test_updater_download_stage_rejects_backslash_zipslip(self):
        with tempfile.TemporaryDirectory() as td:
            buf = io.BytesIO()
            with zipfile.ZipFile(buf, "w") as zf:
                zf.writestr("usage-pet/usage-pet.exe", b"ok")
                zf.writestr("..\\..\\evil.exe", b"pwn")
            raw_zip = buf.getvalue()

            class _FakeResp(io.BytesIO):
                headers = {"Content-Length": str(len(raw_zip))}
                def __enter__(self): return self
                def __exit__(self, *a): pass

            with mock.patch.object(updater, "make_url_opener", return_value=lambda req, timeout=60: _FakeResp(raw_zip)):
                with self.assertRaises(ValueError):
                    updater.download_and_stage_zip("https://example.com/bad.zip", updates_dir=td)
            self.assertFalse(os.path.exists(os.path.join(td, "evil.exe")))
            self.assertFalse(os.path.exists(os.path.join(td, "staging")))

    def test_backup_import_is_atomic_on_malicious_entry(self):
        """If entry #1 is valid and entry #2 is malicious, 0 files may be written to disk."""
        with tempfile.TemporaryDirectory() as td:
            data_dir = os.path.join(td, "data")
            asset_dir = os.path.join(td, "assets")
            os.makedirs(data_dir)
            os.makedirs(asset_dir)
            zpath = os.path.join(td, "poison.zip")
            with zipfile.ZipFile(zpath, "w") as zf:
                zf.writestr("manifest.json", json.dumps({"app": "claude-pet"}))
                zf.writestr("data/innocent.json", '{"ok": 1}')
                zf.writestr("data/../../escape.txt", "pwned")
            with self.assertRaises(ValueError):
                backup.import_backup(zpath, data_dir=data_dir, asset_dir=asset_dir)
            # Atomic safety invariant: innocent.json was NOT partially written!
            self.assertFalse(os.path.exists(os.path.join(data_dir, "innocent.json")))
            self.assertFalse(os.path.exists(os.path.join(td, "escape.txt")))


# ---------------------------------------------------------------------------
# Property 6: Backup Secret Redaction Completeness
# ---------------------------------------------------------------------------

class TestBackupRedactionProperties(unittest.TestCase):
    """Invariant: sanitized backup (include_secrets=False) contains ZERO leaked credentials."""

    def test_random_secrets_never_leak_in_sanitized_backup(self):
        rng = random.Random(777)
        alphabet = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"
        for _ in range(60):
            tok1 = "SEC_" + "".join(rng.choices(alphabet, k=20))
            tok2 = "HOOK_" + "".join(rng.choices(alphabet, k=20))
            tok3 = "PASS_" + "".join(rng.choices(alphabet, k=16))
            tok4 = "SYNC_" + "".join(rng.choices(alphabet, k=20))
            scheme = rng.choice(["http", "https", "socks5", "socks5h"])

            settings = {
                "theme": "glass_dark",
                "proxy_url": f"{scheme}://user:{tok3}@127.0.0.1:7890",
                "webhook_url": f"https://discord.com/api/webhooks/12345/{tok2}",
                "custom_api_key": tok1,
                "my_secret_field": tok4,
                "ai_mode_on": True,
            }
            with tempfile.TemporaryDirectory() as td:
                data_dir = os.path.join(td, "data")
                os.makedirs(data_dir)
                with open(os.path.join(data_dir, "secrets.json"), "w", encoding="utf-8") as fh:
                    json.dump({"k": tok1}, fh)
                with open(os.path.join(data_dir, "agent_config.json"), "w", encoding="utf-8") as fh:
                    json.dump({"enabled": True, "secret": tok4}, fh)
                zpath = os.path.join(td, "bk.zip")
                backup.export_backup(zpath, data_dir=data_dir, asset_dir=td,
                                     settings_dict=settings, include_secrets=False)
                with zipfile.ZipFile(zpath, "r") as zf:
                    blob = b"".join(zf.read(n) for n in zf.namelist()).decode("utf-8", "ignore")
                for secret in (tok1, tok2, tok3, tok4):
                    self.assertNotIn(secret, blob, f"Secret leaked in sanitized backup: {secret}")


# ---------------------------------------------------------------------------
# Property 7: Strip Ordering Bijection & Screen Bounds Containment
# ---------------------------------------------------------------------------

class TestStripGeometryAndOrderProperties(unittest.TestCase):
    """Invariant: arrange() is a bijection on unique ids; strip_pos_for() never escapes screen."""

    def test_arrange_bijection_with_corrupted_duplicates(self):
        rng = random.Random(314)
        pool = [f"p{i}" for i in range(12)]
        for _ in range(300):
            s = mock.MagicMock()
            s.value.side_effect = lambda k, d=None, type=None: d
            prefs = strip.StripPrefs(s)
            # Corrupt persisted order with duplicates and stale entries
            prefs.order = [rng.choice(pool + ["stale1", "stale2"]) for _ in range(rng.randint(0, 15))]
            prefs.hidden = set(rng.sample(pool, rng.randint(0, 5)))
            ids = rng.sample(pool, rng.randint(0, len(pool)))
            arr = prefs.arrange(ids)
            # Strict permutation bijection
            self.assertEqual(len(arr), len(ids))
            self.assertEqual(set(arr), set(ids))
            self.assertEqual(len(arr), len(set(arr)))
            # visible is a subset preserving order
            vis = prefs.visible(ids)
            self.assertEqual(vis, [x for x in arr if x not in prefs.hidden])

    def test_strip_pos_for_containment_all_docks(self):
        rng = random.Random(2718)
        for _ in range(300):
            left = rng.randint(-1920, 1920)
            top = rng.randint(-1080, 1080)
            sw = rng.randint(200, 3840)
            sh = rng.randint(200, 2160)
            w = rng.randint(40, 1200)
            h = rng.randint(24, 600)
            ox = rng.randint(-4000, 4000)
            oy = rng.randint(-4000, 4000)
            dock = rng.choice(["top", "left", "right"])
            pt = strip.strip_pos_for((left, top, sw, sh), w, (ox, oy), dock=dock, height=h)
            self.assertGreaterEqual(pt.x(), left)
            self.assertGreaterEqual(pt.y(), top)
            if w <= sw:
                self.assertLessEqual(pt.x() + w, left + sw, f"right overflow dock={dock}")
            if h <= sh:
                self.assertLessEqual(pt.y() + h, top + sh, f"bottom overflow dock={dock} h={h}")

    def test_short_reset_clock_total_function(self):
        rng = random.Random(1618)
        now = 1_760_000_000.0
        for val in [None, 0, "", "bad", -1e20, 1e20, float("nan"), float("inf")]:
            res = strip.short_reset_clock(val, now=now)
            self.assertIsInstance(res, str)
        for _ in range(200):
            delta = rng.randint(-86400 * 10, 86400 * 30)
            res = strip.short_reset_clock(now + delta, now=now)
            self.assertIsInstance(res, str)
            self.assertTrue(len(res) > 0)


# ---------------------------------------------------------------------------
# Property 8: Color / Theme / Cache Coherence
# ---------------------------------------------------------------------------

class TestColorThemeAndCacheProperties(unittest.TestCase):
    """Invariant: color normalization idempotence, valid RGB/alpha bounds, and zero stale cache."""

    def tearDown(self):
        common.set_theme("light")
        common.set_accent_color(common.ACCENT_DEFAULT)
        common.set_glass_opacity(common.GLASS_OPACITY_DEFAULT)

    def test_normalize_hex_idempotence_and_palette_bounds(self):
        rng = random.Random(888)
        hex_re = re.compile(r"^#[0-9a-f]{6}$")
        for _ in range(300):
            kind = rng.choice(["hex6", "hex3", "tuple", "junk"])
            if kind == "hex6":
                inp = rng.choice(["", "#"]) + "".join(rng.choices("0123456789abcdefABCDEF", k=6))
            elif kind == "hex3":
                inp = "#" + "".join(rng.choices("0123456789abcdefABCDEF", k=3))
            elif kind == "tuple":
                inp = (rng.randint(-50, 300), rng.randint(-50, 300), rng.randint(-50, 300))
            else:
                inp = rng.choice([None, "", "not-a-color", "#zzzzzz", 12345])
            n1 = common.normalize_hex_color(inp)
            n2 = common.normalize_hex_color(n1)
            self.assertRegex(n1, hex_re)
            self.assertEqual(n1, n2, "normalize_hex_color must be idempotent")

            ap = common.accent_palette(dark=rng.choice([True, False]), color=n1)
            for k in ("base", "solid", "hover", "text", "soft_bg", "border", "ink_on_solid"):
                r, g, b = ap[k]
                self.assertTrue(0 <= r <= 255 and 0 <= g <= 255 and 0 <= b <= 255)

    def test_memoized_palette_and_qss_cache_coherence(self):
        rng = random.Random(889)
        for _ in range(80):
            theme = rng.choice(list(common.THEMES.keys()))
            accent = f"#{rng.randint(0, 0xFFFFFF):06x}"
            opacity = rng.randint(-20, 120)
            common.set_theme(theme)
            common.set_accent_color(accent)
            clamped_op = common.set_glass_opacity(opacity)

            self.assertTrue(common.GLASS_OPACITY_MIN <= clamped_op <= common.GLASS_OPACITY_MAX)
            pal = common.palette()
            if pal.get("glass"):
                self.assertEqual(pal["card_alpha"], common.glass_card_alpha(theme))
                self.assertTrue(10 <= pal["card_alpha"] <= 242)

            pq = panel.panel_qss()
            aq = approval.theme_qss()
            self.assertIn(accent, pq)
            self.assertIsInstance(aq, str)
            self.assertGreater(len(aq), 100)


# ---------------------------------------------------------------------------
# Property 9: Custom Expression Evaluator Safety & Accuracy
# ---------------------------------------------------------------------------

class TestCustomExprProperties(unittest.TestCase):
    """Invariant: arithmetic matches Python floats, div-by-zero raises parse error, code exec impossible."""

    def test_random_arithmetic_equivalence_200_trials(self):
        rng = random.Random(2026)
        for _ in range(200):
            a = round(rng.uniform(-500, 500), 3)
            b = round(rng.uniform(-500, 500), 3)
            c = round(rng.uniform(0.5, 50), 3)
            d = round(rng.uniform(1, 50), 3)
            data = {"a": a, "nested": {"b": b}, "arr": [{"c": c, "d": d}]}
            expr = "(a - nested.b) * arr[0].c / arr[0].d + 1.5"
            got = custom.eval_path_expr(data, expr)
            want = (a - b) * c / d + 1.5
            self.assertAlmostEqual(got, want, places=6)

        with self.assertRaises(ProviderError) as ctx:
            custom.eval_path_expr({"a": 10, "b": 0}, "a / b")
        self.assertEqual(ctx.exception.kind, "parse")

    def test_adversarial_code_injection_always_blocked(self):
        payloads = [
            "__import__('os').system('echo pwn')",
            "eval('1+1')",
            "open('/etc/passwd').read()",
            "(lambda: 1)()",
            "a ** 99999999",
            "a // 1",
            "a % 2",
            "[a for a in [1,2]]",
            "a and b",
            "a == b",
        ]
        data = {"a": 10, "b": 2}
        for bad in payloads:
            with self.assertRaises(ProviderError, msg=f"unsafe expr not rejected: {bad}"):
                custom.eval_path_expr(data, bad)


# ---------------------------------------------------------------------------
# Property 10: WellnessStore State-Machine Invariants & Anti-Farming
# ---------------------------------------------------------------------------

class TestWellnessStateMachineProperties(unittest.TestCase):
    """Invariant: non-negativity, XP monotonicity, anti-farming, pause freeze, feed cap."""

    def test_random_400_step_state_machine_fuzz(self):
        rng = random.Random(1101)
        with tempfile.TemporaryDirectory() as td:
            path = os.path.join(td, "wellness.json")
            store = WellnessStore(path=path)
            now = 1_760_000_000.0
            prev_xp = store.bond["xp"]
            todo_ids = []

            for step in range(400):
                op = rng.choice([
                    "water_up", "water_down", "water_cup_change",
                    "stand_start", "stand_pause", "stand_resume", "stand_complete", "stand_cancel",
                    "eye_start", "eye_complete", "alarm_start", "alarm_cancel",
                    "focus", "pat", "feed",
                    "todo_add", "todo_toggle", "todo_del",
                    "tick_active", "tick_away", "next_day",
                ])

                if op == "water_up":
                    store.log_water(+1, now=now)
                elif op == "water_down":
                    store.log_water(-1, now=now)
                elif op == "water_cup_change":
                    store.update_prefs(now=now, water_cup_ml=rng.choice([150, 200, 250, 300, 500]))
                elif op == "stand_start":
                    store.start_stand(minutes=rng.randint(1, 10), now=now)
                elif op == "stand_pause":
                    store.pause_stand(now=now)
                elif op == "stand_resume":
                    store.resume_stand(now=now)
                elif op == "stand_complete":
                    store.complete_stand(now=now, partial=rng.choice([True, False]))
                elif op == "stand_cancel":
                    store.cancel_stand()
                elif op == "eye_start":
                    store.start_eye(seconds=rng.randint(10, 40), now=now)
                elif op == "eye_complete":
                    store.complete_eye(now=now)
                elif op == "alarm_start":
                    store.start_alarm(minutes=rng.randint(1, 30), label="test", now=now)
                elif op == "alarm_cancel":
                    store.cancel_alarm()
                elif op == "focus":
                    store.record_focus_completed(rng.randint(5, 45), now=now)
                elif op == "pat":
                    store.record_pat(now=now)
                elif op == "feed":
                    res = store.feed_snack(now=now)
                    self.assertGreaterEqual(res["remaining"], 0)
                elif op == "todo_add":
                    it = store.add_todo(f"task-{step}", now=now)
                    if it:
                        todo_ids.append(it["id"])
                elif op == "todo_toggle" and todo_ids:
                    store.toggle_todo(rng.choice(todo_ids), now=now)
                elif op == "todo_del" and todo_ids:
                    tid = todo_ids.pop(rng.randrange(len(todo_ids)))
                    store.delete_todo(tid)
                elif op == "tick_active":
                    was_paused = (store.stand_state == "paused")
                    paused_rem = store.stand_remaining_sec(now=now)
                    now += rng.randint(1, 600)
                    evs = store.tick(now=now, away=False)
                    if was_paused:
                        # Pause invariant: paused timer NEVER expires or loses time
                        self.assertEqual(store.stand_state, "paused")
                        self.assertEqual(store.stand_remaining_sec(now=now), paused_rem)
                        self.assertNotIn("stand_done", [e[0] for e in evs])
                elif op == "tick_away":
                    now += rng.randint(10, 3600)
                    evs = store.tick(now=now, away=True)
                    for name, _ in evs:
                        self.assertNotIn(name, ("sit_due", "water_due", "eye_due", "offwork_due"))
                elif op == "next_day":
                    now += 86400.0
                    store.touch_daily_greeting(now=now)

                # GLOBAL INVARIANTS AT EVERY STEP:
                # 1. Zero-penalty XP monotonicity
                self.assertGreaterEqual(store.bond["xp"], prev_xp, f"XP decreased at step {step}")
                prev_xp = store.bond["xp"]
                # 2. All daily counters strictly non-negative & water_cups==0 => water_ml==0
                rec = store.today_record(now=now)
                for k, v in rec.items():
                    self.assertGreaterEqual(v, 0, f"negative {k} at step {step}")
                if rec["water_cups"] == 0:
                    self.assertEqual(rec["water_ml"], 0)
                # 3. Feed cap invariant
                rem_feeds = store.feeds_remaining(now=now)
                self.assertTrue(0 <= rem_feeds <= MAX_FEEDS_PER_DAY)
                # 4. Recent days length & streak bounds
                self.assertEqual(len(store.recent_days(7, now=now)), 7)
                self.assertTrue(0 <= store.streak_days(now=now) <= 366)

    def test_anti_farming_water_and_todo(self):
        with tempfile.TemporaryDirectory() as td:
            store = WellnessStore(path=os.path.join(td, "w.json"))
            store.update_prefs(water_goal_cups=2, water_cup_ml=250)
            now = 1_760_000_000.0

            # Water anti-farming: +1, +1 (goal hit!), then repeat -1/+1 20 times
            r1 = store.log_water(+1, now=now)
            r2 = store.log_water(+1, now=now)
            self.assertTrue(r2["goal_just_hit"])
            xp_after_goal = store.bond["xp"]
            for _ in range(20):
                store.log_water(-1, now=now)
                r = store.log_water(+1, now=now)
                self.assertFalse(r["goal_just_hit"], "goal_just_hit must never fire twice per day")
                self.assertEqual(store.bond["xp"], xp_after_goal, "water undo/redo must not farm XP")

            # Cup ml change does not retroactively jump previously logged water_ml
            store.update_prefs(now=now, water_cup_ml=300)
            r3 = store.log_water(+1, now=now)
            self.assertEqual(r3["ml"], 500 + 300)

            # Todo anti-farming: toggling 20 times awards +5 XP at most once & keeps todos_done accurate
            it = store.add_todo("write proofs", now=now)
            xp_before = store.bond["xp"]
            for i in range(20):
                store.toggle_todo(it["id"], now=now)
            self.assertEqual(store.bond["xp"], xp_before + 5, "todo toggle must grant XP at most once")
            self.assertEqual(store.today_record(now)["todos_done"], 0)  # 20 toggles -> unchecked
            store.toggle_todo(it["id"], now=now)
            self.assertEqual(store.bond["xp"], xp_before + 5)
            self.assertEqual(store.today_record(now)["todos_done"], 1)


# ---------------------------------------------------------------------------
# Property 11: SettingsPage Wheel-Guard, Viewport Containment & Updater Cleanup
# ---------------------------------------------------------------------------

class TestSettingsUIAndUpdaterCleanupProperties(unittest.TestCase):
    """Invariant: wheel never mutates settings controls; no button clips past viewport; legacy exe cleaned."""

    def tearDown(self):
        common.set_theme("light")

    def test_wheel_guard_on_all_settings_controls(self):
        with tempfile.TemporaryDirectory() as td:
            pet = SimpleNamespace(
                wellness=WellnessStore(os.path.join(td, "w.json")),
                ai_mode_on=True,
                scale=0.7,
                pixel_sharp=True,
            )
            sp = panel.SettingsPage(pet)
            combos = sp.findChildren(QComboBox)
            sliders = sp.findChildren(QSlider)
            spins = sp.findChildren(QAbstractSpinBox)
            self.assertGreater(len(combos), 5)
            self.assertGreater(len(spins), 5)

            for cb in combos:
                if cb.count() >= 2:
                    before = cb.currentIndex()
                    we = QWheelEvent(QPointF(5, 5), QPointF(5, 5), QPoint(0, 120), QPoint(0, 120),
                                     Qt.NoButton, Qt.NoModifier, Qt.NoScrollPhase, False)
                    QApplication.sendEvent(cb, we)
                    self.assertEqual(cb.currentIndex(), before, f"wheel mutated QComboBox {cb.objectName()}")
            for sl in sliders:
                before = sl.value()
                we = QWheelEvent(QPointF(5, 5), QPointF(5, 5), QPoint(0, 120), QPoint(0, 120),
                                 Qt.NoButton, Qt.NoModifier, Qt.NoScrollPhase, False)
                QApplication.sendEvent(sl, we)
                self.assertEqual(sl.value(), before)

    def test_settings_page_horizontal_containment_across_all_themes_and_sections(self):
        with tempfile.TemporaryDirectory() as td:
            pet = SimpleNamespace(
                wellness=WellnessStore(os.path.join(td, "w.json")),
                ai_mode_on=True,
                scale=0.7,
                pixel_sharp=True,
            )
            sp = panel.SettingsPage(pet)
            sp.resize(344, 520)
            sp.show()
            _APP.processEvents()
            for theme in ("light", "dark", "glass_dark", "glass_light"):
                common.set_theme(theme)
                sp.setStyleSheet(panel.panel_qss(theme))
                _APP.processEvents()
                for sec in sp._section_index:
                    sp.select_section(sec)
                    _APP.processEvents()
                    vw = sp.content_scroll.viewport().width()
                    hw = sp.content_scroll.widget().maximumWidth()
                    self.assertLessEqual(hw, vw, f"holder maxWidth {hw} > viewport {vw} on {theme}/{sec}")
                    if sec == "system":
                        btn_right = sp.update_btn.mapTo(
                            sp.content_scroll.viewport(), sp.update_btn.rect().bottomRight()
                        ).x()
                        self.assertLessEqual(btn_right, vw, f"update_btn clipped on {theme}: {btn_right} > {vw}")
            sp.close()

    def test_updater_script_removes_legacy_claude_pet_exe(self):
        with tempfile.TemporaryDirectory() as td:
            ps1 = updater.write_windows_update_script(td, app_dir=td, pid=12345, updates_dir=td)
            with open(ps1, "r", encoding="utf-8-sig") as fh:
                text = fh.read()
            self.assertIn("usage-pet.exe", text)
            self.assertIn("Removing legacy executable", text)
            self.assertIn("'claude-pet.exe', 'claude-pet-cli.exe'", text)

    def test_reminder_card_preserves_rgba_alpha_on_glass_dark(self):
        """Bug #1 regression: glass_dark #remSnooze must preserve RGBA alpha, never opaque rgb(255,255,255)."""
        from petapp.wellness_ui import ReminderCard
        card = ReminderCard()
        for theme in ("light", "dark", "glass_dark", "glass_light"):
            common.set_theme(theme)
            card.apply_theme()
            qss = card.styleSheet()
            box = common.palette(theme)["box"]
            if len(box) >= 4:
                self.assertIn(f"rgba({box[0]}, {box[1]}, {box[2]}, {box[3]})", qss)
                self.assertNotIn("background: rgb(255, 255, 255)", qss)
        card.close()

    def test_qspinbox_styled_across_all_four_themes(self):
        """Bug #2 regression: QSpinBox & QSpinBox:focus must be styled in all 4 themes (no white-on-white in dark)."""
        for theme in ("light", "dark", "glass_dark", "glass_light"):
            qss = panel.panel_qss(theme)
            self.assertIn("QSpinBox,", qss, f"QSpinBox missing in {theme} QSS")
            self.assertIn("QSpinBox:focus", qss, f"QSpinBox:focus missing in {theme} QSS")

    def test_quota_strip_stays_hidden_in_pure_pet_mode_across_fullscreen_checks(self):
        """Bug #3 regression: 2s _check_fullscreen() must never resurface QuotaStrip in Pure Pet Mode or Boss Hide."""
        class _FakeProvider:
            kind = "claude"
            name = "Claude"
            changed = mock.MagicMock()
            def state(self, _now=None):
                return {
                    "id": "claude",
                    "kind": "claude",
                    "name": "Claude",
                    "windows": [{"label": "5小时", "used": 20.0, "frac": 0.2, "level": "good"}],
                }

        class _FakeSettings:
            def __init__(self, ai_mode_on=True):
                self._d = {"strip": True, "ai_mode_on": ai_mode_on}
            def value(self, k, d=None, type=None):
                return self._d.get(k, d)
            def setValue(self, k, v):
                self._d[k] = v

        ai_state = {"ai_mode_on": True, "boss": False}
        st = _FakeSettings(ai_mode_on=True)
        qs = strip.QuotaStrip(
            lambda: {"claude": _FakeProvider()},
            st,
            fullscreen_check=lambda: None,
            suppressed_fn=lambda: (not ai_state["ai_mode_on"]) or ai_state["boss"],
        )
        qs.apply_visibility()
        self.assertTrue(qs.isVisible())

        # Switch to Pure Pet Mode -> strip hides, timers stop, repeated _check_fullscreen never re-shows it
        ai_state["ai_mode_on"] = False
        st.setValue("ai_mode_on", False)
        qs.set_suppressed(True)
        self.assertFalse(qs.isVisible())
        self.assertFalse(qs._fs_timer.isActive())
        for _ in range(10):
            qs._check_fullscreen()
            qs.apply_visibility()
            self.assertFalse(qs.isVisible(), "QuotaStrip must never resurface in Pure Pet Mode")

        # Also test settings-only ai_mode_on=False without suppressed_fn
        qs2 = strip.QuotaStrip(lambda: {"claude": _FakeProvider()}, _FakeSettings(ai_mode_on=False), fullscreen_check=lambda: None)
        qs2._check_fullscreen()
        qs2.apply_visibility()
        self.assertFalse(qs2.isVisible())
        qs.close()
        qs2.close()

    def test_usage_hub_restart_after_stop_and_statusline_sync(self):
        """Regression: toggling Pure Pet Mode (stop -> start) must restart UsageHub quota loop and statusline clears errors."""
        import time as _time
        from petapp.usage import UsageHub

        calls = {"n": 0}
        class _FakeFetcher:
            cli_allowed = False
            last_cli_at = 0.0
            def fetch(self):
                calls["n"] += 1
                return {
                    "fetched_at": _time.time(),
                    "source": "api",
                    "plan": "max",
                    "windows": [
                        {"key": "five_hour", "label": "5 小时", "used": 25.0 + calls["n"], "resets_at": _time.time() + 3600},
                    ],
                    "money": [], "extra": {}, "breakdown": [],
                }

        with tempfile.TemporaryDirectory() as td:
            with mock.patch("petapp.usage.data_path", side_effect=lambda *p: os.path.join(td, *p)):
                hub = UsageHub(fetch_quota=True, cli_fallback=False, fetcher=_FakeFetcher())
                hub.start()
                deadline = _time.time() + 3.0
                while calls["n"] < 1 and _time.time() < deadline:
                    _time.sleep(0.02)
                self.assertGreaterEqual(calls["n"], 1)

                # Stop (Pure Pet Mode ON) -> Start (AI Mode back ON)
                hub.stop()
                before_restart = calls["n"]
                hub._last_fetch = 0.0               # 当作离上次请求已经过了最短间隔
                hub.start()
                deadline = _time.time() + 3.0
                while calls["n"] <= before_restart and _time.time() < deadline:
                    _time.sleep(0.02)
                self.assertGreater(calls["n"], before_restart, "UsageHub._quota_loop must resume fetching after stop()->start()")

                # Statusline handles ISO string + ms timestamp and clears stale errors
                hub.quota_error = "429"
                hub.error_kind = "rate"
                future_s = _time.time() + 7200
                hub.update_from_statusline({
                    "five_hour": {"used_percentage": 42.5, "resets_at": future_s * 1000.0},
                    "seven_day": {"used_percentage": 18.0, "resets_at": "2030-01-01T00:00:00Z"},
                })
                self.assertEqual(hub.quota_error, "")
                self.assertEqual(hub.error_kind, "")
                w5 = hub.window("five_hour")
                w7 = hub.window("seven_day")
                self.assertAlmostEqual(w5["used"], 42.5, places=1)
                self.assertLess(abs(w5["resets_at"] - future_s), 2.0)
                self.assertAlmostEqual(w7["used"], 18.0, places=1)
                self.assertGreater(w7["resets_at"], future_s)

                # If reset passed >180s ago AND quota_error is set, window() must NOT fake 0% used (100% remaining)
                hub.quota["windows"][0]["resets_at"] = _time.time() - 300
                hub.quota_error = "问得太勤被限流了"
                hub.error_kind = "rate"
                self.assertIsNone(hub.window("five_hour"))
                hub.stop()

    def test_statusline_defers_redundant_api_poll_and_detects_stale_cli_path(self):
        """Regression: fresh statusline push defers background API poll to prevent 429, and hooks_status flags legacy claude-pet-cli.exe."""
        import time as _time
        from petapp import install_hooks
        from petapp.usage import QUOTA_INTERVAL_S, UsageHub

        with tempfile.TemporaryDirectory() as td:
            with mock.patch("petapp.usage.data_path", side_effect=lambda *p: os.path.join(td, *p)):
                hub = UsageHub(fetch_quota=True, cli_fallback=False)
                now = _time.time()
                hub._qdue = now
                hub.update_from_statusline({
                    "five_hour": {"used_percentage": 33.0, "resets_at": now + 3600},
                })
                self.assertGreaterEqual(hub._qdue, now + QUOTA_INTERVAL_S - 5)

            # Verify hooks_status flags stale claude-pet-cli.exe in statusLine when usage-pet-cli.exe exists
            settings_file = os.path.join(td, "settings.json")
            notify_path = install_hooks.script("claude-pet-notify")
            with open(settings_file, "w", encoding="utf-8") as fh:
                json.dump({
                    "hooks": {"Stop": [{"hooks": [{"type": "command", "command": "cmd", "args": ["/c", "call", notify_path, "hook", "47828"]}]}]},
                    "statusLine": {"type": "command", "command": '"C:/OldDir/claude-pet-cli.exe" statusline', "padding": 0},
                }, fh)
            with mock.patch.object(install_hooks, "bundled_exe", side_effect=lambda n: "C:/NewDir/usage-pet-cli.exe" if n == "usage-pet-cli.exe" else None):
                install_hooks._HOOKS_STATUS_CACHE.clear()
                st = install_hooks.hooks_status(path=settings_file)
                self.assertTrue(st["installed"])
                self.assertFalse(st["path_matches"], "stale claude-pet-cli.exe statusLine must trigger reconnect/repair")


if __name__ == "__main__":
    unittest.main()
