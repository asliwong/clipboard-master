# -*- coding: utf-8 -*-
"""
剪贴板助手 v5「纸白」
桌面常驻剪贴板：历史 / 话术库 / 图片与文件中转 / 手机局域网推送。

产品决策
  1. 一屏一个彩色点：白纸 + 墨青强调，彩色只出现在“当前项、选中词、主按钮”。
  2. 一个主操作：单击记录 = 复制；双击文字才展开挑词；图片/文件单击即写回剪贴板。
  3. 渐进披露：设置收进 ⋯，话术用顶部两个字的切换，不占额外高度。
  4. 关闭 ≠ 退出：× 收进托盘，避免监听中断；退出在设置里。

技术：tkinter 自绘；Win32 剪贴板（文本/DIB/HDROP）；jieba 分词；pystray 托盘；
      内置 HTTPServer 做手机 → 电脑的局域网推送（同一 Wi-Fi，无外网）。
"""
import ctypes
import hashlib
import os
import queue
import re
import sys
import threading
import time
import traceback
from ctypes import wintypes

import tkinter as tk
from tkinter import filedialog, font as tkfont

import clip
import lan
import store
import theme as theme_mod

APP_TITLE = "剪贴板助手"
APP_ID = "ClipboardMaster"
MUTEX_NAME = "Local\\ClipboardMaster_SingleInstance"
EVENT_NAME = "Local\\ClipboardMaster_Show"
EVENT_MODIFY_STATE = 0x0002
WAIT_OBJECT_0 = 0

ROW_H = 44
ROW_SNIP = 52
CORNER_R = 16
MAX_CHIPS = 240
CJK_RE = re.compile(r"^[\u3400-\u9fff]$")
SW_RESTORE = 9
SW_SHOW = 5
ERROR_ALREADY_EXISTS = 183
WM_DROPFILES = 0x0233
WM_SHOW_REQUEST = 0x8000 + 1  # WM_APP+1：第二个实例请已运行的窗口出来
GWLP_WNDPROC = -4

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)
shell32 = ctypes.WinDLL("shell32", use_last_error=True)

user32.FindWindowW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]
user32.FindWindowW.restype = wintypes.HWND
user32.GetParent.argtypes = [wintypes.HWND]
user32.GetParent.restype = wintypes.HWND
user32.SetWindowRgn.argtypes = [wintypes.HWND, wintypes.HANDLE, wintypes.BOOL]
user32.SetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_void_p]
user32.SetWindowLongPtrW.restype = ctypes.c_void_p
user32.CallWindowProcW.argtypes = [ctypes.c_void_p, wintypes.HWND, wintypes.UINT,
                                   ctypes.c_size_t, ctypes.c_ssize_t]
user32.CallWindowProcW.restype = ctypes.c_ssize_t
gdi32.CreateRoundRectRgn.argtypes = [ctypes.c_int] * 6
gdi32.CreateRoundRectRgn.restype = wintypes.HANDLE
shell32.DragAcceptFiles.argtypes = [wintypes.HWND, wintypes.BOOL]
shell32.DragFinish.argtypes = [wintypes.HANDLE]
shell32.DragQueryFileW.argtypes = [wintypes.HANDLE, wintypes.UINT, wintypes.LPWSTR, wintypes.UINT]
shell32.DragQueryFileW.restype = wintypes.UINT
# 这几个函数的参数必须显式声明：默认按 32 位整数传参，64 位下 HWND 会被截断，
# 写窗口标题/类名/矩形时就会写坏内存，进程直接 0xC0000409 闪退。
user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
user32.GetClassNameW.restype = ctypes.c_int
user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
user32.GetWindowTextW.restype = ctypes.c_int
user32.GetWindowTextLengthW.argtypes = [wintypes.HWND]
user32.GetWindowTextLengthW.restype = ctypes.c_int
user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
user32.GetWindowRect.restype = wintypes.BOOL
user32.IsWindowVisible.argtypes = [wintypes.HWND]
user32.IsWindowVisible.restype = wintypes.BOOL
user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
user32.GetWindowThreadProcessId.restype = wintypes.DWORD
user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, ctypes.c_size_t, ctypes.c_ssize_t]
user32.PostMessageW.restype = wintypes.BOOL

WNDPROC = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, wintypes.HWND, wintypes.UINT,
                             ctypes.c_size_t, ctypes.c_ssize_t)


def log_exc():
    try:
        os.makedirs(store.DATA_DIR, exist_ok=True)
        with open(os.path.join(store.DATA_DIR, "error.log"), "a", encoding="utf-8") as f:
            f.write("\n=== %s ===\n" % time.strftime("%Y-%m-%d %H:%M:%S"))
            f.write(traceback.format_exc())
    except Exception:
        pass


# ---------------------------------------------------------------- 绘制基元

def _norm_hex(c):
    c = (c or "#000000").strip()
    if len(c) == 4:
        c = "#" + "".join(ch * 2 for ch in c[1:])
    return c


def mix(c1, c2, k):
    a, b = _norm_hex(c1), _norm_hex(c2)
    a = tuple(int(a[i:i + 2], 16) for i in (1, 3, 5))
    b = tuple(int(b[i:i + 2], 16) for i in (1, 3, 5))
    return "#%02X%02X%02X" % tuple(int(a[i] + (b[i] - a[i]) * k) for i in range(3))


def round_pts(x1, y1, x2, y2, r):
    r = max(0.0, min(r, (x2 - x1) / 2, (y2 - y1) / 2))
    return [x1 + r, y1, x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r, x2, y1 + r,
            x2, y2 - r, x2, y2, x2 - r, y2, x2 - r, y2, x1 + r, y2, x1, y2,
            x1, y2 - r, x1, y2 - r, x1, y1 + r, x1, y1 + r, x1, y1]


def round_rect(cv, x1, y1, x2, y2, r, **kw):
    return cv.create_polygon(round_pts(x1, y1, x2, y2, r), smooth=True, **kw)


# ---------------------------------------------------------------- 分词

_jieba = None
_jieba_lock = threading.Lock()


def _get_jieba():
    global _jieba
    with _jieba_lock:
        if _jieba is None:
            try:
                import jieba
                jieba.setLogLevel(60)
                jieba.initialize()
                _jieba = jieba
            except Exception:
                log_exc()
                _jieba = False
        return _jieba or None


def segment_simple(text):
    pattern = (r"[A-Za-z]+(?:['’\-][A-Za-z]+)*"
               r"|\d+(?:[.,:/]\d+)*"
               r"|[\u3400-\u9fff]"
               r"|[^\sA-Za-z0-9\u3400-\u9fff]")
    return re.findall(pattern, text)


def segment(text, mode="smart", filter_single=True, limit=MAX_CHIPS):
    text = text or ""
    if mode == "smart":
        jb = _get_jieba()
        tokens = jb.lcut(text) if jb is not None else segment_simple(text)
    else:
        tokens = segment_simple(text)
    out = []
    for tok in tokens:
        tok = tok.strip()
        if not tok:
            continue
        if filter_single and len(tok) == 1:
            if mode == "simple":
                if re.match(r"[^\w\u3400-\u9fff]", tok):
                    continue
            elif not re.match(r"[0-9A-Za-z]", tok):
                continue
        out.append(tok)
        if len(out) >= limit:
            break
    return out


def join_tokens(words):
    buf = ""
    for w in words:
        if not buf:
            buf = w
            continue
        if re.match(r"[^\w]", w[0]) or re.match(r"[^\w]", buf[-1]):
            buf += w
        elif CJK_RE.match(buf[-1]) and CJK_RE.match(w[0]):
            buf += w
        else:
            buf += " " + w
    return buf


# ---------------------------------------------------------------- 自绘控件

class IconButton(tk.Canvas):
    def __init__(self, master, kind, command, size=26, palette=None):
        super().__init__(master, width=size, height=size, bd=0, highlightthickness=0,
                         cursor="hand2")
        self.size = size
        self.kind = kind
        self.command = command
        self.hover = False
        self.palette = palette or {"text": "#333333", "sub": "#888888", "bg": "#FFFFFF",
                                   "hover": "#F0F0F0"}
        self.bind("<Button-1>", lambda e: self.command())
        self.bind("<Enter>", self._enter)
        self.bind("<Leave>", self._leave)
        self._draw()

    def set_palette(self, t):
        self.palette = {"text": t["text"], "sub": t["sub"], "bg": t["bar"], "hover": t["soft"]}
        self._draw()

    def _enter(self, _e):
        self.hover = True
        self._draw()

    def _leave(self, _e):
        self.hover = False
        self._draw()

    def _draw(self):
        self.delete("all")
        p = self.palette
        s = self.size
        if self.hover:
            self.configure(bg=p["hover"])
        else:
            self.configure(bg=p["bg"])
        c = p["sub"] if not self.hover else p["text"]
        if self.kind == "close":
            self.create_line(9, 9, s - 9, s - 9, fill=c, width=1.4)
            self.create_line(s - 9, 9, 9, s - 9, fill=c, width=1.4)
        else:
            for x in (8, 13, 18):
                self.create_oval(x - 1.1, s / 2 - 1.1, x + 1.1, s / 2 + 1.1, fill=c, outline="")


class Switch(tk.Canvas):
    def __init__(self, master, value, command, palette, width=34, height=18):
        super().__init__(master, width=width, height=height, bd=0, highlightthickness=0,
                         cursor="hand2")
        self.value = bool(value)
        self.command = command
        self.w, self.h = width, height
        self.palette = palette
        self.bind("<Button-1>", self._click)
        self._draw()

    def set_palette(self, palette):
        self.palette = palette
        self._draw()

    def _click(self, _e):
        self.value = not self.value
        self._draw()
        self.command(self.value)

    def _draw(self):
        self.delete("all")
        t = self.palette
        on = self.value
        self.create_oval(1, 1, self.h - 1, self.h - 1,
                         fill=t["accent"] if on else t["line"], outline="")
        self.create_oval(self.w - self.h + 1, 1, self.w - 1, self.h - 1,
                         fill=t["accent"] if on else t["line"], outline="")
        self.create_rectangle(self.h / 2, 0.5, self.w - self.h / 2, self.h - 0.5,
                              fill=t["accent"] if on else t["line"], outline="")
        cx = self.w - self.h / 2 if on else self.h / 2
        self.create_oval(cx - self.h / 2 + 2.5, 2.5, cx + self.h / 2 - 2.5, self.h - 2.5,
                         fill="#FFFFFF", outline="")


class MiniSlider(tk.Canvas):
    def __init__(self, master, value, on_change, on_release, palette, width=104, height=18):
        super().__init__(master, width=width, height=height, bd=0, highlightthickness=0,
                         cursor="hand2")
        self.value = max(0.4, min(1.0, float(value)))
        self.on_change = on_change
        self.on_release = on_release
        self.w, self.h = width, height
        self.palette = palette
        self.bind("<Button-1>", self._set)
        self.bind("<B1-Motion>", self._set)
        self.bind("<ButtonRelease-1>", lambda e: self.on_release())
        self._draw()

    def set_palette(self, palette):
        self.palette = palette
        self._draw()

    def _set(self, e):
        v = (e.x - 4) / max(1, self.w - 8)
        self.value = max(0.4, min(1.0, v))
        self._draw()
        self.on_change(self.value)

    def _draw(self):
        self.delete("all")
        t = self.palette
        y = self.h / 2
        self.create_line(4, y, self.w - 4, y, fill=t["line"], width=1.6)
        x = 4 + (self.w - 8) * self.value
        self.create_line(4, y, x, y, fill=t["accent"], width=1.6)
        self.create_oval(x - 4, y - 4, x + 4, y + 4, fill=t["bg"], outline=t["accent"], width=1.4)


