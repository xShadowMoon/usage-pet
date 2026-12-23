# -*- coding: utf-8 -*-
"""自定义接口：填一个网址、几行请求头和一个 JSON 路径（比如 data.balance），就能把那个数字放到额度条上。

网址和请求头里常有密钥，所以整份接口设置存在密钥库里（凭据管理器 / data/），设置里只记名字、路径和单位。
"""

import ast
import re

from . import PollingProvider, ProviderError, clean_api_key, http_json, register

MODES = {"balance": "余额", "used": "已用百分比", "remaining": "剩余百分比"}
METHODS = ("GET", "POST")
_PLACEHOLDER_KEYS = {"sk-...", "sk-or-...", "你的访问令牌", "..."}

PRESETS = (
    ("custom", "自定义空白模板", {}),
    ("openrouter", "OpenRouter 剩余余额", {
        "name": "OpenRouter",
        "method": "GET",
        "url": "https://openrouter.ai/api/v1/credits",
        "headers": "Authorization: Bearer sk-or-...",
        "body": "",
        "path": "data.total_credits - data.total_usage",
        "unit": "USD",
        "mode": "balance",
        "reset_path": "",
        "full": 50.0,
    }),
    ("newapi", "NewAPI / OneAPI 余额（美元）", {
        "name": "中转站",
        "method": "GET",
        "url": "https://你的中转站域名/api/user/self",
        "headers": "Authorization: Bearer 你的访问令牌",
        "body": "",
        "path": "data.quota / 500000",
        "unit": "USD",
        "mode": "balance",
        "reset_path": "",
        "full": 50.0,
    }),
    ("siliconflow", "硅基流动余额", {
        "name": "硅基流动",
        "method": "GET",
        "url": "https://api.siliconflow.cn/v1/user/info",
        "headers": "Authorization: Bearer sk-...",
        "body": "",
        "path": "data.totalBalance",
        "unit": "CNY",
        "mode": "balance",
        "reset_path": "",
        "full": 100.0,
    }),
    ("kimi", "Moonshot / Kimi 余额", {
        "name": "Kimi",
        "method": "GET",
        "url": "https://api.moonshot.cn/v1/users/me/balance",
        "headers": "Authorization: Bearer sk-...",
        "body": "",
        "path": "data.available_balance",
        "unit": "CNY",
        "mode": "balance",
        "reset_path": "",
        "full": 100.0,
    }),
    ("relay_grants", "通用 OpenAI 中转余额", {
        "name": "API 中转",
        "method": "GET",
        "url": "https://你的中转站域名/v1/dashboard/billing/credit_grants",
        "headers": "Authorization: Bearer sk-...",
        "body": "",
        "path": "total_available",
        "unit": "USD",
        "mode": "balance",
        "reset_path": "",
        "full": 50.0,
    }),
    ("zhipu", "智谱 GLM 余额（待核实）", {
        "name": "智谱 GLM",
        "method": "GET",
        "url": "https://open.bigmodel.cn/api/biz/account/query-customer-account-report",
        "headers": "Authorization: Bearer sk-...",
        "body": "",
        "path": "data.availableBalance",
        "unit": "CNY",
        "mode": "balance",
        "reset_path": "",
        "full": 100.0,
    }),
    ("minimax", "MiniMax 余额（待核实）", {
        "name": "MiniMax",
        "method": "GET",
        "url": "https://api.minimaxi.com/account/query_balance",
        "headers": "Authorization: Bearer sk-...",
        "body": "",
        "path": "available_amount",
        "unit": "CNY",
        "mode": "balance",
        "reset_path": "",
        "full": 100.0,
    }),
    ("newapi_cny", "NewAPI / OneAPI 余额（人民币）", {
        "name": "中转站(CNY)",
        "method": "GET",
        "url": "https://你的中转站域名/api/user/self",
        "headers": "Authorization: Bearer 你的访问令牌",
        "body": "",
        "path": "data.quota / 500000",
        "unit": "CNY",
        "mode": "balance",
        "reset_path": "",
        "full": 100.0,
    }),
    ("deepseek_extra", "DeepSeek 备用账号余额", {
        "name": "DeepSeek #2",
        "method": "GET",
        "url": "https://api.deepseek.com/user/balance",
        "headers": "Authorization: Bearer sk-...",
        "body": "",
        "path": "balance_infos[0].total_balance",
        "unit": "CNY",
        "mode": "balance",
        "reset_path": "",
        "full": 100.0,
    }),
    ("openai_sub", "OpenAI / 兼容站月度额度", {
        "name": "OpenAI 兼容",
        "method": "GET",
        "url": "https://你的中转站域名/v1/dashboard/billing/subscription",
        "headers": "Authorization: Bearer sk-...",
        "body": "",
        "path": "hard_limit_usd",
        "unit": "USD",
        "mode": "balance",
        "reset_path": "",
        "full": 50.0,
    }),
)


