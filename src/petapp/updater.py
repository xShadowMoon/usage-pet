# -*- coding: utf-8 -*-
"""应用内一键检查与快速更新（支持 Windows 便携版 ZIP 与源码 Git 仓库）。

设计要点：
- 查询 GitHub Releases API（包含 Pre-release，方便 0.x 预览阶段快速迭代），自动走用户配置的代理；
- 便携版（sys.frozen）：后台下载最新 win-x64.zip，必须有配套的 .sha256 并校验通过，
  解压后用独立更新脚本等待当前进程退出、覆盖程序文件（严格保留 data\\ 与用户自定义 assets\\*.gif）并自动重启；
- 源码版：执行 `git pull --ff-only` 后自动重启（若有未提交改动则安全中止并提示）。
"""

import errno
import hashlib
import http.client
import json
import os
import re
import shutil
import socket
import ssl
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
import zipfile

from PySide6.QtCore import QObject, Signal

from . import winutil
from .common import APP_DIR, APP_VERSION, DATA_DIR, GITHUB_REPO, make_url_opener

_VER_RE = re.compile(r"(\d+)\.(\d+)(?:\.(\d+))?(?:\.(\d+))?(?:-([0-9A-Za-z._-]+))?")
_UA = f"usage-pet/{APP_VERSION}"
RETRY_WAITS = (1.5, 3.0)               # 网络抖动时，第 2、3 次尝试之前各等几秒
# 更新脚本运行期间存在的标记，内容是脚本自己的进程号；钩子看到它就不拉起桌宠
UPDATING_FLAG = os.path.join(DATA_DIR, "updating")
_NET_ERRNOS = {errno.ENETUNREACH, errno.EHOSTUNREACH, errno.ENETDOWN, 10050, 10051, 10065}


def is_network_error(err):
    """连不上、断线、超时这类重试可能有用的错误。服务器明确答复的状态码和证书错误不算。"""
    if isinstance(err, urllib.error.HTTPError):
        return False
    if isinstance(err, urllib.error.URLError):
        err = err.reason
    if isinstance(err, ssl.SSLCertVerificationError):
        return False
    if isinstance(err, (socket.gaierror, TimeoutError, ConnectionError, ssl.SSLError, http.client.IncompleteRead)):
        return True
    return isinstance(err, OSError) and err.errno in _NET_ERRNOS


def with_retry(func):
    """网络错误再试两次，其他错误直接抛出。"""
    for wait in RETRY_WAITS:
        try:
            return func()
        except Exception as err:
            if not is_network_error(err):
                raise
            print(f"[更新] 网络错误，{wait:g} 秒后重试：{err!r}")
        time.sleep(wait)
    return func()


def error_text(prefix, err):
    if is_network_error(err):
        print(f"[更新] {prefix}：{err!r}")
        return f"{prefix}：连不上 GitHub，请检查网络后重试"
    return f"{prefix}：{err}"


def update_in_progress(flag=None):
    """更新脚本是否还在替换文件。脚本中途被关掉留下的旧标记会顺手删掉。"""
    flag = flag or UPDATING_FLAG
    try:
        with open(flag, "r", encoding="utf-8-sig") as fh:
            pid = int(fh.read().strip() or 0)
        fresh = time.time() - os.path.getmtime(flag) < 1800      # 进程号可能被别的程序重新用上
    except FileNotFoundError:
        return False
    except (OSError, ValueError):
        pid, fresh = 0, False
    if fresh and winutil.pid_alive(pid):
        return True
    try:
        os.remove(flag)
    except OSError:
        pass
    return False


def parse_version(text):
    """把 v0.4.4 / v0.9.8.1 / 0.4.4-beta 解析成可比较的元组（3 段或 4 段）。"""
    m = _VER_RE.search(str(text or ""))
    if not m:
        return (0, 0, 0)
    a, b, c = int(m.group(1)), int(m.group(2)), int(m.group(3) or 0)
    d = int(m.group(4) or 0)
    return (a, b, c, d) if d > 0 else (a, b, c)


def _version_sort_key(text):
    """严格全序版本键：4 段数字 + 稳定版优先于同号预发布版（如 1.0.0 > 1.0.0-beta）。"""
    m = _VER_RE.search(str(text or ""))
    if not m:
        return ((0, 0, 0, 0), 1, "")
    nums = (int(m.group(1)), int(m.group(2)), int(m.group(3) or 0), int(m.group(4) or 0))
    pre = (m.group(5) or "").strip().lower()
    return (nums, 0 if pre else 1, pre)


