# -*- coding: utf-8 -*-
"""接收本地 hooks、审批请求和遥控事件。

Claude Code 的 hook 用 curl 打本地地址，这里收下来，转成 Qt 信号丢给主线程。
只绑 127.0.0.1，外面的机器连不上；网页发来的请求一律拒绝。

    POST /e/hook          hook 原样转过来的事件（新版 hook 都走这里）
    POST /e/<事件名>       老版本 hook 和命令行遥控用
    POST /permission      要你点"允许"的请求：会一直挂着，等你在桌宠上点了再回
    POST /statusline      命令行版 Claude Code 的状态栏数据（额度、上下文）
    POST /widget          自定义小组件
    GET  /ping            探活
    GET  /status          当前状态
    GET  /usage           额度和用量
    GET  /sessions        各个会话在干什么
"""

import json
import os
import select
import socket
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qsl, urlparse

from PySide6.QtCore import QObject, Signal

from . import ledger, winutil

DEFAULT_PORT = 47828
PORT_TRIES = 6
WAKE_SOURCE_USER = "user"

# 主线程写、服务线程读的共享状态
STATUS = {"state": "idle", "base": "idle", "approvals_on": True, "approval_timeout": 120}

# 这些事件顺手查一下是哪个窗口发来的，用来"点桌宠跳到会话窗口"
MAX_BODY = 4 << 20
BODY_TIMEOUT = 5         # 秒
_SESSIONS_LOCK = threading.Lock()
_CHAIN_EVENTS = {"SessionStart", "UserPromptSubmit"}
_KNOWN_SESSIONS = set()

# 只有带着 CLAUDE_PET_DEBUG=1 启动时才开调试接口，给自动测试用（点卡片按钮、截界面）
DEBUG = os.environ.get("CLAUDE_PET_DEBUG") == "1"


def _is_local_name(name):
    """本机的几种写法。容器里的 Agent 用 host.docker.internal 访问宿主机，也算。"""
    return (name or "").lower() in ("127.0.0.1", "localhost", "::1", "host.docker.internal")


class EventBridge(QObject):
    """跨线程把事件送进 GUI 线程。"""
    received = Signal(str, dict)          # 老接口：事件名, 数据
    hook = Signal(dict)                   # hook 原样数据
    permission = Signal(str, dict)        # 请求 id, hook 数据
    permission_gone = Signal(str, str)    # 请求 id, 原因（gone / timeout）
    statusline = Signal(dict)
    widget = Signal(dict)
    agent_event = Signal(dict)
    wake = Signal()
    debug = Signal(dict)


BRIDGE = EventBridge()


class Pending:
    """挂着的审批请求。主线程点了按钮就 resolve，服务线程那边就能回给 Claude Code。"""

    def __init__(self):
        self.lock = threading.Lock()
        self.items = {}

    def open(self):
        rid = uuid.uuid4().hex[:12]
        item = {"event": threading.Event(), "result": None}
        with self.lock:
            self.items[rid] = item
        return rid, item

    def resolve(self, rid, result):
        with self.lock:
            item = self.items.get(rid)
        if item is not None:
            item["result"] = result
            item["event"].set()

    def close(self, rid):
        with self.lock:
            self.items.pop(rid, None)

    def cancel_all(self):
        with self.lock:
            items = list(self.items.values())
            self.items.clear()
        for item in items:
            item["event"].set()


PENDING = Pending()


