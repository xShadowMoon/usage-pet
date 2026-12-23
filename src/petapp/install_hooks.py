# -*- coding: utf-8 -*-
"""安装、备份或移除桌宠 hooks 与状态栏配置。

原理：Claude Code 每做一件事都会触发一个 hook，我们让它调一个小脚本，脚本用 curl
把事件原样转给桌宠开的本地端口。curl 是 Windows 10 自带的，不用另外装。

一共装三样：
1. 状态类 hook（15 个事件）：在后台跑，不拖慢 Claude Code。
2. 审批 hook（PermissionRequest）：要你点"允许"的时候把请求交给桌宠，你在桌宠上点了
   就直接生效；桌宠没开、或者你一直没理，就什么都不回，照常在窗口里问你。
3. 状态栏（命令行版才有）：底部那一行，顺便把官方额度数字转给桌宠。
   你已经有自己的状态栏的话，不会动它。

用法：
    python install_hooks.py                 装到用户级设置（所有项目都生效）
    python install_hooks.py --project       只装到当前项目的 .claude/settings.json
    python install_hooks.py --remove        卸载
    python install_hooks.py --show          只打印要写入的内容，不动文件
    python install_hooks.py --port 5000     换端口
    python install_hooks.py --no-approve    不装审批 hook
    python install_hooks.py --no-statusline 不装状态栏
"""

import argparse
import glob
import json
import os
import re
import shutil
import sys
import tempfile
import time

MARKER = "claude-pet"
MARKERS = ("usage-pet", "claude-pet", "petapp/statusline.py", "petapp\\statusline.py")
DEFAULT_PORT = 47828
KEEP_BACKUPS = 3        # settings.json 的旧备份留最近几份，另外永远留着最早那份
ASK_WAIT_S = 600        # 审批 hook 最多挂多久；真正等多久看设置里的"审批超时"


def is_our_entry(obj):
    """判断一条 hook 或 statusLine 配置是否由 Usage Pet（含旧名 Claude Pet）写入。"""
    text = json.dumps(obj or {}, ensure_ascii=False)
    return any(m in text for m in MARKERS)

# 状态类事件：全部原样转给桌宠，由桌宠自己分辨是哪个会话、在干什么
ASYNC_EVENTS = [
    "SessionStart", "SessionEnd", "UserPromptSubmit",
    "PreToolUse", "PostToolUse", "PostToolUseFailure",
    "Notification", "SubagentStart", "SubagentStop",
    "PreCompact", "PostCompact", "Stop", "StopFailure",
    "TaskCreated", "TaskCompleted",
]

def _resolve_app_dir():
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    pkg_parent = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.path.dirname(pkg_parent) if os.path.basename(pkg_parent) == "src" else pkg_parent


APP_DIR = _resolve_app_dir()

# Windows 控制台有时不是 UTF-8，先掰正，免得中文报错
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass


def is_windows():
    return sys.platform.startswith("win")


def bundled_exe(name):
    """若同目录下存在打包好的独立可执行文件，返回其绝对路径。"""
    if not is_windows():
        return None
    path = os.path.join(APP_DIR, name)
    return path if os.path.isfile(path) else None


def script(stem):
    fname = stem + (".cmd" if is_windows() else ".sh")
    for cand in (
        os.path.join(APP_DIR, "tools", fname),
        os.path.join(APP_DIR, fname),
        os.path.join(APP_DIR, "scripts", fname),
    ):
        if os.path.exists(cand):
            return cand
    return os.path.join(APP_DIR, "tools", fname)


def async_hook(event, port):
    """拆成 "cmd /c call 脚本 参数" 这种全是普通词的形式最稳，不用操心引号。
    脚本自己永远返回 0，所以桌宠没开的时候 Claude Code 不会报错。"""
    extra = ["wake"] if event == "SessionStart" else []
    if is_windows():
        args = ["/c", "call", script("claude-pet-notify"), "hook", str(port)] + extra
        return {"type": "command", "command": "cmd", "args": args, "timeout": 5, "async": True}
    args = [script("claude-pet-notify"), "hook", str(port)] + extra
    return {"type": "command", "command": "bash", "args": args, "timeout": 5, "async": True}


def ask_hook(port):
    if is_windows():
        args = ["/c", "call", script("claude-pet-ask"), str(port), str(ASK_WAIT_S)]
        cmd = "cmd"
    else:
        args = [script("claude-pet-ask"), str(port), str(ASK_WAIT_S)]
        cmd = "bash"
    return {"type": "command", "command": cmd, "args": args, "timeout": ASK_WAIT_S + 15,
            "onFailure": "continue"}


def build_hooks(port, approve=True):
    hooks = {}
    for event in ASYNC_EVENTS:
        hooks[event] = [{"hooks": [async_hook(event, port)]}]
    if approve:
        hooks["PermissionRequest"] = [{"hooks": [ask_hook(port)]}]
    return hooks


