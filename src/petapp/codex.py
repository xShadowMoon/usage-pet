# -*- coding: utf-8 -*-
"""读取 Codex 会话状态、额度和任务变化。

Codex owns the transcripts. Read only complete JSONL lines and keep byte offsets;
read the thread database in mode=ro for titles/paths, with a file-only fallback.
Never execute the tool-call text stored in a transcript.
"""

import datetime
from contextlib import closing
import json
import math
import os
from pathlib import Path
import re
import sqlite3
import threading
import time

from PySide6.QtCore import QObject, Signal

from . import presence
from .common import fmt_ago, fmt_clock, fmt_tokens, load_json, parse_iso, save_json, data_path
from .sessions import clip, describe_tool
from .codex_stats import CodexStats

POLL_SECONDS = 2
DISCOVERY_SECONDS = 20
TAIL_BYTES = 768 * 1024
MAX_LINE_BYTES = 8 * 1024 * 1024
ACTIVE_AGE = 24 * 3600
QUOTA_REFRESH_SECONDS = 120
QUOTA_RETRY_SECONDS = 60
QUOTA_RESTART_GAP = 45     # 来回切开关时，离上次查询至少隔这么久才自动再查
QUOTA_STALE_SECONDS = 360
QUOTA_AWAY_STALE_SECONDS = 1800
ACCOUNT_SOURCES = ('codex_account', 'codex_wsl')


def stale_after():
    """多久没更新算旧。人不在时本来就问得少，放宽一些。"""
    return QUOTA_AWAY_STALE_SECONDS if presence.settling() else QUOTA_STALE_SECONDS


def codex_home():
    return Path(os.environ.get('CODEX_HOME') or Path.home() / '.codex')


def _json(value):
    if isinstance(value, dict):
        return value
    try:
        result = json.loads(value or '{}')
        return result if isinstance(result, dict) else {}
    except (TypeError, ValueError):
        return {}


def _path_key(value):
    text = str(value)
    if text.startswith('\\\\?\\'):
        text = text[4:]
    return os.path.normcase(os.path.abspath(text))


def _window_key(minutes):
    """按时长归位：一天以内算短窗口，更长的算周额度。账户接口给的先后顺序不能当依据。"""
    return 'five_hour' if minutes < 1440 else 'seven_day'


def _window_label(minutes):
    if minutes == 10080:
        return '本周'
    if minutes % 1440 == 0:
        return f'{minutes // 1440} 天'
    if minutes % 60 == 0:
        return f'{minutes // 60} 小时'
    return f'{minutes} 分钟'


def _known_windows(quota):
    """之前存下的窗口按时长重新归位（旧版本按先后顺序存过），撞在一起的留最新的。"""
    out = {}
    for w in (quota or {}).get('windows', []):
        w = dict(w, fetched_at=w.get('fetched_at', quota.get('fetched_at', 0)))
        if w.get('window_minutes'):
            w['key'] = _window_key(w['window_minutes'])
        if w['key'] not in out or w['fetched_at'] > out[w['key']]['fetched_at']:
            out[w['key']] = w
    return out


