# -*- coding: utf-8 -*-
"""剪贴板底层：文本 / 图片(DIB) / 文件(HDROP) 的读写，全部走 Win32 API。

要点（踩过的坑）：
- 所有句柄类型必须显式声明，否则 x64 下被截断成 32 位；
- 剪贴板随时可能被别的进程占用，读写都要重试；
- 读 DIB 要自己算行对齐（24/32bpp，行按 4 字节对齐，默认自下而上）。
"""
import ctypes
import hashlib
import io
import struct
import time
from ctypes import wintypes

CF_TEXT = 1
CF_BITMAP = 2
CF_DIB = 8
CF_UNICODETEXT = 13
CF_HDROP = 15
GMEM_MOVEABLE = 0x0002
GMEM_ZEROINIT = 0x0040
BI_RGB = 0
BI_BITFIELDS = 3

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
shell32 = ctypes.WinDLL("shell32", use_last_error=True)

user32.OpenClipboard.argtypes = [wintypes.HWND]
user32.OpenClipboard.restype = wintypes.BOOL
user32.CloseClipboard.restype = wintypes.BOOL
user32.EmptyClipboard.restype = wintypes.BOOL
user32.GetClipboardData.argtypes = [wintypes.UINT]
user32.GetClipboardData.restype = wintypes.HANDLE
user32.SetClipboardData.argtypes = [wintypes.UINT, wintypes.HANDLE]
user32.SetClipboardData.restype = wintypes.HANDLE
user32.IsClipboardFormatAvailable.argtypes = [wintypes.UINT]
user32.IsClipboardFormatAvailable.restype = wintypes.BOOL
user32.GetClipboardSequenceNumber.restype = wintypes.DWORD

kernel32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
kernel32.GlobalAlloc.restype = wintypes.HGLOBAL
kernel32.GlobalLock.argtypes = [wintypes.HGLOBAL]
kernel32.GlobalLock.restype = ctypes.c_void_p
kernel32.GlobalUnlock.argtypes = [wintypes.HGLOBAL]
kernel32.GlobalUnlock.restype = wintypes.BOOL
kernel32.GlobalFree.argtypes = [wintypes.HGLOBAL]
kernel32.GlobalFree.restype = wintypes.HGLOBAL
kernel32.GlobalSize.argtypes = [wintypes.HGLOBAL]
kernel32.GlobalSize.restype = ctypes.c_size_t

shell32.DragQueryFileW.argtypes = [wintypes.HANDLE, wintypes.UINT, wintypes.LPWSTR, wintypes.UINT]
shell32.DragQueryFileW.restype = wintypes.UINT


class DROPFILES(ctypes.Structure):
    _fields_ = [("pFiles", wintypes.DWORD), ("pt", wintypes.POINT),
                ("fNC", wintypes.BOOL), ("fWide", wintypes.BOOL)]


def seq():
    return int(user32.GetClipboardSequenceNumber())


def _locked(fn, retries=10, delay=0.05):
    for _ in range(retries):
        if user32.OpenClipboard(None):
            try:
                return fn()
            finally:
                user32.CloseClipboard()
        time.sleep(delay)
    return None


# ----------------------------------------------------------------- 读

def _read_text_locked():
    h = user32.GetClipboardData(CF_UNICODETEXT)
    if not h:
        return None
    p = kernel32.GlobalLock(h)
    if not p:
        return None
    try:
        return ctypes.wstring_at(p)
    finally:
        kernel32.GlobalUnlock(h)


def read_clipboard_text():
    return _locked(_read_text_locked)


def _read_hdrop_locked():
    h = user32.GetClipboardData(CF_HDROP)
    if not h:
        return []
    n = shell32.DragQueryFileW(h, 0xFFFFFFFF, None, 0)
    out = []
    for i in range(n):
        buf = ctypes.create_unicode_buffer(32768)
        ln = shell32.DragQueryFileW(h, i, buf, 32768)
        if ln:
            out.append(buf.value)
    return out


def read_clipboard_files():
    return _locked(_read_hdrop_locked) or []


def _read_dib_locked():
    h = user32.GetClipboardData(CF_DIB)
    if not h:
        return None
    p = kernel32.GlobalLock(h)
    if not p:
        return None
    try:
        size = int(kernel32.GlobalSize(h))
        if size <= 40:
            return None
        return ctypes.string_at(p, size)
    finally:
        kernel32.GlobalUnlock(h)