import functools as _functools

_PATH_SPLIT_RE = re.compile(r"\.|\[(\d+)\]")


@_functools.lru_cache(maxsize=512)
def _split_json_path(raw_path):
    parts = [p for p in _PATH_SPLIT_RE.split(raw_path) if p not in (None, "")]
    out = []
    for p in parts:
        out.append((p, int(p) if p.isdigit() else None))
    return tuple(out)


def json_path(data, path):
    """按 "data.balance"、"data.items[0].left"、"data.items.0.left" 取值；取不到抛 ProviderError（附可用字段提示）。"""
    cur = data
    raw = str(path or "").strip()
    parts = _split_json_path(raw) if raw else ()
    if not parts:
        raise ProviderError("parse", "JSON 路径是空的")
    for part, idx in parts:
        if isinstance(cur, list):
            if idx is None or idx >= len(cur):
                raise ProviderError("parse", f"JSON 路径里的 [{part}] 越界（列表长度 {len(cur)}）")
            cur = cur[idx]
        elif isinstance(cur, dict) and part in cur:
            cur = cur[part]
        else:
            hint = ""
            if isinstance(cur, dict) and cur:
                keys = ", ".join(str(k) for k in list(cur.keys())[:6])
                hint = f"（可用字段：{keys}）"
            raise ProviderError("parse", f"JSON 路径里的 {part} 找不到{hint}")
    return cur


def diagnose_custom_error(exc):
    """将自定义接口测试/拉取异常转成明确易懂的排障建议（区分密钥、路径、地址与代理网络）。"""
    kind = getattr(exc, "kind", "") if isinstance(exc, ProviderError) else ""
    msg = str(exc or "").strip()
    if kind == "nokey":
        return f"配置未完成：{msg}"
    if kind == "key" or "401" in msg or "403" in msg:
        return f"认证失败：{msg}。请检查 API Key 是否有效、是否填错前缀或缺少自定义请求头。"
    if "404" in msg:
        return f"接口地址不存在（404）：请核对中转站域名与接口路径。"
    if kind == "net":
        return f"网络连接失败：{msg}。请检查网络连通性或前往「设置 → 代理」填写 HTTP/SOCKS 代理。"
    if kind == "parse":
        return f"字段解析失败：{msg}。接口已连通，请按提示修正「数值路径」。"
    if kind == "rate":
        return f"请求过于频繁（429）：请稍后再试。"
    return msg or "接口测试失败"


def to_number(value):
    import math
    if isinstance(value, bool):
        raise ProviderError("parse", "路径指到的不是数字")
    if isinstance(value, (int, float)):
        num = float(value)
    else:
        try:
            num = float(str(value).replace(",", "").strip().lstrip("$¥￥"))
        except (TypeError, ValueError):
            raise ProviderError("parse", "路径指到的不是数字")
    if not math.isfinite(num):
        raise ProviderError("parse", "路径指到的不是有效数字")
    return num


_PATH_TOKEN_RE = re.compile(r"(?<![0-9A-Za-z_])[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z0-9_]+|\[\d+\])*")