def normalize_limits(raw, at, previous=None, source='codex_local'):
    if not isinstance(raw, dict):
        return None
    # Account RPC uses camelCase; transcripts use snake_case. Only the Codex
    # bucket belongs on these bars: premium/helper limits are separate buckets.
    if 'rateLimits' in raw or 'rateLimitsByLimitId' in raw:
        buckets = raw.get('rateLimitsByLimitId') or {}
        raw = buckets.get('codex') or buckets.get('default') or raw.get('rateLimits') or {}
    if 'primary' not in raw and 'secondary' not in raw:
        raw = raw.get('codex') or raw.get('default') or {}
    if not isinstance(raw, dict) or (raw.get('limitId') or raw.get('limit_id') or 'codex') not in ('codex', 'default'):
        return None
    prior = previous or {}
    # 账户接口每次给全部窗口，没给的就是没有了；对话记录里的可能只有一部分，缺的沿用
    windows = {} if source in ACCOUNT_SOURCES else _known_windows(prior)
    fresh = set()
    changed = False
    for field in ('primary', 'secondary'):
        val = raw.get(field)
        if not isinstance(val, dict):
            continue
        used_value = val.get('used_percent')
        if used_value is None:
            used_value = val.get('usedPercent')
        if used_value is None:
            continue
        try:
            used = float(used_value)
            minutes = int(val.get('window_minutes') or val.get('windowDurationMins') or
                          (300 if field == 'primary' else 10080))
            reset_value = val.get('resets_at')
            if reset_value is None:
                reset_value = val.get('resetsAt')
            reset = None
            if reset_value is not None and not isinstance(reset_value, bool):
                try:
                    reset = float(reset_value)
                except (ValueError, TypeError):
                    reset = parse_iso(str(reset_value))
                if reset is not None and reset > 2e10:
                    reset /= 1000.0
            if not math.isfinite(used) or minutes <= 0 or (reset is not None and not math.isfinite(reset)):
                continue
        except (ValueError, TypeError, OverflowError):
            continue
        key = _window_key(minutes)
        if key in fresh:                # 两个窗口落在同一档，后一个放到空着的那格
            key = 'seven_day' if key == 'five_hour' else 'five_hour'
        fresh.add(key)
        windows[key] = {'key': key, 'label': _window_label(minutes),
                        'used': max(0., min(100., used)), 'resets_at': reset,
                        'window_minutes': minutes, 'fetched_at': at}
        changed = True
    if not changed:
        return None
    return {'fetched_at': at, 'source': source,
            'plan': raw.get('plan_type') or raw.get('planType') or prior.get('plan') or '',
            'windows': [windows[k] for k in ('five_hour', 'seven_day') if k in windows], 'credits': raw.get('credits') or prior.get('credits') or {}}


def tool_description(name, raw):
    args = _json(raw)
    leaf = name.split('.')[-1]
    if leaf in ('exec', 'js'):
        # Code-mode is a container for actual tools. Classify names only; don't
        # eval the code, or infer permissions from quoted example code.
        text = raw if isinstance(raw, str) else ''
        calls = re.findall(r'\btools\.([A-Za-z0-9_]+)\s*\(', text)
        for candidate in calls:
            if candidate in ('exec_command', 'apply_patch', 'web__run'):
                return {'exec_command': ('running', 'Codex 在跑命令', ''),
                        'apply_patch': ('working', 'Codex 在改文件', ''),
                        'web__run': ('web', 'Codex 在查资料', '')}[candidate]
        return 'working', 'Codex 在调用工具', ''
    if leaf in ('exec_command', 'shell', 'shell_command', 'run_shell_command'):
        return describe_tool('Bash', {'command': args.get('cmd') or args.get('command') or '',
                                      'description': args.get('description') or ''})
    if leaf in ('apply_patch', 'write_file', 'edit_file'):
        return 'working', 'Codex 在改文件', ''
    if leaf in ('web__run', 'web_run', 'web_search', 'search_query'):
        return 'web', 'Codex 在查资料', ''
    if leaf in ('request_user_input', 'ask_user'):
        return 'waiting', 'Codex 有问题等你回答', ''
    if leaf == 'request_user_input_async':
        return 'thinking', 'Codex 发了一个可稍后回答的问题', ''
    if leaf in ('spawn_agent', 'multi_agent_v1__spawn_agent'):
        return 'agent', 'Codex 叫了个帮手', ''
    if leaf in ('update_plan',):
        return 'working', 'Codex 在更新任务清单', ''
    if leaf in ('wait', 'wait_agent', 'write_stdin'):
        return 'running', 'Codex 等待工具执行结果', ''
    return describe_tool(name, args)


