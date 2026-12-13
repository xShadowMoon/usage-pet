# -*- coding: utf-8 -*-
"""向本机 Codex 查账户额度：起一个 codex app-server，只发 account/rateLimits/read。

不开对话、不跑模型、不发通知（-c notify=[]）。原来放在 Mini 的 chat.py 里，
Mini 删掉后单独留下这一部分。
"""
from collections import deque
import json
import os
from pathlib import Path
import shutil
import subprocess
import threading
import time

import psutil

from . import __version__

WSL_CACHE_TTL = 600.0
_WSL_CACHE_LOCK = threading.Lock()
_WSL_CACHE = {"at": 0.0, "distro": "", "bin": ""}


def clear_wsl_cache():
    """清空 WSL Codex 路径缓存（用于测试或手动重试）。"""
    with _WSL_CACHE_LOCK:
        _WSL_CACHE.update({"at": 0.0, "distro": "", "bin": ""})


def _decode_wsl_output(raw):
    """兼容 wsl.exe 的 UTF-16LE 与 UTF-8 输出。"""
    if isinstance(raw, str):
        return raw.lstrip("\ufeff")
    if not raw:
        return ""
    if b"\x00" in raw:
        try:
            return raw.decode("utf-16-le", errors="replace").lstrip("\ufeff")
        except Exception:
            pass
    return raw.decode("utf-8", errors="replace").lstrip("\ufeff")


def wsl_running_distros(runner=None, *, is_win=None):
    """返回当前已在运行中的 WSL 发行版列表（绝不冷启动已停止的 WSL）。"""
    win = (os.name == "nt") if is_win is None else bool(is_win)
    if not win:
        return []
    run = runner or subprocess.run
    kwargs = {"capture_output": True, "timeout": 3}
    if os.name == "nt":
        kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW
    try:
        res = run(["wsl.exe", "--list", "--running", "--quiet"], **kwargs)
    except Exception:
        return []
    if getattr(res, "returncode", 1) != 0:
        return []
    text = _decode_wsl_output(getattr(res, "stdout", b""))
    distros = []
    for line in text.splitlines():
        name = line.strip().strip("\x00").strip()
        if not name:
            continue
        if name.lower().startswith("docker-desktop"):
            continue
        distros.append(name)
    return distros


def find_wsl_codex(runner=None, *, now=None, is_win=None):
    """若 WSL 正在运行且其中装有 codex，返回 (distro, codex_path)，否则返回 None。"""
    distros = wsl_running_distros(runner=runner, is_win=is_win)
    if not distros:
        return None
    ts = time.monotonic() if now is None else float(now)
    with _WSL_CACHE_LOCK:
        if (_WSL_CACHE["distro"] in distros and _WSL_CACHE["bin"]
                and (ts - _WSL_CACHE["at"]) < WSL_CACHE_TTL):
            return _WSL_CACHE["distro"], _WSL_CACHE["bin"]

    run = runner or subprocess.run
    probe = (
        'command -v codex 2>/dev/null || '
        'for p in "$HOME/.local/bin/codex" "$HOME/.npm-global/bin/codex" '
        '"$HOME/.nvm/versions/node"/*/bin/codex /usr/local/bin/codex /usr/bin/codex; do '
        '[ -x "$p" ] && echo "$p" && exit 0; done'
    )
    kwargs = {"capture_output": True, "timeout": 5}
    if os.name == "nt":
        kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW

    for distro in distros:
        try:
            res = run(["wsl.exe", "-d", distro, "--", "sh", "-lc", probe], **kwargs)
        except Exception:
            continue
        if getattr(res, "returncode", 1) != 0:
            continue
        out = _decode_wsl_output(getattr(res, "stdout", b""))
        for line in out.splitlines():
            path = line.strip()
            if path.startswith("/") and " " not in path:
                with _WSL_CACHE_LOCK:
                    _WSL_CACHE.update({"at": ts, "distro": distro, "bin": path})
                return distro, path
    return None


def cli_path(provider):
    explicit = os.environ.get('CLAUDE_PET_' + provider.upper() + '_BIN')
    if explicit and Path(explicit).is_file():
        return explicit
    names = (provider + '.exe', provider + '.cmd', provider) if os.name == 'nt' else (provider,)
    for name in names:
        found = shutil.which(name)
        if found:
            return found
    home = Path.home()
    candidates = [home / '.local' / 'bin' / (provider + ('.exe' if os.name == 'nt' else ''))]
    if os.name == 'nt':
        appdata = os.environ.get('APPDATA') or str(home / 'AppData' / 'Roaming')
        candidates.append(Path(appdata) / 'npm' / f'{provider}.cmd')
        candidates.append(Path(appdata) / 'npm' / f'{provider}.exe')
    if provider == 'codex' and os.name == 'nt':
        base = Path(os.environ.get('LOCALAPPDATA') or home / 'AppData' / 'Local') / 'OpenAI' / 'Codex' / 'bin'
        candidates += sorted(base.glob('*/codex.exe'), key=lambda p:p.stat().st_mtime, reverse=True)
    for path in candidates:
        if path.is_file():
            return str(path)
    raise RuntimeError(f'没找到 {provider} 命令，请先安装并登录对应 CLI。')


def process_options(cwd):
    env = dict(os.environ)
    env.pop('CLAUDECODE', None)
    opts = dict(env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                stderr=subprocess.PIPE, text=True, encoding='utf-8', errors='replace',
                bufsize=1, creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0)
    if cwd is not None:
        opts['cwd'] = cwd
    return opts


