# -*- coding: utf-8 -*-
"""配置与自定义皮肤一键备份/恢复（纯标准库 zipfile，支持脱敏导出与防路径穿越校验）。"""

import json
import os
import posixpath
import re
import time
import zipfile

from .common import APP_VERSION, ASSET_DIR, DATA_DIR

_SECRET_DATA_FILES = {
    "sync_secret.txt",
    "secrets.json",
    "secrets.bin",
    "antigravity_token.json",
    "token_cache.json",
    "oauth_tokens.json",
}
_SKIP_DATA_DIRS = {"updates", "__pycache__", "tmp"}
_SKIP_DATA_EXTS = (".log", ".tmp", ".lock", ".bak")
_URL_CRED_RE = re.compile(r"([a-zA-Z][a-zA-Z0-9+.-]*://)([^/@\s]+)@")
_SECRET_SETTING_KEYS = ("webhook_url", "sync_secret", "api_key", "apikey", "token", "secret", "password")


def _is_safe_arcname(name):
    if not name or "\x00" in name or "\\" in name or name.startswith("/") or name.startswith("~"):
        return False
    if ":" in name.split("/")[0]:
        return False
    norm = posixpath.normpath(name)
    if norm in (".", "..") or norm.startswith("../") or norm.startswith("/"):
        return False
    return norm == name.rstrip("/")


def _redact_url(val):
    return _URL_CRED_RE.sub(r"\1***@", str(val or ""))


_KNOWN_SECRET_KEYS = ("deepseek_api_key", "copilot_token", "antigravity_oauth")


def _collect_secret_keys(settings_dict=None, secret_store=None):
    keys = list(_KNOWN_SECRET_KEYS)
    seen = set(keys)
    raw_provs = (settings_dict or {}).get("providers")
    provs = []
    if isinstance(raw_provs, str) and raw_provs.strip():
        try:
            parsed = json.loads(raw_provs)
            if isinstance(parsed, list):
                provs = parsed
        except ValueError:
            provs = []
    elif isinstance(raw_provs, list):
        provs = raw_provs
    for item in provs:
        if isinstance(item, dict) and item.get("kind") == "custom" and item.get("id"):
            ck = "custom_" + str(item["id"])
            if ck not in seen:
                seen.add(ck)
                keys.append(ck)
    # 兜底文件库中若还有额外自定义键，也一并纳入
    fb = getattr(secret_store, "fallback", None)
    if fb is not None and hasattr(fb, "_all"):
        try:
            for k in (fb._all() or {}):
                if isinstance(k, str) and k not in seen:
                    seen.add(k)
                    keys.append(k)
        except Exception:
            pass
    return keys


def _sanitize_settings(settings_dict, include_secrets=False):
    out = {}
    for k, v in (settings_dict or {}).items():
        if not isinstance(k, str):
            continue
        if isinstance(v, (str, int, float, bool)) or v is None:
            val = v
        elif isinstance(v, (list, tuple)):
            val = [x for x in v if isinstance(x, (str, int, float, bool))]
        else:
            continue
        if not include_secrets and isinstance(val, str):
            lk = k.lower()
            if lk == "webhook_url" or any(tok in lk for tok in ("secret", "token", "password", "api_key", "apikey")):
                val = ""
            elif "://" in val:
                val = _redact_url(val)
        out[k] = val
    return out


def export_backup(
    dest_zip,
    data_dir=DATA_DIR,
    asset_dir=ASSET_DIR,
    settings_dict=None,
    include_secrets=False,
    secret_store=None,
):
    """把设置、data 配置与 assets/skins 自定义皮肤打包成单个 .zip 备份文件。"""
    dest_zip = os.path.abspath(str(dest_zip))
    os.makedirs(os.path.dirname(dest_zip) or ".", exist_ok=True)
    data_files = []
    skin_files = []
    skin_names = set()
    secrets_count = 0

    with zipfile.ZipFile(dest_zip, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        # 1. QSettings 导出
        clean_settings = _sanitize_settings(settings_dict, include_secrets=include_secrets)
        if clean_settings:
            zf.writestr("settings.json", json.dumps(clean_settings, ensure_ascii=False, indent=2))

        # 1.5 若勾选包含敏感信息且传入 secret_store，把系统凭据管理器/兜底密钥一并导出
        if include_secrets and secret_store is not None:
            exported_secrets = {}
            for sk in _collect_secret_keys(settings_dict, secret_store):
                try:
                    val = secret_store.get(sk)
                except Exception:
                    val = None
                if val:
                    exported_secrets[sk] = val
            if exported_secrets:
                secrets_count = len(exported_secrets)
                zf.writestr("secrets_export.json", json.dumps(exported_secrets, ensure_ascii=False, indent=2))

        # 2. data/ 目录（自动跳过临时更新缓存与日志；默认脱敏密钥文件）
        if data_dir and os.path.isdir(data_dir):
            for root, dirs, files in os.walk(data_dir):
                dirs[:] = sorted(d for d in dirs if d not in _SKIP_DATA_DIRS)
                for fname in sorted(files):
                    low = fname.lower()
                    if low.endswith(_SKIP_DATA_EXTS):
                        continue
                    full = os.path.join(root, fname)
                    if os.path.abspath(full) == dest_zip:
                        continue
                    rel = os.path.relpath(full, data_dir).replace("\\", "/")
                    if not include_secrets and (low in _SECRET_DATA_FILES or "secret" in low or "token" in low):
                        continue
                    arc = f"data/{rel}"
                    if not include_secrets and low == "agent_config.json":
                        try:
                            with open(full, "r", encoding="utf-8-sig") as fh:
                                cfg = json.load(fh)
                            if isinstance(cfg, dict):
                                if cfg.get("secret"):
                                    cfg["secret"] = ""
                                    cfg["enabled"] = False
                                zf.writestr(arc, json.dumps(cfg, ensure_ascii=False, indent=2))
                                data_files.append(rel)
                        except Exception:
                            # 解析失败时绝不把原文写进脱敏备份，防止明文 secret 泄漏
                            pass
                        continue
                    zf.write(full, arc)
                    data_files.append(rel)

        # 3. assets/skins/ 自定义皮肤目录
        skins_root = os.path.join(asset_dir, "skins") if asset_dir else ""
        if skins_root and os.path.isdir(skins_root):
            for root, dirs, files in os.walk(skins_root):
                dirs[:] = sorted(d for d in dirs if d != "__pycache__")
                for fname in sorted(files):
                    full = os.path.join(root, fname)
                    if os.path.abspath(full) == dest_zip:
                        continue
                    rel = os.path.relpath(full, skins_root).replace("\\", "/")
                    top = rel.split("/")[0]
                    if top:
                        skin_names.add(top)
                    zf.write(full, f"assets/skins/{rel}")
                    skin_files.append(rel)

        manifest = {
            "app": "claude-pet",
            "version": APP_VERSION,
            "created_at": int(time.time()),
            "include_secrets": bool(include_secrets),
            "settings_count": len(clean_settings),
            "secrets_count": secrets_count,
            "data_count": len(data_files),
            "skin_count": len(skin_names),
            "skin_files": len(skin_files),
        }
        zf.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2))

    return manifest