def is_newer(remote_tag, current=APP_VERSION):
    return _version_sort_key(remote_tag) > _version_sort_key(current)


def _pick_win_assets(assets):
    zip_url = ""
    zip_name = ""
    sha_url = ""
    for a in assets or []:
        name = str(a.get("name") or "")
        url = str(a.get("browser_download_url") or "")
        low = name.lower()
        if low.endswith("-win-x64.zip") and url:
            zip_url, zip_name = url, name
        elif low.endswith("-win-x64.zip.sha256") and url:
            sha_url = url
    return zip_name, zip_url, sha_url


def check_latest_release(repo=GITHUB_REPO, current=APP_VERSION, include_prerelease=True, timeout=10):
    """查询 GitHub Releases，返回最新版本信息字典。"""
    url = f"https://api.github.com/repos/{repo}/releases?per_page=10"
    req = urllib.request.Request(
        url,
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": _UA,
        },
    )

    def fetch():
        with make_url_opener()(req, timeout=timeout) as resp:
            return resp.read()

    releases = json.loads(with_retry(fetch).decode("utf-8", "ignore"))

    candidates = []
    for rel in releases or []:
        if rel.get("draft"):
            continue
        if not include_prerelease and rel.get("prerelease"):
            continue
        tag = str(rel.get("tag_name") or "").strip()
        if not tag or parse_version(tag) == (0, 0, 0):
            continue
        candidates.append(rel)

    if not candidates:
        return {
            "has_update": False,
            "current": current,
            "latest": current,
            "name": f"v{current}",
            "body": "",
            "html_url": f"https://github.com/{repo}/releases",
            "prerelease": False,
            "zip_name": "",
            "zip_url": "",
            "sha256_url": "",
        }

    best = max(candidates, key=lambda r: _version_sort_key(r.get("tag_name")))
    tag = str(best.get("tag_name") or "").strip()
    zip_name, zip_url, sha_url = _pick_win_assets(best.get("assets"))
    return {
        "has_update": is_newer(tag, current),
        "current": current,
        "latest": tag.lstrip("v"),
        "tag": tag,
        "name": str(best.get("name") or tag),
        "body": str(best.get("body") or "").strip(),
        "html_url": str(best.get("html_url") or f"https://github.com/{repo}/releases"),
        "prerelease": bool(best.get("prerelease")),
        "zip_name": zip_name,
        "zip_url": zip_url,
        "sha256_url": sha_url,
    }


def _is_safe_zip_member(member):
    """跨平台防 Zip-Slip 校验：拒绝反斜杠穿越、驱动器盘符、绝对路径、NUL 字节与 .. 段。"""
    raw = str(member or "")
    if not raw or "\x00" in raw:
        return False
    posix = raw.replace("\\", "/")
    if posix.startswith(("/", "~")):
        return False
    parts = [p for p in posix.split("/") if p not in ("", ".")]
    if not parts:
        return False
    if ":" in parts[0]:
        return False
    return all(p != ".." for p in parts)


def _download_bytes(url, timeout=15):
    req = urllib.request.Request(url, headers={"User-Agent": _UA})

    def fetch():
        with make_url_opener()(req, timeout=timeout) as resp:
            return resp.read()

    return with_retry(fetch)