def stop_process(proc, *, grace_s=4.0, async_wait=False):
    """Stop this transport and only its descendants, never other assistant apps.

    先关闭 stdin 让 codex app-server 自行收尾退出，避免强杀进程树撞上其后台
    拉起的 git 导致 Windows 间歇弹出 git.exe 0xc0000142 错误窗；超时再兜底强杀。
    """
    if proc is None or proc.poll() is not None:
        return True
    if async_wait:
        threading.Thread(
            target=stop_process,
            args=(proc,),
            kwargs={"grace_s": grace_s, "async_wait": False},
            daemon=True,
            name="codex-graceful-stop",
        ).start()
        return True
    stdin = getattr(proc, "stdin", None)
    if stdin is not None:
        try:
            stdin.close()
        except Exception:
            pass
    if grace_s and grace_s > 0:
        try:
            proc.wait(timeout=float(grace_s))
            return True
        except Exception:
            if proc.poll() is not None:
                return True
    try:
        parent = psutil.Process(proc.pid)
        children = parent.children(recursive=True)
        for child in reversed(children):
            try: child.terminate()
            except psutil.Error: pass
        parent.terminate()
        _, alive = psutil.wait_procs(children + [parent], timeout=1)
        for child in alive:
            try: child.kill()
            except psutil.Error: pass
    except psutil.Error:
        try:
            proc.kill()
        except Exception:
            pass
    return False


class CodexTransport:
    def __init__(self, emit):
        self.emit = emit
        self.process = None
        self.thread_id = ''
        self.turn_id = ''
        self._counter = 0
        self._lock = threading.Lock()
        self._write_lock = threading.Lock()
        self._pending = {}
        self._requests = {}
        self._items = {}
        self._stderr = deque(maxlen=25)
        self._cancel = threading.Event()
        self._closed = False
        self._in_turn = False
        self._finished = threading.Event()

    def _write(self, obj):
        with self._write_lock:
            if not self.process or self.process.poll() is not None:
                raise RuntimeError('Codex 本地连接已断开，请重试。')
            self.process.stdin.write(json.dumps(obj, ensure_ascii=False) + '\n')
            self.process.stdin.flush()

    def rpc(self, method, params, timeout=45):
        with self._lock:
            self._counter += 1
            rid = f'quota-{self._counter}'
            pending = {'event':threading.Event()}
            self._pending[rid] = pending
        try:
            self._write({'id':rid,'method':method,'params':params})
            if not pending['event'].wait(timeout):
                raise RuntimeError(f'Codex {method} 等待超时，请重试。')
            result = pending.get('reply') or {}
            if 'error' in result:
                raise RuntimeError(str((result['error'] or {}).get('message') or 'Codex 请求失败'))
            return result.get('result') or {}
        finally:
            with self._lock:
                self._pending.pop(rid, None)

    def _connect(self, cwd, *, quota_only=False, wsl_target=None):
        with self._lock:
            if self._closed:
                raise RuntimeError('Codex 连接已关闭。')
            if self.process and self.process.poll() is None:
                return
        if wsl_target:
            distro, codex_bin = wsl_target
            command = ['wsl.exe', '-d', distro, '--', codex_bin]
            popen_cwd = None
        else:
            command = [cli_path('codex')]
            popen_cwd = cwd
        if quota_only:
            command += ['-c', 'notify=[]']
        proc = subprocess.Popen(command + ['app-server'], **process_options(popen_cwd))
        with self._lock:
            if self._closed:
                stop_process(proc)
                raise RuntimeError('Codex 连接已关闭。')
            self.process = proc
        threading.Thread(target=lambda:self._stderr.extend(proc.stderr), daemon=True).start()
        threading.Thread(target=self._read, args=(proc,), daemon=True).start()
        self.rpc('initialize', {'clientInfo':{'name':'claude_pet_quota','title':'Claude Pet','version':__version__},
                                'capabilities':{'experimentalApi':True}}, timeout=15 if quota_only else 45)
        self._write({'method':'initialized','params':{}})
        self.thread_id = ''

    def read_rate_limits(self, cwd, *, wsl_target=None):
        """Only account reads: no conversation, model turn, or completion toast."""
        if wsl_target:
            self._connect(cwd, quota_only=True, wsl_target=wsl_target)
        else:
            self._connect(cwd, quota_only=True)
        return self.rpc('account/rateLimits/read', {}, timeout=20)

    def _read(self, proc):
        try:
            for line in proc.stdout:
                try: obj = json.loads(line)
                except ValueError: continue
                self.handle(obj)
        finally:
            with self._lock:
                for pending in self._pending.values():
                    pending['reply'] = {'error':{'message':'Codex 本地进程已退出。'}}
                    pending['event'].set()
            if not self._closed and self._in_turn:
                self._in_turn = False
                if self._cancel.is_set():
                    self.emit('done', {'status':'interrupted'})
                else:
                    self.emit('error', {'text':''.join(self._stderr)[-1500:] or 'Codex 本地连接断开，请重试。'})
            self._finished.set()

    def handle(self, obj):
        """只认对自己请求的回复；服务端发来的其它请求一律拒绝，不替你批准任何东西。"""
        if 'id' in obj and 'method' not in obj:
            with self._lock:
                pending = self._pending.get(obj['id'])
                if pending:
                    pending['reply'] = obj
                    pending['event'].set()
            return
        if 'id' in obj:
            self._write({'id': obj['id'], 'error': {'code': -32601, 'message': 'quota-only client'}})

    def close(self, async_wait=False):
        self._closed = True
        self._cancel.set()
        stop_process(self.process, async_wait=async_wait)