class _Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def _reply(self, payload, code=200):
        body = json.dumps(payload).encode("utf-8")      # 默认 ensure_ascii，管道里不怕乱码
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Connection", "close")
        self.end_headers()
        self.close_connection = True
        try:
            self.wfile.write(body)
        except Exception:
            pass

    def _reply_empty(self):
        self.send_response(200)
        self.send_header("Content-Length", "0")
        self.send_header("Connection", "close")
        self.end_headers()
        self.close_connection = True

    def _read_body(self):
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            length = 0
        if length <= 0 or length > MAX_BODY:
            return {}
        try:
            self.connection.settimeout(BODY_TIMEOUT)    # 说了有正文却一直不发的，不陪它等
            raw = self.rfile.read(length)
            self.connection.settimeout(None)
            data = json.loads(raw.decode("utf-8", "ignore"))
            return data if isinstance(data, dict) else {}
        except Exception:
            return {}

    def _chain(self):
        return winutil.client_chain(self.client_address[1], self.server.server_address[1])

    def _client_gone(self):
        """curl 那头断了没有（比如你在终端里先点了，Claude Code 把 hook 收掉了）。"""
        try:
            readable, _, _ = select.select([self.connection], [], [], 0)
            if not readable:
                return False
            return self.connection.recv(1, socket.MSG_PEEK) == b""
        except (OSError, ValueError):
            return True

    def _from_web_page(self):
        """这个请求是不是网页发来的。hook 和命令行不带这些头；浏览器里随便一个网站都能往本机端口发请求。"""
        host = self.headers.get("Host")
        if host and not _is_local_name(urlparse("//" + host).hostname):
            return True                 # 域名被改指到 127.0.0.1（DNS 重绑定）时，Host 还是人家的域名
        origin = self.headers.get("Origin")
        if origin and not _is_local_name(urlparse(origin).hostname):
            return True
        return (self.headers.get("Sec-Fetch-Site") or "").lower() in ("cross-site", "same-site") and not origin

    def _handle(self):
        path = urlparse(self.path).path

        if self._from_web_page():
            ledger.record("hook", src="server", ev="blocked", result="dropped", detail="web_origin")
            self._read_body()       # 正文没读完就断开，Windows 上对方收到的会是连接中断，不是 403
            self._reply({"ok": False, "error": "forbidden"}, 403)
            return

        if path == "/ping":
            self._reply({"ok": True, "app": "claude-pet"})
            return
        if path == "/wake":
            # 只有用户亲手重复启动才弹面板；旧版本 / 旧 wake.vbs 发来的 /wake 不带来源，
            # 多半是 hook 间接触发的，记一笔就好，绝不弹窗。
            by_user = self._read_body().get("source") == WAKE_SOURCE_USER
            ledger.record("pet", src="wake", ev="wake", result="opened" if by_user else "ignored",
                          detail="user" if by_user else "no_user_source")
            if by_user:
                BRIDGE.wake.emit()
            self._reply({"ok": True, "action": "wake" if by_user else "ignored"})
            return
        if path == "/status":
            self._reply({"ok": True, "state": STATUS.get("state"), "base": STATUS.get("base"),
                         "geom": STATUS.get("geom")})
            return
        if path == "/usage":
            self._reply({"ok": True, **(STATUS.get("usage") or {}),
                         "codex": STATUS.get("codex_usage") or {}})
            return
        if path == "/sessions":
            self._reply({"ok": True, "sessions": STATUS.get("sessions") or []})
            return

        if path == "/permission":
            self._permission()
            return

        if path == "/debug" and DEBUG:
            BRIDGE.debug.emit(dict(parse_qsl(urlparse(self.path).query)))
            self._reply({"ok": True})
            return

        if path == "/statusline":
            data = self._read_body()
            self._reply({"ok": True})
            if data:
                ledger.record("hook", src="statusline", ev="statusline",
                              sid=data.get("session_id") or "", result="received")
                BRIDGE.statusline.emit(data)
            return

        if path == "/widget":
            data = self._read_body()
            if not data:
                self._reply({"ok": False, "error": "empty widget"}, 400)
                return
            BRIDGE.widget.emit(data)
            self._reply({"ok": True})
            return

        if path == "/agent/event":
            data = self._read_body()
            if not data:
                self._reply({"ok": False, "error": "empty agent event"}, 400)
                return
            agent_id = str(data.get("agent") or "custom_agent")
            st_val = str(data.get("state") or "working")
            ledger.record("hook", src="agent", ev=st_val, tool=agent_id,
                          sid=data.get("session_id") or "", result="received")
            BRIDGE.agent_event.emit(data)
            self._reply({"ok": True, "agent": agent_id, "state": st_val})
            return

        if path.startswith("/e/"):
            name = path[3:].strip("/")
            data = self._read_body()
            if not name:
                self._reply({"ok": False, "error": "empty event"}, 400)
                return
            sid = data.get("session_id")
            if data.get("hook_event_name") and sid:
                ev_name = data["hook_event_name"]
                if ev_name == "SessionEnd":
                    with _SESSIONS_LOCK:
                        _KNOWN_SESSIONS.discard(sid)
                else:
                    need_chain = False
                    with _SESSIONS_LOCK:
                        if ev_name in _CHAIN_EVENTS or sid not in _KNOWN_SESSIONS:
                            need_chain = True
                            _KNOWN_SESSIONS.add(sid)
                            if len(_KNOWN_SESSIONS) > 512:
                                _KNOWN_SESSIONS.clear()
                                _KNOWN_SESSIONS.add(sid)
                    if need_chain:
                        data["_pids"] = self._chain()
            ev_label = data.get("hook_event_name") or name
            tool_label = data.get("tool_name") or ""
            ledger.record("hook", src="claude", ev=ev_label, tool=tool_label,
                          sid=sid or "", result="received")
            if name == "hook":
                BRIDGE.hook.emit(data)
            else:
                BRIDGE.received.emit(name, data)
            self._reply({"ok": True, "event": name})
            return

        self._reply({"ok": False, "error": "not found"}, 404)

    def _permission(self):
        data = self._read_body()
        timeout = float(STATUS.get("approval_timeout") or 0)
        if not data or not STATUS.get("approvals_on") or timeout <= 0:
            ledger.record("hook", src="permission", ev="PermissionRequest",
                          tool=(data or {}).get("tool_name") or "",
                          sid=(data or {}).get("session_id") or "",
                          result="dropped", detail="approvals_off")
            self._reply_empty()             # 不在桌宠上审批：什么都不回，照常在窗口里问你
            return
        ledger.record("hook", src="permission", ev="PermissionRequest",
                      tool=data.get("tool_name") or "",
                      sid=data.get("session_id") or "",
                      result="received")
        data["_pids"] = self._chain()
        rid, item = PENDING.open()
        BRIDGE.permission.emit(rid, data)
        deadline = time.time() + timeout
        gone = False
        while time.time() < deadline:
            if item["event"].wait(0.25):
                break
            if self._client_gone():
                gone = True
                break
        PENDING.close(rid)
        result = item["result"]
        if not result:
            try:
                BRIDGE.permission_gone.emit(rid, "gone" if gone else "timeout")
            except RuntimeError:
                pass
            if not gone:
                self._reply_empty()
            return
        self._reply(result)

    do_GET = _handle
    do_POST = _handle

    def log_message(self, *args, **kwargs):
        # 不要往控制台刷日志
        pass