def statusline_entry(port):
    cli_exe = bundled_exe("usage-pet-cli.exe") or bundled_exe("claude-pet-cli.exe")
    if cli_exe:
        cmd = f'"{cli_exe.replace(chr(92), "/")}" statusline'
    else:
        path = os.path.join(APP_DIR, "src", "petapp", "statusline.py").replace("\\", "/")
        if shutil.which("python"):
            cmd = f'python "{path}"'
        else:
            cmd = f'"{sys.executable.replace(chr(92), "/")}" "{path}"'
    if port != DEFAULT_PORT:
        cmd += f" {port}"
    return {"type": "command", "command": cmd, "padding": 0}


def write_wake_script():
    """开新会话时桌宠没开，就用它在后台把桌宠叫起来。"""
    if not is_windows():
        return None
    pet_exe = bundled_exe("usage-pet.exe") or bundled_exe("claude-pet.exe")
    extra_env = ""
    if pet_exe:
        run_cmd = f'"""{pet_exe}"" --autowake"'
    else:
        pyw = sys.executable
        if pyw.lower().endswith("python.exe"):
            pyw = pyw[:-len("python.exe")] + "pythonw.exe"
        src_dir = os.path.join(APP_DIR, "src")
        extra_env = f'sh.Environment("PROCESS")("PYTHONPATH") = "{src_dir}"\r\n'
        run_cmd = f'"""{pyw}"" -m petapp --autowake"'
    path = os.path.join(APP_DIR, "wake.vbs")
    content = (
        "' claude-pet: start the pet in the background (generated by install_hooks.py)\r\n"
        'Set sh = CreateObject("WScript.Shell")\r\n'
        f'sh.CurrentDirectory = "{APP_DIR}"\r\n'
        f"{extra_env}"
        f'sh.Run {run_cmd}, 0, False\r\n'
    )
    with open(path, "w", encoding="utf-16") as fh:
        fh.write(content)
    return path


def settings_path(project):
    if project:
        return os.path.join(os.getcwd(), ".claude", "settings.json")
    home = os.environ.get("CLAUDE_CONFIG_DIR") or os.path.join(os.path.expanduser("~"), ".claude")
    return os.path.join(home, "settings.json")


def load_settings(path):
    if not os.path.exists(path):
        return {}
    try:
        with open(path, "r", encoding="utf-8-sig") as fh:
            text = fh.read().strip()
        return json.loads(text) if text else {}
    except Exception as err:
        print(f"读不了现有设置 {path}：{err}")
        print("为了不弄坏你的配置，这里先停下。请手动检查这个文件。")
        sys.exit(1)


def strip_ours(hooks):
    """把之前装过的桌宠 hook 清掉，别重复堆积。你自己的 hook 一条都不动。"""
    cleaned = {}
    if not isinstance(hooks, dict):
        return cleaned
    for event, groups in hooks.items():
        if not isinstance(groups, list):
            continue
        kept = []
        for group in groups:
            if not isinstance(group, dict):
                kept.append(group)
                continue
            raw_inner = group.get("hooks")
            if not isinstance(raw_inner, list):
                kept.append(group)
                continue
            inner = [h for h in raw_inner if not is_our_entry(h)]
            if inner:
                new_group = dict(group)
                new_group["hooks"] = inner
                kept.append(new_group)
        if kept:
            cleaned[event] = kept
    return cleaned


def merge(existing, ours):
    merged = dict(existing)
    for event, groups in ours.items():
        merged.setdefault(event, [])
        merged[event] = merged[event] + groups
    return merged


def _prune_backups(path):
    """自动修复会反复备份，只留最早一份（装桌宠之前的原样）和最近几份。"""
    olds = sorted(p for p in glob.glob(glob.escape(path) + ".bak-*")
                  if re.search(r"\.bak-\d{8}-\d{6}$", p))
    for old in olds[1:-KEEP_BACKUPS]:
        try:
            os.remove(old)
        except OSError:
            pass


def _replace_text(path, text):
    """先写临时文件再整个换上去，写到一半断电也不会留下半个 settings.json。"""
    real = os.path.realpath(path)           # 设置文件可能是软链接，要换的是它指向的那个
    fd, tmp = tempfile.mkstemp(prefix=".tmp_", suffix=".json", dir=os.path.dirname(real))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(text)
        if os.path.exists(real):
            shutil.copymode(real, tmp)
        for attempt in range(5):
            try:
                os.replace(tmp, real)
                return
            except PermissionError:         # Windows 上别的程序正开着它，等一下再试
                if attempt == 4:
                    raise
                time.sleep(0.1)
    except BaseException:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise


