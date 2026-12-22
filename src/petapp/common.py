# -*- coding: utf-8 -*-
"""提供共享路径、时间金额格式和主题配色。"""

import datetime
import functools
import json
import os
import sys
import time

APP_NAME = "Usage Pet"
APP_VERSION = "1.1.7"
GITHUB_REPO = "xShadowMoon/usage-pet"

if getattr(sys, "frozen", False):
    _EXE_DIR = os.path.dirname(sys.executable)
    _MEI_DIR = getattr(sys, "_MEIPASS", _EXE_DIR)
    APP_DIR = _EXE_DIR
    DATA_DIR = os.path.join(_EXE_DIR, "data")
    ASSET_DIR = os.path.join(_EXE_DIR, "assets") if os.path.isdir(os.path.join(_EXE_DIR, "assets")) else os.path.join(_MEI_DIR, "assets")
    _def_exe = os.path.join(_EXE_DIR, "assets", "default")
    DEFAULT_ASSET_DIR = _def_exe if os.path.isdir(_def_exe) else os.path.join(_MEI_DIR, "assets", "default")
else:
    _PKG_PARENT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    APP_DIR = os.path.dirname(_PKG_PARENT) if os.path.basename(_PKG_PARENT) == "src" else _PKG_PARENT
    DATA_DIR = os.path.join(APP_DIR, "data")
    ASSET_DIR = os.path.join(APP_DIR, "assets")
    DEFAULT_ASSET_DIR = os.path.join(ASSET_DIR, "default")


def claude_home():
    """Claude Code 的配置目录。默认 ~/.claude，设了 CLAUDE_CONFIG_DIR 就用那个。"""
    return os.environ.get("CLAUDE_CONFIG_DIR") or os.path.join(os.path.expanduser("~"), ".claude")


def data_path(name):
    os.makedirs(DATA_DIR, exist_ok=True)
    return os.path.join(DATA_DIR, name)


def load_json(path, default=None):
    for attempt in range(3):
        try:
            with open(path, "r", encoding="utf-8") as fh:
                return json.load(fh)
        except PermissionError:             # Windows 上别的程序正占着，稍等再读，别当成空的
            time.sleep(0.05)
        except ValueError:
            _keep_broken(path)
            return default
        except Exception:
            return default
    return default


def _keep_broken(path):
    """桌宠自己的数据文件读不懂时先留一份 .broken，免得接下来保存就把它覆盖掉。别的程序的文件不碰。"""
    import shutil
    try:
        if os.path.realpath(path).startswith(os.path.realpath(DATA_DIR) + os.sep) and os.path.getsize(path):
            shutil.copy2(path, path + ".broken")
    except OSError:
        pass


SAVE_ERRORS = {}        # 没存上的数据文件：文件名 -> (时间, 原因)，存上了就去掉


def save_json(path, data):
    """先写唯一临时文件再原子替换，写到一半断电或多线程并发也不会把旧文件弄坏。返回存上了没有。"""
    import tempfile
    parent = os.path.dirname(os.path.abspath(path)) or "."
    tmp = None
    try:
        os.makedirs(parent, exist_ok=True)
        fd, tmp = tempfile.mkstemp(prefix=".tmp_", suffix=".json", dir=parent)
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=False, separators=(",", ":"))
        os.replace(tmp, path)
        tmp = None
        SAVE_ERRORS.pop(os.path.basename(path), None)
        return True
    except Exception as err:
        SAVE_ERRORS[os.path.basename(path)] = (time.time(), str(err))
        if tmp:
            try:
                os.remove(tmp)
            except OSError:
                pass
        return False