# ---------------------------------------------------------------- 主应用

class App:
    def __init__(self):
        self.cfg = store.Config()
        self.hist = store.History()
        self.snips = store.Snippets()
        self.q = queue.Queue()
        self._stop = threading.Event()
        self._lock = threading.Lock()
        self._self_sig = None

        self.view = self.cfg.data.get("view") if self.cfg.data.get("view") in ("history", "snippets") else "history"
        self.group = None
        self.items = []
        self.row_h = ROW_H
        self._hover_row = -1
        self.current_id = None
        self.current_text = ""

        self.tokens = []
        self.chips = []
        self.sel = set()
        self._drag_sel = None
        self._cut_time = 0.0
        self._drawer_open = False
        self._panel_open = False
        self._editor_open = False
        self._clear_armed = 0.0
        self._last_chip_click = (0.0, -1)
        self._drag = None
        self._resize = None
        self._round_job = None
        self._geo_job = None
        self._list_job = None
        self._chip_job = None
        self._thumbs = {}
        self._qr_ref = None
        self._old_proc = None
        self._wndproc = None
        self._wndprocs = []
        self._drop_hwnd = 0
        self._show_evt = _show_evt
        self.icon = None
        self.bridge = None
        self.drop_ok = False

        # 主题要在首次布局前就位：上次停在「话术库」时，_layout_view 会先画分组，
        # 那时还没有 self.t 就会 AttributeError 直接起不来。
        self.theme_name = theme_mod.resolve(self.cfg.data.get("theme"))
        self.t = dict(theme_mod.THEMES[self.theme_name])

        threading.Thread(target=_get_jieba, daemon=True).start()
        self._build()
        self._layout_view()
        self.apply_theme(theme_mod.resolve(self.cfg.data.get("theme")), save=False)
        if self.hist.items:
            top = self.hist.items[0]
            self.current_id = top.get("id")
            self.current_text = top.get("text") or ""
        self._start_watcher()
        self._start_tray()
        self.root.after(700, self._enable_drop)
        if self.cfg.data.get("lan_enabled"):
            self._start_lan(silent=True)
        self.refresh()
        self.root.after(120, self._apply_round)
        self.root.after(180, self._prune_media)
        self.root.after(260, self._poll)

    # ---------- 构建
    def _pick_font(self):
        fams = set(tkfont.families())
        for name in ("Microsoft YaHei UI", "Microsoft YaHei", "PingFang SC", "Segoe UI"):
            if name in fams:
                return name
        return "TkDefaultFont"

    def _build(self):
        self.root = tk.Tk()
        self.root.title(APP_TITLE)
        self.root.overrideredirect(True)
        geo = self.cfg.data.get("geo") or ""
        if not re.match(r"^\d+x\d+\+-?\d+\+-?\d+$", geo):
            geo = "388x548+120+80"
        self.root.geometry(geo)
        self.root.minsize(330, 420)

        fam = self._pick_font()
        self.f_title = tkfont.Font(family=fam, size=-16, weight="bold")
        self.f_tab = tkfont.Font(family=fam, size=-12)
        self.f_tab_b = tkfont.Font(family=fam, size=-12, weight="bold")
        self.f_ui = tkfont.Font(family=fam, size=-13)
        self.f_sm = tkfont.Font(family=fam, size=-12)
        self.f_sm_b = tkfont.Font(family=fam, size=-12, weight="bold")
        self.f_tiny = tkfont.Font(family=fam, size=-11)

        self.alpha_target = float(self.cfg.data.get("opacity", 1.0))
        try:
            self.root.attributes("-topmost", bool(self.cfg.data.get("topmost", True)))
            self.root.attributes("-alpha", self.alpha_target)
        except Exception:
            pass
        self.root.bind("<Button-1>", self._root_click, add="+")

        # 顶栏：标题 + 视图切换 + ⋯ ×
        self.header = tk.Frame(self.root, height=44)
        self.header.pack(fill="x")
        self.header.pack_propagate(False)
        self.title_lbl = tk.Label(self.header, text=APP_TITLE, font=self.f_title, bd=0,
                                  padx=16, anchor="w")
        self.title_lbl.pack(side="left")

        self.tab_wrap = tk.Frame(self.header)
        self.tab_wrap.pack(side="left", padx=(10, 0))
        self.tab_hist = tk.Label(self.tab_wrap, text="历史", font=self.f_tab, bd=0, cursor="hand2")
        self.tab_hist.pack(side="left", padx=(0, 14))
        self.tab_snip = tk.Label(self.tab_wrap, text="话术", font=self.f_tab, bd=0, cursor="hand2")
        self.tab_snip.pack(side="left")
        self.tab_hist.bind("<Button-1>", lambda e: self.set_view("history"))
        self.tab_snip.bind("<Button-1>", lambda e: self.set_view("snippets"))

        self.btn_close = IconButton(self.header, "close", self.hide_window)
        self.btn_close.pack(side="right", padx=(0, 6))
        self.btn_more = IconButton(self.header, "more", self.toggle_panel)
        self.btn_more.pack(side="right")
        for w in (self.header, self.title_lbl):
            w.bind("<ButtonPress-1>", self._drag_start)
            w.bind("<B1-Motion>", self._drag_move)

        self.hair_top = tk.Frame(self.root, height=1, bd=0)
        self.hair_top.pack(fill="x")

        # 搜索（仅历史）
        self.search_wrap = tk.Frame(self.root, bd=0)
        self.search_var = tk.StringVar()
        self.search_entry = tk.Entry(self.search_wrap, textvariable=self.search_var, bd=0,
                                     relief="flat", font=self.f_ui, highlightthickness=0,
                                     insertwidth=1)
        self.search_entry.pack(fill="x", padx=(2, 2), ipady=3)
        self.search_rule = tk.Frame(self.search_wrap, height=1, bd=0)
        self.search_rule.pack(fill="x", pady=(2, 0))
        self.search_var.trace_add("write", lambda *a: self.refresh())
        self.search_entry.bind("<FocusIn>", self._search_in)
        self.search_entry.bind("<FocusOut>", self._search_out)
        self.search_entry.bind("<Return>", lambda e: None)
        self.search_entry.bind("<Escape>", self._search_escape)

        # 分组行（仅话术）
        self.groups_canvas = tk.Canvas(self.root, height=36, bd=0, highlightthickness=0)
        self.groups_canvas.bind("<Button-1>", self._group_click)
        self.groups_canvas.bind("<Configure>", lambda e: self._draw_groups())

        # 列表
        self.list_wrap = tk.Frame(self.root, bd=0)
        self.list_wrap.pack(fill="both", expand=True, padx=(6, 6))
        self.list_canvas = tk.Canvas(self.list_wrap, bd=0, highlightthickness=0,
                                     height=ROW_H, yscrollincrement=ROW_H)
        self.list_canvas.pack(fill="both", expand=True)
        self.list_wrap.bind("<Configure>", lambda e: self._relayout())
        self.list_canvas.bind("<Configure>", lambda e: self.render())
        self.list_canvas.bind("<Button-1>", self._list_click)
        self.list_canvas.bind("<Double-Button-1>", self._list_double)
        self.list_canvas.bind("<Button-3>", self._list_right)
        self.list_canvas.bind("<Motion>", self._list_hover)
        self.list_canvas.bind("<Leave>", self._list_leave)
        self.list_canvas.bind("<MouseWheel>", self._wheel)

        # 挑词抽屉
        self.drawer = tk.Frame(self.root, bd=0)
        self.drawer_line = tk.Frame(self.drawer, height=1, bd=0)
        self.drawer_line.pack(fill="x")
        head = tk.Frame(self.drawer)
        head.pack(fill="x", padx=16, pady=(8, 2))
        self.drawer_title = tk.Label(head, text="挑词", font=self.f_sm_b, bd=0)
        self.drawer_title.pack(side="left")
        self.drawer_hint = tk.Label(head, text="", font=self.f_tiny, bd=0)
        self.drawer_hint.pack(side="left", padx=(8, 0))
        self.drawer_fold = tk.Label(head, text="收起", font=self.f_tiny, bd=0, cursor="hand2")
        self.drawer_fold.pack(side="right")
        self.drawer_fold.bind("<Button-1>", lambda e: self.close_drawer())
        self.drawer_head = head

        self.chip_canvas = tk.Canvas(self.drawer, bd=0, highlightthickness=0,
                                     height=self._chip_h() * 2 + 13, yscrollincrement=20)
        self.chip_canvas.pack(fill="x", padx=10, pady=(0, 2))
        self.chip_canvas.bind("<Button-1>", self._chip_click)
        self.chip_canvas.bind("<B1-Motion>", self._chip_drag)
        self.chip_canvas.bind("<ButtonRelease-1>", self._chip_release)
        self.chip_canvas.bind("<Double-Button-1>", self._chip_cut)
        self.chip_canvas.bind("<Button-3>", self._chip_menu)
        self.chip_canvas.bind("<Configure>", self._on_chip_resize)
        self.chip_canvas.bind("<MouseWheel>",
                              lambda e: self.chip_canvas.yview_scroll(int(-e.delta / 120) * 2, "units"))

        foot = tk.Frame(self.drawer)
        foot.pack(fill="x", padx=16, pady=(0, 9))
        self.btn_copy_sel = tk.Label(foot, text="复制选中", font=self.f_sm_b, bd=0, cursor="hand2")
        self.btn_copy_sel.pack(side="left")
        self.btn_copy_sel.bind("<Button-1>", lambda e: self.copy_selection())
        self.btn_all = tk.Label(foot, text="全选", font=self.f_tiny, bd=0, cursor="hand2")
        self.btn_all.pack(side="left", padx=(16, 0))
        self.btn_all.bind("<Button-1>", lambda e: self.select_all())
        self.btn_none = tk.Label(foot, text="清空", font=self.f_tiny, bd=0, cursor="hand2")
        self.btn_none.pack(side="left", padx=(12, 0))
        self.btn_none.bind("<Button-1>", lambda e: self.clear_selection())
        self.drawer_foot = foot

        # 状态栏
        self.hair_bottom = tk.Frame(self.root, height=1, bd=0)
        self.hair_bottom.pack(fill="x")
        self.status = tk.Frame(self.root, height=30)
        self.status.pack(fill="x", padx=16)
        self.status.pack_propagate(False)
        self.status_lbl = tk.Label(self.status, text="", font=self.f_tiny, bd=0, anchor="w")
        self.status_lbl.pack(side="left")
        self.btn_action = tk.Label(self.status, text="挑词", font=self.f_tiny, bd=0, cursor="hand2")
        self.btn_action.pack(side="right")
        self.btn_action.bind("<Button-1>", lambda e: self._action_click())

        # 缩放手柄
        self.grip = tk.Canvas(self.root, width=14, height=14, bd=0, highlightthickness=0,
                              cursor="bottom_right_corner")
        self.grip.place(relx=1.0, rely=1.0, anchor="se")
        self.grip.bind("<ButtonPress-1>", self._resize_start)
        self.grip.bind("<B1-Motion>", self._resize_move)

        self.panel = tk.Frame(self.root, bd=0)
        self.editor = tk.Frame(self.root, bd=0)

        self.root.protocol("WM_DELETE_WINDOW", self.hide_window)
        self.root.bind("<Escape>", self._on_escape)
        self.root.bind("<Configure>", self._on_configure)
        self._menu = tk.Menu(self.root, tearoff=0, font=self.f_sm)

    # ---------- 主题
    def apply_theme(self, name, save=True):
        name = theme_mod.resolve(name)
        self.theme_name = name
        t = self.t = dict(theme_mod.THEMES[name])
        if save:
            self.cfg.data["theme"] = name
            self.cfg.save()

        self.root.configure(bg=t["bg"])
        for w in (self.header, self.title_lbl, self.tab_wrap, self.search_wrap,
                  self.list_wrap, self.drawer, self.drawer_head, self.drawer_foot,
                  self.status, self.groups_canvas):
            w.configure(bg=t["bg"])
        for w in (self.hair_top, self.hair_bottom, self.search_rule):
            w.configure(bg=t["line"])
        self.tab_hist.configure(bg=t["bg"])
        self.tab_snip.configure(bg=t["bg"])
        self.search_entry.configure(bg=t["bg"], fg=t["text"], insertbackground=t["accent"])
        self.list_canvas.configure(bg=t["bg"])
        self.groups_canvas.configure(bg=t["bg"])
        self.drawer_line.configure(bg=t["line"])
        self.drawer_title.configure(bg=t["bg"], fg=t["text"])
        self.drawer_hint.configure(bg=t["bg"], fg=t["sub"])
        self.drawer_fold.configure(bg=t["bg"], fg=t["sub"])
        self.chip_canvas.configure(bg=t["bg"])
        self.status_lbl.configure(bg=t["bg"], fg=t["sub"])
        self.btn_action.configure(bg=t["bg"], fg=t["accent"])
        self.btn_copy_sel.configure(bg=t["bg"], fg=t["accent"])
        for b in (self.btn_all, self.btn_none):
            b.configure(bg=t["bg"], fg=t["sub"])
        self.grip.configure(bg=t["bg"])
        self.btn_close.set_palette(t)
        self.btn_more.set_palette(t)
        self._sync_tabs()
        self._search_placeholder(force=True)
        self._draw_groups()
        self.render()
        if self._panel_open:
            self._build_panel()
            self._place_panel()
        if self._editor_open:
            self._build_editor()

    def _sync_tabs(self):
        t = self.t
        self.tab_hist.configure(font=self.f_tab_b if self.view == "history" else self.f_tab,
                                fg=t["text"] if self.view == "history" else t["sub"])
        self.tab_snip.configure(font=self.f_tab_b if self.view == "snippets" else self.f_tab,
                                fg=t["text"] if self.view == "snippets" else t["sub"])

    # ---------- 搜索占位
    def _search_placeholder(self, force=False):
        if self.search_var.get().strip():
            return
        self.search_var.set("搜索历史")
        self.search_entry.configure(fg=self.t["sub"])

    def _search_escape(self, _e=None):
        # 只清搜索词，不要顺手把整个窗口收到托盘里
        self.search_var.set("")
        self.search_entry.configure(fg=self.t["sub"])
        return "break"

    def _on_escape(self, _e=None):
        """Esc 逐层退：先关键辑器 / 设置 / 抽屉，都关着才收窗口。"""
        if self._editor_open:
            self.close_editor()
            return "break"
        if self._panel_open:
            self.close_panel()
            return "break"
        if self._drawer_open:
            self.close_drawer()
            return "break"
        self.hide_window()
        return "break"

    def _search_in(self, _e):
        if self.search_var.get() == "搜索历史":
            self.search_var.set("")
        self.search_entry.configure(fg=self.t["text"])
        self.search_rule.configure(bg=self.t["accent"])

    def _search_out(self, _e):
        if not self.search_var.get().strip():
            self.search_entry.configure(fg=self.t["sub"])
            self.search_var.set("搜索历史")
        self.search_rule.configure(bg=self.t["line"])

    # ---------- 视图
    def set_view(self, view_name):
        if view_name not in ("history", "snippets"):
            return
        if view_name == self.view:
            return
        self.view = view_name
        self.cfg.data["view"] = view_name
        self.cfg.save()
        self.close_drawer()
        self.close_panel()
        self.close_editor()
        self._sync_tabs()
        self._layout_view()
        self.refresh()

    def _layout_view(self):
        self.btn_action.configure(text="挑词" if self.view == "history" else "＋ 新增")
        if self.view == "history":
            self.groups_canvas.pack_forget()
            self.search_wrap.pack(fill="x", padx=16, pady=(9, 8), before=self.list_wrap)
        else:
            self.search_wrap.pack_forget()
            self.groups_canvas.pack(fill="x", padx=14, pady=(9, 6), before=self.list_wrap)
            self._draw_groups()

    def set_group(self, name):
        self.group = name
        self._draw_groups()
        self.refresh()

    def _draw_groups(self):
        cv = self.groups_canvas
        t = self.t
        cv.delete("all")
        cv.configure(bg=t["bg"])
        self._group_boxes = []
        names = ["全部"] + [g["name"] for g in self.snips.groups]
        x, y = 0, 4
        for nm in names:
            on = (nm == "全部" and not self.group) or (nm == self.group)
            wpx = self.f_sm.measure(nm) + 20
            box = (x, y, x + wpx, y + 26)
            round_rect(cv, box[0], box[1], box[2], box[3], 13,
                       fill=t["soft"] if on else t["bg"],
                       outline=t["soft"] if on else t["line"], width=1)
            cv.create_text(x + wpx / 2, y + 13, text=nm, font=self.f_sm,
                           fill=t["accent"] if on else t["sub"])
            self._group_boxes.append((box, None if nm == "全部" else nm))
            x += wpx + 6
        # 右侧 ＋ 新建分组
        bx = max(cv.winfo_width() - 26, x + 2)
        cv.create_text(bx + 10, y + 13, text="＋", font=self.f_sm, fill=t["sub"])
        self._group_boxes.append(((bx, y, bx + 24, y + 26), "__new__"))

    def _group_click(self, e):
        for box, name in getattr(self, "_group_boxes", []):
            if box[0] <= e.x <= box[2] and box[1] <= e.y <= box[3]:
                if name == "__new__":
                    self.open_editor(new_group=True)
                else:
                    self.set_group(name)
                return

    # ---------- 数据刷新
    def refresh(self):
        if self.view == "history":
            q = self.search_var.get().strip().lower()
            if q == "搜索历史":
                q = ""
            src = self.hist.items
            if q:
                src = [it for it in src if q in (it.get("text") or "").lower()
                       or q in " ".join(it.get("paths") or []).lower()]
            self.items = list(src)
            self.row_h = ROW_H
        else:
            self.items = self.snips.all_items(self.group)
            self.row_h = ROW_SNIP
        self.list_canvas.configure(yscrollincrement=self.row_h)
        self.render()

    def _relayout(self):
        self._fit_scroll()
        self.render()

    def _fit_scroll(self):
        cv = self.list_canvas
        try:
            total = max(1, len(self.items) * self.row_h)
            h = max(cv.winfo_height(), self.row_h)
            top = int(round(cv.canvasy(0) / self.row_h)) * self.row_h
            top = max(0, min(top, max(0, total - h)))
            if int(cv.canvasy(0)) != top:
                cv.yview_moveto(top / total)
        except Exception:
            pass

    def _wheel(self, e):
        self.list_canvas.yview_scroll(-1 if e.delta > 0 else 1, "units")
        self._fit_scroll()
        self.render()

    def render(self):
        cv, t = self.list_canvas, self.t
        cv.delete("all")
        w = max(cv.winfo_width(), 80)
        h = max(cv.winfo_height(), self.row_h)
        self._hover_row = -1
        if not self.items:
            first = (self.view == "history" and not self.hist.items)
            msg = ("还没有记录" if first else "没有匹配的内容") if self.view == "history" else "这一组还没有话术"
            sub = ("复制任意文字、图片或文件，都会自动出现在这里" if first else
                   ("换个词试试" if self.view == "history" else "点右下角「＋ 新增」加一条"))
            cv.configure(scrollregion=(0, 0, w, h))
            cv.create_text(w / 2, h / 2 - 12, text=msg, font=self.f_ui, fill=t["sub"])
            cv.create_text(w / 2, h / 2 + 12, text=sub, font=self.f_tiny,
                           fill=mix(t["sub"], t["bg"], 0.35))
            self.count_status()
            return
        total = len(self.items) * self.row_h
        cv.configure(scrollregion=(0, 0, w, max(total, h)))
        full = max(1, int((h - 1) // self.row_h))
        start = max(0, min(int(round(cv.canvasy(0) / self.row_h)), max(0, len(self.items) - full)))
        for i in range(start, min(start + full, len(self.items))):
            if self.view == "history":
                self._draw_history(i, self.items[i])
            else:
                self._draw_snippet(i, self.items[i])
        self.count_status()

    def _row_bg(self, i, cur):
        cv, t = self.list_canvas, self.t
        if not (cur or i == self._hover_row):
            return
        y0 = i * self.row_h
        fill = t["soft"] if cur else t["hover"]
        round_rect(cv, 2, y0 + 3, max(cv.winfo_width(), 80) - 4, y0 + self.row_h - 3, 9,
                   fill=fill, outline="", tags=("row%d" % i,))

    def _draw_history(self, i, item):
        cv, t = self.list_canvas, self.t
        tag = "row%d" % i
        w = max(cv.winfo_width(), 80)
        y0 = i * ROW_H
        mid = y0 + ROW_H / 2
        cur = item.get("id") == self.current_id
        if cur or i == self._hover_row:
            fill = t["soft"] if cur else t["hover"]
            round_rect(cv, 2, y0 + 3, w - 4, y0 + ROW_H - 3, 9, fill=fill, outline="",
                       tags=(tag,))
        if cur:
            round_rect(cv, 4, y0 + 13, 6.6, y0 + ROW_H - 13, 1.3, fill=t["accent"],
                       outline="", tags=(tag,))
        kind = item.get("kind", "text")
        x_text = 16
        if kind == "image":
            self._draw_thumb(item, 13, y0 + 7, 30, tag)
            x_text = 54
        elif kind == "files":
            self._draw_file_glyph(13, y0 + 9, 22, tag)
            x_text = 54
        text = re.sub(r"\s+", " ", item.get("text") or "").strip()
        ts = time.strftime("%H:%M", time.localtime(item.get("ts", time.time())))
        time_w = self.f_tiny.measure(ts) + 6
        star_w = 12 if item.get("fav") else 0
        shown = self._ellipsize(self.f_ui, text, w - x_text - 22 - time_w - star_w)
        cv.create_text(x_text, mid, text=shown, anchor="w", font=self.f_ui,
                       fill=t["text"] if cur else mix(t["text"], t["bg"], 0.14), tags=(tag,))
        if star_w:
            cv.create_text(w - 16 - time_w - 2, mid, text="★", anchor="e", font=self.f_tiny,
                           fill=t["accent"], tags=(tag,))
        cv.create_text(w - 16, mid, text=ts, anchor="e", font=self.f_tiny, fill=t["sub"],
                       tags=(tag,))

    def _draw_snippet(self, i, item):
        cv, t = self.list_canvas, self.t
        tag = "row%d" % i
        w = max(cv.winfo_width(), 80)
        y0 = i * ROW_SNIP
        if i == self._hover_row:
            round_rect(cv, 2, y0 + 3, w - 4, y0 + ROW_SNIP - 3, 9, fill=t["hover"],
                       outline="", tags=(tag,))
        title = item.get("title") or (item.get("text") or "")[:12]
        cv.create_text(16, y0 + 17, text=title, anchor="w", font=self.f_sm_b,
                       fill=t["text"], tags=(tag,))
        body = re.sub(r"\s+", " ", item.get("text") or "")
        cv.create_text(16, y0 + 36, text=self._ellipsize(self.f_tiny, body, w - 60),
                       anchor="w", font=self.f_tiny, fill=t["sub"], tags=(tag,))
        cv.create_text(w - 16, y0 + 17, text=item.get("group") or "", anchor="e",
                       font=self.f_tiny, fill=mix(t["sub"], t["bg"], 0.25), tags=(tag,))

    def _draw_file_glyph(self, x, y, s, tag):
        cv, t = self.list_canvas, self.t
        c = mix(t["accent"], t["bg"], 0.55)
        cv.create_polygon(x, y, x + s - 6, y, x + s, y + 6, x + s, y + s * 1.2, x, y + s * 1.2,
                          fill="", outline=c, width=1.2, tags=(tag,))
        cv.create_line(x + s - 6, y, x + s - 6, y + 6, x + s, y + 6, fill=c, width=1.2,
                       tags=(tag,))
        for k in (0.55, 0.78):
            cv.create_line(x + 4, y + s * k, x + s - 4, y + s * k, fill=c, width=1.1, tags=(tag,))

    def _draw_thumb(self, item, x, y, size, tag):
        cv = self.list_canvas
        photo = self._thumb(item.get("path"), size)
        if photo is not None:
            pw, ph = photo.width(), photo.height()
            cv.create_rectangle(x - 1, y - 1, x + pw + 1, y + ph + 1,
                                outline=mix(self.t["line"], self.t["sub"], 0.35), width=1,
                                tags=(tag,))
            cv.create_image(x, y, image=photo, anchor="nw", tags=(tag,))
        else:
            round_rect(cv, x, y, x + size, y + size, 4, fill=self.t["soft"], outline="",
                       tags=(tag,))
            cv.create_text(x + size / 2, y + size / 2, text="图", font=self.f_tiny,
                           fill=self.t["sub"], tags=(tag,))

    def _thumb(self, path, size=30):
        if not path:
            return None
        key = (path, size)
        if key in self._thumbs:
            return self._thumbs[key]
        # 缩略图缓存要设上限：历史里几百张图逐个滚过去会一直攒着，内存只涨不落
        if len(self._thumbs) > 96:
            self._thumbs.clear()
        try:
            from PIL import Image, ImageTk
            im = Image.open(path)
            im.thumbnail((size, size))
            photo = ImageTk.PhotoImage(im)
            self._thumbs[key] = photo
            return photo
        except Exception:
            return None

    def _ellipsize(self, font, text, max_w):
        if max_w <= 12:
            return ""
        if font.measure(text) <= max_w:
            return text
        lo, hi = 0, len(text)
        while lo < hi:
            mid = (lo + hi + 1) // 2
            if font.measure(text[:mid] + "…") <= max_w:
                lo = mid
            else:
                hi = mid - 1
        return text[:lo] + "…"

    def _row_at(self, e):
        idx = int(self.list_canvas.canvasy(e.y) // self.row_h)
        return idx if 0 <= idx < len(self.items) else -1

    # ---------- 交互
    def _list_click(self, e):
        idx = self._row_at(e)
        if idx < 0:
            return
        item = self.items[idx]
        if self.view == "snippets":
            self._copy_text(item["text"], "已复制话术")
            return
        self.current_id = item.get("id")
        self.current_text = item.get("text") or ""
        self._copy_item(item, "已复制")
        if self._drawer_open:
            self.open_drawer()
        self.render()

    def _list_double(self, e):
        idx = self._row_at(e)
        if idx < 0:
            return
        item = self.items[idx]
        if self.view == "snippets":
            # 话术行不做双击：双击容易误触进编辑器，改/分词/删除统一走右键
            return
        kind = item.get("kind", "text")
        if kind == "text":
            self.current_id = item.get("id")
            self.current_text = item.get("text") or ""
            self.render()
            self.open_drawer()
        elif kind == "image":
            try:
                os.startfile(item["path"])
            except Exception:
                log_exc()
        else:
            self._open_folder(item)

    def _list_hover(self, e):
        idx = self._row_at(e)
        if idx == self._hover_row:
            return
        old, self._hover_row = self._hover_row, idx
        if 0 <= old < len(self.items):
            self._redraw_row(old)
        if 0 <= idx < len(self.items):
            self._redraw_row(idx)
        self.list_canvas.configure(cursor="hand2" if idx >= 0 else "")

    def _list_leave(self, _e):
        old, self._hover_row = self._hover_row, -1
        if 0 <= old < len(self.items):
            self._redraw_row(old)

    def _redraw_row(self, i):
        if not (0 <= i < len(self.items)):
            return
        tag = "row%d" % i
        self.list_canvas.delete(tag)
        if self.view == "history":
            self._draw_history(i, self.items[i])
        else:
            self._draw_snippet(i, self.items[i])

    def _list_right(self, e):
        idx = self._row_at(e)
        if idx < 0:
            return
        item = self.items[idx]
        m = self._menu
        m.delete(0, "end")
        if self.view == "snippets":
            m.add_command(label="复制这条话术", command=lambda: self._copy_text(item["text"], "已复制话术"))
            m.add_command(label="分词（挑词）", command=lambda: self._open_drawer_for(item))
            m.add_command(label="编辑", command=lambda: self.open_editor(item=item))
            m.add_separator()
            m.add_command(label="删除", command=lambda: self._delete_snippet(item))
        else:
            m.add_command(label="复制（写回剪贴板）", command=lambda: self._copy_item(item, "已复制"))
            if item.get("kind") == "text":
                m.add_command(label="挑词复制", command=lambda: self._open_drawer_for(item))
            else:
                m.add_command(label="打开", command=lambda: self._open_item(item))
                m.add_command(label="打开所在文件夹", command=lambda: self._open_folder(item))
            m.add_command(label="收藏 / 取消收藏", command=lambda: self._toggle_fav(item))
            m.add_separator()
            m.add_command(label="删除这条", command=lambda: self._delete_item(item))
            m.add_command(label="清空（保留收藏）", command=lambda: self._clear_history(True))
            m.add_command(label="清空全部", command=lambda: self._clear_history(False))
        try:
            m.tk_popup(e.x_root, e.y_root)
        finally:
            m.grab_release()

    # ---------- 复制
    def _sig_text(self, text):
        return ("t", text)

    def _copy_text(self, text, note="已复制"):
        if not text:
            return
        ok = clip.write_text(text)
        with self._lock:
            self._self_sig = self._sig_text(text)
        self.flash(note if ok else "复制失败：剪贴板被占用")

    def _copy_item(self, item, note="已复制"):
        kind = item.get("kind", "text")
        if kind == "text":
            self._copy_text(item.get("text") or "", note)
            return
        if kind == "files":
            paths = [p for p in (item.get("paths") or []) if os.path.exists(p)]
            if not paths:
                self.flash("文件已不在了")
                return
            ok = clip.write_files(paths)
            with self._lock:
                self._self_sig = ("f", tuple(paths))
            self.flash(note if ok else "复制失败")
            return
        try:
            from PIL import Image
            img = Image.open(item["path"])
            ok = clip.write_image(img)
            with self._lock:
                self._self_sig = ("i", clip.image_hash(img))
            self.flash(note if ok else "复制失败")
        except Exception:
            log_exc()
            self.flash("图片读不出来")

    def _open_item(self, item):
        try:
            if item.get("kind") == "files":
                os.startfile(item["paths"][0])
            else:
                os.startfile(item["path"])
        except Exception:
            log_exc()

    def _open_folder(self, item):
        try:
            import subprocess
            p = item.get("path") or (item.get("paths") or [""])[0]
            if not p:
                return
            if os.path.isdir(p):
                os.startfile(p)
            else:
                # 文件名里可能有引号/空格，交给 list 参数传，别拼字符串给 shell
                subprocess.Popen(["explorer", "/select," + p])
        except Exception:
            log_exc()

    def _toggle_fav(self, item):
        item["fav"] = not item.get("fav")
        self.hist.save()
        self.render()

    def _delete_item(self, item):
        self.hist.delete(item.get("id"))
        self.hist.save()
        if self.current_id == item.get("id"):
            self.current_id = None
            self.current_text = ""
        self.refresh()

    def _clear_history(self, keep_fav):
        self.hist.clear(keep_fav=keep_fav)
        self.hist.save()
        self.current_id = None
        self.current_text = ""
        self.close_drawer()
        self.refresh()
        self.flash("已清空（保留收藏）" if keep_fav else "已清空")

    def _delete_snippet(self, item):
        self.snips.delete_item(item.get("id"))
        if self._drawer_open and self.current_id == item.get("id"):
            self.current_id = None
            self.current_text = ""
            self.close_drawer()
        self.refresh()

    def flash(self, msg):
        self.status_lbl.configure(text=msg, fg=self.t["accent"])
        self.root.after(1600, self.count_status)

    def count_status(self):
        if self.view == "history":
            total = len(self.hist.items)
            imgs = sum(1 for it in self.hist.items if it.get("kind") == "image")
            files = sum(1 for it in self.hist.items if it.get("kind") == "files")
            txt = "%d 条" % total
            extra = []
            if imgs:
                extra.append("%d 图" % imgs)
            if files:
                extra.append("%d 文件" % files)
            if extra:
                txt += " · " + " · ".join(extra)
            if self.cfg.data.get("pause"):
                txt += " · 已暂停"
            if self.cfg.data.get("lan_enabled") and self.bridge and self.bridge.running:
                txt += " · 手机已连接"
        else:
            txt = "%d 条话术" % len(self.items)
        self.status_lbl.configure(text=txt, fg=self.t["sub"])

    # ---------- 挑词
    def _chip_h(self):
        return self.f_sm.metrics("linespace") + 12

    def _action_click(self):
        # 抽屉开着时这个位置的按钮是「收起」，任何视图下都先收抽屉，
        # 不然在话术视图点了只会弹编辑器，抽屉收不掉。
        if self._drawer_open:
            self.close_drawer()
            return
        if self.view == "snippets":
            self.open_editor()
        else:
            self.toggle_drawer()

    def toggle_drawer(self):
        if self._drawer_open:
            self.close_drawer()
        else:
            self.open_drawer()

    def _open_drawer_for(self, item):
        self.current_id = item.get("id")
        self.current_text = item.get("text") or ""
        self.render()
        self.open_drawer()

    def open_drawer(self):
        if not self.current_text:
            # 只允许历史视图兜底：话术视图里兜底会挑到一条跟眼前无关的历史文字
            if self.view == "history" and self.hist.items:
                self.current_id = self.hist.items[0].get("id")
                self.current_text = self.hist.items[0].get("text") or ""
            else:
                self.flash("这条没有文字可拆")
                return
        self._drawer_open = True
        self._dbg("drawer 1 pack")
        if not self.drawer.winfo_ismapped():
            self.drawer.pack(fill="x", before=self.hair_bottom)
        self._dbg("drawer 2 segment")
        self.tokens = segment(self.current_text,
                              mode=self.cfg.data.get("segment_mode", "smart"),
                              filter_single=bool(self.cfg.data.get("filter_single", True)))
        self._dbg("drawer 3 tokens=%s" % len(self.tokens))
        self.chips = []
        self.sel = set()
        self.btn_action.configure(text="收起")
        if self.btn_action.winfo_ismapped():
            self.btn_action.pack_forget()
        self.root.update_idletasks()
        self._dbg("drawer 4 relayout")
        self._relayout()
        self._dbg("drawer 5 chips")
        self.render_chips()
        self._dbg("drawer 6 done")

    def close_drawer(self):
        self._drawer_open = False
        self.drawer.pack_forget()
        self.btn_action.configure(text="挑词" if self.view == "history" else "＋ 新增")
        if not self.btn_action.winfo_ismapped():
            self.btn_action.pack(side="right")
        self._relayout()

    def _on_chip_resize(self, _e=None):
        if self._chip_job:
            self.root.after_cancel(self._chip_job)
        self._chip_job = self.root.after(130, self.render_chips)

    def render_chips(self):
        cv, t = self.chip_canvas, self.t
        selected = self.sel
        cv.delete("all")
        self.chips = []
        cv.yview_moveto(0)
        w = max(cv.winfo_width(), 120)
        if not self.tokens:
            cv.configure(scrollregion=(0, 0, w, 60))
            cv.create_text(12, 18, text="这条没有可拆的词", anchor="w", font=self.f_tiny,
                           fill=mix(t["sub"], t["bg"], 0.35))
            self._fit_chips(48)
            self._update_sel()
            return
        padx, h = 20, self._chip_h()
        x, y, idx = 10, 4, 0
        for word in self.tokens:
            tw = self.f_sm.measure(word) + padx
            if x + tw > w - 10 and x > 10:
                x, y = 10, y + h + 6
            box = (x, y, x + tw, y + h)
            sel = idx in selected
            round_rect(cv, box[0], box[1], box[2], box[3], h / 2,
                       fill=mix(t["accent"], t["bg"], 0.90) if sel else t["bg"],
                       outline=t["accent"] if sel else t["line"], width=1)
            cv.create_text((box[0] + box[2]) / 2, (box[1] + box[3]) / 2, text=word,
                           font=self.f_sm, fill=t["accent"] if sel else t["text"])
            self.chips.append([word, box, sel])
            x += tw + 6
            idx += 1
        cv.configure(scrollregion=(0, 0, w, y + h + 10))
        self._fit_chips(min(y + h + 10, h * 2 + 6 + 10))
        self._update_sel()

    def _fit_chips(self, height):
        cv = self.chip_canvas
        height = int(height)
        try:
            if int(cv.cget("height")) != height:
                cv.configure(height=height)
        except Exception:
            pass

    def _chip_at(self, e):
        x, y = self.chip_canvas.canvasx(e.x), self.chip_canvas.canvasy(e.y)
        for i, item in enumerate(self.chips):
            box = item[1]
            if box[0] <= x <= box[2] and box[1] <= y <= box[3]:
                return i, x
        return -1, x

    def _chip_click(self, e):
        """按下：记住原来的选中，新点/新拖都是在原基础上继续加，不会把前面的吃掉。"""
        i, _x = self._chip_at(e)
        if i < 0:
            # 点在空白处不清空：清空只能点「清空」，免得手一滑全丢
            self._drag_sel = None
            return
        base = set(self.sel)
        self._drag_sel = {"anchor": i, "base": base, "moved": False}
        if i not in base:
            self.sel = base | {i}
            self.render_chips()

    def _chip_drag(self, e):
        st = self._drag_sel
        if not st:
            return
        i, _x = self._chip_at(e)
        if i < 0:
            return
        anchor = st["anchor"]
        lo, hi = min(anchor, i), max(anchor, i)
        new = st["base"] | set(range(lo, hi + 1))
        st["moved"] = st["moved"] or i != anchor
        if new != self.sel:
            self.sel = new
            self.render_chips()

    def _chip_release(self, e):
        st = self._drag_sel
        self._drag_sel = None
        if not st:
            return
        # 双击的第二下会先走一次 press/release，切开之后别再动选中状态
        if time.time() - self._cut_time < 0.45:
            return
        if not st["moved"]:
            i = st["anchor"]
            if not (0 <= i < len(self.tokens)):
                return
            base = st["base"]
            self.sel = (base - {i}) if i in base else (base | {i})
            self.render_chips()

    def _chip_menu(self, e):
        """右键词块：只要这一个词，直接进剪贴板。"""
        i, _x = self._chip_at(e)
        if i < 0 or i >= len(self.tokens):
            return
        self._copy_text(self.tokens[i], "已复制「%s」" % self.tokens[i])

    def _chip_cut(self, e):
        """双击词块＝小刀：按落点把它切成两段，两段都留着选中。"""
        i, x = self._chip_at(e)
        if i < 0 or i >= len(self.tokens):
            return
        word = self.tokens[i]
        if len(word) < 2:
            self.flash("这个词已经是最小单位")
            return
        box = self.chips[i][1]
        padx = 20
        text_x = (box[0] + box[2]) / 2 - self.f_sm.measure(word) / 2
        rel = max(1, min(len(word) - 1, x - text_x))
        k = 1
        best = 1e9
        for j in range(1, len(word)):
            d = abs(self.f_sm.measure(word[:j]) - rel)
            if d < best:
                best, k = d, j
        head, tail = word[:k], word[k:]
        # 切开后词表多了一位：原来的选中要保着，后面那些下标整体后移一位
        kept = {j + 1 if j > i else j for j in self.sel if j != i}
        self.tokens[i:i + 1] = [head, tail]
        self.sel = kept | {i, i + 1}
        self._cut_time = time.time()
        self.render_chips()
        self.flash("切开：%s | %s" % (head, tail))

    def _update_sel(self):
        n = len(self.sel)
        if n:
            self.btn_copy_sel.configure(text="复制 %d 个词" % n)
            self.drawer_hint.configure(text="已选 %d" % n)
        else:
            self.btn_copy_sel.configure(text="复制选中")
            self.drawer_hint.configure(text="点选可叠加 · 拖一片连选 · 双击切开")

    def copy_selection(self):
        words = [self.tokens[i] for i in sorted(self.sel) if 0 <= i < len(self.tokens)]
        if not words:
            self.flash("先点几个词")
            return
        self._copy_text(join_tokens(words), "已复制 %d 个词" % len(words))

    def select_all(self):
        self.sel = set(range(len(self.tokens)))
        self.render_chips()

    def clear_selection(self):
        self.sel = set()
        self.render_chips()

    # ---------- 话术编辑
    def open_editor(self, item=None, new_group=False):
        self._editor_item = item
        self._editor_new_group = new_group
        self._editor_open = True
        self.close_panel()
        self.close_drawer()
        self._build_editor()
        self._place_editor()

    def _build_editor(self):
        t = self.t
        for ch in self.editor.winfo_children():
            ch.destroy()
        self.editor.configure(bg=mix(t["line"], t["sub"], 0.55))
        inner = tk.Frame(self.editor, bg=t["bg"])
        inner.pack(fill="both", expand=True, padx=1, pady=1)
        item = getattr(self, "_editor_item", None)
        head = tk.Frame(inner, bg=t["bg"])
        head.pack(fill="x", padx=16, pady=(12, 6))
        tk.Label(head, text="编辑话术" if item else "新增话术", font=self.f_sm_b, bg=t["bg"],
                 fg=t["text"], bd=0).pack(side="left")
        tk.Label(head, text="话术行右键可改写 / 分词 / 删除", font=self.f_tiny, bg=t["bg"], fg=t["sub"],
                 bd=0).pack(side="left", padx=(8, 0))

        def field_row(label, value, width=None):
            r = tk.Frame(inner, bg=t["bg"])
            r.pack(fill="x", padx=16, pady=(4, 0))
            tk.Label(r, text=label, font=self.f_tiny, bg=t["bg"], fg=t["sub"], bd=0,
                     width=4, anchor="w").pack(side="left")
            e = tk.Entry(r, font=self.f_ui, bd=0, relief="flat", highlightthickness=0,
                         bg=t["bg"], fg=t["text"], insertbackground=t["accent"])
            e.insert(0, value or "")
            e.pack(side="left", fill="x", expand=True)
            return e

        self.ed_title = field_row("标题", item.get("title") if item else "")
        group_default = (item.get("group") if item else (self.group or (self.snips.names() or ["地址"])[0]))
        self.ed_group = field_row("分组", group_default)

        body = tk.Frame(inner, bg=t["bg"])
        body.pack(fill="both", expand=True, padx=16, pady=(10, 0))
        self.ed_text = tk.Text(body, height=5, font=self.f_ui, bd=0, relief="flat",
                               highlightthickness=1, highlightbackground=t["line"],
                               highlightcolor=t["accent"], bg=t["bg"], fg=t["text"],
                               insertbackground=t["accent"], wrap="word", padx=8, pady=6)
        self.ed_text.pack(fill="both", expand=True)
        if item:
            self.ed_text.insert("1.0", item.get("text") or "")

        foot = tk.Frame(inner, bg=t["bg"])
        foot.pack(fill="x", padx=16, pady=(10, 12))
        save = tk.Label(foot, text="保存", font=self.f_sm_b, bg=t["bg"], fg=t["accent"],
                        bd=0, cursor="hand2")
        save.pack(side="left")
        save.bind("<Button-1>", lambda e: self.save_editor())
        cancel = tk.Label(foot, text="取消", font=self.f_tiny, bg=t["bg"], fg=t["sub"],
                          bd=0, cursor="hand2")
        cancel.pack(side="left", padx=(16, 0))
        cancel.bind("<Button-1>", lambda e: self.close_editor())
        if item:
            rm = tk.Label(foot, text="删除", font=self.f_tiny, bg=t["bg"], fg=t["sub"],
                          bd=0, cursor="hand2")
            rm.pack(side="right")
            rm.bind("<Button-1>", lambda e: (self._delete_snippet(item), self.close_editor()))
        self.ed_text.focus_set()

    def _place_editor(self):
        w = self.root.winfo_width()
        h = self.root.winfo_height()
        top = 52
        self.editor.place(x=8, y=top, width=w - 16, height=max(220, min(h - top - 12, 340)))
        self.editor.lift()

    def save_editor(self):
        title = self.ed_title.get().strip()
        group = self.ed_group.get().strip() or "未分组"
        text = self.ed_text.get("1.0", "end").strip()
        if not text:
            self.flash("内容不能为空")
            return
        item = getattr(self, "_editor_item", None)
        if item:
            self.snips.update_item(item.get("id"), group, title, text)
        else:
            self.snips.add_item(group, title, text)
        self.close_editor()
        if self.view != "snippets":
            self.set_view("snippets")
        else:
            self.refresh()
        self.flash("已保存")

    def close_editor(self):
        if not self._editor_open:
            return
        self._editor_open = False
        self.editor.place_forget()

    # ---------- 设置面板
    def toggle_panel(self):
        if self._panel_open:
            self.close_panel()
        else:
            self._panel_open = True
            self.close_drawer()
            self.close_editor()
            self._build_panel()
            self._place_panel()

    def close_panel(self):
        if not self._panel_open:
            return
        self._panel_open = False
        self.panel.place_forget()

    def _place_panel(self):
        w = self.root.winfo_width()
        h = self.root.winfo_height()
        pw = min(320, w - 20)
        self.panel.place(x=w - pw - 10, y=48, width=pw)
        self.panel.lift()

    def _build_panel(self):
        t = self.t
        for ch in self.panel.winfo_children():
            ch.destroy()
        self.panel.configure(bg=mix(t["line"], t["sub"], 0.55))
        inner = tk.Frame(self.panel, bg=t["bg"])
        inner.pack(fill="both", expand=True, padx=1, pady=1)

        def row(pady=(9, 0), padx=16):
            f = tk.Frame(inner, bg=t["bg"])
            f.pack(fill="x", padx=padx, pady=pady)
            return f

        def label(parent, text, fg=None, font=None):
            lb = tk.Label(parent, text=text, font=font or self.f_sm, bg=t["bg"],
                          fg=fg or t["text"], bd=0)
            lb.pack(side="left")
            return lb

        def rule(pady=(12, 0)):
            tk.Frame(inner, height=1, bg=t["line"]).pack(fill="x", padx=16, pady=pady)

        def chip(parent, text, on, cmd):
            lb = tk.Label(parent, text=text, font=self.f_sm_b if on else self.f_sm,
                          bg=t["soft"] if on else t["bg"], fg=t["accent"] if on else t["sub"],
                          bd=0, padx=9, pady=2, cursor="hand2", highlightthickness=1,
                          highlightbackground=t["accent"] if on else t["line"])
            lb.pack(side="left", padx=(0, 6))
            lb.bind("<Button-1>", lambda e: cmd())
            return lb

        # 外观
        r = row((12, 0))
        label(r, "外观", fg=t["sub"])
        box = tk.Frame(r, bg=t["bg"])
        box.pack(side="right")
        for nm in theme_mod.ORDER:
            chip(box, nm, nm == self.theme_name, lambda n=nm: self.apply_theme(n))

        r = row((10, 0))
        label(r, "透明度", fg=t["sub"])
        pct = tk.Label(r, text="%d%%" % round(self.alpha_target * 100), font=self.f_tiny,
                       bg=t["bg"], fg=t["sub"], bd=0, width=4, anchor="e")
        pct.pack(side="right")
        sl = MiniSlider(r, self.alpha_target,
                        lambda v: (self._set_alpha(v), pct.configure(text="%d%%" % round(v * 100))),
                        self._save_alpha, t, width=110)
        sl.pack(side="right", padx=(0, 10))

        rule()
        for text, key, cb in (("置顶显示", "topmost", self._set_topmost),
                              ("开机自启", "autostart", self._set_autostart),
                              ("暂停记录", "pause", self._set_pause)):
            r = row((7, 0))
            label(r, text)
            val = autostart_enabled() if key == "autostart" else bool(self.cfg.data.get(key))
            Switch(r, val, cb, t).pack(side="right")

        rule()
        r = row((8, 0))
        label(r, "分词", fg=t["sub"])
        box = tk.Frame(r, bg=t["bg"])
        box.pack(side="right")
        for text, mode in (("智能", "smart"), ("单字", "simple")):
            chip(box, text, self.cfg.data.get("segment_mode") == mode,
                 lambda m=mode: self._set_mode(m))
        r = row((6, 0))
        label(r, "过滤单个字和标点")
        Switch(r, bool(self.cfg.data.get("filter_single", True)), self._set_filter, t).pack(side="right")

        rule()
        r = row((8, 0))
        label(r, "手机推送")
        Switch(r, bool(self.cfg.data.get("lan_enabled")), self._set_lan, t).pack(side="right")
        self._lan_box = tk.Frame(inner, bg=t["bg"])
        self._lan_box.pack(fill="x", padx=16, pady=(6, 0))
        self._fill_lan_box()

        rule((14, 0))
        r = row((8, 12))
        self.clear_lbl = tk.Label(r, text="清空历史", font=self.f_tiny, bg=t["bg"],
                                  fg=t["sub"], bd=0, cursor="hand2")
        self.clear_lbl.pack(side="left")
        self.clear_lbl.bind("<Button-1>", lambda e: self._armed_clear())
        give = tk.Label(r, text="支持一下", font=self.f_tiny, bg=t["bg"], fg=t["accent"],
                        bd=0, cursor="hand2")
        give.pack(side="left", padx=(16, 0))
        give.bind("<Button-1>", lambda e: self._show_donate())
        q = tk.Label(r, text="退出", font=self.f_tiny, bg=t["bg"], fg=t["sub"], bd=0,
                     cursor="hand2")
        q.pack(side="right")
        q.bind("<Button-1>", lambda e: self.quit_app())

    def _show_donate(self):
        """自愿打赏：不打赏也全功能可用，所以只弹个码，不拦任何操作。"""
        t = self.t
        win = tk.Toplevel(self.root)
        win.title("支持一下")
        win.configure(bg=t["bg"])
        win.transient(self.root)
        win.resizable(False, False)
        win.attributes("-topmost", True)

        wrap = tk.Frame(win, bg=t["bg"])
        wrap.pack(padx=22, pady=18)
        tk.Label(wrap, text="请作者喝杯咖啡", font=self.f_sm_b, bg=t["bg"],
                 fg=t["text"], bd=0).pack()
        tk.Label(wrap, text="纯自愿，不再解锁任何东西——功能本来就全给了。",
                 font=self.f_tiny, bg=t["bg"], fg=t["sub"], bd=0).pack(pady=(6, 12))

        base = getattr(sys, "_MEIPASS", None) if getattr(sys, "frozen", False) else None
        base = base or os.path.dirname(os.path.abspath(__file__))
        path = os.path.join(base, "donate_qr.png")
        shown = False
        try:
            from PIL import Image, ImageTk
            if os.path.exists(path):
                im = Image.open(path)
                im.thumbnail((240, 240))
                win._qr = ImageTk.PhotoImage(im)
                tk.Label(wrap, image=win._qr, bg=t["bg"], bd=0).pack()
                shown = True
        except Exception:
            shown = False
        if not shown:
            tk.Label(wrap, text="（把 donate_qr.png 放在程序同目录，就显示收款码）",
                     font=self.f_tiny, bg=t["bg"], fg=t["sub"], bd=0,
                     wraplength=260, justify="center").pack()

        tk.Label(wrap, text="微信「扫一扫」扫这张码就行。\n一分不给也照用，别有心理负担。",
                 font=self.f_tiny, bg=t["bg"], fg=t["sub"], bd=0,
                 justify="center").pack(pady=(12, 0))
        btn = tk.Label(wrap, text="关闭", font=self.f_tiny, bg=t["bg"], fg=t["accent"],
                       bd=0, cursor="hand2")
        btn.pack(pady=(12, 0))
        btn.bind("<Button-1>", lambda e: win.destroy())
        win.bind("<Escape>", lambda e: win.destroy())
        win.update_idletasks()
        x = self.root.winfo_rootx() + (self.root.winfo_width() - win.winfo_width()) // 2
        y = self.root.winfo_rooty() + 60
        win.geometry("+%d+%d" % (max(x, 0), max(y, 0)))
        win.focus_force()

    def _fill_lan_box(self):
        t = self.t
        for ch in self._lan_box.winfo_children():
            ch.destroy()
        running = self.bridge is not None and self.bridge.running
        if not running:
            tip = tk.Label(self._lan_box, text="打开后手机连同一 Wi-Fi，扫码就能把文字和图片发到电脑",
                           font=self.f_tiny, bg=t["bg"], fg=t["sub"], bd=0,
                           wraplength=320, justify="left")
            tip.pack(anchor="w")
            return
        url = self.bridge.url()
        wrap = tk.Frame(self._lan_box, bg=t["bg"])
        wrap.pack(fill="x")
        qr = self.bridge.qr_image()
        if qr is not None:
            try:
                from PIL import ImageTk
                self._qr_ref = ImageTk.PhotoImage(qr.resize((78, 78)))
                tk.Label(wrap, image=self._qr_ref, bg=t["bg"], bd=0).pack(side="left")
            except Exception:
                pass
        right = tk.Frame(wrap, bg=t["bg"])
        right.pack(side="left", fill="x", expand=True, padx=(10, 0))
        lbl = tk.Label(right, text=url, font=self.f_tiny, bg=t["bg"], fg=t["accent"], bd=0,
                       cursor="hand2", wraplength=210, justify="left", anchor="w")
        lbl.pack(anchor="w")
        lbl.bind("<Button-1>", lambda e: self._copy_text(url, "地址已复制"))
        cp = tk.Label(right, text="点地址复制", font=self.f_tiny, bg=t["bg"], fg=t["sub"],
                      bd=0, cursor="hand2")
        cp.pack(anchor="w", pady=(4, 0))
        cp.bind("<Button-1>", lambda e: self._copy_text(url, "地址已复制"))

    def _place_panel(self):
        w = self.root.winfo_width()
        h = self.root.winfo_height()
        self.panel.update_idletasks()
        self.panel.place(x=8, y=48, width=w - 16)
        self.panel.lift()

    def _pick_theme(self, i):
        if 0 <= i < len(theme_mod.ORDER):
            self.apply_theme(theme_mod.ORDER[i])

    def _armed_clear(self):
        now = time.time()
        if now - self._clear_armed < 3:
            self._clear_armed = 0
            self._clear_history(False)
            self.close_panel()
        else:
            self._clear_armed = now
            self.clear_lbl.configure(text="再点一次，确认清空", fg=self.t["accent"])

    def _set_alpha(self, v):
        self.alpha_target = v
        try:
            self.root.attributes("-alpha", v)
        except Exception:
            pass

    def _save_alpha(self):
        self.cfg.data["opacity"] = round(float(self.alpha_target), 2)
        self.cfg.save()

    def _set_topmost(self, on):
        self.cfg.data["topmost"] = bool(on)
        self.cfg.save()
        try:
            self.root.attributes("-topmost", bool(on))
        except Exception:
            pass
        self.flash("已置顶" if on else "已取消置顶")
        self._sync_tray_menu()

    def _set_pause(self, on):
        self.cfg.data["pause"] = bool(on)
        self.cfg.save()
        self.count_status()
        self.flash("已暂停记录" if on else "已恢复记录")
        self._sync_tray_menu()

    def _set_autostart(self, on):
        try:
            real = set_windows_autostart(bool(on))
            self.flash("已开启开机自启" if real else "已关闭开机自启")
        except Exception:
            log_exc()
            self.flash("设置失败，详见 error.log")
        self._sync_tray_menu()

    def _set_mode(self, mode):
        self.cfg.data["segment_mode"] = mode
        self.cfg.save()
        self._build_panel()
        self._place_panel()
        if self._drawer_open:
            self.open_drawer()

    def _set_filter(self, on):
        self.cfg.data["filter_single"] = bool(on)
        self.cfg.save()
        if self._drawer_open:
            self.open_drawer()

    def _set_lan(self, on):
        self.cfg.data["lan_enabled"] = bool(on)
        self.cfg.save()
        if on:
            ok = self._start_lan()
            if not ok:
                self.flash("启动失败：端口被占用或被防火墙拦了")
        else:
            self._stop_lan()
            self.flash("手机推送已关闭")
        if self._panel_open:
            self._build_panel()
            self._place_panel()
        self.count_status()
        self._sync_tray_menu()

    # ---------- 手机推送
    def _start_lan(self, silent=False):
        if self.bridge is None:
            self.bridge = lan.Bridge(port=int(self.cfg.data.get("lan_port", 8765)),
                                     on_payload=lambda p: self.q.put(dict(p)),
                                     token=self.cfg.data.get("lan_token") or None)
        ok = self.bridge.start()
        self._dbg("lan start ok=%s port=%s err=%s" % (
            ok, self.bridge.port, self.bridge.last_error))
        if ok:
            self.cfg.data["lan_port"] = self.bridge.port
            self.cfg.data["lan_token"] = self.bridge.token
            self.cfg.save()
            if not silent:
                self.flash("手机推送已开启：%s" % self.bridge.url())
        elif not silent:
            self.flash("手机推送启动失败：%s" % (self.bridge.last_error or "未知原因"))
        return ok

    def _stop_lan(self):
        if self.bridge:
            self.bridge.stop()

    def _lan_url(self):
        return self.bridge.url() if (self.bridge and self.bridge.running) else ""

    # ---------- 监听剪贴板
    def _start_watcher(self):
        def loop():
            last_seq = -1
            while not self._stop.is_set():
                try:
                    if self.cfg.data.get("pause"):
                        time.sleep(0.4)
                        continue
                    seq_now = clip.seq()
                    if seq_now == last_seq:
                        time.sleep(0.28)
                        continue
                    last_seq = seq_now
                    snap = clip.snapshot()
                    if snap:
                        sig = clip.signature(snap)
                        if sig:
                            with self._lock:
                                mine = self._self_sig
                                if mine is not None and sig == mine:
                                    self._self_sig = None
                                    continue
                            self.q.put(snap)
                except Exception:
                    log_exc()
                time.sleep(0.24)
        threading.Thread(target=loop, daemon=True).start()

    def _poll(self):
        changed = False
        self._check_show_event()
        try:
            while True:
                snap = self.q.get_nowait()
                kind = snap.get("kind")
                mx = int(self.cfg.data.get("max_items", 300))
                src = snap.get("src", "pc")
                added = None
                if kind == "text":
                    added = self.hist.add_text(snap.get("text"), mx, src=src)
                elif kind == "image":
                    img = snap.get("image")
                    if img is not None:
                        added = self.hist.add_image(img, mx, src=src)
                elif kind == "files":
                    added = self.hist.add_files(snap.get("paths"), mx, src=src)
                if added is not None:
                    changed = True
                    if src == "phone":
                        self.flash("手机发来了%s" % ("图片" if kind == "image" else "内容"))
                        if not self.root.winfo_ismapped():
                            self.show_window()
                if src == "drop":
                    self.set_view("history")
        except queue.Empty:
            pass
        if changed:
            self.hist.save()
            self.refresh()
        self._drop_watch()
        self.root.after(320, self._poll)

    def _check_show_event(self):
        """第二个实例双击时置位「请出来」事件，这里把它变成一次 show_window。"""
        h = getattr(self, "_show_evt", None)
        if not h:
            return
        try:
            if kernel32.WaitForSingleObject(h, 0) == WAIT_OBJECT_0:
                self.show_window()
        except Exception:
            log_exc()

    def _prune_media(self):
        try:
            self.hist.prune_media(int(self.cfg.data.get("keep_media_days", 7)))
        except Exception:
            pass

    # ---------- 拖入文件
    def _drop_watch(self):
        """窗口若被重建（可见性/圆角/主题切换）hwnd 会变，钩子随之失效，定期补挂。"""
        if not self.drop_ok:
            return
        try:
            if self._hwnd() != getattr(self, "_drop_hwnd", 0):
                self._drop_hooked = False
                self._old_proc = 0
                self._dbg("rehook drop")
                self._enable_drop()
        except Exception:
            log_exc()

    def _hwnd(self):
        """定位真正可见的顶层窗：Tk 进程里有多个 TkTopLevel（含隐藏的辅助窗），
        只靠类名会挂到空标题的隐藏窗上，拖放因此收不到消息。"""
        def info(h):
            cls = ctypes.create_unicode_buffer(64)
            user32.GetClassNameW(h, cls, 64)
            title = ctypes.create_unicode_buffer(128)
            user32.GetWindowTextW(h, title, 128)
            rc = wintypes.RECT()
            user32.GetWindowRect(h, ctypes.byref(rc))
            return (cls.value, title.value, bool(user32.IsWindowVisible(h)),
                    rc.right - rc.left)

        best = 0
        h = self.root.winfo_id()
        for _ in range(6):
            if not h:
                break
            cls, title, vis, width = info(h)
            if vis and width > 100 and title == APP_TITLE:
                return h
            if vis and width > 100 and cls == "TkTopLevel" and not best:
                best = h
            h = user32.GetParent(h)
        if best:
            return best
        found = user32.FindWindowW("TkTopLevel", APP_TITLE)
        if found and user32.IsWindowVisible(found):
            return found
        return self.root.winfo_id()

    def _dbg(self, msg):
        if not os.environ.get("CLIPBOARDMASTER_DEBUG"):
            return
        try:
            with open(os.path.join(store.DATA_DIR, "debug.log"), "a", encoding="utf-8") as fh:
                fh.write("%s %s\n" % (time.strftime("%H:%M:%S"), msg))
        except Exception:
            pass

    def _enable_drop(self):
        if getattr(self, "_drop_hooked", False) or os.environ.get("CM_NO_DROP"):
            return
        try:
            hwnd = self._hwnd()
            if os.environ.get("CLIPBOARDMASTER_DEBUG"):
                chain, cur = [], self.root.winfo_id()
                for _ in range(6):
                    if not cur:
                        break
                    c_buf = ctypes.create_unicode_buffer(64)
                    user32.GetClassNameW(cur, c_buf, 64)
                    t_buf = ctypes.create_unicode_buffer(128)
                    user32.GetWindowTextW(cur, t_buf, 128)
                    rc = wintypes.RECT()
                    user32.GetWindowRect(cur, ctypes.byref(rc))
                    chain.append("%s|%s|%s|%s" % (
                        cur, c_buf.value, bool(user32.IsWindowVisible(cur)),
                        rc.right - rc.left))
                    cur = user32.GetParent(cur)
                self._dbg("chain " + " <- ".join(chain))

            def proc(h, msg, wparam, lparam):
                if msg == WM_DROPFILES:
                    self._dbg("WM_DROPFILES hwnd=%s" % h)
                    try:
                        n = shell32.DragQueryFileW(wparam, 0xFFFFFFFF, None, 0)
                        paths = []
                        for i in range(n):
                            buf = ctypes.create_unicode_buffer(32768)
                            shell32.DragQueryFileW(wparam, i, buf, 32768)
                            if buf.value:
                                paths.append(buf.value)
                        shell32.DragFinish(wparam)
                        if paths:
                            self.q.put({"kind": "files", "paths": paths, "src": "drop"})
                    except Exception:
                        log_exc()
                    return 0
                try:
                    return user32.CallWindowProcW(self._old_proc, h, msg, wparam, lparam)
                except BaseException as exc:  # 回调里抛异常会直接让进程 fatal
                    self._dbg("wndproc exc %s msg=%s" % (type(exc).__name__, msg))
                    log_exc()
                    return 0

            if self._drop_hwnd and self._drop_hwnd != hwnd and self._old_proc:
                # 换窗之前先把自己那条链还原，避免旧回调被回收后 Windows 还在调它
                try:
                    user32.SetWindowLongPtrW(self._drop_hwnd, GWLP_WNDPROC,
                                             ctypes.c_void_p(self._old_proc))
                    self._dbg("unhook %s" % self._drop_hwnd)
                except Exception:
                    log_exc()
                self._old_proc = 0

            cb = WNDPROC(proc)
            # 回调对象必须一直活着：Windows 只记住函数指针，Python 回收就是野指针
            self._wndprocs.append(cb)
            self._wndproc = cb
            shell32.DragAcceptFiles(hwnd, True)
            old = user32.SetWindowLongPtrW(hwnd, GWLP_WNDPROC,
                                           ctypes.cast(cb, ctypes.c_void_p))
            self._old_proc = old or 0
            self.drop_ok = bool(old)
            self._drop_hooked = self.drop_ok
            self._drop_hwnd = hwnd
            self._dbg("drop hook hwnd=%s old=%s" % (hwnd, old))
        except Exception:
            self.drop_ok = False
            log_exc()

    # ---------- 窗口
    def _apply_round(self):
        try:
            w, h = max(self.root.winfo_width(), 10), max(self.root.winfo_height(), 10)
            rgn = gdi32.CreateRoundRectRgn(0, 0, w + 1, h + 1, CORNER_R, CORNER_R)
            user32.SetWindowRgn(self._hwnd(), rgn, True)
        except Exception:
            log_exc()

    def _on_configure(self, e):
        if e.widget is not self.root:
            return
        if self._round_job:
            self.root.after_cancel(self._round_job)
        self._round_job = self.root.after(60, self._apply_round)
        if self._list_job:
            self.root.after_cancel(self._list_job)
        self._list_job = self.root.after(40, self._relayout)
        if self._geo_job:
            self.root.after_cancel(self._geo_job)
        self._geo_job = self.root.after(900, self._save_geo)
        if self._panel_open:
            self._place_panel()
        if self._editor_open:
            self._place_editor()

    def _save_geo(self):
        try:
            geo = self.root.geometry()
            if re.match(r"^\d+x\d+\+-?\d+\+-?\d+$", geo):
                self.cfg.data["geo"] = geo
                self.cfg.save()
        except Exception:
            pass

    def _drag_start(self, e):
        self._drag = (e.x_root, e.y_root, self.root.winfo_x(), self.root.winfo_y())

    def _drag_move(self, e):
        if not self._drag:
            return
        x0, y0, wx, wy = self._drag
        self.root.geometry("+%d+%d" % (wx + e.x_root - x0, wy + e.y_root - y0))

    def _resize_start(self, e):
        self._resize = (e.x_root, e.y_root, self.root.winfo_width(), self.root.winfo_height())

    def _resize_move(self, e):
        if not self._resize:
            return
        x0, y0, w, h = self._resize
        self.root.geometry("%dx%d" % (max(330, w + e.x_root - x0), max(420, h + e.y_root - y0)))

    def _root_click(self, e):
        # ⋯ 自己那一击不算“点外面”，否则卡片刚开就被自己关掉
        if e.widget is getattr(self, "btn_more", None):
            return
        if self._panel_open:
            # 一律用屏幕坐标比：子控件里的 x/y 是相对自己的，不能直接比
            px, py = self.panel.winfo_rootx(), self.panel.winfo_rooty()
            if not (px <= e.x_root <= px + self.panel.winfo_width() and
                    py <= e.y_root <= py + self.panel.winfo_height()):
                self.close_panel()

    def show_window(self):
        try:
            self.root.deiconify()
            self.root.lift()
            if self.cfg.data.get("topmost"):
                self.root.attributes("-topmost", True)
            self.root.focus_force()
            self.root.attributes("-alpha", 0.25)
            self._fade(5)
            self._apply_round()
        except Exception:
            log_exc()

    def _fade(self, step):
        try:
            cur = float(self.root.attributes("-alpha"))
            target = float(self.alpha_target)
            if step <= 0 or cur >= target - 0.02:
                self.root.attributes("-alpha", target)
                return
            self.root.attributes("-alpha", min(target, cur + target / 4.0))
            self.root.after(20, lambda: self._fade(step - 1))
        except Exception:
            pass

    def hide_window(self):
        self.close_panel()
        self.close_editor()
        self.close_drawer()
        self.root.withdraw()

    def quit_app(self):
        try:
            self._save_geo()
            self._stop.set()
            self._stop_lan()
            if self.icon is not None:
                try:
                    self.icon.stop()
                except Exception:
                    pass
            self.root.destroy()
        except Exception:
            pass
        os._exit(0)

    # ---------- 托盘
    def _post(self, fn):
        try:
            self.root.after(0, fn)
        except Exception:
            pass

    def _tray_image(self):
        from PIL import Image, ImageDraw
        size = 64
        img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        acc = _norm_hex(self.t["accent"]).lstrip("#")
        rgb = tuple(int(acc[i:i + 2], 16) for i in (0, 2, 4)) + (255,)
        d.rounded_rectangle((3, 3, size - 4, size - 4), radius=15, fill=rgb)
        d.rounded_rectangle((21, 16, 43, 49), radius=4, outline=(255, 255, 255, 255), width=2)
        d.rectangle((27, 12, 37, 19), fill=(255, 255, 255, 255))
        for y in (27, 34, 41):
            d.line((27, y, 37, y), fill=(255, 255, 255, 255), width=2)
        return img

    def _start_tray(self):
        try:
            import pystray
            from pystray import Menu, MenuItem
        except Exception:
            log_exc()
            return
        menu = Menu(
            MenuItem("打开", lambda: self._post(self.show_window), default=True),
            MenuItem("置顶", lambda: self._post(self._toggle_topmost_tray),
                     checked=lambda i: bool(self.cfg.data.get("topmost"))),
            MenuItem("暂停记录", lambda: self._post(self._toggle_pause_tray),
                     checked=lambda i: bool(self.cfg.data.get("pause"))),
            MenuItem("手机推送", lambda: self._post(self._toggle_lan_tray),
                     checked=lambda i: bool(self.cfg.data.get("lan_enabled"))),
            MenuItem("开机自启", lambda: self._post(self._toggle_autostart_tray),
                     checked=lambda i: autostart_enabled()),
            Menu.SEPARATOR,
            MenuItem("退出", lambda: self._post(self.quit_app)),
        )
        try:
            self.icon = pystray.Icon(APP_ID, self._tray_image(), APP_TITLE, menu)
            threading.Thread(target=self.icon.run, daemon=True).start()
        except Exception:
            log_exc()

    def _sync_tray_menu(self):
        try:
            if self.icon is not None:
                self.icon.update_menu()
        except Exception:
            pass

    def _toggle_topmost_tray(self):
        self._set_topmost(not bool(self.cfg.data.get("topmost")))

    def _toggle_pause_tray(self):
        self._set_pause(not bool(self.cfg.data.get("pause")))

    def _toggle_lan_tray(self):
        self._set_lan(not bool(self.cfg.data.get("lan_enabled")))

    def _toggle_autostart_tray(self):
        self._set_autostart(not autostart_enabled())

    # ---------- 启动
    def run(self):
        try:
            if "--show" not in sys.argv and self.cfg.data.get("start_hidden", False):
                self.root.withdraw()
            mode = os.environ.get("CLIPBOARDMASTER_UITEST", "")
            if mode:
                delay = int(os.environ.get("CLIPBOARDMASTER_UITEST_DELAY", "1200"))
                self.root.after(delay, lambda: self._uitest(mode))
            self.root.mainloop()
        except Exception:
            log_exc()

    def _uitest(self, mode="drawer"):
        """仅用于开发期截图：CLIPBOARDMASTER_UITEST=drawer|snippets|panel"""
        try:
            if mode in ("drawer", "panel"):
                if self.hist.items:
                    first = next((it for it in self.hist.items if it.get("kind") == "text"), None)
                    if first:
                        self.current_id = first.get("id")
                        self.current_text = first.get("text")
                        self.render()
                if mode == "drawer":
                    self.open_drawer()
                    # 直接铺 self.sel：早先改 chips[i][2] 会被 render_chips 按 sel 重算覆盖掉
                    self.sel = {i for i in (0, 2, 3) if i < len(self.chips)}
                    self.render_chips()
                else:
                    self.toggle_panel()
            elif mode == "snippets":
                self.set_view("snippets")
            elif mode == "hide":
                # 自测用：模拟用户点 × 收进托盘
                self.hide_window()
            elif mode == "shot":
                pass
        except Exception:
            log_exc()


# ---------------------------------------------------------------- 自启

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"


def launch_command():
    if getattr(sys, "frozen", False):
        return '"%s"' % sys.executable
    exe_dir = os.path.dirname(sys.executable)
    pyw = os.path.join(exe_dir, "pythonw.exe")
    runner = pyw if os.path.exists(pyw) else sys.executable
    return '"%s" "%s"' % (runner, os.path.abspath(__file__))


def autostart_enabled():
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
            val, _ = winreg.QueryValueEx(key, APP_ID)
            return bool(val)
    except Exception:
        return False


store_windows_autostart = autostart_enabled


def set_autostart(enabled):
    import winreg
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
        if enabled:
            winreg.SetValueEx(key, APP_ID, 0, winreg.REG_SZ, launch_command())
        else:
            try:
                winreg.DeleteValue(key, APP_ID)
            except FileNotFoundError:
                pass
    return autostart_enabled()


set_windows_autostart = set_autostart


_mutex = None
_show_evt = None


def _trace(msg):
    if not os.environ.get("CLIPBOARDMASTER_DEBUG"):
        return
    try:
        os.makedirs(store.DATA_DIR, exist_ok=True)
        with open(os.path.join(store.DATA_DIR, "start.log"), "a", encoding="utf-8") as fh:
            fh.write("%s %s" % (time.strftime("%H:%M:%S"), msg) + chr(10))
    except Exception:
        pass


def _find_main_window(timeout=0.0):
    """找已经在跑的主窗口；timeout>0 时最多等这么久（新实例可能还在初始化）。"""
    deadline = time.time() + timeout
    while True:
        try:
            hwnd = user32.FindWindowW("TkTopLevel", APP_TITLE)
        except Exception:
            hwnd = 0
        if hwnd:
            return hwnd
        if time.time() >= deadline:
            return 0
        time.sleep(0.1)


def _signal_show(timeout=3.0):
    """第二个实例只干一件事：把「请出来」这个内核事件置上，然后退出。

    以前是往窗口发自定义消息，跨进程把一个 Python 回调叫起来，等于让别人的
    消息循环替自己执行 Python 代码，实测会撞上 GIL 断言（PyEval_RestoreThread）
    直接 0xC0000409 闪退。改用命名事件，谁也不用碰谁的消息循环。
    """
    deadline = time.time() + timeout
    while True:
        try:
            h = kernel32.OpenEventW(EVENT_MODIFY_STATE, False, EVENT_NAME)
        except Exception:
            h = 0
        if h:
            try:
                kernel32.SetEvent(h)
            finally:
                kernel32.CloseHandle(h)
            return True
        if time.time() >= deadline:
            return False
        time.sleep(0.1)


def main():
    if os.environ.get("CLIPBOARDMASTER_DEBUG"):
        import faulthandler
        _fh = open(os.path.join(store.DATA_DIR, "crash.log"), "a", encoding="utf-8")
        faulthandler.enable(file=_fh, all_threads=True)
    global _mutex
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass
    kernel32.CreateMutexW.argtypes = [wintypes.LPVOID, wintypes.BOOL, wintypes.LPCWSTR]
    kernel32.CreateMutexW.restype = wintypes.HANDLE
    kernel32.CreateEventW.argtypes = [wintypes.LPVOID, wintypes.BOOL, wintypes.BOOL,
                                      wintypes.LPCWSTR]
    kernel32.CreateEventW.restype = wintypes.HANDLE
    kernel32.OpenEventW.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.LPCWSTR]
    kernel32.OpenEventW.restype = wintypes.HANDLE
    kernel32.SetEvent.argtypes = [wintypes.HANDLE]
    kernel32.SetEvent.restype = wintypes.BOOL
    kernel32.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    kernel32.WaitForSingleObject.restype = wintypes.DWORD
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel32.CloseHandle.restype = wintypes.BOOL
    user32.FindWindowW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]
    user32.FindWindowW.restype = wintypes.HWND
    user32.IsWindowVisible.argtypes = [wintypes.HWND]
    user32.IsWindowVisible.restype = wintypes.BOOL
    ctypes.set_last_error(0)
    _mutex = kernel32.CreateMutexW(None, False, MUTEX_NAME)
    err = ctypes.get_last_error()
    exists = err == ERROR_ALREADY_EXISTS
    hwnd = _find_main_window()
    _trace("pid=%s mutex=%s err=%s exists=%s hwnd=%s vis=%s" % (
        os.getpid(), _mutex, err, exists, hwnd,
        bool(hwnd) and bool(user32.IsWindowVisible(hwnd))))
    if exists or hwnd:
        # 已经有实例在跑：请它自己出来，然后自己退出，不留重复进程
        ok = _signal_show()
        _trace("signal show ok=%s" % ok)
        return
    global _show_evt
    _show_evt = kernel32.CreateEventW(None, False, False, EVENT_NAME)
    os.makedirs(store.DATA_DIR, exist_ok=True)
    app = App()
    app.run()


if __name__ == "__main__":
    try:
        main()
    except Exception:
        log_exc()