def write_settings(path, data, quiet=False):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if os.path.exists(path):
        try:
            same = _load_settings_safe(path) == data
        except ValueError:
            same = False
        if same:
            if not quiet:
                print(f"设置没有变化：{path}")
            return
        backup = f"{path}.bak-{time.strftime('%Y%m%d-%H%M%S')}"
        shutil.copy2(path, backup)
        if not quiet:
            print(f"旧设置已备份到：{backup}")
        _prune_backups(path)
    _replace_text(path, json.dumps(data, ensure_ascii=False, indent=2) + "\n")
    if not quiet:
        print(f"写好了：{path}")


def _load_settings_safe(path):
    """GUI 安全版本：失败时抛 ValueError 而不是 sys.exit。"""
    if not os.path.exists(path):
        return {}
    try:
        with open(path, "r", encoding="utf-8-sig") as fh:
            text = fh.read().strip()
        return json.loads(text) if text else {}
    except Exception as err:
        raise ValueError(f"无法解析 {path}：{err}") from err


_HOOKS_STATUS_CACHE = {}


def _configured_ports(hooks, statusline):
    """我们写进设置里的 hook 和状态栏各指向哪个端口。"""
    ports = set()
    for groups in hooks.values():
        for group in groups if isinstance(groups, list) else []:
            for h in (group.get("hooks") or []) if isinstance(group, dict) else []:
                if isinstance(h, dict) and is_our_entry(h):
                    words = [str(a) for a in h.get("args") or []] or str(h.get("command") or "").split()
                    ports.add(next((int(w) for w in words if re.fullmatch(r"\d{4,5}", w)), DEFAULT_PORT))
    if isinstance(statusline, dict) and is_our_entry(statusline):
        hit = re.search(r"\s(\d{4,5})\s*$", str(statusline.get("command") or ""))
        ports.add(int(hit.group(1)) if hit else DEFAULT_PORT)
    return ports


def hooks_status(project=False, path=None, port=None):
    """检查 settings.json 里有没有装好桌宠的 hook（文件没变就用缓存）。
    给了 port，就在 port_matches 里说明 hook 是不是都指向桌宠现在用的端口。"""
    res = _read_hooks_status(project, path)
    ports = res.pop("ports", set())
    res["port_matches"] = port is None or not ports or ports == {int(port)}
    return res


def _read_hooks_status(project, path):
    target = path or settings_path(project)
    try:
        st = os.stat(target)
    except OSError:
        return {"installed": False, "count": 0, "path": target, "path_matches": False, "error": ""}
    notify = script("claude-pet-notify")
    ckey = (target, st.st_mtime_ns, st.st_size, notify)
    cached = _HOOKS_STATUS_CACHE.get(target)
    if cached is not None and cached[0] == ckey:
        return dict(cached[1])
    try:
        data = _load_settings_safe(target)
    except ValueError as err:
        return {"installed": False, "count": 0, "path": target, "path_matches": False, "error": str(err)}
    if not isinstance(data, dict):
        data = {}
    hooks = data.get("hooks")
    if not isinstance(hooks, dict):
        hooks = {}
    count = 0
    for groups in hooks.values():
        if not isinstance(groups, list):
            continue
        for group in groups:
            if not isinstance(group, dict):
                continue
            for h in group.get("hooks") or []:
                if is_our_entry(h):
                    count += 1
    text = json.dumps(hooks, ensure_ascii=False)
    matches = bool(count) and (notify in text or notify.replace("\\", "\\\\") in text)
    sl = data.get("statusLine")
    if matches and isinstance(sl, dict) and is_our_entry(sl):
        cli_now = bundled_exe("usage-pet-cli.exe")
        sl_cmd = str(sl.get("command") or "")
        if cli_now and "claude-pet-cli.exe" in sl_cmd.lower():
            matches = False
    res = {
        "installed": count > 0,
        "count": count,
        "path": target,
        "path_matches": matches,
        "error": "",
        "ports": _configured_ports(hooks, sl),
    }
    _HOOKS_STATUS_CACHE[target] = (ckey, res)
    return dict(res)


def is_hooks_installed(project=False, path=None):
    """返回当前是否已连接 Claude Code hooks。"""
    return bool(hooks_status(project=project, path=path).get("installed"))