def download_and_stage_zip(zip_url, updates_dir=None, sha256_url="", progress_cb=None, timeout=60):
    """下载便携版 ZIP、校验 SHA256 并安全解压到 staging 目录，返回包含主程序 exe 的源目录。"""
    if not zip_url:
        raise ValueError("该版本未附带 Windows 便携版 ZIP 包")
    if not sha256_url:
        raise ValueError("该版本没有附带 SHA256 校验文件，没法确认安装包完整，请到发布页手动下载")

    base = updates_dir or os.path.join(DATA_DIR, "updates")
    os.makedirs(base, exist_ok=True)
    zip_path = os.path.join(base, "release.zip")
    stage_dir = os.path.join(base, "staging")

    req = urllib.request.Request(zip_url, headers={"User-Agent": _UA})

    def fetch():
        h = hashlib.sha256()
        with make_url_opener()(req, timeout=timeout) as resp:
            total = int(resp.headers.get("Content-Length") or 0)
            done = 0
            with open(zip_path, "wb") as fh:
                while True:
                    chunk = resp.read(1 << 16)
                    if not chunk:
                        break
                    fh.write(chunk)
                    h.update(chunk)
                    done += len(chunk)
                    if progress_cb and total > 0:
                        progress_cb(min(99, int(done * 100 / total)))
        if done < total:               # 中途断线时 read() 只会返回空，不报错
            raise http.client.IncompleteRead(b"", total - done)
        return h

    h = with_retry(fetch)

    if sha256_url:
        raw_sha = _download_bytes(sha256_url, timeout=15).decode("utf-8-sig", "ignore").strip()
        expected = raw_sha.split()[0].lower() if raw_sha else ""
        actual = h.hexdigest().lower()
        if not re.fullmatch(r"[0-9a-f]{64}", expected):
            try:
                os.remove(zip_path)
            except OSError:
                pass
            raise ValueError("安装包 SHA256 校验文件格式异常，已安全中止更新")
        if actual != expected:
            try:
                os.remove(zip_path)
            except OSError:
                pass
            raise ValueError(f"安装包 SHA256 校验失败（期望 {expected[:12]}…，实际 {actual[:12]}…）")

    if os.path.isdir(stage_dir):
        shutil.rmtree(stage_dir, ignore_errors=True)
    os.makedirs(stage_dir, exist_ok=True)

    real_stage = os.path.realpath(stage_dir)
    try:
        with zipfile.ZipFile(zip_path, "r") as zf:
            for member in zf.namelist():
                if not _is_safe_zip_member(member):
                    raise ValueError(f"压缩包包含非法路径：{member}")
                rel_parts = [p for p in member.replace("\\", "/").split("/") if p not in ("", ".")]
                target = os.path.realpath(os.path.join(real_stage, *rel_parts))
                if os.path.commonpath([real_stage, target]) != real_stage:
                    raise ValueError(f"压缩包包含非法路径：{member}")
            zf.extractall(stage_dir)
    except Exception:
        shutil.rmtree(stage_dir, ignore_errors=True)
        try:
            os.remove(zip_path)
        except OSError:
            pass
        raise

    # 定位解压后的根目录（兼容 usage-pet/、claude-pet/ 单顶层目录或直接平铺）
    for folder in ("usage-pet", "claude-pet", ""):
        cand = os.path.join(stage_dir, folder) if folder else stage_dir
        for exe_name in ("usage-pet.exe", "claude-pet.exe"):
            if os.path.isfile(os.path.join(cand, exe_name)):
                return cand, zip_path
    shutil.rmtree(stage_dir, ignore_errors=True)
    raise ValueError("压缩包中未找到主程序可执行文件（usage-pet.exe / claude-pet.exe），已取消更新")


def _ps_quote(text):
    """PowerShell 单引号字面量转义（兼容弯引号，完全无视 $、%、&、空格与中文路径）。"""
    s = str(text or "")
    for ch in ("'", "\u2018", "\u2019", "\u201a", "\u201b"):
        s = s.replace(ch, ch + ch)
    return "'" + s + "'"