@_functools.lru_cache(maxsize=256)
def _compile_path_expr(raw):
    """编译并校验安全四则算术 AST（缓存后重复求值零正则/零 ast.parse 开销）。"""
    tokens = []

    def _replace_path(match):
        tok = match.group(0)
        key = f"__v{len(tokens)}"
        tokens.append((key, tok))
        return key

    rewritten = _PATH_TOKEN_RE.sub(_replace_path, raw)
    try:
        tree = ast.parse(rewritten, mode="eval")
    except SyntaxError:
        raise ProviderError("parse", f"路径或表达式格式不正确：{raw}")

    valid_names = {k for k, _ in tokens}

    def _validate(node):
        if isinstance(node, ast.Expression):
            return _validate(node.body)
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
            return ("const", float(node.value))
        if isinstance(node, ast.Name) and node.id in valid_names:
            return ("var", int(node.id[3:]))
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
            return ("uadd" if isinstance(node.op, ast.UAdd) else "usub", _validate(node.operand))
        if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Add, ast.Sub, ast.Mult, ast.Div)):
            op = (
                "add" if isinstance(node.op, ast.Add) else
                "sub" if isinstance(node.op, ast.Sub) else
                "mul" if isinstance(node.op, ast.Mult) else "div"
            )
            return (op, _validate(node.left), _validate(node.right))
        raise ProviderError("parse", f"表达式仅支持字段路径与 + - * / 运算：{raw}")

    ir = _validate(tree)
    return tuple(tok for _, tok in tokens), ir


def _exec_ir(node, vals):
    op = node[0]
    if op == "const":
        return node[1]
    if op == "var":
        return vals[node[1]]
    if op == "uadd":
        return _exec_ir(node[1], vals)
    if op == "usub":
        return -_exec_ir(node[1], vals)
    left = _exec_ir(node[1], vals)
    right = _exec_ir(node[2], vals)
    if op == "add":
        return left + right
    if op == "sub":
        return left - right
    if op == "mul":
        return left * right
    if right == 0.0:
        raise ProviderError("parse", "表达式除数为 0")
    return left / right


def eval_path_expr(data, expr):
    """支持纯 JSON 路径（如 data.balance）或安全四则算术表达式（如 data.total_credits - data.total_usage、data.quota / 500000）。"""
    raw = str(expr or "").strip()
    if not raw:
        raise ProviderError("parse", "JSON 路径是空的")
    # 1. 优先尝试直接按单路径取值（兼容字段名本身带连字符等情况）
    if not any(ch in raw for ch in "+*/() "):
        try:
            return to_number(json_path(data, raw))
        except ProviderError:
            if "-" not in raw:
                raise
    # 2. 缓存编译后的安全 IR 树求值
    paths, ir = _compile_path_expr(raw)
    vals = [to_number(json_path(data, tok)) for tok in paths]
    return float(_exec_ir(ir, vals))


def parse_headers(text):
    """"名字: 值" 一行一个 -> dict。"""
    out = {}
    for line in str(text or "").splitlines():
        name, sep, val = line.partition(":")
        if sep and name.strip():
            out[name.strip()] = val.strip()
    return out


def format_headers(headers):
    return "\n".join(f"{k}: {v}" for k, v in (headers or {}).items())


def extract_bearer_key(headers):
    """从请求头字典或文本里提取真实 Bearer 密钥（忽略预设占位符）。"""
    hdrs = parse_headers(headers) if isinstance(headers, str) else dict(headers or {})
    for k, v in hdrs.items():
        if k.lower() == "authorization":
            token = clean_api_key(v)
            if token and token not in _PLACEHOLDER_KEYS and not token.endswith("..."):
                return token
    return ""


def apply_bearer_key(headers, raw_key):
    """将用户单独输入的 API Key 写入请求头的 Authorization: Bearer 项（保留其它头）。"""
    hdrs = parse_headers(headers) if isinstance(headers, str) else dict(headers or {})
    key = clean_api_key(raw_key)
    if not key:
        return hdrs
    auth_key = next((k for k in hdrs if k.lower() == "authorization"), "Authorization")
    hdrs[auth_key] = f"Bearer {key}"
    return hdrs