class _HTTPServer(ThreadingHTTPServer):
    # Windows 上开了地址复用，端口被别的程序占着也能绑成功，事件就不知道发给谁了；关掉才会报错、换下一个端口
    allow_reuse_address = os.name != "nt"


class EventServer:
    def __init__(self, port=DEFAULT_PORT):
        self.wanted_port = port
        self.port = None
        self.httpd = None
        self.thread = None

    def start(self):
        last_err = None
        for offset in range(PORT_TRIES):
            port = self.wanted_port + offset
            try:
                self.httpd = _HTTPServer(("127.0.0.1", port), _Handler)
            except OSError as err:
                last_err = err
                continue
            self.httpd.daemon_threads = True
            self.port = self.httpd.server_address[1]
            self.thread = threading.Thread(
                target=self.httpd.serve_forever,
                kwargs={"poll_interval": 0.3},
                daemon=True,
            )
            self.thread.start()
            return self.port
        print("端口都被占了，事件服务没起来：", last_err)
        return None

    def stop(self):
        PENDING.cancel_all()
        if self.httpd is not None:
            try:
                self.httpd.shutdown()
                self.httpd.server_close()
            except Exception:
                pass
            self.httpd = None


def wake_running_instance(preferred_port=None, timeout=1.0):
    """用户重复启动时，向已在运行的本机实例发送 /wake，将其桌宠与主面板唤起置顶。"""
    import urllib.request
    ports = []
    if preferred_port:
        try:
            ports.append(int(preferred_port))
        except (TypeError, ValueError):
            pass
    for offset in range(PORT_TRIES):
        p = DEFAULT_PORT + offset
        if p not in ports:
            ports.append(p)
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    body = json.dumps({"source": WAKE_SOURCE_USER}).encode("utf-8")
    for port in ports:
        try:
            req = urllib.request.Request(f"http://127.0.0.1:{port}/wake", method="POST", data=body)
            with opener.open(req, timeout=timeout) as resp:
                if resp.status == 200:
                    return True
        except Exception:
            continue
    return False