def write_windows_update_script(stage_root, app_dir=APP_DIR, pid=None, updates_dir=None):
    """生成 Windows PowerShell 自更新脚本：
    1. 真正等待主进程退出（修复旧版 cmd 下 DETACHED_PROCESS 导致 timeout 立刻失效的问题）；
    2. 校验主程序、CLI 可执行文件与 python312.dll 已完全解锁后才开始覆盖，绝不半途写坏 _internal；
    3. 覆盖前先备份旧版可执行文件与 _internal 到 rollback 目录，更新中途失败自动回滚并清理残余新 exe；
    4. 严格保留 data\\、assets\\skins\\ 与用户顶层 assets\\*.gif；
    5. 更新完成后稳妥重启新版程序、清理 staging/release.zip 并记录完整 update.log；
    6. 运行期间放一个 data\\updating 标记挡住钩子自动拉起，覆盖和回滚前再关掉从本目录启动的桌宠。
       不借用 no-autowake：那是用户自己的开关，脚本中途被关掉时会把它留在关闭状态。
    """
    base = updates_dir or os.path.join(DATA_DIR, "updates")
    os.makedirs(base, exist_ok=True)
    script_path = os.path.join(base, "apply_update.ps1")
    log_path = os.path.join(base, "update.log")
    rollback_dir = os.path.join(base, "rollback")
    stage_parent = os.path.join(base, "staging")
    release_zip = os.path.join(base, "release.zip")
    pid_val = int(os.getpid() if pid is None else pid)

    content = f"""$ErrorActionPreference = 'Stop'
$Src = {_ps_quote(stage_root)}
$StageRoot = {_ps_quote(stage_parent)}
$ReleaseZip = {_ps_quote(release_zip)}
$Dst = {_ps_quote(app_dir)}
$DstNames = @({_ps_quote(os.path.abspath(app_dir))}, {_ps_quote(os.path.realpath(app_dir))})
$Rollback = {_ps_quote(rollback_dir)}
$TargetPid = {pid_val}
$Log = {_ps_quote(log_path)}
$Modified = $false
$Flag = Join-Path (Join-Path $Dst 'data') 'updating'
$ProgramDirs = @('assets\\default', 'assets\\presets', 'assets\\brands', 'tools')

function Write-Log([string]$Msg) {{
    $ts = Get-Date -Format 'yyyy-MM-dd HH:mm:ss'
    Add-Content -LiteralPath $Log -Value "[$ts] $Msg" -Encoding UTF8 -ErrorAction SilentlyContinue
}}

function Wait-Unlocked([string]$Path, [int]$MaxSec = 15) {{
    if (-not (Test-Path -LiteralPath $Path)) {{ return $true }}
    for ($i = 0; $i -lt ($MaxSec * 2); $i++) {{
        try {{
            $fs = [System.IO.File]::Open($Path, [System.IO.FileMode]::Open, [System.IO.FileAccess]::ReadWrite, [System.IO.FileShare]::None)
            $fs.Close()
            return $true
        }} catch {{
            Start-Sleep -Milliseconds 500
        }}
    }}
    return $false
}}

function Invoke-Robocopy([string]$From, [string]$To, [string]$ModeFlag) {{
    if (-not (Test-Path -LiteralPath $From)) {{ return }}
    & robocopy $From $To $ModeFlag /R:5 /W:1 /NFL /NDL /NJH /NJS /NP | Out-Null
    $rc = $LASTEXITCODE
    if ($rc -ge 8) {{
        throw "robocopy failed ($rc): $From -> $To"
    }}
}}

function Copy-FileRetry([string]$From, [string]$To) {{
    for ($i = 0; $i -lt 8; $i++) {{
        try {{
            Copy-Item -LiteralPath $From -Destination $To -Force
            return
        }} catch {{
            if ($i -eq 7) {{ throw }}
            Start-Sleep -Milliseconds 500
        }}
    }}
}}

# 更新期间又被拉起来的桌宠会占住程序文件，只关从本目录启动的
function Stop-Strays {{
    foreach ($p in @(Get-Process -Name 'usage-pet', 'usage-pet-cli', 'claude-pet', 'claude-pet-cli' -ErrorAction SilentlyContinue)) {{
        if ($p.Path -and ($DstNames -contains (Split-Path -Parent $p.Path))) {{
            Write-Log "Stopping $($p.ProcessName) (PID=$($p.Id)) started during update..."
            Stop-Process -Id $p.Id -Force -ErrorAction SilentlyContinue
            Wait-Process -Id $p.Id -Timeout 10 -ErrorAction SilentlyContinue
        }}
    }}
}}

function Clear-Flag {{
    Remove-Item -LiteralPath $Flag -Force -ErrorAction SilentlyContinue
}}

Write-Log "=== Start update (PID=$TargetPid) ==="
try {{
    [System.IO.Directory]::CreateDirectory((Split-Path -Parent $Flag)) | Out-Null
    [System.IO.File]::WriteAllText($Flag, "$PID")
}} catch {{
    Write-Log "Cannot write update flag: $($_.Exception.Message)"
}}
Write-Log "SRC=$Src"
Write-Log "DST=$Dst"

try {{
    # 1. 等待旧进程完全退出（最长 20 秒，超时后安全兜底结束旧进程）
    for ($i = 0; $i -lt 40; $i++) {{
        $proc = Get-Process -Id $TargetPid -ErrorAction SilentlyContinue
        if (-not $proc) {{ break }}
        Start-Sleep -Milliseconds 500
    }}
    $still = Get-Process -Id $TargetPid -ErrorAction SilentlyContinue
    if ($still) {{
        Write-Log "Target PID $TargetPid still alive after 20s, stopping it..."
        Stop-Process -Id $TargetPid -Force -ErrorAction SilentlyContinue
        Start-Sleep -Milliseconds 1500
    }}
    Stop-Strays

    # 2. 确认可执行文件与 Python 运行库已彻底释放锁，否则绝不破坏旧目录
    $pyDll = Join-Path (Join-Path $Dst '_internal') 'python312.dll'
    foreach ($exeName in @('usage-pet.exe', 'usage-pet-cli.exe', 'claude-pet.exe', 'claude-pet-cli.exe')) {{
        $candExe = Join-Path $Dst $exeName
        if (-not (Wait-Unlocked $candExe 15)) {{
            throw "$exeName is still locked, aborting update safely"
        }}
    }}
    if (-not (Wait-Unlocked $pyDll 15)) {{
        throw "_internal\\python312.dll is still locked, aborting update safely"
    }}

    # 2.5 写入前备份当前二进制到 rollback 目录，确保更新中途失败可自动回滚
    if (Test-Path -LiteralPath $Rollback) {{
        Remove-Item -LiteralPath $Rollback -Recurse -Force -ErrorAction SilentlyContinue
    }}
    [System.IO.Directory]::CreateDirectory($Rollback) | Out-Null
    foreach ($binName in @('usage-pet.exe', 'usage-pet-cli.exe', 'claude-pet.exe', 'claude-pet-cli.exe')) {{
        $binDst = Join-Path $Dst $binName
        if (Test-Path -LiteralPath $binDst) {{
            Copy-FileRetry $binDst (Join-Path $Rollback $binName)
        }}
    }}
    if (Test-Path -LiteralPath (Join-Path $Dst '_internal')) {{
        Write-Log "Backing up _internal for rollback safety..."
        Invoke-Robocopy (Join-Path $Dst '_internal') (Join-Path $Rollback '_internal') '/MIR'
    }}
    foreach ($dirName in $ProgramDirs) {{
        Invoke-Robocopy (Join-Path $Dst $dirName) (Join-Path $Rollback $dirName) '/MIR'
    }}
    Get-ChildItem -LiteralPath $Src -File | ForEach-Object {{
        $oldFile = Join-Path $Dst $_.Name
        if (Test-Path -LiteralPath $oldFile) {{
            Copy-FileRetry $oldFile (Join-Path $Rollback $_.Name)
        }}
    }}

    # 3. 覆盖程序文件（严格保留 data\\、assets\\skins\\ 与用户自定义顶层 assets\\*.gif）
    Stop-Strays
    $Modified = $true
    Write-Log "Updating _internal..."
    Invoke-Robocopy (Join-Path $Src '_internal') (Join-Path $Dst '_internal') '/MIR'

    Write-Log "Updating assets\\default..."
    Invoke-Robocopy (Join-Path (Join-Path $Src 'assets') 'default') (Join-Path (Join-Path $Dst 'assets') 'default') '/MIR'

    Write-Log "Updating assets\\presets..."
    Invoke-Robocopy (Join-Path (Join-Path $Src 'assets') 'presets') (Join-Path (Join-Path $Dst 'assets') 'presets') '/MIR'

    Write-Log "Updating assets\\brands..."
    Invoke-Robocopy (Join-Path (Join-Path $Src 'assets') 'brands') (Join-Path (Join-Path $Dst 'assets') 'brands') '/MIR'

    Write-Log "Updating docs..."
    Invoke-Robocopy (Join-Path $Src 'docs') (Join-Path $Dst 'docs') '/E'

    Write-Log "Updating tools..."
    Invoke-Robocopy (Join-Path $Src 'tools') (Join-Path $Dst 'tools') '/MIR'

    $readmeSrc = Join-Path (Join-Path $Src 'assets') 'README.md'
    if (Test-Path -LiteralPath $readmeSrc) {{
        $assetsDst = Join-Path $Dst 'assets'
        [System.IO.Directory]::CreateDirectory($assetsDst) | Out-Null
        Copy-FileRetry $readmeSrc (Join-Path $assetsDst 'README.md')
    }}

    Write-Log "Updating top-level executables & scripts..."
    Stop-Strays
    Get-ChildItem -LiteralPath $Src -File | ForEach-Object {{
        Copy-FileRetry $_.FullName (Join-Path $Dst $_.Name)
    }}

    # 3.5 若新版已迁移为 usage-pet.exe，清理旧名 claude-pet.exe 防止快捷方式误启旧版字节码
    if (Test-Path -LiteralPath (Join-Path $Src 'usage-pet.exe')) {{
        foreach ($legacyExe in @('claude-pet.exe', 'claude-pet-cli.exe')) {{
            $legacyPath = Join-Path $Dst $legacyExe
            if ((Test-Path -LiteralPath $legacyPath) -and (-not (Test-Path -LiteralPath (Join-Path $Src $legacyExe)))) {{
                Write-Log "Removing legacy executable $legacyExe..."
                Remove-Item -LiteralPath $legacyPath -Force -ErrorAction SilentlyContinue
            }}
        }}
    }}

    # 4. 等待文件系统与杀软扫描稳定后重启新版桌宠（优先 usage-pet.exe，兼容旧版 claude-pet.exe）
    Start-Sleep -Milliseconds 800
    $launchExe = Join-Path $Dst 'usage-pet.exe'
    if (-not (Test-Path -LiteralPath $launchExe)) {{
        $launchExe = Join-Path $Dst 'claude-pet.exe'
    }}
    Write-Log "Launching updated $launchExe..."
    Clear-Flag
    Start-Process -FilePath $launchExe -WorkingDirectory $Dst

    # 5. 清理临时解压、安装包与回滚目录
    Remove-Item -LiteralPath $Src -Recurse -Force -ErrorAction SilentlyContinue
    if (Test-Path -LiteralPath $StageRoot) {{
        Remove-Item -LiteralPath $StageRoot -Recurse -Force -ErrorAction SilentlyContinue
    }}
    if (Test-Path -LiteralPath $ReleaseZip) {{
        Remove-Item -LiteralPath $ReleaseZip -Force -ErrorAction SilentlyContinue
    }}
    Remove-Item -LiteralPath $Rollback -Recurse -Force -ErrorAction SilentlyContinue
    Write-Log "=== Update succeeded ==="
}} catch {{
    Write-Log "ERROR: $($_.Exception.Message)"
    if ($Modified -and (Test-Path -LiteralPath $Rollback)) {{
        Write-Log "Attempting automatic rollback to previous version..."
        try {{
            Stop-Strays
            if (Test-Path -LiteralPath (Join-Path $Rollback '_internal')) {{
                Invoke-Robocopy (Join-Path $Rollback '_internal') (Join-Path $Dst '_internal') '/MIR'
            }}
            foreach ($dirName in $ProgramDirs) {{
                Invoke-Robocopy (Join-Path $Rollback $dirName) (Join-Path $Dst $dirName) '/MIR'
            }}
            Get-ChildItem -LiteralPath $Rollback -File | ForEach-Object {{
                Copy-FileRetry $_.FullName (Join-Path $Dst $_.Name)
            }}
            # 清理 rollback 中原本不存在的新增 exe（避免 claude-pet -> usage-pet 回滚后优先拉起坏的新 exe）
            foreach ($binName in @('usage-pet.exe', 'usage-pet-cli.exe', 'claude-pet.exe', 'claude-pet-cli.exe')) {{
                $rbBin = Join-Path $Rollback $binName
                $dstBin = Join-Path $Dst $binName
                if ((-not (Test-Path -LiteralPath $rbBin)) -and (Test-Path -LiteralPath $dstBin)) {{
                    Remove-Item -LiteralPath $dstBin -Force -ErrorAction SilentlyContinue
                }}
            }}
            Write-Log "Rollback completed."
        }} catch {{
            Write-Log "Rollback failed: $($_.Exception.Message)"
        }}
    }}
    Clear-Flag
    foreach ($fbName in @('usage-pet.exe', 'claude-pet.exe')) {{
        $exeFallback = Join-Path $Dst $fbName
        if (Test-Path -LiteralPath $exeFallback) {{
            Start-Process -FilePath $exeFallback -WorkingDirectory $Dst -ErrorAction SilentlyContinue
            break
        }}
    }}
    exit 1
}}
"""
    # UTF-8 with BOM：确保 Windows 内置 PowerShell 5.1 正确识别中文路径
    with open(script_path, "w", encoding="utf-8-sig", newline="\r\n") as fh:
        fh.write(content)
    return script_path


