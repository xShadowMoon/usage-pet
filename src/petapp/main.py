# -*- coding: utf-8 -*-
"""启动日志、单实例检查和 Qt 桌宠应用。

用法：
    python main.py            正常启动
    pythonw main.py           启动且不带黑框（Windows）
    python main.py --port 5000  换一个事件端口
"""

import argparse
import os
import sys
import time
import traceback

from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication

from petapp import winutil
from petapp.common import DATA_DIR
from petapp.updater import update_in_progress


def setup_log():
    """pythonw 没有控制台，出了错就写到 data/pet.log 里，方便查。"""
    if sys.stderr is not None and sys.stdout is not None:
        return
    os.makedirs(DATA_DIR, exist_ok=True)
    path = os.path.join(DATA_DIR, "pet.log")
    try:
        if os.path.getsize(path) > 1_000_000:
            os.replace(path, path + ".old")
    except OSError:
        pass
    log = open(path, "a", encoding="utf-8", buffering=1)
    log.write(f"\n==== 启动 {time.strftime('%Y-%m-%d %H:%M:%S')} ====\n")
    sys.stdout = sys.stderr = log

    def hook(kind, value, tb):
        log.write(time.strftime("[%H:%M:%S] "))
        traceback.print_exception(kind, value, tb, file=log)

    sys.excepthook = hook


def launched_by_hook(environ=None):
    """是不是由 Claude Code 的 hook 拉起来的：hook 子进程会继承这些环境变量，双击图标启动则没有。"""
    environ = os.environ if environ is None else environ
    return bool(environ.get("CLAUDE_PROJECT_DIR") or environ.get("CLAUDECODE"))


def main():
    setup_log()
    parser = argparse.ArgumentParser(description="Claude 桌宠")
    parser.add_argument("--port", type=int, default=None, help="本地事件端口，默认 47828")
    parser.add_argument("--after", type=int, default=None, help="等这个进程退出后再启动（重启时用）")
    parser.add_argument("--autowake", action="store_true", help="由 AI 钩子后台自动拉起：若桌宠已在运行则静默退出，不弹窗抢焦点")
    args = parser.parse_args()

    if args.after:
        winutil.wait_for_exit(args.after, 15.0)

    if args.port:
        QSettings("ClaudePet", "ClaudePet").setValue("port", args.port)

    # 更新脚本正在替换程序文件，这时启动会占住文件让更新失败；更新完脚本会自己把桌宠拉起来
    if update_in_progress():
        print("正在更新，更新完会自动启动。")
        return 0

    # 已经有一只在跑了就别再开第二只；仅用户手动重复启动才唤起现有窗口，钩子拉起的（含没带 --autowake 的旧脚本）静默退出
    if not winutil.single_instance():
        if args.autowake or launched_by_hook():
            return 0
        from petapp.server import wake_running_instance
        saved_port = args.port or QSettings("ClaudePet", "ClaudePet").value("port", 47828)
        woke = wake_running_instance(saved_port)
        print("桌宠已经在跑了，已唤起现有窗口。" if woke else "桌宠已经在跑了。")
        return 0

    app = QApplication(sys.argv)
    app.setApplicationName("Claude 桌宠")
    app.setQuitOnLastWindowClosed(False)
    from PySide6.QtGui import QIcon
    from petapp.common import DEFAULT_ASSET_DIR
    for ico_name in ("app.ico", "06_idle.gif"):
        ico_path = os.path.join(DEFAULT_ASSET_DIR, ico_name)
        if os.path.isfile(ico_path):
            app.setWindowIcon(QIcon(ico_path))
            break

    from petapp.window import Pet
    pet = Pet()
    if pet.desktop_show() != "strip":
        pet.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