def _refusal(data):
    """有的接口出错也回 200，错误写在正文里（智谱 code 401、MiniMax base_resp）。是的话返回 ProviderError。"""
    if not isinstance(data, dict):
        return None
    base = data.get("base_resp")
    if isinstance(base, dict) and base.get("status_code"):
        code, msg = base["status_code"], base.get("status_msg")
    elif data.get("code") not in (None, 0, 200, "0", "200", "") or data.get("success") is False:
        code, msg = data.get("code"), data.get("msg") or data.get("message")
    else:
        return None
    bad_key = str(code) in ("401", "403", "1004", "2049")
    said = f"：{str(msg).strip()[:80]}" if msg else ""
    return ProviderError("key" if bad_key else "server", f"接口{'不认这个密钥' if bad_key else '没给数据'}（{code}）{said}")


def fetch_custom_window(url, headers, path, mode="balance", unit="", reset_path="",
                        full=0.0, method="GET", body="", opener=None):
    """执行一次自定义接口拉取并返回标准窗口 dict。供 CustomProvider 和界面测试复用。"""
    url = str(url or "").strip()
    if not url:
        raise ProviderError("nokey", "还没填接口网址")
    if not url.lower().startswith(("https://", "http://")):
        raise ProviderError("parse", "网址要以 https:// 开头")
    verb = str(method or "GET").upper()
    if verb not in METHODS:
        verb = "GET"
    payload = None
    if verb == "POST":
        raw_body = str(body or "").strip()
        payload = raw_body if raw_body else "{}"
    data = http_json(url, headers, opener=opener, method=verb, data=payload)
    try:
        val = eval_path_expr(data, path)
    except ProviderError as err:
        raise (_refusal(data) or err) from None
    mode = mode if mode in MODES else "balance"
    win = {"key": "value", "label": {"balance": "余额", "used": "已用", "remaining": "剩余"}[mode],
           "unit": unit}
    if mode == "used":
        win["used"] = max(0.0, min(100.0, val))
        win["unit"] = "%"
    elif mode == "remaining":
        win["used"] = max(0.0, min(100.0, 100.0 - val))
        win["unit"] = "%"
    else:
        full_val = float(full or 0)
        win["balance"] = val
        win["frac"] = max(0.0, min(1.0, val / full_val)) if full_val > 0 else (1.0 if val > 0 else 0.0)
    if reset_path:
        try:
            from ..common import parse_iso
            raw = json_path(data, reset_path)
            ts = None
            if isinstance(raw, bool):
                ts = None
            elif isinstance(raw, (int, float)):
                ts = float(raw)
            elif raw is not None:
                s = str(raw).strip()
                try:
                    ts = float(s)
                except ValueError:
                    ts = parse_iso(s)
            if ts and ts > 1e11:
                ts /= 1000.0
            if ts and ts > 0:
                win["resets_at"] = ts
        except ProviderError:
            pass
    return win


class CustomProvider(PollingProvider):
    kind = "custom"
    icon = "▣"
    panel = "providers"

    def __init__(self, pid, name, secrets, path="", unit="", mode="balance", reset_path="",
                 full=0.0, method="GET", opener=None):
        super().__init__(pid, name)
        self.secrets = secrets
        self.path = path
        self.unit = unit
        self.mode = mode if mode in MODES else "balance"
        self.reset_path = reset_path
        self.full = float(full or 0)
        self.method = str(method or "GET").upper()
        self.opener = opener

    def endpoint(self):
        conf = self.secrets.get_json("custom_" + self.pid, {}) if self.secrets is not None else {}
        conf = conf or {}
        return conf.get("url") or "", conf.get("headers") or {}, conf.get("body") or ""

    def fetch(self):
        url, headers, body = self.endpoint()
        win = fetch_custom_window(
            url, headers, self.path, mode=self.mode, unit=self.unit,
            reset_path=self.reset_path, full=self.full, method=self.method,
            body=body, opener=self.opener,
        )
        return [win]


@register("custom")
def make(ctx, conf):
    p = CustomProvider(
        conf["id"], conf.get("name") or "自定义", ctx.secrets, conf.get("path", ""),
        conf.get("unit", ""), conf.get("mode", "balance"), conf.get("reset_path", ""),
        conf.get("full", 0), conf.get("method", "GET"),
    )
    if ctx.settings is not None:
        p.apply_alert_settings(ctx.settings)
    return p
