# -*- coding: utf-8 -*-
"""各平台官方状态页：分清是平台自己出故障，还是桌宠这边没拿到数据。

只读公开的状态页接口（Statuspage 的 summary.json），不带密钥、不带任何身份信息。
DeepSeek、Antigravity 没有找到能这样读的状态页，不显示。
"""

import threading
import time

from PySide6.QtCore import QObject, Signal

from . import presence
from .providers import ProviderError, http_json

INTERVAL_S = 600
FRESH_S = 45 * 60           # 比这更旧的结果不拿来下结论（人不在时最多 25 分钟问一次）
LEVELS = {"operational": 0, "under_maintenance": 1, "degraded_performance": 2, "partial_outage": 3, "major_outage": 4}
WORDS = {1: "维护中", 2: "变慢或不稳定", 3: "部分故障", 4: "大面积故障"}


def _claude(name):
    return name.startswith(("claude code", "claude api", "claude.ai"))


def _codex(name):
    return "codex" in name or name in ("cli", "vs code extension")


# 种类 -> (名字, 状态页网址, 哪些组件和额度、写代码有关)
SERVICES = {
    "claude": ("Claude", "https://status.claude.com", _claude),
    "codex": ("OpenAI Codex", "https://status.openai.com", _codex),
    "copilot": ("GitHub Copilot", "https://www.githubstatus.com", lambda name: "copilot" in name),
}


def parse(data, wanted):
    """summary.json -> (最严重的级别, 出问题的组件名列表)。认不出组件时抛 ProviderError。"""
    comps = data.get("components") if isinstance(data, dict) else None
    level, broken, seen = 0, [], False
    for c in comps if isinstance(comps, list) else []:
        if not isinstance(c, dict) or not wanted(str(c.get("name") or "").strip().lower()):
            continue
        rank = LEVELS.get(c.get("status"))
        if rank is None:
            continue
        seen = True
        if rank:
            broken.append((rank, str(c["name"]).strip()))
            level = max(level, rank)
    if not seen:
        raise ProviderError("parse", "状态页的格式变了，读不出来")
    return level, [name for rank, name in broken if rank == level]


class ServiceStatus(QObject):
    changed = Signal()

    def __init__(self, kinds, opener=None):
        """kinds：一个函数，返回现在启用了哪些平台。"""
        super().__init__()
        self._kinds = kinds
        self._opener = opener
        self.results = {}           # 种类 -> {"level", "names", "at"}；读不到时是 {"error", "at"（上次读到的）}
        self._stop = threading.Event()
        self._thread = None
        self._last = 0.0

    def start(self):
        if self._thread is not None and self._thread.is_alive() and not self._stop.is_set():
            return
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._loop, args=(self._stop,), daemon=True, name="service-status")
        self._thread.start()

    def stop(self):
        self._stop.set()
        self._thread = None
        self.results = {}

    def poll_once(self, now=None):
        now = time.time() if now is None else now
        self._last = now
        out = {}
        for kind in [k for k in self._kinds() if k in SERVICES]:
            _name, url, wanted = SERVICES[kind]
            old = self.results.get(kind) or {}
            try:
                level, names = parse(http_json(url + "/api/v2/summary.json", opener=self._opener), wanted)
                out[kind] = {"level": level, "names": names, "at": now, "error": ""}
            except ProviderError as err:
                text = "连不上状态页" if err.kind == "net" else err.text if err.kind == "parse" else "状态页暂时读不了"
                out[kind] = {**old, "at": old.get("at"), "error": text}
        return out

    def _loop(self, stop):
        while not stop.is_set():
            fresh_kind = any(k in SERVICES and k not in self.results for k in self._kinds())     # 刚加的平台马上问
            if fresh_kind or time.time() - self._last >= INTERVAL_S and not presence.hold(self._last):
                try:
                    out = self.poll_once()
                except Exception:
                    out = self.results
                if stop.is_set():
                    return
                self.results = out
                try:
                    self.changed.emit()
                except RuntimeError:
                    return
            stop.wait(30)

    def level(self, kind, now=None):
        """0 正常，大于 0 有问题，None 不知道。"""
        now = time.time() if now is None else now
        r = self.results.get(kind) or {}
        return r.get("level") if r.get("at") and now - r["at"] < FRESH_S else None

    def text(self, kind, now=None):
        """有问题时说一句；正常或不知道返回空字符串。"""
        level = self.level(kind, now)
        if not level:
            return ""
        names = self.results[kind]["names"]
        more = f"等 {len(names)} 项" if len(names) > 2 else ""
        return f"官方状态页：{'、'.join(names[:2])}{more} {WORDS[level]}"

    def explain(self, kind, provider_error, now=None):
        """清单里放的那句话：平台有故障就说故障；桌宠没拿到数据、平台又正常，就说清楚是这边的事。"""
        text = self.text(kind, now)
        if text or provider_error not in ("net", "server", "stale") or self.level(kind, now) is None:
            return text
        return "官方状态页显示正常，是桌宠这边没拿到数据"
