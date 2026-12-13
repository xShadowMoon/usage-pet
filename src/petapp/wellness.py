# -*- coding: utf-8 -*-
"""桌宠日常健康陪伴与互动数据引擎（纯本地 JSON，零网络、零外部依赖）。

涵盖：
- 久坐提醒 + 一键站立倒计时（支持暂停 / 提前完成 / 取消与累计站立统计）
- 喝水提醒 + 每日喝水打卡（自定义间隔、每日目标杯数与单杯容量）
- 20-20-20 护眼提醒 + 护眼倒计时
- 快捷小闹钟 / 定时倒计时 + 下班倒计时
- 今日待办小清单 (To-Do)
- 轻量亲密度 / 相伴天数 / 今日心情与投喂小点心互动（永不扣分、随时可关）
"""

import datetime
import os
import random
import re
import time
import uuid

from .common import data_path, day_key, load_json, save_json

DEFAULT_PREFS = {
    "sit_enabled": True,
    "sit_interval_min": 50,
    "stand_target_min": 5,
    "water_enabled": True,
    "water_interval_min": 60,
    "water_goal_cups": 8,
    "water_cup_ml": 250,
    "eye_enabled": False,
    "eye_interval_min": 20,
    "eye_rest_sec": 20,
    "offwork_enabled": False,
    "offwork_time": "18:00",
    "bond_enabled": True,
    "reminder_card_enabled": True,
    "mini_pill_enabled": True,
}

BOND_LEVELS = (
    (1, 0, "初次见面"),
    (2, 60, "熟络伙伴"),
    (3, 180, "贴心小助手"),
    (4, 400, "默契搭档"),
    (5, 800, "专属搭档"),
)

SNACKS = (
    ("🍰", "草莓蛋糕", "甜甜的草莓蛋糕！谢谢投喂，干劲加满啦~"),
    ("🧋", "珍珠奶茶", "哇是奶茶！咕噜咕噜，一起加油吧~"),
    ("🍪", "黄油曲奇", "咔嚓咔嚓~ 好香的小饼干，超级开心！"),
    ("🍮", "焦糖布丁", "软乎乎的布丁最治愈了，摸摸你~"),
    ("🍓", "新鲜草莓", "酸酸甜甜的草莓，能量瞬间回满！"),
)

MAX_FEEDS_PER_DAY = 3
MAX_PAT_XP_PER_DAY = 10
PAT_XP_COOLDOWN_S = 60.0

_TIME_RE = re.compile(r"^\s*(\d{1,2})\s*[:：]\s*(\d{2})\s*$")


def parse_hhmm(text, default="18:00"):
    m = _TIME_RE.match(str(text or ""))
    if not m:
        m = _TIME_RE.match(default)
    h = max(0, min(23, int(m.group(1))))
    mi = max(0, min(59, int(m.group(2))))
    return f"{h:02d}:{mi:02d}"


def fmt_mmss(seconds):
    sec = max(0, int(round(seconds)))
    h = sec // 3600
    m = (sec % 3600) // 60
    s = sec % 60
    if h > 0:
        return f"{h}:{m:02d}:{s:02d}"
    return f"{m:02d}:{s:02d}"


def _empty_day():
    return {
        "water_cups": 0,
        "water_ml": 0,
        "water_xp_highwater": 0,
        "water_goal_rewarded": 0,
        "stand_count": 0,
        "stand_sec": 0,
        "eye_count": 0,
        "focus_count": 0,
        "focus_min": 0,
        "todos_done": 0,
        "pats": 0,
        "feeds": 0,
    }


def _clamp_int(val, lo, hi, default):
    try:
        n = int(val)
    except (TypeError, ValueError):
        return default
    return max(lo, min(hi, n))


