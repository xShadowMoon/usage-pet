# -*- coding: utf-8 -*-
"""从官方定价页读最新的 Claude 价格表，存到 data/prices_online.json。

优先级：你手动改的 > 在线价格 > 程序自带的。页面看不懂、数字不合理就整份不要，继续用原来的。
只发一个普通的网页请求，不带任何账号信息。
"""

import re
import time
import urllib.request

from .common import data_path, load_json, make_url_opener, save_json

PRICE_URL = "https://platform.claude.com/docs/en/about-claude/pricing.md"
AUTO_EVERY_S = 7 * 86400
MIN_MODELS = 5
MAX_BYTES = 2 << 20

_MODEL = re.compile(r"Claude\s+([A-Za-z]+)\s+(\d+)(?:\.(\d+))?\b")
_USD = re.compile(r"\$\s*([\d,]*\.?\d+)")


def _cells(line):
    return [c.strip() for c in line.strip().strip("|").split("|")]


def parse_prices(text):
    """把定价页的模型表变成 {模型: (输入, 输出, 缓存读)}。看不懂就抛 ValueError。"""
    cols, out = None, {}
    for line in text.splitlines():
        if not line.lstrip().startswith("|"):
            if cols:
                break                       # 只认第一张模型表，后面的批量价、长上下文价不要
            continue
        cells = _cells(line)
        if cols is None:
            low = [c.lower() for c in cells]
            find = lambda *words: next((i for i, c in enumerate(low) if all(w in c for w in words)), None)
            found = (find("base", "input"), find("output"), find("cache", "hit"))
            if None not in found:
                cols = found
            continue
        hit = _MODEL.search(cells[0])
        if not hit or len(cells) <= max(cols):
            continue
        prices = [_USD.search(cells[i]) for i in cols]
        if not all(prices):
            continue
        fam, major, minor = hit.groups()
        key = f"claude-{fam.lower()}-{major}" + (f"-{minor}" if minor else "")
        vals = tuple(float(m.group(1).replace(",", "")) for m in prices)
        if not 0 < vals[2] <= vals[0] <= vals[1] <= 1000:
            raise ValueError(f"{key} 的价格不合理")
        out.setdefault(key, vals)           # 同一个模型按提示词长短分档时，用第一档
    if len(out) < MIN_MODELS:
        raise ValueError("没在官方定价页里找到价格表")
    return out


def load_online():
    """返回 (价格, 更新时间)。"""
    raw = load_json(data_path("prices_online.json"), {})
    rows = raw.get("prices") if isinstance(raw, dict) else None
    out = {}
    for key, val in (rows.items() if isinstance(rows, dict) else ()):
        try:
            vals = tuple(float(x) for x in val)
        except (TypeError, ValueError):
            continue
        if len(vals) == 3:
            out[key] = vals
    return out, (raw.get("at") if out else None)


def fetch(timeout=20):
    """下载、核对、存好，返回 {模型: 价格}。"""
    req = urllib.request.Request(PRICE_URL, headers={"User-Agent": "usage-pet", "Accept": "text/markdown"})
    with make_url_opener()(req, timeout=timeout) as resp:
        prices = parse_prices(resp.read(MAX_BYTES).decode("utf-8", "replace"))
    if not save_json(data_path("prices_online.json"), {"at": time.time(), "url": PRICE_URL, "prices": prices}):
        raise OSError("价格存不进数据目录")
    return prices