def import_backup(src_zip, data_dir=DATA_DIR, asset_dir=ASSET_DIR, secret_store=None):
    """安全校验并恢复 .zip 备份中的 data/、assets/skins/、settings.json 与可选凭据。"""
    if not src_zip or not os.path.isfile(src_zip):
        raise FileNotFoundError("找不到备份文件")
    manifest = {}
    settings_data = {}
    secrets_data = {}
    data_restored = 0
    skin_restored = 0
    secrets_restored = 0

    with zipfile.ZipFile(src_zip, "r") as zf:
        infos = zf.infolist()
        names = [i.filename for i in infos]
        if "manifest.json" not in names and "settings.json" not in names and not any(
            n.startswith(("data/", "assets/skins/")) for n in names
        ):
            raise ValueError("这不是有效的 Claude Pet 备份包")

        # 先全量校验所有路径，保证发现任一恶意条目时零文件落盘（原子拒绝）
        base_data = os.path.abspath(data_dir)
        skins_base = os.path.abspath(os.path.join(asset_dir, "skins"))
        for info in infos:
            if info.is_dir():
                continue
            name = info.filename
            if not _is_safe_arcname(name):
                raise ValueError(f"备份包包含不安全路径：{name}")
            if name.startswith("data/"):
                rel = name[len("data/"):]
                if rel:
                    target = os.path.abspath(os.path.join(base_data, *rel.split("/")))
                    if not (target == base_data or target.startswith(base_data + os.sep)):
                        raise ValueError(f"路径越界：{name}")
            elif name.startswith("assets/skins/"):
                rel = name[len("assets/skins/"):]
                if rel:
                    target = os.path.abspath(os.path.join(skins_base, *rel.split("/")))
                    if not (target == skins_base or target.startswith(skins_base + os.sep)):
                        raise ValueError(f"路径越界：{name}")

        for info in infos:
            if info.is_dir():
                continue
            name = info.filename
            if name == "manifest.json":
                try:
                    manifest = json.loads(zf.read(info).decode("utf-8", "ignore"))
                except ValueError:
                    manifest = {}
                continue
            if name == "settings.json":
                try:
                    parsed = json.loads(zf.read(info).decode("utf-8", "ignore"))
                    if isinstance(parsed, dict):
                        settings_data = parsed
                except ValueError:
                    settings_data = {}
                continue
            if name == "secrets_export.json":
                try:
                    parsed = json.loads(zf.read(info).decode("utf-8", "ignore"))
                    if isinstance(parsed, dict):
                        secrets_data = {
                            str(k): str(v) for k, v in parsed.items()
                            if isinstance(k, str) and isinstance(v, str) and v
                        }
                except ValueError:
                    secrets_data = {}
                continue
            if name.startswith("data/"):
                rel = name[len("data/"):]
                if not rel:
                    continue
                target = os.path.abspath(os.path.join(base_data, *rel.split("/")))
                os.makedirs(os.path.dirname(target), exist_ok=True)
                with open(target, "wb") as out:
                    out.write(zf.read(info))
                data_restored += 1
            elif name.startswith("assets/skins/"):
                rel = name[len("assets/skins/"):]
                if not rel:
                    continue
                target = os.path.abspath(os.path.join(skins_base, *rel.split("/")))
                os.makedirs(os.path.dirname(target), exist_ok=True)
                with open(target, "wb") as out:
                    out.write(zf.read(info))
                skin_restored += 1

    if secret_store is not None and secrets_data:
        for k, v in secrets_data.items():
            try:
                if secret_store.set(k, v):
                    secrets_restored += 1
            except Exception:
                pass

    return {
        "manifest": manifest,
        "settings": settings_data,
        "data_count": data_restored,
        "skin_files": skin_restored,
        "secrets_count": secrets_restored,
    }