class CodexReader:
    """Pure reader, independently testable without starting Qt threads."""
    def __init__(self, root=None):
        self.root = Path(root) if root else codex_home()
        self.files = {}
        self.quota = None
        self.last_discovery = 0.
        self.rows = {}
        self.last_error = ''

    def discover(self, now):
        rows = {}
        excluded = set()
        databases = sorted(self.root.glob('state_*.sqlite'), key=lambda p: p.stat().st_mtime, reverse=True)
        if databases:
            try:
                with closing(sqlite3.connect(databases[0].as_uri() + '?mode=ro', uri=True, timeout=.3)) as db:
                    db.row_factory = sqlite3.Row
                    for r in db.execute('SELECT id, rollout_path, title, cwd, source, model, archived, updated_at '
                                        'FROM threads WHERE updated_at>? '
                                        'ORDER BY updated_at DESC LIMIT 50', (now - ACTIVE_AGE,)):
                        src = _json(r['source'])
                        key = _path_key(r['rollout_path'])
                        if r['archived'] or 'subagent' in src or 'subagent' in str(r['source']).lower():
                            excluded.add(key)
                            continue
                        rows[key] = dict(r)
            except (OSError, sqlite3.Error, ValueError):
                pass  # Existing Desktop versions and locked DBs use file fallback.
        # Include today's and yesterday's files even if sqlite lags behind.
        base = self.root / 'sessions'
        for date in {datetime.date.today(), datetime.datetime.now(datetime.timezone.utc).date()}:
            for delta in range(2):
                d = date - datetime.timedelta(days=delta)
                folder = base / f'{d.year:04d}' / f'{d.month:02d}' / f'{d.day:02d}'
                try:
                    candidates = folder.glob('*.jsonl')
                    for path in candidates:
                        if path.stat().st_mtime >= now - ACTIVE_AGE:
                            key = _path_key(path)
                            if key not in excluded:
                                rows.setdefault(key, {})
                except OSError:
                    continue
        self.rows = rows
        self.last_discovery = now

    def poll(self, now=None, force=False):
        now = time.time() if now is None else now
        if force or now - self.last_discovery >= DISCOVERY_SECONDS:
            self.discover(now)
        updates = []
        for filename, meta in list(self.rows.items()):
            try:
                update = self.read(Path(filename), meta, now)
                if update:
                    updates.append(update)
            except (OSError, ValueError, TypeError):
                continue  # Partial writes/replaced transcripts must not kill monitoring.
        # Bounded memory: old sessions can be rediscovered when they run again.
        for filename in list(self.files):
            if filename not in self.rows:
                old=self.files.pop(filename)
                if old.get('id'):
                    updates.append({'id':old['id'],'removed':True})
        return updates

    def read(self, path, meta, now):
        stat = path.stat()
        key = str(path)
        state = self.files.get(key)
        bootstrap = state is None or stat.st_size < state['offset']
        title = meta.get('title') or ''
        if bootstrap:
            with path.open('rb') as fh:
                first = fh.readline(MAX_LINE_BYTES)
            try:
                header = json.loads(first)
            except ValueError:
                return None
            h = header.get('payload') or {}
            source = h.get('source') or ''
            if isinstance(source, dict) and 'subagent' in source:
                self.files[key] = {'offset': stat.st_size, 'ignored': True}
                return None
            sid = h.get('id') or meta.get('id')
            if not sid:
                return None
            state = {'offset': max(0, stat.st_size - TAIL_BYTES), 'id': f'codex:{sid}',
                     'thread_id': sid, 'provider': 'codex', 'title': title, 'cwd': h.get('cwd') or meta.get('cwd') or '',
                     'source': 'Codex 桌面版' if ('desktop' in str(h.get('originator')).lower()
                               or source == 'vscode') else 'Codex 终端',
                     'state': 'idle', 'kind': 'idle', 'activity': '', 'last_message': '',
                     'last_event_at': 0., 'turn_started_at': None, 'turn_id': '', 'turns': 0,
                     'tokens': {}, 'turn_tokens': 0, 'baseline': 0, 'model': meta.get('model') or '',
                     'context_pct': None, 'changed': [], 'todo_done': 0, 'todo_total': 0,
                     'unseen': False, 'ignored': False, 'pending_calls': {}}
            self.files[key] = state
        if state.get('ignored'):
            state['offset'] = stat.st_size
            return None
        title_changed = bool(title and state['title'] != title)
        if title:
            state['title'] = title
        if not bootstrap and stat.st_size == state['offset'] and not title_changed:
            return None
        recent_event = None
        with path.open('rb') as fh:
            fh.seek(state['offset'])
            if bootstrap and state['offset']:
                fh.readline()  # discard first incomplete line of a tail read
                state['offset'] = fh.tell()
            while True:
                line = fh.readline(MAX_LINE_BYTES + 1)
                if not line:
                    break
                if len(line) > MAX_LINE_BYTES:
                    # Skip one giant line as a unit; never parse its tail as JSON.
                    while line and not line.endswith(b'\n'):
                        line = fh.readline(MAX_LINE_BYTES + 1)
                    if line.endswith(b'\n'):
                        state['offset'] = fh.tell()
                        continue
                    break
                if not line.endswith(b'\n'):
                    break
                state['offset'] = fh.tell()
                try:
                    obj = json.loads(line)
                except ValueError:
                    continue
                event = self.apply(state, obj)
                if event:
                    recent_event = event
        result = {k:v for k,v in state.items() if k not in ('offset', 'pending_calls', 'baseline')}
        # Never replay old completion sounds/bubbles at startup.
        result['event'] = None if bootstrap else recent_event
        result['bootstrap'] = bootstrap
        result['transcript'] = str(path)
        # A historical start without an end must not create a forever-busy pet.
        if now - state['last_event_at'] > 1200 and result['state'] in ('working', 'thinking', 'compacting', 'waiting'):
            result.update(state='idle', kind='idle', activity='好一会儿没动静了', turn_started_at=None)
        return result

    def apply(self, s, obj):
        p = obj.get('payload')
        if not isinstance(p, dict):
            return None
        ts = parse_iso(obj.get('timestamp')) or s['last_event_at']
        typ, sub = obj.get('type'), p.get('type')
        event = None
        if typ == 'token_usage_record':
            # New Desktop transcripts contain exact per-turn totals. These are
            # the same request as token_count, not another charge to add up.
            total = p.get('thread_token_usage') or {}
            turn = p.get('turn_token_usage') or {}
            if total.get('total_tokens') is not None and turn.get('total_tokens') is not None:
                s['tokens'] = total
                s['turn_tokens'] = int(turn['total_tokens'])
                s['baseline'] = max(0, int(total['total_tokens']) - s['turn_tokens'])
        elif typ == 'turn_context':
            s['model'] = p.get('model') or s['model']
            s['cwd'] = p.get('cwd') or s['cwd']
        elif typ == 'event_msg':
            if sub in ('task_started', 'turn_started'):
                turn = p.get('turn_id') or str(ts)
                if turn != s['turn_id']:
                    s.update(turn_id=turn, state='thinking', kind='thinking', activity='Codex 在想…',
                             turn_started_at=p.get('started_at') or ts, unseen=False, turn_tokens=0)
                    s['baseline'] = int(s['tokens'].get('total_tokens') or 0)
                    s['pending_calls'].clear()
                    event = 'prompt'
            elif sub in ('task_complete', 'turn_complete'):
                s.update(state='idle', kind='idle', activity='做完了', turn_started_at=None, unseen=True)
                s['pending_calls'].clear()
                s['turns'] += 1
                if p.get('last_agent_message'):
                    s['last_message'] = clip(p['last_agent_message'], 160)
                event = 'done'
            elif sub in ('turn_aborted', 'task_aborted', 'interrupted'):
                s.update(state='idle', kind='idle', activity='这一轮已停止', turn_started_at=None, unseen=False)
                s['pending_calls'].clear()
                event = 'interrupt'
            elif sub in ('error', 'task_failed'):
                s.update(state='error', kind='idle', activity=clip(p.get('message') or 'Codex 出错了', 80),
                         turn_started_at=None)
                event = 'api_error'
            elif sub in ('approval_request', 'request_user_input'):
                s.update(state='waiting', kind='waiting', activity='Codex 在等你确认')
                event = 'waiting'
            elif sub == 'token_count':
                info = p.get('info') or {}
                total = info.get('total_token_usage')
                if isinstance(total, dict):
                    s['tokens'] = total
                    s['turn_tokens'] = max(0, int(total.get('total_tokens') or 0) - s['baseline'])
                last, size = info.get('last_token_usage') or {}, info.get('model_context_window')
                if size:
                    s['context_pct'] = min(100., 100. * int(last.get('input_tokens') or 0) / size)
                q = normalize_limits(p.get('rate_limits'), ts, self.quota)
                if q and (not self.quota or ts >= self.quota['fetched_at']):
                    self.quota = q
            elif sub == 'item_completed':
                item = p.get('item') or {}
                itype = str(item.get('type') or '').lower()
                if itype in ('commandexecution', 'command_execution') and s['state'] != 'idle':
                    s.update(kind='thinking', state='thinking', activity='Codex 在想下一步…')
                elif itype in ('filechange', 'file_change'):
                    changes = item.get('changes') or []
                    paths = list(changes) if isinstance(changes, dict) else \
                            [c.get('path') for c in changes if isinstance(c, dict)]
                    for path in paths:
                        if path and path not in s['changed']:
                            s['changed'].append(path)
        elif typ == 'response_item':
            if sub in ('function_call', 'custom_tool_call'):
                name = p.get('name') or ''
                raw = p.get('arguments') if sub == 'function_call' else p.get('input')
                kind, activity, _ = tool_description(name, raw)
                s['pending_calls'][p.get('call_id') or name] = kind
                s.update(state='waiting' if kind == 'waiting' else 'working', kind=kind, activity=activity)
                if s['turn_started_at'] is None:
                    s['turn_started_at'] = ts
                args = _json(raw)
                if name.split('.')[-1] == 'update_plan':
                    plan = [t for t in args.get('plan', []) if isinstance(t, dict)]
                    s['todo_total'] = len(plan)
                    s['todo_done'] = sum(t.get('status') == 'completed' for t in plan)
                event = 'waiting' if kind == 'waiting' else 'activity'
            elif sub in ('function_call_output', 'custom_tool_call_output'):
                s['pending_calls'].pop(p.get('call_id'), None)
                if s['state'] != 'idle':
                    waiting = 'waiting' in s['pending_calls'].values()
                    s.update(state='waiting' if waiting else 'thinking', kind='waiting' if waiting else 'thinking',
                             activity='Codex 在等你回答' if waiting else 'Codex 在想下一步…')
            elif sub == 'message' and p.get('role') == 'assistant':
                parts = [v.get('text', '') for v in p.get('content', []) if isinstance(v, dict)]
                text = ' '.join(parts).strip()
                if p.get('phase') == 'final_answer' and text:
                    s['last_message'] = clip(text, 160)
            elif sub == 'reasoning' and s['state'] not in ('idle', 'waiting'):
                s.update(kind='thinking', state='thinking', activity='Codex 在想…')
        if typ in ('event_msg', 'response_item', 'turn_context'):
            s['last_event_at'] = max(s['last_event_at'], ts)
        return event


