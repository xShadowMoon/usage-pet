# -*- coding: utf-8 -*-
"""人在不在电脑前：锁屏或好一阵没碰键鼠、又没有 AI 在干活时，额度少问几次，回来马上补问。

只有一个全局状态，由主窗口每几秒更新一次，各个查询线程自己来看。
"""

import ctypes
import sys
import time

IDLE_AWAY_S = 10 * 60
AWAY_GAP_S = 25 * 60        # 离开时最多隔这么久问一次；比"半小时就算旧数据"短，数字不会消失
BACK_GRACE_S = 90           # 刚回来这一小会儿，数据还在补，不算旧

IS_WIN = sys.platform.startswith("win")

_since = None               # 从什么时候起不在；None 表示在
_back_at = 0.0


def _session_lock_flag():
    """问 Windows 当前会话锁没锁：True / False，问不到返回 None。"""
    try:
        wts = ctypes.WinDLL("wtsapi32", use_last_error=True)
        query = wts.WTSQuerySessionInformationW
        query.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_int, ctypes.POINTER(ctypes.c_void_p),
                          ctypes.POINTER(ctypes.c_uint32)]
        query.restype = ctypes.c_int
        wts.WTSFreeMemory.argtypes = [ctypes.c_void_p]
        buf, size = ctypes.c_void_p(), ctypes.c_uint32()
        if not query(None, 0xFFFFFFFF, 25, ctypes.byref(buf), ctypes.byref(size)):       # 当前会话，WTSSessionInfoEx
            return None
        try:
            raw = ctypes.string_at(buf, size.value)
        finally:
            wts.WTSFreeMemory(buf)
        return parse_session_info(raw)
    except Exception:
        return None


def parse_session_info(raw):
    """WTSINFOEXW：开头是 Level，对齐到 8 字节后依次是 SessionId、SessionState、SessionFlags（0 锁了，1 没锁）。"""
    if len(raw) < 20 or int.from_bytes(raw[:4], "little") != 1:
        return None
    return {0: True, 1: False}.get(int.from_bytes(raw[16:20], "little"))


def screen_locked():
    """Windows 是不是锁屏了。其他系统一律当没锁。"""
    if not IS_WIN:
        return False
    locked = _session_lock_flag()
    if locked is not None:
        return locked
    try:        # 问不到时退一步：输密码的界面上，普通程序打不开输入桌面（停在锁屏封面时看不出来）
        user32 = ctypes.WinDLL("user32", use_last_error=True)
        user32.OpenInputDesktop.restype = ctypes.c_void_p
        user32.CloseDesktop.argtypes = [ctypes.c_void_p]
        desk = user32.OpenInputDesktop(0, False, 0x0001)      # DESKTOP_READOBJECTS
        if not desk:
            return True
        user32.CloseDesktop(desk)
        return False
    except Exception:
        return False


def update(locked, idle_s, working, now=None):
    """更新状态；刚回来返回离开了多少秒，其他时候返回 0。"""
    global _since, _back_at
    now = time.time() if now is None else now
    gone = not working and (locked or (idle_s or 0) >= IDLE_AWAY_S)
    if gone:
        if _since is None:
            _since = now
        return 0
    if _since is None:
        return 0
    away_s, _since, _back_at = now - _since, None, now
    return away_s


def away():
    return _since is not None


def settling(now=None):
    """不在，或者刚回来还在补数据：这时候数字旧一点是正常的。"""
    now = time.time() if now is None else now
    return away() or 0 <= now - _back_at < BACK_GRACE_S


def hold(last_try, resets=(), now=None):
    """现在该不该先别问：人不在、上次问过没多久、中间也没有窗口到点重置。"""
    if not away():
        return False
    now = time.time() if now is None else now
    if now - last_try >= AWAY_GAP_S:
        return False
    return not any(r and last_try < r <= now for r in resets)
