import ctypes, time
from ctypes import wintypes
u = ctypes.WinDLL("user32")
u.FindWindowW.restype = wintypes.HWND
titles = ["Windows 安全警报", "Windows Security Alert", "Windows Defender 防火墙", "Windows 防火墙"]
found = []
EnumProc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
def cb(h, l):
    n = u.GetWindowTextLengthW(h)
    if n:
        b = ctypes.create_unicode_buffer(n + 1)
        u.GetWindowTextW(h, b, n + 1)
        if "安全" in b.value or "Alert" in b.value or "防火墙" in b.value:
            found.append((h, b.value))
    return True
u.EnumWindows(EnumProc(cb), 0)
print(found)
for h, t in found:
    u.PostMessageW(h, 0x0010, 0, 0)
time.sleep(1)
print("closed?")