def launch_windows_update(script_path, app_dir=APP_DIR):
    # 使用 CREATE_NO_WINDOW + CREATE_NEW_PROCESS_GROUP，cwd 放在 updates 目录不占用 app_dir 句柄
    flags = (0x08000000 | 0x00000200) if sys.platform.startswith("win") else 0
    work_dir = os.path.dirname(os.path.abspath(script_path)) or app_dir
    subprocess.Popen(
        [
            "powershell.exe",
            "-NoProfile",
            "-NonInteractive",
            "-ExecutionPolicy", "Bypass",
            "-WindowStyle", "Hidden",
            "-File", script_path,
        ],
        cwd=work_dir,
        creationflags=flags,
        close_fds=True,
    )


def run_git_update(app_dir=APP_DIR):
    """源码版通过 git pull --ff-only 快速更新。"""
    if not os.path.isdir(os.path.join(app_dir, ".git")):
        return False, "当前目录不是 Git 仓库，请前往 GitHub Releases 下载便携版"
    if shutil.which("git") is None:
        return False, "系统未安装 git，请手动下载新版"
    extra = {"creationflags": 0x08000000} if sys.platform.startswith("win") else {}
    st = subprocess.run(
        ["git", "status", "--porcelain"],
        cwd=app_dir, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=10,
        **extra,
    )
    if st.returncode != 0:
        return False, st.stderr.strip() or "检查 git 状态失败"
    if st.stdout.strip():
        return False, "当前源码目录有未提交的本地修改，为防覆盖已取消自动 pull"
    res = subprocess.run(
        ["git", "pull", "--ff-only"],
        cwd=app_dir, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30,
        **extra,
    )
    if res.returncode != 0:
        return False, (res.stderr or res.stdout or "git pull 失败").strip()
    return True, (res.stdout or "已拉取最新代码").strip()


