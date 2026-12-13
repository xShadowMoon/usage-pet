# -*- coding: utf-8 -*-
"""显示 Claude 终端状态栏并同步额度数据。

Claude Code 每次刷新状态栏，都会把这个会话的数据（模型、上下文用了多少、官方的额度百分比……）
从 stdin 交给这个脚本。这里做两件事：
1. 顺手把数据转给桌宠，她的额度血条就能用上最新的官方数字；
2. 打印一行简短的状态，显示在终端底部。桌宠没开也照常打印。

用法（install_hooks.py 会帮你写进设置）：
    python claude-pet-statusline.py [端口]
"""

import json
import sys
import time
import urllib.request


def _parse_reset_ts(raw):
    if raw is None or isinstance(raw, bool):
        return 0.0
    if isinstance(raw, (int, float)):
        ts = float(raw)
        return ts / 1000.0 if ts > 2e10 else ts
    s = str(raw).strip()
    if not s:
        return 0.0
    try:
        ts = float(s)
        return ts / 1000.0 if ts > 2e10 else ts
    except ValueError:
        pass
    try:
        import datetime
        return datetime.datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp()
    except ValueError:
        return 0.0


def main():
    port = 47828
    if len(sys.argv) > 1:
        try:
            port = int(sys.argv[1])
        except ValueError:
            pass
    raw = sys.stdin.buffer.read()
    try:
        data = json.loads(raw.decode("utf-8") or "{}")
    except Exception:
        data = {}
    if not isinstance(data, dict):
        data = {}

    try:
        req = urllib.request.Request(f"http://127.0.0.1:{port}/statusline", data=raw,
                                     headers={"Content-Type": "application/json"})
        urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req, timeout=0.4).read()
    except Exception:
        pass

    parts = []
    model_obj = data.get("model")
    model = model_obj.get("display_name") if isinstance(model_obj, dict) else None
    if model:
        parts.append(str(model))
    ctx_obj = data.get("context_window")
    ctx = ctx_obj.get("used_percentage") if isinstance(ctx_obj, dict) else None
    if ctx is not None:
        try:
            parts.append(f"上下文 {float(ctx):.0f}%")
        except (TypeError, ValueError):
            pass
    limits = data.get("rate_limits")
    if not isinstance(limits, dict):
        limits = {}
    five = limits.get("five_hour")
    if isinstance(five, dict) and five.get("used_percentage") is not None:
        try:
            text = f"5h {float(five['used_percentage']):.0f}%"
            reset_ts = _parse_reset_ts(five.get("resets_at"))
            left = reset_ts - time.time() if reset_ts else 0.0
            if left > 0:
                text += f"（{int(left // 3600)}:{int(left % 3600 // 60):02d} 后重置）"
            parts.append(text)
        except (TypeError, ValueError):
            pass
    week = limits.get("seven_day")
    if isinstance(week, dict) and week.get("used_percentage") is not None:
        try:
            parts.append(f"本周 {float(week['used_percentage']):.0f}%")
        except (TypeError, ValueError):
            pass
    cost_obj = data.get("cost")
    cost = cost_obj.get("total_cost_usd") if isinstance(cost_obj, dict) else None
    if cost:
        try:
            parts.append(f"本会话 ≈${float(cost):.2f}")
        except (TypeError, ValueError):
            pass
    sys.stdout.buffer.write(" · ".join(parts).encode("utf-8"))


if __name__ == "__main__":
    main()
