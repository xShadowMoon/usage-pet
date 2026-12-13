# -*- coding: utf-8 -*-
"""外部通知分发（Webhook：飞书 / 企业微信 / 钉钉 / Discord / Slack / 通用 JSON）与各平台官方用量/账单直达链接。"""

import json
import threading
import urllib.error
import urllib.request
from urllib.parse import urlparse

from .common import APP_NAME, APP_VERSION, make_url_opener

BILLING_URLS = {
    "claude": "https://claude.ai/settings/usage",
    "codex": "https://chatgpt.com/codex/settings/usage",
    "openai": "https://platform.openai.com/usage",
    "antigravity": "https://aistudio.google.com/usage",
    "gemini": "https://aistudio.google.com/usage",
    "deepseek": "https://platform.deepseek.com/usage",
    "copilot": "https://github.com/settings/copilot",
    "cursor": "https://www.cursor.com/settings",
    "openrouter": "https://openrouter.ai/credits",
    "siliconflow": "https://cloud.siliconflow.cn/account/ak",
    "kimi": "https://platform.moonshot.cn/console/account",
    "moonshot": "https://platform.moonshot.cn/console/account",
    "zhipu": "https://open.bigmodel.cn/finance-center/overview",
    "minimax": "https://platform.minimaxi.com/user-center/payment/balance",
}


def billing_url_for(kind, name="", custom_url=""):
    """根据平台类型或名称返回对应的官方额度/账单网页链接；自定义中转站回退到其域名首页。"""
    k = str(kind or "").strip().lower()
    if k in BILLING_URLS:
        return BILLING_URLS[k]
    low = str(name or "").strip().lower()
    for key, url in BILLING_URLS.items():
        if key in low:
            return url
    if "硅基" in low:
        return BILLING_URLS["siliconflow"]
    if "智谱" in low or "glm" in low:
        return BILLING_URLS["zhipu"]
    cu = str(custom_url or "").strip()
    if cu.lower().startswith(("http://", "https://")):
        parsed = urlparse(cu)
        if parsed.scheme and parsed.netloc:
            return f"{parsed.scheme}://{parsed.netloc}/"
    return ""


def build_webhook_payload(url, title, message, event=""):
    """按 Webhook 域名自动适配飞书 / 企业微信 / 钉钉 / Discord / Slack / 通用 JSON 格式。"""
    low = str(url or "").lower()
    title_s = str(title or APP_NAME).strip()
    msg_s = str(message or "").strip()
    combined = f"{title_s}\n{msg_s}" if msg_s else title_s

    if "open.feishu.cn" in low or "open.larksuite.com" in low:
        return {"msg_type": "text", "content": {"text": combined}}
    if "qyapi.weixin.qq.com" in low or "oapi.dingtalk.com" in low:
        return {"msgtype": "text", "text": {"content": combined}}
    if "discord.com/api/webhooks" in low or "discordapp.com/api/webhooks" in low:
        return {"content": f"**{title_s}**\n{msg_s}" if msg_s else f"**{title_s}**"}
    if "hooks.slack.com" in low:
        return {"text": f"*{title_s}*\n{msg_s}" if msg_s else f"*{title_s}*"}
    return {
        "app": APP_NAME,
        "version": APP_VERSION,
        "event": str(event or "notify"),
        "title": title_s,
        "message": msg_s,
        "text": combined,
    }


def send_webhook(url, title, message, event="", timeout=8, opener=None):
    """同步发送一条 Webhook 通知，返回 (ok, detail)。"""
    target = str(url or "").strip()
    if not target:
        return False, "未填写 Webhook 地址"
    if not target.lower().startswith(("https://", "http://")):
        return False, "Webhook 地址需以 https:// 或 http:// 开头"
    payload = build_webhook_payload(target, title, message, event=event)
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        target,
        data=body,
        method="POST",
        headers={
            "Content-Type": "application/json; charset=utf-8",
            "User-Agent": f"UsagePet/{APP_VERSION}",
        },
    )
    op = opener or make_url_opener()
    open_fn = op.open if hasattr(op, "open") else op
    try:
        with open_fn(req, timeout=timeout) as resp:
            code = int(getattr(resp, "status", 200) or 200)
            raw_body = b""
            try:
                raw_body = resp.read(4096) or b""
            except Exception:
                pass
            if 200 <= code < 300:
                if raw_body:
                    try:
                        parsed = json.loads(raw_body.decode("utf-8", "ignore"))
                    except ValueError:
                        parsed = None
                    if isinstance(parsed, dict):
                        errcode = parsed.get("errcode")
                        if isinstance(errcode, (int, float)) and not isinstance(errcode, bool) and errcode != 0:
                            errmsg = str(parsed.get("errmsg") or f"errcode={errcode}")
                            return False, f"平台拒绝：{errmsg}"
                        bcode = parsed.get("code")
                        if isinstance(bcode, (int, float)) and not isinstance(bcode, bool) and bcode != 0:
                            bmsg = str(parsed.get("msg") or parsed.get("message") or f"code={bcode}")
                            return False, f"平台拒绝：{bmsg}"
                return True, f"推送成功（HTTP {code}）"
            return False, f"服务端返回 HTTP {code}"
    except urllib.error.HTTPError as err:
        return False, f"HTTP {err.code}: {err.reason}"
    except Exception as err:
        return False, f"网络错误：{err}"


def dispatch_webhook_async(url, title, message, event="", on_done=None, timeout=8):
    """后台线程异步发送 Webhook，绝不阻塞桌宠或 UI 主线程。"""
    target = str(url or "").strip()
    if not target:
        return None

    def _run():
        ok, detail = send_webhook(target, title, message, event=event, timeout=timeout)
        if callable(on_done):
            try:
                on_done(ok, detail)
            except Exception:
                pass

    t = threading.Thread(target=_run, daemon=True, name="usage-pet-webhook")
    t.start()
    return t
