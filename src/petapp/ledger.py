# -*- coding: utf-8 -*-
"""隐私安全的本地滚动事件流水账（Hook 侧 + 桌宠侧双流水账）。

铁律：
- 仅记录白名单元数据：时间、来源、事件名、工具名、6 位会话哈希、处理结果、短原因码。
- 绝不记录 prompt、工具参数/结果、AI 回复、文件路径、工作目录或任何密钥。
- 每个流最多保留 200 条（超 240 条自动原子截断），任何 I/O 异常静默忽略，绝不拖慢或影响 Hook/GUI。
"""

import datetime
import hashlib
import json
import os
import tempfile
import threading
import time

from . import common

LEDGER_KEEP = 200
LEDGER_MAX = 240
VALID_STREAMS = ("hook", "pet")
DIAG_CATEGORIES = (
    ("all", "全部诊断（完整）"),
    ("action", "AI 干活没反应"),
    ("quota", "额度 / 余额不对"),
    ("display", "桌宠不见了 / 显示异常"),
)

_LOCK = threading.Lock()


def events_dir(base_dir=None):
    root = base_dir if base_dir is not None else common.DATA_DIR
    return os.path.join(root, "events")


def ledger_path(stream, base_dir=None):
    name = str(stream or "pet").strip().lower()
    if name not in VALID_STREAMS:
        name = "pet"
    return os.path.join(events_dir(base_dir), f"{name}.jsonl")


def hash_session(session_id):
    """将会话 ID 折叠为 6 位不可逆十六进制哈希，仅用于区分会话。"""
    s = str(session_id or "").strip()
    if not s:
        return ""
    return hashlib.sha256(s.encode("utf-8", errors="ignore")).hexdigest()[:6]


def _safe_token(val, max_len=48):
    s = str(val or "").replace("\r", " ").replace("\n", " ").strip()
    if len(s) > max_len:
        s = s[: max_len - 1] + "…"
    return s


def record(stream, *, src="", ev="", tool="", sid="", result="", detail="", ts=None, base_dir=None):
    """追加一条脱敏事件记录（非阻塞 best-effort，永不抛异常）。"""
    try:
        path = ledger_path(stream, base_dir=base_dir)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        entry = {
            "t": round(time.time() if ts is None else float(ts), 2),
            "src": _safe_token(src, 24),
            "ev": _safe_token(ev, 40),
            "tool": _safe_token(tool, 40),
            "sid": hash_session(sid),
            "result": _safe_token(result, 24),
            "detail": _safe_token(detail, 64),
        }
        line = json.dumps(entry, ensure_ascii=False, separators=(",", ":"))
        with _LOCK:
            with open(path, "a", encoding="utf-8") as fh:
                fh.write(line + "\n")
            try:
                with open(path, "r", encoding="utf-8", errors="replace") as fh:
                    rows = fh.read().splitlines()
                if len(rows) > LEDGER_MAX:
                    kept = rows[-LEDGER_KEEP:]
                    fd, tmp = tempfile.mkstemp(prefix=".tmp_ledger_", suffix=".jsonl", dir=os.path.dirname(path))
                    try:
                        with os.fdopen(fd, "w", encoding="utf-8") as tfh:
                            tfh.write("\n".join(kept) + "\n")
                        os.replace(tmp, path)
                    except Exception:
                        try:
                            os.unlink(tmp)
                        except OSError:
                            pass
            except Exception:
                pass
        return entry
    except Exception:
        return None


def read_recent(stream, limit=40, base_dir=None):
    """读取最近 limit 条记录，返回字典列表（旧到新）。"""
    path = ledger_path(stream, base_dir=base_dir)
    if not os.path.isfile(path):
        return []
    try:
        with _LOCK:
            with open(path, "r", encoding="utf-8", errors="replace") as fh:
                rows = fh.read().splitlines()
    except Exception:
        return []
    out = []
    for raw in rows[-max(1, int(limit or 40)):]:
        try:
            obj = json.loads(raw)
            if isinstance(obj, dict):
                out.append(obj)
        except ValueError:
            continue
    return out


def format_lines(stream, limit=25, base_dir=None):
    """将最近事件格式化为紧凑易读的单行摘要，供诊断报告附带。"""
    entries = read_recent(stream, limit=limit, base_dir=base_dir)
    lines = []
    for e in entries:
        try:
            t_str = datetime.datetime.fromtimestamp(float(e.get("t") or 0)).strftime("%H:%M:%S")
        except Exception:
            t_str = "--:--:--"
        parts = [t_str]
        if e.get("src"):
            parts.append(str(e["src"]))
        if e.get("ev"):
            parts.append(str(e["ev"]))
        if e.get("tool"):
            parts.append(f"tool={e['tool']}")
        if e.get("sid"):
            parts.append(f"#{e['sid']}")
        if e.get("result"):
            parts.append(f"->{e['result']}")
        if e.get("detail"):
            parts.append(f"({e['detail']})")
        lines.append("  " + " ".join(parts))
    return lines
