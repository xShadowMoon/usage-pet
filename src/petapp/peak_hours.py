# -*- coding: utf-8 -*-
"""DeepSeek / 智谱 GLM 峰谷时段计算（纯逻辑，按北京时间 UTC+8，与本机时区无关）。

规则来源（法定节假日暂不识别，周末全天空闲）：
- DeepSeek 官方 API：工作日 09:00-12:00、14:00-18:00 为高峰，其余时段半价空闲。
- 智谱 GLM 编程套餐：工作日 14:00-18:00 为高峰，其余时段积分减半。
"""

import datetime
import time

BEIJING_TZ = datetime.timezone(datetime.timedelta(hours=8))

# weekday: 1=周一 ... 7=周日；区间左闭右开 [start_min, end_min)
RULES = {
    "deepseek": {
        "name": "DeepSeek 官方 API",
        "workdays": (1, 2, 3, 4, 5),
        "peak": ((9 * 60, 12 * 60), (14 * 60, 18 * 60)),
        "ticks": (0, 9, 12, 14, 18, 24),
        "valley_label": "空闲 · 半价",
        "peak_label": "高峰时段",
        "summary": "工作日 09-12 / 14-18 点高峰，其余半价",
    },
    "glm": {
        "name": "智谱 GLM 编程套餐",
        "workdays": (1, 2, 3, 4, 5),
        "peak": ((14 * 60, 18 * 60),),
        "ticks": (0, 14, 18, 24),
        "valley_label": "非高峰 · 50% 积分",
        "peak_label": "高峰时段",
        "summary": "工作日 14-18 点高峰，其余积分减半",
    },
}

_WEEKDAY_CN = ("", "周一", "周二", "周三", "周四", "周五", "周六", "周日")


def detect_peak_rule(provider_state):
    """根据 provider 状态字典判断适用的峰谷规则 id（'deepseek' / 'glm' / None）。"""
    if not isinstance(provider_state, dict):
        return None
    kind = str(provider_state.get("kind") or "").strip().lower()
    if kind == "deepseek":
        return "deepseek"
    pid = str(provider_state.get("id") or "").strip().lower()
    name = str(provider_state.get("name") or "").strip().lower()
    url = str(provider_state.get("url") or "").strip().lower()
    blob = f"{pid} {name} {url}"
    if "deepseek" in blob:
        return "deepseek"
    if any(k in blob for k in ("glm", "zhipu", "智谱", "bigmodel.cn")):
        return "glm"
    return None


def beijing_datetime(ts=None):
    epoch = time.time() if ts is None else float(ts)
    return datetime.datetime.fromtimestamp(epoch, tz=BEIJING_TZ)


def _fmt_hhmm(minute):
    m = int(minute) % 1440
    return f"{m // 60:02d}:{m % 60:02d}"


def _fmt_minutes(mins):
    m = max(1, int(round(mins)))
    h, rem = divmod(m, 60)
    if h >= 24:
        days, hh = divmod(h, 24)
        return f"{days}天{hh}小时" if hh else f"{days}天"
    if h and rem:
        return f"{h}小时{rem}分"
    if h:
        return f"{h}小时"
    return f"{rem}分钟"


def build_day_segments(rule_id, is_workday):
    """返回覆盖 [0, 1440] 的有序区间列表：[(start_min, end_min, is_peak), ...]。"""
    rule = RULES.get(rule_id)
    if not rule:
        return []
    if not is_workday:
        return [(0, 1440, False)]
    segs = []
    cur = 0
    for s, e in rule["peak"]:
        if s > cur:
            segs.append((cur, s, False))
        segs.append((s, e, True))
        cur = e
    if cur < 1440:
        segs.append((cur, 1440, False))
    return segs


def _next_transition(rule, dt):
    """计算距离下一次峰谷切换的 (目标状态is_peak, 描述文本, 剩余分钟)。"""
    wd = dt.isoweekday()
    cur_min = dt.hour * 60 + dt.minute + dt.second / 60.0
    is_work = wd in rule["workdays"]
    peaks = rule["peak"]

    if is_work:
        for s, e in peaks:
            if s <= cur_min < e:
                rem = e - cur_min
                return False, f"{_fmt_hhmm(e)} 转空闲（还有 {_fmt_minutes(rem)}）", rem
            if cur_min < s:
                rem = s - cur_min
                return True, f"{_fmt_hhmm(s)} 转高峰（还有 {_fmt_minutes(rem)}）", rem

    # 今天剩余时间不再有高峰：找到下一个工作日的第一个高峰起点
    first_peak_start = peaks[0][0]
    for delta in range(1, 8):
        next_wd = ((wd - 1 + delta) % 7) + 1
        if next_wd in rule["workdays"]:
            rem = (delta * 1440 - cur_min) + first_peak_start
            day_tag = "明天" if delta == 1 else _WEEKDAY_CN[next_wd]
            return True, f"{day_tag} {_fmt_hhmm(first_peak_start)} 转高峰（还有 {_fmt_minutes(rem)}）", rem
    return False, "", 0.0


def evaluate_peak_hours(rule_id, ts=None):
    """计算指定规则在时刻 ts（默认现在）下的峰谷状态与 24h 时间条数据。"""
    rule = RULES.get(rule_id)
    if not rule:
        return None
    dt = beijing_datetime(ts)
    wd = dt.isoweekday()
    is_work = wd in rule["workdays"]
    minute_of_day = dt.hour * 60 + dt.minute
    exact_min = minute_of_day + dt.second / 60.0
    is_peak = is_work and any(s <= exact_min < e for s, e in rule["peak"])
    next_is_peak, next_text, next_mins = _next_transition(rule, dt)
    return {
        "rule_id": rule_id,
        "name": rule["name"],
        "is_peak": is_peak,
        "is_workday": is_work,
        "is_weekend": not is_work,
        "status_text": rule["peak_label"] if is_peak else rule["valley_label"],
        "next_is_peak": next_is_peak,
        "next_text": next_text,
        "next_minutes": next_mins,
        "minute_of_day": minute_of_day,
        "now_hhmm": f"{dt.hour:02d}:{dt.minute:02d}",
        "now_frac": max(0.0, min(1.0, exact_min / 1440.0)),
        "segments": build_day_segments(rule_id, is_work),
        "ticks": rule["ticks"],
        "summary": rule["summary"],
        "note": "按北京时间 UTC+8 展示；法定节假日暂不识别，第三方渠道以各自定价为准。",
    }