class UpdateWorker(QObject):
    """后台检查与下载更新的异步桥，保证 Qt 主线程零卡顿。"""
    checked = Signal(dict)          # 成功查到版本信息
    progress = Signal(int, str)     # (百分比 0-100, 提示文字)
    ready_portable = Signal(str)    # (apply_update.ps1 路径)
    ready_source = Signal(str)      # (git pull 成功信息)
    failed = Signal(str)            # 错误信息

    def __init__(self, parent=None):
        super().__init__(parent)
        self._busy = False

    def is_busy(self):
        return self._busy

    def check_async(self, silent=False):
        if self._busy:
            return
        self._busy = True

        def job():
            try:
                info = check_latest_release()
                info["silent"] = bool(silent)
                self.checked.emit(info)
            except Exception as err:
                if not silent:
                    self.failed.emit(error_text("检查更新失败", err))
            finally:
                self._busy = False

        threading.Thread(target=job, daemon=True).start()

    def apply_async(self, info):
        if self._busy:
            return
        self._busy = True

        def job():
            try:
                if getattr(sys, "frozen", False):
                    if not sys.platform.startswith("win"):
                        self.failed.emit("当前系统暂不支持应用内自动覆盖，请前往 GitHub Releases 下载最新安装包")
                        return
                    self.progress.emit(1, "正在下载新版安装包…")
                    stage_root, _ = download_and_stage_zip(
                        info.get("zip_url") or "",
                        sha256_url=info.get("sha256_url") or "",
                        progress_cb=lambda pct: self.progress.emit(pct, f"正在下载更新… {pct}%"),
                    )
                    self.progress.emit(100, "下载校验完成，准备重启应用更新…")
                    script = write_windows_update_script(stage_root, APP_DIR, os.getpid())
                    self.ready_portable.emit(script)
                else:
                    self.progress.emit(50, "正在通过 git pull 拉取最新代码…")
                    ok, msg = run_git_update(APP_DIR)
                    if ok:
                        self.ready_source.emit(msg)
                    else:
                        self.failed.emit(msg)
            except Exception as err:
                self.failed.emit(error_text("更新失败", err))
            finally:
                self._busy = False

        threading.Thread(target=job, daemon=True).start()
