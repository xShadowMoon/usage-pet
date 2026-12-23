# -*- coding: utf-8 -*-
"""Claude：额度还是 usage.UsageHub 去拿（令牌 → 命令行兜底那一套，行为不变），这里只把它换成统一的样子。"""

from ..usage import MODEL_WEEK_PREFIX, STALE_SHOW_S
from . import Provider, register


def _call_with_now(fn, now):
    try:
        return fn(now)
    except TypeError:
        return fn()


class ClaudeProvider(Provider):
    kind = "claude"
    icon = "✳"
    panel = "claude"

    def __init__(self, hub, pid="claude", name="Claude"):
        super().__init__(pid, name)
        self.hub = hub
        self._linked = True
        hub.quota_changed.connect(self.changed)       # 直接连信号；连 .emit 每次都是新对象，断不开

    def snapshot(self, now):
        hub = self.hub
        q = hub.quota or {}
        wins = []
        models = [w["key"] for w in q.get("windows") or [] if str(w.get("key")).startswith(MODEL_WEEK_PREFIX)]
        for key in ("five_hour", "seven_day", "seven_day_opus", "seven_day_sonnet", *models):
            w = hub.window(key, now)                       # 太旧的这里已经是 None 了
            if not w:
                continue
            wins.append({"key": key, "label": w.get("label") or key, "used": float(w["used"]),
                         "resets_at": w.get("resets_at"), "unit": "%",
                         "detail": "已重置，等刷新" if w.get("after_reset") else "",
                         "age": w.get("age") or 0})
        detail_age = getattr(hub, "detail_age", None)
        detail_fresh = detail_age is None or _call_with_now(detail_age, now) < STALE_SHOW_S
        if wins and detail_fresh and _call_with_now(hub.quota_fresh, now):
            for m in q.get("money") or []:
                limit = float(m.get("limit") or 0)
                if limit > 0:
                    wins.append({"key": m.get("key") or "money", "label": m.get("label") or "附加额度",
                                 "balance": float(m.get("remaining") or 0), "unit": "USD",
                                 "frac": float(m.get("remaining") or 0) / limit, "resets_at": m.get("resets_at")})
        fetched = q.get("fetched_at")
        if wins:
            return wins, fetched, "", ""
        note = _call_with_now(hub.hud_note, now)
        if note == "需要登录" or hub.error_kind in ("login", "none"):
            kind = "login"
        elif note == "登录过期" or hub.error_kind == "expired":
            kind = "expired"
        elif hub.error_kind in ("net", "rate", "server"):
            kind = hub.error_kind
        elif q.get("windows"):
            kind = "stale"
        else:
            kind = "wait"
        return [], fetched, kind, _call_with_now(hub.stale_note, now) or hub.quota_error

    def refresh(self, force=False):
        self.hub.refresh_quota(force=force)

    def stop(self):
        if not self._linked:                    # 切 AI 模式时会停两次，第二次已经没有可断的了
            return
        self._linked = False
        try:
            self.hub.quota_changed.disconnect(self.changed)
        except (RuntimeError, TypeError):
            pass


@register("claude")
def make(ctx, conf):
    if ctx.hub is None:
        return None
    return ClaudeProvider(ctx.hub, conf.get("id", "claude"), conf.get("name") or "Claude")