def install_hooks_api(port=DEFAULT_PORT, approve=True, statusline=True, project=False, path=None):
    """应用内一键安装 Claude Code hooks，返回 (ok, message)，永不调用 sys.exit。"""
    target = path or settings_path(project)
    for stem in ("claude-pet-notify", "claude-pet-ask"):
        s_path = script(stem)
        if not os.path.exists(s_path):
            return False, f"找不到通知脚本：{s_path}"
        if not is_windows():
            try:
                os.chmod(s_path, 0o755)
            except Exception:
                pass
    try:
        data = _load_settings_safe(target)
    except ValueError as err:
        return False, str(err)

    ours = build_hooks(port, approve=approve)
    data["hooks"] = strip_ours(data.get("hooks", {}))
    ours_statusline = is_our_entry(data.get("statusLine"))
    data["hooks"] = merge(data["hooks"], ours)
    if statusline:
        if "statusLine" not in data or ours_statusline:
            data["statusLine"] = statusline_entry(port)
    elif ours_statusline:
        data.pop("statusLine", None)
    try:
        write_settings(target, data, quiet=True)
        write_wake_script()
    except Exception as err:
        return False, f"写入配置失败：{err}"

    count = sum(len(v) for v in ours.values())
    warn = "（注意：未检测到 curl，请确认系统已安装 curl）" if shutil.which("curl") is None else ""
    return True, f"已连接 Claude Code（写入 {count} 条通知，端口 {port}）{warn}"


def remove_hooks_api(project=False, path=None):
    """应用内一键卸载本桌宠写入的 Claude Code hooks，返回 (ok, message)。"""
    target = path or settings_path(project)
    if not os.path.exists(target):
        return True, "未找到 Claude Code 配置文件，无需断开"
    try:
        data = _load_settings_safe(target)
    except ValueError as err:
        return False, str(err)

    data["hooks"] = strip_ours(data.get("hooks", {}))
    if not data["hooks"]:
        data.pop("hooks", None)
    if is_our_entry(data.get("statusLine")):
        data.pop("statusLine", None)
    try:
        write_settings(target, data, quiet=True)
    except Exception as err:
        return False, f"写入配置失败：{err}"
    return True, "已断开 Claude Code 联动（未动你自己的其他配置）"


def main():
    parser = argparse.ArgumentParser(description="给 Claude Code 装桌宠 hook")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser.add_argument("--project", action="store_true", help="只装到当前项目")
    parser.add_argument("--remove", action="store_true", help="卸载")
    parser.add_argument("--show", action="store_true", help="只看内容，不写文件")
    parser.add_argument("--no-approve", action="store_true", help="不装审批 hook")
    parser.add_argument("--no-statusline", action="store_true", help="不装状态栏")
    args = parser.parse_args()

    path = settings_path(args.project)
    ours = build_hooks(args.port, approve=not args.no_approve)

    if not args.remove:
        for stem in ("claude-pet-notify", "claude-pet-ask"):
            if not os.path.exists(script(stem)):
                print(f"找不到脚本：{script(stem)}")
                print("请确认 install_hooks.py 和它在同一个文件夹里。")
                sys.exit(1)
            if not is_windows():
                try:
                    os.chmod(script(stem), 0o755)
                except Exception:
                    pass
        if shutil.which("curl") is None:
            print("警告：系统里没找到 curl，hook 会调不通。")
            print("Windows 10 1803 以后自带 curl，太老的系统需要自己装一个。")

    if args.show:
        print(json.dumps({"hooks": ours, "statusLine": statusline_entry(args.port)}, ensure_ascii=False, indent=2))
        return

    data = load_settings(path)
    data["hooks"] = strip_ours(data.get("hooks", {}))
    ours_statusline = is_our_entry(data.get("statusLine"))

    if args.remove:
        if not data["hooks"]:
            data.pop("hooks", None)
        if ours_statusline:
            data.pop("statusLine", None)
        write_settings(path, data)
        print("桌宠的 hook 已经拆掉了。")
        return

    data["hooks"] = merge(data["hooks"], ours)
    statusline_note = ""
    if not args.no_statusline:
        if "statusLine" not in data or ours_statusline:
            data["statusLine"] = statusline_entry(args.port)
            statusline_note = "状态栏也装上了（命令行版 Claude Code 底部那一行）。"
        else:
            statusline_note = "你已经有自己的状态栏了，没动它。"
    elif ours_statusline:
        data.pop("statusLine", None)
    write_settings(path, data)
    wake = write_wake_script()

    count = sum(len(v) for v in ours.values())
    print(f"装了 {count} 条 hook，端口 {args.port}。")
    if statusline_note:
        print(statusline_note)
    if wake:
        print(f"开新会话时桌宠没开会自动叫醒她（{os.path.basename(wake)}），不想要就在设置里关掉「会话自动唤醒桌宠」。")
    if bundled_exe("usage-pet.exe"):
        launch_hint = "usage-pet.exe 或 run.bat"
    elif bundled_exe("claude-pet.exe"):
        launch_hint = "claude-pet.exe 或 run.bat"
    else:
        launch_hint = "run.bat"
    print("下一步：")
    print(f"  1. 先把桌宠跑起来（双击 {launch_hint}）。")
    print("  2. Claude Code 会自己读到新的 hook，不用重开会话；随便让它做点事，看她会不会换表情。")
    print("  3. 想确认桌宠在听：浏览器打开 http://127.0.0.1:%d/ping" % args.port)


if __name__ == "__main__":
    main()