class WellnessStore:
    """持久化健康打卡、倒计时、待办与亲密度状态机。"""

    def __init__(self, path=None):
        self.path = path or data_path("wellness.json")
        self.prefs = dict(DEFAULT_PREFS)
        self.days = {}
        self.todos = []
        self.bond = {
            "xp": 0,
            "days_seen": [],
            "last_feed_day": "",
            "feeds_today": 0,
            "last_pat_day": "",
            "pat_xp_today": 0,
            "last_pat_xp_at": 0.0,
        }

        # 运行期计时状态（不落盘，重启从当前时间温和开始，不弹历史过期提醒）
        now = time.time()
        self._sit_active_since = now
        self._sit_next_due = now + self.prefs["sit_interval_min"] * 60
        self._water_next_due = now + self.prefs["water_interval_min"] * 60
        self._eye_next_due = now + self.prefs["eye_interval_min"] * 60
        self._offwork_fired_day = ""
        self._was_away = False
        self._away_started_at = 0.0

        # 站立倒计时
        self.stand_state = "idle"     # idle | running | paused
        self._stand_total_s = 0
        self._stand_end_at = 0.0
        self._stand_paused_left = 0.0

        # 护眼倒计时
        self.eye_state = "idle"       # idle | running
        self._eye_total_s = 0
        self._eye_end_at = 0.0

        # 通用小闹钟
        self.alarm_state = "idle"     # idle | running
        self.alarm_label = ""
        self._alarm_total_s = 0
        self._alarm_end_at = 0.0

        self.load()
        self.reset_reminder_clocks(now)
        self.touch_daily_greeting(now)

    # ------------------------------------------------------------------
    # 持久化
    # ------------------------------------------------------------------
    def load(self):
        raw = load_json(self.path, None)
        if not isinstance(raw, dict):
            return
        saved_prefs = raw.get("prefs")
        if isinstance(saved_prefs, dict):
            self._apply_prefs_dict(saved_prefs, save=False)
        saved_days = raw.get("days")
        if isinstance(saved_days, dict):
            cleaned = {}
            for dk, dv in saved_days.items():
                if not isinstance(dk, str) or not isinstance(dv, dict):
                    continue
                rec = _empty_day()
                for k in rec:
                    try:
                        rec[k] = max(0, int(dv.get(k, 0) or 0))
                    except (TypeError, ValueError):
                        rec[k] = 0
                rec["water_xp_highwater"] = max(rec["water_xp_highwater"], rec["water_cups"])
                if rec["water_cups"] >= self.prefs["water_goal_cups"]:
                    rec["water_goal_rewarded"] = 1
                cleaned[dk] = rec
            self.days = cleaned
        saved_todos = raw.get("todos")
        if isinstance(saved_todos, list):
            out = []
            for item in saved_todos[:120]:
                if not isinstance(item, dict):
                    continue
                txt = str(item.get("text") or "").strip()
                if not txt:
                    continue
                done = bool(item.get("done", False))
                out.append({
                    "id": str(item.get("id") or uuid.uuid4().hex[:10]),
                    "text": txt[:120],
                    "done": done,
                    "rewarded": bool(item.get("rewarded", done)),
                    "created_day": str(item.get("created_day") or day_key()),
                    "done_day": str(item.get("done_day") or ""),
                })
            self.todos = out
        saved_bond = raw.get("bond")
        if isinstance(saved_bond, dict):
            self.bond["xp"] = _clamp_int(saved_bond.get("xp", 0), 0, 10**9, 0)
            seen = saved_bond.get("days_seen")
            if isinstance(seen, list):
                self.bond["days_seen"] = sorted({str(d) for d in seen if isinstance(d, str) and len(d) == 10})[-3650:]
            self.bond["last_feed_day"] = str(saved_bond.get("last_feed_day") or "")
            self.bond["feeds_today"] = _clamp_int(saved_bond.get("feeds_today", 0), 0, 1000, 0)
            self.bond["last_pat_day"] = str(saved_bond.get("last_pat_day") or "")
            self.bond["pat_xp_today"] = _clamp_int(saved_bond.get("pat_xp_today", 0), 0, 1000, 0)
            try:
                self.bond["last_pat_xp_at"] = float(saved_bond.get("last_pat_xp_at", 0.0) or 0.0)
            except (TypeError, ValueError):
                self.bond["last_pat_xp_at"] = 0.0

    def save(self):
        # 仅保留近 400 天记录防止文件无限膨胀
        if len(self.days) > 400:
            keep = sorted(self.days.keys())[-400:]
            self.days = {k: self.days[k] for k in keep}
        os.makedirs(os.path.dirname(self.path) or ".", exist_ok=True)
        save_json(self.path, {
            "version": 1,
            "prefs": dict(self.prefs),
            "days": self.days,
            "todos": self.todos,
            "bond": self.bond,
        })

    def _apply_prefs_dict(self, updates, save=True):
        p = self.prefs
        for key in ("sit_enabled", "water_enabled", "eye_enabled", "offwork_enabled",
                    "bond_enabled", "reminder_card_enabled", "mini_pill_enabled"):
            if key in updates:
                p[key] = bool(updates[key])
        if "sit_interval_min" in updates:
            p["sit_interval_min"] = _clamp_int(updates["sit_interval_min"], 10, 180, p["sit_interval_min"])
        if "stand_target_min" in updates:
            p["stand_target_min"] = _clamp_int(updates["stand_target_min"], 1, 30, p["stand_target_min"])
        if "water_interval_min" in updates:
            p["water_interval_min"] = _clamp_int(updates["water_interval_min"], 10, 240, p["water_interval_min"])
        if "water_goal_cups" in updates:
            p["water_goal_cups"] = _clamp_int(updates["water_goal_cups"], 1, 20, p["water_goal_cups"])
        if "water_cup_ml" in updates:
            p["water_cup_ml"] = _clamp_int(updates["water_cup_ml"], 50, 1000, p["water_cup_ml"])
        if "eye_interval_min" in updates:
            p["eye_interval_min"] = _clamp_int(updates["eye_interval_min"], 10, 120, p["eye_interval_min"])
        if "eye_rest_sec" in updates:
            p["eye_rest_sec"] = _clamp_int(updates["eye_rest_sec"], 10, 120, p["eye_rest_sec"])
        if "offwork_time" in updates:
            p["offwork_time"] = parse_hhmm(updates["offwork_time"], p["offwork_time"])
        if save:
            self.save()

    def update_prefs(self, now=None, **updates):
        now = time.time() if now is None else now
        old_sit = self.prefs["sit_interval_min"]
        old_water = self.prefs["water_interval_min"]
        old_eye = self.prefs["eye_interval_min"]
        old_off = self.prefs["offwork_time"]
        old_sit_on = bool(self.prefs["sit_enabled"])
        old_water_on = bool(self.prefs["water_enabled"])
        old_eye_on = bool(self.prefs["eye_enabled"])
        self._apply_prefs_dict(updates, save=True)
        if self.prefs["sit_interval_min"] != old_sit or (not old_sit_on and self.prefs["sit_enabled"]):
            self._sit_next_due = now + self.prefs["sit_interval_min"] * 60
        if self.prefs["water_interval_min"] != old_water or (not old_water_on and self.prefs["water_enabled"]):
            self._water_next_due = now + self.prefs["water_interval_min"] * 60
        if self.prefs["eye_interval_min"] != old_eye or (not old_eye_on and self.prefs["eye_enabled"]):
            self._eye_next_due = now + self.prefs["eye_interval_min"] * 60
        if self.prefs["offwork_time"] != old_off:
            self._offwork_fired_day = ""
        return dict(self.prefs)

    def reset_reminder_clocks(self, now=None):
        now = time.time() if now is None else now
        self._sit_active_since = now
        self._sit_next_due = now + self.prefs["sit_interval_min"] * 60
        self._water_next_due = now + self.prefs["water_interval_min"] * 60
        self._eye_next_due = now + self.prefs["eye_interval_min"] * 60

    def today_record(self, now=None):
        dk = day_key(now)
        rec = self.days.get(dk)
        if rec is None:
            rec = _empty_day()
            self.days[dk] = rec
        return rec

    # ------------------------------------------------------------------
    # 亲密度与今日心情（零惩罚、正向反馈）
    # ------------------------------------------------------------------
    def _level_info(self, xp):
        cur = BOND_LEVELS[0]
        nxt = None
        for idx, item in enumerate(BOND_LEVELS):
            if xp >= item[1]:
                cur = item
                nxt = BOND_LEVELS[idx + 1] if idx + 1 < len(BOND_LEVELS) else None
        return cur, nxt

    def add_xp(self, amount):
        """增加亲密度，返回 (old_level, new_level) 方便外层播放升级欢呼。"""
        if not self.prefs.get("bond_enabled", True) or amount <= 0:
            lv = self._level_info(self.bond["xp"])[0][0]
            return lv, lv
        old_lv = self._level_info(self.bond["xp"])[0][0]
        self.bond["xp"] = max(0, int(self.bond["xp"]) + int(amount))
        new_lv = self._level_info(self.bond["xp"])[0][0]
        return old_lv, new_lv

    def touch_daily_greeting(self, now=None):
        dk = day_key(now)
        if dk not in self.bond["days_seen"]:
            self.bond["days_seen"].append(dk)
            self.add_xp(5)
            self.save()
            return True
        return False

    def record_pat(self, now=None):
        now = time.time() if now is None else now
        dk = day_key(now)
        rec = self.today_record(now)
        rec["pats"] += 1
        if self.bond.get("last_pat_day") != dk:
            self.bond["last_pat_day"] = dk
            self.bond["pat_xp_today"] = 0
        gained = 0
        old_lv = new_lv = self._level_info(self.bond["xp"])[0][0]
        if (self.prefs.get("bond_enabled", True)
                and self.bond["pat_xp_today"] < MAX_PAT_XP_PER_DAY
                and (now - float(self.bond.get("last_pat_xp_at") or 0.0)) >= PAT_XP_COOLDOWN_S):
            gained = min(2, MAX_PAT_XP_PER_DAY - self.bond["pat_xp_today"])
            self.bond["pat_xp_today"] += gained
            self.bond["last_pat_xp_at"] = now
            old_lv, new_lv = self.add_xp(gained)
        self.save()
        return {"gained": gained, "leveled_up": new_lv > old_lv, "level": new_lv, "pats_today": rec["pats"]}

    def feeds_remaining(self, now=None):
        dk = day_key(now)
        used = self.bond.get("feeds_today", 0) if self.bond.get("last_feed_day") == dk else 0
        return max(0, MAX_FEEDS_PER_DAY - used)

    def feed_snack(self, now=None):
        now = time.time() if now is None else now
        dk = day_key(now)
        if self.bond.get("last_feed_day") != dk:
            self.bond["last_feed_day"] = dk
            self.bond["feeds_today"] = 0
        if self.bond["feeds_today"] >= MAX_FEEDS_PER_DAY:
            return {
                "ok": False,
                "remaining": 0,
                "bubble": "今天的小点心已经吃得饱饱的啦，明天再来投喂我吧~",
                "leveled_up": False,
                "level": self._level_info(self.bond["xp"])[0][0],
            }
        self.bond["feeds_today"] += 1
        rec = self.today_record(now)
        rec["feeds"] += 1
        icon, name, line = random.choice(SNACKS)
        old_lv, new_lv = self.add_xp(6)
        self.save()
        return {
            "ok": True,
            "icon": icon,
            "snack": name,
            "bubble": f"{icon} {line}",
            "remaining": max(0, MAX_FEEDS_PER_DAY - self.bond["feeds_today"]),
            "leveled_up": new_lv > old_lv,
            "level": new_lv,
        }

    def bond_status(self, now=None):
        rec = self.today_record(now)
        xp = int(self.bond.get("xp", 0) or 0)
        cur, nxt = self._level_info(xp)
        lv, floor_xp, title = cur
        if nxt is not None:
            span = max(1, nxt[1] - floor_xp)
            frac = max(0.0, min(1.0, (xp - floor_xp) / span))
            next_xp = nxt[1]
        else:
            frac = 1.0
            next_xp = xp
        score = (
            rec["water_cups"] * 2
            + rec["stand_count"] * 4
            + rec["eye_count"] * 2
            + rec["focus_count"] * 4
            + rec["todos_done"] * 3
            + rec["feeds"] * 4
            + min(5, rec["pats"])
        )
        if score >= 24:
            mood = "💖 超级粘你"
        elif score >= 12:
            mood = "🥰 超开心"
        elif score >= 4:
            mood = "✨ 元气满满"
        else:
            mood = "🙂 悠闲待机"
        return {
            "enabled": bool(self.prefs.get("bond_enabled", True)),
            "xp": xp,
            "level": lv,
            "title": title,
            "next_xp": next_xp,
            "frac": frac,
            "days_together": max(1, len(self.bond.get("days_seen") or [])),
            "mood": mood,
            "feeds_left": self.feeds_remaining(now),
            "feeds_max": MAX_FEEDS_PER_DAY,
        }

    def level_title(self, level):
        for lv, _xp, title in BOND_LEVELS:
            if lv == level:
                return title
        return BOND_LEVELS[0][2]

    # ------------------------------------------------------------------
    # 喝水打卡
    # ------------------------------------------------------------------
    def log_water(self, delta=1, now=None):
        now = time.time() if now is None else now
        rec = self.today_record(now)
        goal = self.prefs["water_goal_cups"]
        cup_ml = self.prefs["water_cup_ml"]
        step = int(delta)
        before = rec["water_cups"]
        after = max(0, before + step)
        actual_delta = after - before
        rec["water_cups"] = after
        if after == 0:
            rec["water_ml"] = 0
        else:
            rec["water_ml"] = max(0, int(rec["water_ml"]) + actual_delta * cup_ml)
        goal_just_hit = False
        old_lv = new_lv = self._level_info(self.bond["xp"])[0][0]
        if actual_delta > 0:
            # 刚喝完水，把下一次喝水提醒顺延一个完整间隔
            self._water_next_due = now + self.prefs["water_interval_min"] * 60
            hw = max(int(rec.get("water_xp_highwater", 0)), before)
            new_cups = max(0, after - hw)
            rec["water_xp_highwater"] = max(hw, after)
            xp_gain = new_cups * 4
            if not rec.get("water_goal_rewarded") and before < goal <= after:
                goal_just_hit = True
                rec["water_goal_rewarded"] = 1
                xp_gain += 10
            if xp_gain > 0:
                old_lv, new_lv = self.add_xp(xp_gain)
        self.save()
        return {
            "cups": after,
            "ml": rec["water_ml"],
            "goal": goal,
            "goal_just_hit": goal_just_hit,
            "leveled_up": new_lv > old_lv,
            "level": new_lv,
        }

    def snooze_water(self, minutes=15, now=None):
        now = time.time() if now is None else now
        self._water_next_due = now + max(1, int(minutes)) * 60

    def next_water_in_sec(self, now=None):
        if not self.prefs.get("water_enabled"):
            return None
        now = time.time() if now is None else now
        return max(0, int(self._water_next_due - now))

    # ------------------------------------------------------------------
    # 久坐与站立倒计时
    # ------------------------------------------------------------------
    def start_stand(self, minutes=None, now=None):
        now = time.time() if now is None else now
        mins = _clamp_int(minutes, 1, 60, self.prefs["stand_target_min"]) if minutes is not None else self.prefs["stand_target_min"]
        self._stand_total_s = mins * 60
        self._stand_end_at = now + self._stand_total_s
        self._stand_paused_left = 0.0
        self.stand_state = "running"
        return self._stand_total_s

    def pause_stand(self, now=None):
        if self.stand_state != "running":
            return False
        now = time.time() if now is None else now
        self._stand_paused_left = max(1.0, self._stand_end_at - now)
        self.stand_state = "paused"
        return True

    def resume_stand(self, now=None):
        if self.stand_state != "paused":
            return False
        now = time.time() if now is None else now
        self._stand_end_at = now + max(1.0, self._stand_paused_left)
        self._stand_paused_left = 0.0
        self.stand_state = "running"
        return True

    def stand_remaining_sec(self, now=None):
        if self.stand_state == "idle":
            return 0
        if self.stand_state == "paused":
            return max(0, int(round(self._stand_paused_left)))
        now = time.time() if now is None else now
        return max(0, int(round(self._stand_end_at - now)))

    def complete_stand(self, now=None, partial=False):
        """完成当前站立倒计时，记录站立次数与站立秒数，并重置久坐计时。"""
        now = time.time() if now is None else now
        if self.stand_state == "idle":
            return None
        rem = self.stand_remaining_sec(now)
        elapsed = self._stand_total_s if not partial else max(15, self._stand_total_s - rem)
        self.stand_state = "idle"
        self._stand_total_s = 0
        self._stand_end_at = 0.0
        self._stand_paused_left = 0.0
        self._sit_active_since = now
        self._sit_next_due = now + self.prefs["sit_interval_min"] * 60

        rec = self.today_record(now)
        rec["stand_count"] += 1
        rec["stand_sec"] += int(elapsed)
        old_lv, new_lv = self.add_xp(8)
        self.save()
        return {
            "stand_count": rec["stand_count"],
            "stand_sec_today": rec["stand_sec"],
            "elapsed_sec": int(elapsed),
            "leveled_up": new_lv > old_lv,
            "level": new_lv,
        }

    def cancel_stand(self):
        was_active = self.stand_state != "idle"
        self.stand_state = "idle"
        self._stand_total_s = 0
        self._stand_end_at = 0.0
        self._stand_paused_left = 0.0
        return was_active

    def snooze_sit(self, minutes=10, now=None):
        now = time.time() if now is None else now
        self._sit_next_due = now + max(1, int(minutes)) * 60

    def next_sit_in_sec(self, now=None):
        if not self.prefs.get("sit_enabled"):
            return None
        now = time.time() if now is None else now
        return max(0, int(self._sit_next_due - now))

    # ------------------------------------------------------------------
    # 20-20-20 护眼倒计时
    # ------------------------------------------------------------------
    def start_eye(self, seconds=None, now=None):
        now = time.time() if now is None else now
        secs = _clamp_int(seconds, 10, 180, self.prefs["eye_rest_sec"]) if seconds is not None else self.prefs["eye_rest_sec"]
        self._eye_total_s = secs
        self._eye_end_at = now + secs
        self.eye_state = "running"
        return secs

    def eye_remaining_sec(self, now=None):
        if self.eye_state != "running":
            return 0
        now = time.time() if now is None else now
        return max(0, int(round(self._eye_end_at - now)))

    def complete_eye(self, now=None):
        now = time.time() if now is None else now
        if self.eye_state != "running":
            return None
        self.eye_state = "idle"
        self._eye_total_s = 0
        self._eye_end_at = 0.0
        self._eye_next_due = now + self.prefs["eye_interval_min"] * 60
        rec = self.today_record(now)
        rec["eye_count"] += 1
        old_lv, new_lv = self.add_xp(5)
        self.save()
        return {"eye_count": rec["eye_count"], "leveled_up": new_lv > old_lv, "level": new_lv}

    def cancel_eye(self):
        was = self.eye_state != "idle"
        self.eye_state = "idle"
        self._eye_total_s = 0
        self._eye_end_at = 0.0
        return was

    def snooze_eye(self, minutes=10, now=None):
        now = time.time() if now is None else now
        self._eye_next_due = now + max(1, int(minutes)) * 60

    # ------------------------------------------------------------------
    # 通用快捷小闹钟 / 番茄专注统计 / 下班倒计时
    # ------------------------------------------------------------------
    def start_alarm(self, minutes, label="", now=None):
        now = time.time() if now is None else now
        mins = max(1, min(360, int(minutes)))
        self._alarm_total_s = mins * 60
        self._alarm_end_at = now + self._alarm_total_s
        self.alarm_label = str(label or "").strip()[:32] or f"{mins} 分钟提醒"
        self.alarm_state = "running"
        return self._alarm_total_s

    def alarm_remaining_sec(self, now=None):
        if self.alarm_state != "running":
            return 0
        now = time.time() if now is None else now
        return max(0, int(round(self._alarm_end_at - now)))

    def cancel_alarm(self):
        was = self.alarm_state != "idle"
        self.alarm_state = "idle"
        self.alarm_label = ""
        self._alarm_total_s = 0
        self._alarm_end_at = 0.0
        return was

    def record_focus_completed(self, minutes, now=None):
        now = time.time() if now is None else now
        rec = self.today_record(now)
        rec["focus_count"] += 1
        rec["focus_min"] += max(1, int(minutes))
        old_lv, new_lv = self.add_xp(10)
        self.save()
        return {
            "focus_count": rec["focus_count"],
            "focus_min": rec["focus_min"],
            "leveled_up": new_lv > old_lv,
            "level": new_lv,
        }

    def offwork_remaining_sec(self, now=None):
        """返回距离今日下班时间还剩多少秒（已过下班时间返回 0；未启用返回 None）。"""
        if not self.prefs.get("offwork_enabled"):
            return None
        now = time.time() if now is None else now
        lt = datetime.datetime.fromtimestamp(now)
        hh, mm = map(int, parse_hhmm(self.prefs.get("offwork_time")).split(":"))
        target = lt.replace(hour=hh, minute=mm, second=0, microsecond=0)
        diff = int((target - lt).total_seconds())
        return max(0, diff)

    # ------------------------------------------------------------------
    # 今日待办小清单 (To-Do)
    # ------------------------------------------------------------------
    def add_todo(self, text, now=None):
        txt = str(text or "").strip()
        if not txt:
            return None
        item = {
            "id": uuid.uuid4().hex[:10],
            "text": txt[:120],
            "done": False,
            "rewarded": False,
            "created_day": day_key(now),
            "done_day": "",
        }
        self.todos.insert(0, item)
        self.todos = self.todos[:120]
        self.save()
        return dict(item)

    def toggle_todo(self, todo_id, now=None):
        now = time.time() if now is None else now
        dk = day_key(now)
        for item in self.todos:
            if item["id"] == todo_id:
                item["done"] = not item["done"]
                gained = 0
                old_lv = new_lv = self._level_info(self.bond["xp"])[0][0]
                if item["done"]:
                    item["done_day"] = dk
                    rec = self.today_record(now)
                    rec["todos_done"] += 1
                    if not item.get("rewarded"):
                        item["rewarded"] = True
                        old_lv, new_lv = self.add_xp(5)
                        gained = 5
                else:
                    prev_day = item.get("done_day") or ""
                    if prev_day and prev_day in self.days:
                        self.days[prev_day]["todos_done"] = max(0, int(self.days[prev_day].get("todos_done", 0)) - 1)
                    item["done_day"] = ""
                self.save()
                return {
                    "item": dict(item),
                    "completed": item["done"],
                    "gained": gained,
                    "leveled_up": new_lv > old_lv,
                    "level": new_lv,
                }
        return None

    def delete_todo(self, todo_id):
        before = len(self.todos)
        self.todos = [t for t in self.todos if t["id"] != todo_id]
        if len(self.todos) != before:
            self.save()
            return True
        return False

    def clear_done_todos(self):
        before = len(self.todos)
        self.todos = [t for t in self.todos if not t.get("done")]
        if len(self.todos) != before:
            self.save()
            return before - len(self.todos)
        return 0

    # ------------------------------------------------------------------
    # 历史趋势与连续打卡天数
    # ------------------------------------------------------------------
    def recent_days(self, count=7, now=None):
        now = time.time() if now is None else now
        base = datetime.date.fromtimestamp(now)
        out = []
        for i in range(count - 1, -1, -1):
            d = base - datetime.timedelta(days=i)
            dk = d.strftime("%Y-%m-%d")
            rec = self.days.get(dk) or _empty_day()
            row = dict(rec)
            row["day"] = dk
            row["label"] = d.strftime("%m/%d")
            out.append(row)
        return out

    def streak_days(self, now=None):
        now = time.time() if now is None else now
        base = datetime.date.fromtimestamp(now)
        streak = 0
        for i in range(0, 366):
            d = base - datetime.timedelta(days=i)
            dk = d.strftime("%Y-%m-%d")
            rec = self.days.get(dk)
            active = bool(rec and (
                rec.get("water_cups", 0) > 0
                or rec.get("stand_count", 0) > 0
                or rec.get("focus_count", 0) > 0
                or rec.get("eye_count", 0) > 0
                or rec.get("todos_done", 0) > 0
            ))
            if active:
                streak += 1
            elif i == 0:
                # 今天刚开始还没打卡时，允许顺延看昨天连续记录
                continue
            else:
                break
        return streak

    def active_countdown(self, now=None, focus_on=False, focus_phase="work", focus_end=0.0, focus_total_s=0):
        """返回当前最优先展示在桌宠头顶微胶囊里的倒计时字典，没有则返回 None。"""
        now = time.time() if now is None else now
        if self.stand_state in ("running", "paused"):
            rem = self.stand_remaining_sec(now)
            prefix = "⏸ 站立" if self.stand_state == "paused" else "🧍 站立"
            return {"kind": "stand", "text": f"{prefix} {fmt_mmss(rem)}", "rem": rem, "total": max(1, self._stand_total_s)}
        if self.eye_state == "running":
            rem = self.eye_remaining_sec(now)
            return {"kind": "eye", "text": f"👀 护眼 {fmt_mmss(rem)}", "rem": rem, "total": max(1, self._eye_total_s)}
        if self.alarm_state == "running":
            rem = self.alarm_remaining_sec(now)
            return {"kind": "alarm", "text": f"⏰ {fmt_mmss(rem)}", "rem": rem, "total": max(1, self._alarm_total_s)}
        if focus_on and focus_end > now:
            rem = max(0, int(focus_end - now))
            icon = "🍅 专注" if focus_phase == "work" else "☕ 休息"
            total = max(rem, int(focus_total_s or 0), 1)
            return {"kind": "focus", "text": f"{icon} {fmt_mmss(rem)}", "rem": rem, "total": total}
        return None

    # ------------------------------------------------------------------
    # 每秒推进
    # ------------------------------------------------------------------
    def tick(self, now=None, away=False, sit_minutes_ambient=None):
        """每秒调用一次，返回触发事件列表：[(event_name, payload_dict), ...]。"""
        now = time.time() if now is None else now
        events = []

        # 1. 站立倒计时到期
        if self.stand_state == "running" and now >= self._stand_end_at:
            res = self.complete_stand(now=now, partial=False)
            if res:
                events.append(("stand_done", res))

        # 2. 护眼倒计时到期
        if self.eye_state == "running" and now >= self._eye_end_at:
            res = self.complete_eye(now=now)
            if res:
                events.append(("eye_done", res))

        # 3. 快捷小闹钟到期
        if self.alarm_state == "running" and now >= self._alarm_end_at:
            label = self.alarm_label
            self.cancel_alarm()
            events.append(("alarm_done", {"label": label}))

        # 人不在电脑前时暂停周期提醒，回来后按离开时长顺延/重置，防止一回来堆满弹窗
        if away:
            if not self._was_away:
                self._was_away = True
                self._away_started_at = now
            return events
        if self._was_away:
            self._was_away = False
            gone = max(0.0, now - (self._away_started_at or now))
            self._away_started_at = 0.0
            if gone >= 300.0:
                # 离开超过 5 分钟算自然起身休息，重新计算久坐与护眼周期
                self._sit_active_since = now
                self._sit_next_due = now + self.prefs["sit_interval_min"] * 60
                self._eye_next_due = now + self.prefs["eye_interval_min"] * 60
            else:
                self._sit_next_due = max(self._sit_next_due + gone, now + 60.0)
                self._eye_next_due = max(self._eye_next_due + gone, now + 60.0)
            if self._water_next_due <= now:
                # 若离开期间错过喝水提醒，回到电脑后缓冲 3 分钟温和提醒，不与其他弹窗撞车
                self._water_next_due = now + 180.0
            else:
                self._water_next_due += gone

        # 4. 久坐提醒（若正在站立就不重复提醒）
        if self.prefs.get("sit_enabled") and self.stand_state == "idle":
            interval_min = self.prefs["sit_interval_min"]
            sat_min = sit_minutes_ambient if (sit_minutes_ambient is not None and sit_minutes_ambient > 0) else int((now - self._sit_active_since) / 60)
            if now >= self._sit_next_due:
                self._sit_next_due = now + interval_min * 60
                events.append(("sit_due", {
                    "sat_min": max(interval_min, int(sat_min)),
                    "stand_min": self.prefs["stand_target_min"],
                }))

        # 5. 喝水提醒
        if self.prefs.get("water_enabled") and now >= self._water_next_due:
            self._water_next_due = now + self.prefs["water_interval_min"] * 60
            rec = self.today_record(now)
            events.append(("water_due", {
                "cups": rec["water_cups"],
                "goal": self.prefs["water_goal_cups"],
                "cup_ml": self.prefs["water_cup_ml"],
            }))

        # 6. 20-20-20 护眼提醒
        if self.prefs.get("eye_enabled") and self.eye_state == "idle" and now >= self._eye_next_due:
            self._eye_next_due = now + self.prefs["eye_interval_min"] * 60
            events.append(("eye_due", {"rest_sec": self.prefs["eye_rest_sec"]}))

        # 7. 下班倒计时到达
        if self.prefs.get("offwork_enabled"):
            dk = day_key(now)
            if self._offwork_fired_day != dk:
                lt = datetime.datetime.fromtimestamp(now)
                hh, mm = map(int, parse_hhmm(self.prefs.get("offwork_time")).split(":"))
                target = lt.replace(hour=hh, minute=mm, second=0, microsecond=0)
                diff = (lt - target).total_seconds()
                if 0 <= diff < 120:
                    self._offwork_fired_day = dk
                    events.append(("offwork_reached", {"time": self.prefs["offwork_time"]}))

        return events