class CodexMonitor(QObject):
    updated = Signal(dict)
    quota_changed = Signal()
    status_changed = Signal()
    stats_changed = Signal()

    def __init__(self, root=None):
        super().__init__()
        self.reader = CodexReader(root)
        self.quota = load_json(data_path('codex_quota.json'))
        if isinstance(self.quota, dict):
            self.quota['windows'] = list(_known_windows(self.quota).values())
        self.reader.quota = self.quota
        self._last_attempt = 0.         # 上次查询的时刻（monotonic），停了再开也记得
        self._quota_force = False       # 用户点了刷新：人不在时的少查规则不管用
        self.quota_error = ''
        self.local = {}
        self.stats = CodexStats(self.reader.root, data_path('codex_stats.json'))
        self.enabled = True
        self._stop = threading.Event()
        self._wake = threading.Event()
        self._quota_wake = threading.Event()
        self._quota_lock = threading.Lock()
        self._read_lock = threading.Lock()      # 旧读取线程还没收尾时，新线程等它
        self._fetch_lock = threading.Lock()
        self._quota_thread = None
        self._quota_transport = None
        self.quota_refreshing = False
        self.wsl_note = ''
        self._thread = None
        self._reset = False
        self.error = ''

    def start(self):
        if self._thread is not None and self._thread.is_alive() and not self._stop.is_set():
            return
        self._stop = threading.Event()          # 换新的，停掉的旧线程不会被重新放行
        self._wake = threading.Event()          # 跟着换新的：清掉旧的，正要睡下的旧线程就收不到"该停了"
        self._quota_wake = threading.Event()
        self._thread = threading.Thread(target=self._loop, args=(self._stop,), daemon=True, name='codex-pet-reader')
        self._thread.start()
        self._quota_thread = threading.Thread(target=self._quota_loop, args=(self._stop,), daemon=True, name='codex-pet-quota')
        self._quota_thread.start()

    def stop(self, wait=True):
        self._stop.set()
        self._wake.set()
        self._quota_wake.set()
        if self._quota_transport:
            self._quota_transport.close(async_wait=not wait)
        if wait and self._thread and self._thread.is_alive():
            self._thread.join(timeout=2)
        if wait and self._quota_thread and self._quota_thread.is_alive():
            self._quota_thread.join(timeout=2)
        self._thread = None
        self._quota_thread = None

    def refresh_quota(self, force=False):
        if force:
            self._quota_force = True
        self._wake.set()
        self._quota_wake.set()

    def set_enabled(self, on):
        self.enabled = bool(on)
        self._reset = bool(on)
        self._wake.set()
        self._quota_wake.set()

    def _accept_quota(self, q):
        with self._quota_lock:
            if self.quota and q['fetched_at'] <= self.quota['fetched_at']:
                return
            old = _known_windows(self.quota)
            merged = {} if q.get('source') in ACCOUNT_SOURCES else dict(old)
            for w in q['windows']:
                k = w['key']
                if k in old and old[k].get('fetched_at', self.quota['fetched_at']) > w.get('fetched_at', q['fetched_at']):
                    merged[k] = old[k]
                else:
                    merged[k] = w
            q = dict(q, windows=[merged[k] for k in ('five_hour', 'seven_day') if k in merged])
            self.quota = q
            self.reader.quota = q
            save_json(data_path('codex_quota.json'), q)
        if not self._stop.is_set():
            self.quota_changed.emit()

    def _fetch_quota(self, stop=None):
        stop = self._stop if stop is None else stop
        with self._fetch_lock:
            return False if stop.is_set() else self._fetch_quota_locked(stop)

    def _fetch_quota_locked(self, stop):
        from .codex_rpc import CodexTransport, find_wsl_codex
        self.quota_refreshing = True
        if not stop.is_set():
            self.status_changed.emit()
        local_err = None
        try:
            transport = CodexTransport(lambda *_: None)
            self._quota_transport = transport
            try:
                if stop.is_set():
                    return False
                raw = transport.read_rate_limits(str(Path.home()))
                q = normalize_limits(raw, time.time(), source='codex_account', previous=self.quota)
                if not q:
                    raise RuntimeError('账户没有返回 Codex 的窗口额度；请确认使用 ChatGPT 登录 Codex。')
                if not stop.is_set():
                    self._accept_quota(q)
                    self.quota_error = ''
                    self.wsl_note = ''
                return True
            except Exception as err:
                local_err = err
            finally:
                transport.close(async_wait=True)
                self._quota_transport = None

            # Windows 端本机 Codex 查不到时，若 WSL 已运行且装有 Codex，自动兜底查询
            if not stop.is_set():
                wsl_target = find_wsl_codex()
                if wsl_target:
                    wsl_transport = CodexTransport(lambda *_: None)
                    self._quota_transport = wsl_transport
                    try:
                        raw = wsl_transport.read_rate_limits(str(Path.home()), wsl_target=wsl_target)
                        q = normalize_limits(raw, time.time(), source='codex_wsl', previous=self.quota)
                        if q:
                            if not stop.is_set():
                                self._accept_quota(q)
                                self.quota_error = ''
                                self.wsl_note = f'WSL ({wsl_target[0]})'
                            return True
                    except Exception as wsl_err:
                        self.wsl_note = f'WSL ({wsl_target[0]}) 查询失败：{wsl_err}'
                    finally:
                        wsl_transport.close(async_wait=True)
                        self._quota_transport = None

            self.quota_error = f'Codex 额度查询失败：{local_err}'
            return False
        finally:
            self.quota_refreshing = False
            if not stop.is_set():
                self.status_changed.emit()

    def _quota_loop(self, stop):
        delay = max(0., self._last_attempt + QUOTA_RESTART_GAP - time.monotonic()) if self._last_attempt else 0.
        wake = self._quota_wake
        while not stop.is_set():
            wake.wait(delay)
            wake.clear()
            if stop.is_set():
                break
            if not self.enabled:
                delay = QUOTA_REFRESH_SECONDS
                continue
            # Coalesce repeated clicks instead of flooding the account endpoint.
            gap = time.monotonic() - self._last_attempt
            if self._last_attempt and gap < 5:
                delay = 5 - gap
                continue
            resets = [w.get('resets_at') for w in (self.quota or {}).get('windows', [])]
            if self._last_attempt and not self._quota_force and presence.hold(time.time() - gap, resets):
                delay = 60.
                continue
            self._quota_force = False
            self._last_attempt = time.monotonic()
            ok = self._fetch_quota(stop)
            delay = self._next_delay() if ok else QUOTA_RETRY_SECONDS

    def _next_delay(self, now=None):
        """平时 2 分钟一次；中间有窗口到点重置，就在重置后几秒去问。"""
        now = time.time() if now is None else now
        waits = [w['resets_at'] + 5 - now for w in (self.quota or {}).get('windows', [])
                 if w.get('resets_at') and w['resets_at'] > now]
        return max(5., min([QUOTA_REFRESH_SECONDS] + waits))

    def _loop(self, stop):
        with self._read_lock:
            self._read_until(stop)

    def _read_until(self, stop):
        first = True
        next_stats = 0.
        wake = self._wake
        while not stop.is_set():
            wake.clear()
            if self.enabled:
                try:
                    if self._reset:
                        self.reader.files.clear()
                        self._reset = False
                    updates = self.reader.poll(force=first)
                    first = False
                    q = self.reader.quota
                    if q and q != self.quota:
                        self._accept_quota(q)
                    for state in updates:
                        self.updated.emit(state)
                    if time.time() >= next_stats:
                        titles = {r['id']: r['title'] for r in self.reader.rows.values() if r.get('id') and r.get('title')}
                        changed = self.stats.scan(titles)
                        if changed or not (self.local or {}).get('ready'):
                            self.local = self.stats.snapshot()
                            if changed:
                                self.stats.save()
                            self.stats_changed.emit()
                        next_stats = time.time() + 30
                    if self.error:
                        self.error = ''
                        self.status_changed.emit()
                except Exception as err:
                    self.error = f'Codex 本机记录暂时读不到：{err}'
                    self.status_changed.emit()
            if stop.is_set():
                break
            wake.wait(POLL_SECONDS if self.enabled else 30.0)

    def window(self, key):
        for raw in (self.quota or {}).get('windows', []):
            if raw.get('key') == key:
                w = dict(raw)
                observed_at = w.get('fetched_at', (self.quota or {}).get('fetched_at', 0))
                w['stale'] = time.time() - observed_at > stale_after()
                if w.get('resets_at') and w['resets_at'] <= time.time():
                    # A reset date passing doesn't prove a fresh full allowance.
                    # Keep the observed value, mark it stale, wait for Codex data.
                    w['expired'] = True
                return w
        return None

    def quota_age(self):
        return time.time() - (self.quota or {}).get('fetched_at', 0)

    def brief(self):
        return ' · '.join(f"{w['label']} 剩{100-w['used']:.0f}%" + ('（待更新）' if w.get('expired') or w.get('stale') else '')
                          for w in (self.window('five_hour'), self.window('seven_day')) if w) or '等待 Codex 用量记录'

    def tooltip(self):
        lines = ['Codex · ' + self.brief()]
        for w in (self.window('five_hour'), self.window('seven_day')):
            if w and w.get('resets_at'):
                lines.append(f"{w['label']}：{fmt_clock(w['resets_at'])} 重置")
        lines.append(self.quota_status())
        lines.append('每 2 分钟查询；可在面板手动刷新')
        return '\n'.join(lines)

    def quota_status(self):
        q = self.quota or {}
        src = q.get('source')
        source = 'WSL 账户额度' if src == 'codex_wsl' else ('账户额度' if src == 'codex_account' else '本机记录')
        observed = f"{source} · {fmt_ago(q.get('fetched_at'))}更新" if q else '尚未获取额度'
        if self.quota_refreshing:
            return '正在查询额度… · ' + observed
        if self.quota_error:
            return self.quota_error + (' · 保留上次数据' if q else '')
        return observed + (' · 等待新数据' if q and self.quota_age() > stale_after() else '')
