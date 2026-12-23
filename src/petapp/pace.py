# -*- coding: utf-8 -*-
"""额度节奏：把"用了多少"和"时间过了多少"放在一起比，看是不是用得偏快。纯逻辑，不碰界面。

只对知道有多长、也知道什么时候重置的窗口有意思；余额、旧数据、刚重置的都不算。
"""

import calendar
import datetime

FIVE_H = 5 * 3600
WEEK_S = 7 * 86400
MIN_ELAPSED = 0.15          # 窗口刚开始时一两条消息就能差很多，先不判断
MIN_USED = 25.0
MIN_AHEAD = 15.0            # 用量比时间多走这么多个百分点才算偏快
OLD_S = 20 * 60             # 数字比这更旧就不拿来比


def month_before(ts):
    """按月重置的额度：从重置时间倒推一个月，返回这一期有多少秒。"""
    end = datetime.datetime.fromtimestamp(ts, datetime.timezone.utc)
    year, month = (end.year, end.month - 1) if end.month > 1 else (end.year - 1, 12)
    start = end.replace(year=year, month=month, day=min(end.day, calendar.monthrange(year, month)[1]))
    return (end - start).total_seconds()


def length_of(win):
    """这个窗口有多长（秒）；说不准返回 None。"""
    if win.get("length_s"):
        return float(win["length_s"])
    if win.get("window_minutes"):
        return float(win["window_minutes"]) * 60
    key = str(win.get("key") or "")
    if key == "five_hour":
        return FIVE_H
    if key.startswith("seven_day"):
        return WEEK_S
    return None


def elapsed(win, now):
    """窗口的时间过了多少（0~1）；没法比较时返回 None。"""
    if not win or win.get("used") is None or win.get("balance") is not None:
        return None
    if win.get("after_reset") or win.get("stale") or win.get("expired") or (win.get("age") or 0) >= OLD_S:
        return None
    reset, length = win.get("resets_at"), length_of(win)
    if not reset or not length or reset <= now:
        return None
    left = (reset - now) / length
    return None if left > 1.02 else max(0.0, 1.0 - left)


def mark(win, now):
    """额度条上时间刻度的位置：匀速用的话现在该剩多少（0~1）。"""
    e = elapsed(win, now)
    return None if e is None else 1.0 - e


def note(win, now):
    """一句对比；比不了返回空字符串。"""
    e = elapsed(win, now)
    if e is None:
        return ""
    ahead = float(win["used"]) - e * 100
    verdict = "，用得偏快" if ahead >= MIN_AHEAD else "，还有富余" if ahead <= -MIN_AHEAD else "，差不多正好"
    return f"时间过了 {e * 100:.0f}%，用了 {float(win['used']):.0f}%{verdict}"


def too_fast(win, now, low_pct=20.0):
    """用得明显比时间快、又还没到低额提醒线时，返回 (时间过了的比例, 照这速度还能用几秒)；否则 None。"""
    e = elapsed(win, now)
    if e is None or e < MIN_ELAPSED:
        return None
    used = float(win["used"])
    if used < MIN_USED or used >= 100.0 - max(0.0, low_pct) or used - e * 100 < MIN_AHEAD:
        return None
    return e, (100.0 - used) * e * length_of(win) / used