def dib_to_image(data):
    """BITMAPINFO -> PIL.Image（24/32bpp 直读，8/4/1bpp 走调色板）。"""
    from PIL import Image
    if not data or len(data) < 40:
        return None
    bi_size, w, h, planes, bpp, comp = struct.unpack_from("<IiiHHI", data, 0)
    if w <= 0 or h == 0 or w > 20000 or abs(h) > 20000:
        return None
    top_down = h < 0
    h = abs(h)
    clr_used = struct.unpack_from("<I", data, 32)[0]
    offset = bi_size
    palette = None
    if bpp <= 8:
        n = clr_used or (1 << bpp)
        palette = []
        for i in range(n):
            b, g, r, _ = data[offset + i * 4: offset + i * 4 + 4]
            palette.append((r, g, b))
        offset += n * 4
    try:
        if bpp == 32:
            stride = w * 4
            img = Image.frombuffer("RGB", (w, h), data[offset:offset + stride * h],
                                   "raw", "BGRX", stride, 1 if top_down else -1)
            return img.convert("RGB")
        if bpp == 24:
            stride = ((w * 3 + 3) // 4) * 4
            img = Image.frombuffer("RGB", (w, h), data[offset:offset + stride * h],
                                   "raw", "BGR", stride, 1 if top_down else -1)
            return img.convert("RGB")
        if bpp in (8, 4, 1) and palette:
            stride = ((w * bpp + 31) // 32) * 4
            rows = []
            for y in range(h):
                src = offset + y * stride
                line = data[src:src + stride]
                px = []
                if bpp == 8:
                    for x in range(w):
                        px.append(palette[line[x]] if x < len(line) else (0, 0, 0))
                elif bpp == 4:
                    for x in range(w):
                        byte = line[x // 2] if x // 2 < len(line) else 0
                        idx = (byte >> 4) if x % 2 == 0 else (byte & 0x0F)
                        px.append(palette[idx] if idx < len(palette) else (0, 0, 0))
                else:
                    for x in range(w):
                        byte = line[x // 8] if x // 8 < len(line) else 0
                        bit = (byte >> (7 - x % 8)) & 1
                        px.append(palette[bit] if bit < len(palette) else (0, 0, 0))
                rows.append(px)
            if not top_down:
                rows.reverse()
            img = Image.new("RGB", (w, h))
            img.putdata([c for row in rows for c in row])
            return img
    except Exception:
        return None
    return None


# ----------------------------------------------------------------- 写

def _set(fmt, payload):
    # 先把句柄准备好再打开/清空：分配失败时原剪贴板内容还在
    h = kernel32.GlobalAlloc(GMEM_MOVEABLE | GMEM_ZEROINIT, len(payload))
    if not h:
        return False
    p = kernel32.GlobalLock(h)
    if not p:
        kernel32.GlobalFree(h)
        return False
    ctypes.memmove(p, payload, len(payload))
    kernel32.GlobalUnlock(h)
    for _ in range(8):
        if not user32.OpenClipboard(None):
            time.sleep(0.06)
            continue
        try:
            user32.EmptyClipboard()
            if not user32.SetClipboardData(fmt, h):
                kernel32.GlobalFree(h)
                return False
            return True   # 句柄归系统所有，不能再 Free
        finally:
            user32.CloseClipboard()
    kernel32.GlobalFree(h)
    return False


def write_text(text):
    return _set(CF_UNICODETEXT, (text or "").encode("utf-16-le") + b"\x00\x00")


write_clipboard_text = write_text


def write_files(paths):
    paths = [p for p in (paths or []) if p]
    if not paths:
        return False
    head = DROPFILES()
    head.pFiles = ctypes.sizeof(DROPFILES)
    head.fWide = True
    blob = bytes(head) + b"".join(p.encode("utf-16-le") + b"\x00\x00" for p in paths) + b"\x00\x00"
    return _set(CF_HDROP, blob)


def image_to_dib(img):
    if img is None:
        return None
    img = img.convert("RGB")
    w, h = img.size
    try:
        raw = img.tobytes("raw", "BGR;24")      # 每像素 3 字节，BGR 顺序
    except Exception:
        rgb = img.tobytes()
        tmp = bytearray(len(rgb))
        tmp[0::3] = rgb[2::3]
        tmp[1::3] = rgb[1::3]
        tmp[2::3] = rgb[0::3]
        raw = bytes(tmp)
    stride = w * 3
    pad = b"\x00" * ((-stride) % 4)
    rows = [raw[y * stride:(y + 1) * stride] + pad for y in range(h - 1, -1, -1)]
    body = b"".join(rows)
    header = struct.pack("<IiiHHIIiiII", 40, w, h, 1, 24, BI_RGB, len(body), 0, 0, 0, 0)
    return header + body


def write_image(img):
    dib = image_to_dib(img)
    if not dib:
        return False
    return _set(CF_DIB, dib)


# ----------------------------------------------------------------- 快照

def png_bytes(img):
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue()


def image_hash(img):
    """按“写回剪贴板时的 DIB 字节”算哈希，和读回来的内容对得上。"""
    dib = image_to_dib(img)
    return hashlib.sha1(dib or b"").hexdigest()


def snapshot():
    """一次拿到剪贴板里最值得记的东西：文本 > 文件 > 图片。"""
    def inner():
        has = lambda f: bool(user32.IsClipboardFormatAvailable(f))
        if has(CF_UNICODETEXT):
            txt = _read_text_locked()
            if txt and txt.strip():
                return {"kind": "text", "text": txt}
        if has(CF_HDROP):
            paths = _read_hdrop_locked()
            if paths:
                return {"kind": "files", "paths": paths}
        if has(CF_DIB):
            data = _read_dib_locked()
            if data:
                img = dib_to_image(data)
                if img is not None:
                    return {"kind": "image", "image": img,
                            "hash": hashlib.sha1(data).hexdigest()}
        return None
    return _locked(inner)


def signature(snap):
    if not snap:
        return None
    if snap["kind"] == "text":
        return ("t", snap["text"])
    if snap["kind"] == "files":
        return ("f", tuple(snap["paths"]))
    return ("i", snap.get("hash") or hashlib.sha1(png_bytes(snap["image"])).hexdigest())
