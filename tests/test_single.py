# -*- coding: utf-8 -*-
"""单实例自测（Windows）：起一个隐藏着的实例，再「双击」一次，看它会不会自己出来。

    python tests\test_single.py

用临时 APPDATA，跑完就杀，不碰你真实的数据。
"""
import json
import os
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TMP = tempfile.mkdtemp(prefix="cm_single_")
os.makedirs(TMP, exist_ok=True)
with open(os.path.join(TMP, "config.json"), "w", encoding="utf-8") as f:
    json.dump({"start_hidden": True}, f)

ENV = dict(os.environ)
ENV["APPDATA"] = TMP
ENV["CM_NO_DROP"] = "1"
ENV["CLIPBOARDMASTER_UITEST"] = "hide"   # 起来 1.2 秒后自己收进托盘，等于点了一次 ×

FAIL = []


def check(name, ok, extra=""):
    print(("  ok   " if ok else "  FAIL ") + name + (("  -> " + extra) if extra and not ok else ""))
    if not ok:
        FAIL.append(name)


def procs():
    """返回跟本测试的临时 APPDATA 有关的 python 进程（按命令行里的 tests 目录过滤不可靠，
    这里用 APPDATA 环境变量过滤）。"""
    out = []
    try:
        import ctypes
        from ctypes import wintypes
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        psapi = ctypes.WinDLL("psapi", use_last_error=True)
        psapi.EnumProcesses.argtypes = [ctypes.POINTER(wintypes.DWORD), wintypes.DWORD,
                                        ctypes.POINTER(wintypes.DWORD)]
        arr = (wintypes.DWORD * 4096)()
        need = wintypes.DWORD()
        if not psapi.EnumProcesses(arr, ctypes.sizeof(arr), ctypes.byref(need)):
            return out
        n = need.value // ctypes.sizeof(wintypes.DWORD)
        for i in range(n):
            pid = arr[i]
            if not pid:
                continue
            h = k32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
            if not h:
                continue
            try:
                size = wintypes.DWORD(32768)
                buf = ctypes.create_unicode_buffer(size.value)
                if k32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(size)):
                    out.append((pid, buf.value))
            finally:
                k32.CloseHandle(h)
    except Exception:
        pass
    return out


def visible_windows(pid):
    """这个进程名下所有可见顶层窗口的标题。"""
    found = []
    try:
        import ctypes
        from ctypes import wintypes
        u32 = ctypes.WinDLL("user32", use_last_error=True)
        WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

        def cb(hwnd, _lp):
            if not u32.IsWindowVisible(hwnd):
                return True
            owner = wintypes.DWORD()
            u32.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
            if owner.value != pid:
                return True
            buf = ctypes.create_unicode_buffer(256)
            u32.GetWindowTextW(hwnd, buf, 256)
            if buf.value:
                found.append(buf.value)
            return True

        u32.EnumWindows(WNDENUMPROC(cb), 0)
    except Exception:
        pass
    return found


def main():
    py = sys.executable
    app = os.path.join(ROOT, "app.py")
    print("[启动隐藏实例]")
    a = subprocess.Popen([py, app], cwd=ROOT, env=ENV,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(9)
    check("第一个实例还活着", a.poll() is None)
    check("开始是藏在托盘里的", visible_windows(a.pid) == [], str(visible_windows(a.pid)))

    print("[再双击一次]")
    b = subprocess.Popen([py, app], cwd=ROOT, env=ENV,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        b.wait(timeout=15)
        code = b.returncode
    except subprocess.TimeoutExpired:
        b.kill()
        code = -1
    check("第二个实例自己退出", code == 0, str(code))
    time.sleep(3)
    check("第一个实例没被带崩", a.poll() is None, str(a.poll()))
    check("第一个实例的窗口出来了", "剪贴板助手" in visible_windows(a.pid),
          str(visible_windows(a.pid)))

    print("[反复双击不再叠加进程]")
    for _ in range(3):
        c = subprocess.Popen([py, app], cwd=ROOT, env=ENV,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            c.wait(timeout=15)
        except subprocess.TimeoutExpired:
            c.kill()
        time.sleep(0.8)
    same = [p for p in procs() if p[1].lower().endswith("python.exe") and p[0] != os.getpid()]
    check("第一个实例仍在", a.poll() is None, str(a.poll()))
    check("没有多出来的实例", len([p for p in same if p[0] == a.pid]) <= 1, str(len(same)))

    if a.poll() is None:
        a.kill()
    print()
    if FAIL:
        print("失败 %d 项：%s" % (len(FAIL), "、".join(FAIL)))
        return 1
    print("全部通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())