def parse_iso(text):
    """ISO 时间字符串 -> Unix 秒。解析不了返回 None。"""
    if not text:
        return None
    try:
        return datetime.datetime.fromisoformat(str(text).replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


def day_key(ts=None):
    return time.strftime("%Y-%m-%d", time.localtime(time.time() if ts is None else ts))


# ---------------------------------------------------------------------------
# 代理设置（仅用于外部额度接口，不影响本机回环和局域网同步）
# ---------------------------------------------------------------------------

_PROXY_URL = ""


def normalize_proxy(url):
    text = str(url or "").strip()
    if not text:
        return ""
    if "://" not in text:
        text = "http://" + text
    return text


def set_proxy(url):
    global _PROXY_URL
    _PROXY_URL = normalize_proxy(url)
    return _PROXY_URL


def get_proxy():
    return _PROXY_URL


def make_url_opener(proxy=None, ssl_context=None):
    """返回兼容 urlopen(req, timeout=...) 的调用函数；未设代理时沿用系统默认。"""
    import urllib.request
    p = normalize_proxy(_PROXY_URL if proxy is None else proxy)
    handlers = []
    if p:
        handlers.append(urllib.request.ProxyHandler({"http": p, "https": p}))
    if ssl_context is not None:
        handlers.append(urllib.request.HTTPSHandler(context=ssl_context))
    if not handlers:
        return urllib.request.urlopen
    return urllib.request.build_opener(*handlers).open


def make_direct_opener(ssl_context=None):
    """直连本机 127.0.0.1 用，显式绕过系统代理和自定义代理。"""
    import urllib.request
    handlers = [urllib.request.ProxyHandler({})]
    if ssl_context is not None:
        handlers.append(urllib.request.HTTPSHandler(context=ssl_context))
    return urllib.request.build_opener(*handlers).open


# ---------------------------------------------------------------------------
# 格式化
# ---------------------------------------------------------------------------

def fmt_tokens(n):
    n = float(n or 0)
    for size, unit in ((1e9, "B"), (1e6, "M"), (1e3, "k")):
        if n >= size:
            v = n / size
            return f"{v:.0f}{unit}" if v >= 100 else f"{v:.1f}{unit}"
    return str(int(n))


def fmt_money(x):
    if x is None:
        return "—"
    if x >= 100:
        return f"${x:,.0f}"
    if x >= 10:
        return f"${x:.1f}"
    return f"${x:.2f}"


def fmt_span(seconds):
    """2 小时 11 分 / 47 分钟 / 3 天 5 小时。"""
    s = max(0, int(seconds))
    d, rem = divmod(s, 86400)
    h, rem = divmod(rem, 3600)
    m = rem // 60
    if d:
        return f"{d} 天 {h} 小时" if h else f"{d} 天"
    if h:
        return f"{h} 小时 {m} 分" if m else f"{h} 小时"
    if m:
        return f"{m} 分钟"
    return "不到 1 分钟"


def fmt_hm(seconds):
    """血条上用的短格式：2:11 或 47分。"""
    s = max(0, int(seconds))
    if s >= 86400:
        return f"{s // 86400}天{(s % 86400) // 3600}时"
    if s >= 3600:
        return f"{s // 3600}:{(s % 3600) // 60:02d}"
    return f"{max(1, s // 60)}分"


WEEKDAYS = "一二三四五六日"


def fmt_clock(ts):
    """今天的只写几点，别的日子带上日期和星期。"""
    lt = time.localtime(ts)
    hm = f"{lt.tm_hour}:{lt.tm_min:02d}"
    days = (datetime.date(lt.tm_year, lt.tm_mon, lt.tm_mday) - datetime.date.today()).days
    if days == 0:
        return hm
    if days == 1:
        return f"明天 {hm}"
    if days == -1:
        return f"昨天 {hm}"
    return f"{lt.tm_mon}月{lt.tm_mday}日 周{WEEKDAYS[lt.tm_wday]} {hm}"


def fmt_ago(ts):
    if not ts:
        return "还没"
    s = time.time() - ts
    if s < 60:
        return "刚刚"
    return fmt_span(s) + "前"


# ---------------------------------------------------------------------------
# 配色，和气泡一个色系
# ---------------------------------------------------------------------------

INK = (72, 56, 66)
MUTED = (150, 128, 140)
PINK = (236, 170, 196)
ROSE = (214, 92, 140)
GOOD = (82, 190, 130)
WARN = (238, 168, 58)
BAD = (230, 88, 92)
WEEK = (128, 148, 238)

PROVIDER_RGB = {
    "claude": (224, 126, 92),
    "codex": (76, 184, 176),
    "antigravity": (94, 154, 248),
    "deepseek": (112, 132, 244),
    "copilot": (146, 126, 250),
    "custom": (84, 196, 136),
    "other": (160, 148, 224),
}

THEME_ORDER = ("light", "dark", "glass_dark", "glass_light")
THEME_LABELS = {
    "light": "☀ 浅粉",
    "dark": "☾ 暗夜粉",
    "glass_dark": "◈ 玻璃深",
    "glass_light": "◇ 玻璃浅",
}

GLASS_OPACITY_MIN = 5
GLASS_OPACITY_MAX = 95
GLASS_OPACITY_DEFAULT = 38
_GLASS_OPACITY = GLASS_OPACITY_DEFAULT

ACCENT_DEFAULT = "#d65c8c"
ACCENT_PRESETS = (
    ("#d65c8c", "樱花粉"),
    ("#e07a5f", "珊瑚橘"),
    ("#8b72e8", "薰衣草"),
    ("#3b8ff5", "晴空蓝"),
    ("#2eb886", "薄荷绿"),
    ("#1ca7c9", "冰川青"),
    ("#e09b2d", "暖阳金"),
)
_ACCENT_COLOR = ACCENT_DEFAULT

_THEME = "light"
THEMES = {
    "light": {
        "bg": (255, 247, 250),
        "card": (255, 253, 254),
        "card_alpha": 244,
        "box": (255, 247, 250),
        "border": PINK,
        "border_hi": (255, 255, 255, 180),
        "sep": (236, 170, 196, 140),
        "ink": INK,
        "muted": MUTED,
        "accent": ROSE,
        "bar_bg": (243, 228, 235),
        "grey": (176, 164, 172),
        "shadow": (214, 92, 140, 4),
        "chart_bar": (240, 176, 202),
        "chart_hl": ROSE,
        "grid_line": (240, 222, 230),
        "heat_empty": (246, 230, 237),
        "heat_low": (248, 200, 220),
        "heat_high": ROSE,
        "dark": False,
        "glass": False,
    },
    "dark": {
        "bg": (32, 26, 36),
        "card": (25, 21, 30),
        "card_alpha": 246,
        "box": (38, 31, 44),
        "border": (184, 108, 146),
        "border_hi": (246, 152, 196, 128),
        "sep": (156, 94, 128, 130),
        "ink": (245, 236, 242),
        "muted": (176, 152, 168),
        "accent": (246, 138, 184),
        "bar_bg": (62, 48, 62),
        "grey": (146, 128, 142),
        "shadow": (180, 72, 124, 9),
        "chart_bar": (196, 118, 160),
        "chart_hl": (248, 142, 188),
        "grid_line": (78, 56, 72),
        "heat_empty": (48, 38, 52),
        "heat_low": (132, 72, 108),
        "heat_high": (248, 142, 188),
        "dark": True,
        "glass": False,
    },
    "glass_dark": {
        "bg": (18, 22, 34),
        "card": (16, 22, 36),
        "card_alpha": 97,
        "box": (255, 255, 255, 20),
        "border": (255, 255, 255, 74),
        "border_hi": (255, 255, 255, 136),
        "sep": (255, 255, 255, 34),
        "ink": (246, 249, 255),
        "muted": (176, 190, 212),
        "accent": (244, 136, 182),
        "bar_bg": (255, 255, 255, 34),
        "grey": (132, 146, 168),
        "shadow": (0, 6, 18, 6),
        "chart_bar": (214, 124, 166),
        "chart_hl": (248, 146, 190),
        "grid_line": (255, 255, 255, 28),
        "heat_empty": (255, 255, 255, 22),
        "heat_low": (128, 68, 102),
        "heat_high": (248, 152, 194),
        "dark": True,
        "glass": True,
    },
    "glass_light": {
        "bg": (244, 248, 255),
        "card": (244, 248, 255),
        "card_alpha": 102,
        "box": (255, 255, 255, 110),
        "border": (255, 255, 255, 198),
        "border_hi": (255, 255, 255, 248),
        "sep": (120, 142, 178, 68),
        "ink": (20, 28, 42),
        "muted": (78, 94, 118),
        "accent": ROSE,
        "bar_bg": (110, 134, 170, 56),
        "grey": (122, 136, 156),
        "shadow": (28, 48, 86, 4),
        "chart_bar": (240, 176, 202),
        "chart_hl": ROSE,
        "grid_line": (120, 144, 182, 68),
        "heat_empty": (255, 255, 255, 96),
        "heat_low": (248, 200, 220),
        "heat_high": ROSE,
        "dark": False,
        "glass": True,
    },
}


def normalize_hex_color(value, default=ACCENT_DEFAULT):
    """把用户输入/存储的颜色值规整为标准 #rrggbb 小写格式。"""
    if isinstance(value, (tuple, list)) and len(value) >= 3:
        try:
            r, g, b = (max(0, min(255, int(round(float(c))))) for c in value[:3])
            return f"#{r:02x}{g:02x}{b:02x}"
        except (TypeError, ValueError):
            return default
    s = str(value or "").strip().lower()
    if s.startswith("#"):
        s = s[1:]
    if len(s) == 3 and all(ch in "0123456789abcdef" for ch in s):
        s = "".join(ch * 2 for ch in s)
    if len(s) == 6 and all(ch in "0123456789abcdef" for ch in s):
        return f"#{s}"
    return default


def hex_to_rgb(value, default=ROSE):
    h = normalize_hex_color(value, default="")
    if not h:
        return default
    return (int(h[1:3], 16), int(h[3:5], 16), int(h[5:7], 16))


def _mix_rgb(c1, c2, t):
    t = max(0.0, min(1.0, float(t)))
    return (
        int(round(c1[0] + (c2[0] - c1[0]) * t)),
        int(round(c1[1] + (c2[1] - c1[1]) * t)),
        int(round(c1[2] + (c2[2] - c1[2]) * t)),
    )


def get_accent_color():
    """当前外观强调色（#rrggbb，默认樱花粉 #d65c8c）。"""
    return _ACCENT_COLOR


def set_accent_color(value):
    global _ACCENT_COLOR
    _ACCENT_COLOR = normalize_hex_color(value, ACCENT_DEFAULT)
    return _ACCENT_COLOR


def accent_rgb(color=None):
    return hex_to_rgb(color or _ACCENT_COLOR, ROSE)


@functools.lru_cache(maxsize=256)
def _accent_palette_cached(dark, norm_hex):
    base = (int(norm_hex[1:3], 16), int(norm_hex[3:5], 16), int(norm_hex[5:7], 16))
    luma = 0.299 * base[0] + 0.587 * base[1] + 0.114 * base[2]
    if dark:
        solid = _mix_rgb(base, (255, 255, 255), 0.10) if luma < 105 else base
        hover = _mix_rgb(solid, (255, 255, 255), 0.14)
        text = _mix_rgb(base, (255, 255, 255), 0.34)
        soft_bg = _mix_rgb(base, (30, 24, 36), 0.68)
        border = _mix_rgb(base, (255, 255, 255), 0.24)
        chart_bar = _mix_rgb(base, (255, 255, 255), 0.12)
        heat_low = _mix_rgb(base, (26, 22, 34), 0.55)
    else:
        solid = _mix_rgb(base, (0, 0, 0), 0.08) if luma > 205 else base
        hover = _mix_rgb(solid, (0, 0, 0), 0.10)
        text = _mix_rgb(base, (0, 0, 0), 0.12) if luma > 165 else base
        soft_bg = _mix_rgb(base, (255, 255, 255), 0.84)
        border = _mix_rgb(base, (255, 255, 255), 0.44)
        chart_bar = _mix_rgb(base, (255, 255, 255), 0.45)
        heat_low = _mix_rgb(base, (255, 255, 255), 0.68)
    solid_luma = 0.299 * solid[0] + 0.587 * solid[1] + 0.114 * solid[2]
    ink_on_solid = (30, 24, 34) if solid_luma > 192 else (255, 255, 255)
    return {
        "hex": norm_hex,
        "base": base,
        "solid": solid,
        "hover": hover,
        "text": text,
        "soft_bg": soft_bg,
        "border": border,
        "ink_on_solid": ink_on_solid,
        "chart_bar": chart_bar,
        "chart_hl": text if dark else solid,
        "heat_low": heat_low,
        "heat_high": text if dark else solid,
    }


def accent_palette(dark=False, color=None):
    """按当前强调色和明暗模式生成一套和谐的按钮/选中态/边框/图表配色（按参数缓存）。"""
    norm = _ACCENT_COLOR if color is None else normalize_hex_color(color, ACCENT_DEFAULT)
    return _accent_palette_cached(bool(dark), norm)


def get_theme():
    return _THEME


def set_theme(name):
    global _THEME
    key = str(name or "").strip().lower()
    _THEME = key if key in THEMES else "light"
    return _THEME


def get_glass_opacity():
    """当前玻璃主题卡片不透明度百分比（5~95，默认 38）。"""
    return _GLASS_OPACITY


def set_glass_opacity(pct):
    global _GLASS_OPACITY
    try:
        val = int(round(float(pct)))
    except (TypeError, ValueError):
        val = GLASS_OPACITY_DEFAULT
    _GLASS_OPACITY = max(GLASS_OPACITY_MIN, min(GLASS_OPACITY_MAX, val))
    return _GLASS_OPACITY


def glass_card_alpha(theme=None):
    """按当前玻璃透明度百分比换算卡片 Alpha（0~255），支持低至 5% 的极清透玻璃。"""
    t = theme or _THEME
    pct = _GLASS_OPACITY + (2 if t == "glass_light" and _GLASS_OPACITY >= 20 else 0)
    return max(10, min(242, int(round(255.0 * pct / 100.0))))


def is_dark_theme(name=None):
    key = name or _THEME
    return bool(THEMES.get(key, THEMES["light"]).get("dark", False))


def is_glass_theme(name=None):
    key = name or _THEME
    return bool(THEMES.get(key, THEMES["light"]).get("glass", False))


def next_theme(name=None):
    cur = name or _THEME
    try:
        idx = THEME_ORDER.index(cur)
    except ValueError:
        return THEME_ORDER[0]
    return THEME_ORDER[(idx + 1) % len(THEME_ORDER)]


@functools.lru_cache(maxsize=256)
def _palette_cached(key, accent_hex, glass_opacity):
    base = THEMES.get(key, THEMES["light"])
    out = dict(base)
    ap = _accent_palette_cached(bool(base.get("dark", False)), accent_hex)
    out["accent"] = ap["chart_hl"]
    out["accent_solid"] = ap["solid"]
    out["chart_bar"] = ap["chart_bar"]
    out["chart_hl"] = ap["chart_hl"]
    out["heat_low"] = ap["heat_low"]
    out["heat_high"] = ap["heat_high"]
    if not base.get("glass"):
        out["border"] = ap["border"]
        out["sep"] = (ap["border"][0], ap["border"][1], ap["border"][2], 135)
        out["shadow"] = (ap["solid"][0], ap["solid"][1], ap["solid"][2], 9 if base.get("dark") else 4)
    if base.get("glass"):
        pct = glass_opacity + (2 if key == "glass_light" and glass_opacity >= 20 else 0)
        out["card_alpha"] = max(10, min(242, int(round(255.0 * pct / 100.0))))
    return out


_LAST_PAL_KEY = None
_LAST_PAL_VAL = None


def palette(name=None):
    global _LAST_PAL_KEY, _LAST_PAL_VAL
    key = name or _THEME
    k = (key, _ACCENT_COLOR, _GLASS_OPACITY)
    if k == _LAST_PAL_KEY:
        return _LAST_PAL_VAL
    val = _palette_cached(key, _ACCENT_COLOR, _GLASS_OPACITY)
    _LAST_PAL_KEY = k
    _LAST_PAL_VAL = val
    return val


def provider_rgb(kind):
    return PROVIDER_RGB.get(str(kind or "").lower(), PROVIDER_RGB["other"])


def remain_rgb(remain):
    """剩得多是绿的，快没了是红的。"""
    if remain is None:
        return (190, 180, 186)
    if remain > 50:
        return GOOD
    if remain > 20:
        return WARN
    return BAD


def menu_qss(name=None):
    """统一的主题适配 QMenu 样式（含深色/浅色/玻璃主题与禁用态清晰对比度）。"""
    t = name or _THEME
    if t == "glass_dark":
        return (
            "QMenu { background: rgba(18, 24, 38, 232); color: rgb(246, 250, 255); "
            "border: 1px solid rgba(255, 255, 255, 68); border-radius: 11px; padding: 5px; }"
            "QMenu::item { padding: 6px 14px; border-radius: 7px; }"
            "QMenu::item:selected { background: rgba(108, 190, 255, 68); color: white; }"
            "QMenu::item:disabled { color: rgb(146, 160, 184); }"
            "QMenu::separator { height: 1px; background: rgba(255, 255, 255, 36); margin: 4px 10px; }"
        )
    if t == "glass_light":
        return (
            "QMenu { background: rgba(246, 250, 255, 240); color: rgb(20, 28, 42); "
            "border: 1px solid rgba(130, 152, 188, 128); border-radius: 11px; padding: 5px; }"
            "QMenu::item { padding: 6px 14px; border-radius: 7px; }"
            "QMenu::item:selected { background: rgba(10, 122, 255, 42); color: rgb(10, 102, 224); }"
            "QMenu::item:disabled { color: rgb(120, 134, 156); }"
            "QMenu::separator { height: 1px; background: rgba(120, 142, 178, 72); margin: 4px 10px; }"
        )
    if t == "dark":
        return (
            "QMenu { background: rgb(32, 26, 38); color: rgb(245, 236, 242); "
            "border: 1px solid rgb(138, 86, 114); border-radius: 10px; padding: 5px; }"
            "QMenu::item { padding: 6px 14px; border-radius: 6px; }"
            "QMenu::item:selected { background: rgb(72, 40, 60); color: rgb(252, 156, 198); }"
            "QMenu::item:disabled { color: rgb(148, 126, 142); }"
            "QMenu::separator { height: 1px; background: rgb(92, 62, 80); margin: 4px 10px; }"
        )
    return (
        "QMenu { background: rgb(255, 252, 254); color: rgb(72, 56, 66); "
        "border: 1px solid rgb(232, 164, 191); border-radius: 10px; padding: 5px; }"
        "QMenu::item { padding: 6px 14px; border-radius: 6px; }"
        "QMenu::item:selected { background: rgb(252, 230, 240); color: rgb(214, 92, 140); }"
        "QMenu::item:disabled { color: rgb(156, 134, 146); }"
        "QMenu::separator { height: 1px; background: rgb(242, 212, 226); margin: 4px 10px; }"
    )


def style_menu(menu, name=None):
    """递归给 QMenu 及其所有子菜单应用统一主题样式。"""
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QMenu
    qss = menu_qss(name)
    menu.setStyleSheet(qss)
    menu.setAttribute(Qt.WA_TranslucentBackground, True)
    menu.setWindowFlags(menu.windowFlags() | Qt.FramelessWindowHint | Qt.NoDropShadowWindowHint)
    for sub in menu.findChildren(QMenu):
        sub.setStyleSheet(qss)
        sub.setAttribute(Qt.WA_TranslucentBackground, True)
        sub.setWindowFlags(sub.windowFlags() | Qt.FramelessWindowHint | Qt.NoDropShadowWindowHint)

