# -*- coding: utf-8 -*-
"""把历史条目拖出到微信 / 文件夹 / 桌面（Windows OLE 拖放源）。

纯 tkinter 没有拖出能力，这里用 ctypes 自写最小可用的 COM 对象：
IDataObject（CF_HDROP 文件 / CF_UNICODETEXT 文字）+ IDropSource，
再调 ole32.DoDragDrop。只给 COPY 效果：拖到文件夹是复制，
不会把 media 里的原图移走。

隔离原则：本模块在非 Windows 上也能 import（纯逻辑部分可测），
真正拖放只在 Windows 执行；任何失败都抛 DragOutError 或返回
"cancel"，由调用方回退（复制到剪贴板），绝不崩溃。
"""
import os
import struct
import tempfile

DRAG_THRESHOLD_PX = 8

CF_UNICODETEXT = 13
CF_HDROP = 15


class DragOutError(Exception):
    """拖出不可用/失败，调用方回退到复制。"""


def exceeds_threshold(x0, y0, x1, y1, threshold=DRAG_THRESHOLD_PX):
    """按住移动超过阈值才算拖，避免误触单击复制。"""
    return abs(x1 - x0) > threshold or abs(y1 - y0) > threshold


def build_payload(item):
    """条目 -> ("files", [路径...]) / ("text", 文字) / None（没法拖）。

    文件/图片拖出为文件：图片用 media 里的原图路径；原图不在了
    就没法导出（没有别的数据源），返回 None 让调用方提示。
    文字（及话术）拖出为文本。
    """
    if not item:
        return None
    kind = item.get("kind", "text")
    if kind == "files":
        paths = [p for p in (item.get("paths") or []) if p and os.path.exists(p)]
        return ("files", paths) if paths else None
    if kind == "image":
        path = item.get("path") or ""
        if path and os.path.exists(path):
            return ("files", [path])
        img = item.get("_pil_image")
        if img is not None:
            return ("files", [export_temp_png(img)])
        return None
    text = item.get("text") or ""
    return ("text", text) if text else None


def export_temp_png(pil_img, directory=None):
    """把 PIL 图片临时导出成 PNG 文件，返回路径（拖出用）。"""
    fd, path = tempfile.mkstemp(prefix="clipboardmaster_", suffix=".png",
                                 dir=directory)
    os.close(fd)
    pil_img.convert("RGB").save(path, "PNG")
    return path


def build_dropfiles_bytes(paths):
    """CF_HDROP 数据：DROPFILES 头 + 双零结尾的宽字符路径表。"""
    body = b"".join(os.path.abspath(p).encode("utf-16-le") + b"\x00\x00"
                    for p in paths) + b"\x00\x00"
    # DROPFILES: pFiles(偏移) pt.x pt.y fNC fWide
    head = struct.pack("<IiiII", 20, 0, 0, 0, 1)
    return head + body


def build_unicode_text_bytes(text):
    return (text or "").encode("utf-16-le") + b"\x00\x00"


def drag_out(payload):
    """执行一次 OLE 拖放（阻塞到松手/取消）。返回 "drop"/"cancel"。

    必须在 UI 线程、鼠标还按着时调用。失败抛 DragOutError。
    """
    if os.name != "nt":
        raise DragOutError("拖出只支持 Windows")
    if not payload:
        raise DragOutError("这条没法拖出")
    kind, data = payload
    if kind == "files":
        formats = [(CF_HDROP, build_dropfiles_bytes(data))]
    elif kind == "text":
        formats = [(CF_UNICODETEXT, build_unicode_text_bytes(data))]
    else:
        raise DragOutError("这条没法拖出")
    return _do_drag_drop(formats)


# ------------------------------------------------------------------ COM 实现
# 以下只在 Windows 上真正运行；Linux 上只定义常量/纯函数，import 不崩。

_S_OK = 0
_S_FALSE = 1
_E_NOTIMPL = -2147467263          # 0x80004001
_E_NOINTERFACE = -2147467262      # 0x80004002
_DV_E_FORMATETC = -2147221404     # 0x80040064
_DV_E_TYMED = -2147221399         # 0x80040069
_DV_E_DVASPECT = -2147221397      # 0x8004006B
_OLE_E_ADVISENOTSUPPORTED = -2147221501  # 0x80040003
_DRAGDROP_S_DROP = 0x00040100
_DRAGDROP_S_CANCEL = 0x00040101
_DRAGDROP_S_USEDEFAULTCURSORS = 0x00040102
_DROPEFFECT_COPY = 1
_TYMED_HGLOBAL = 1
_DVASPECT_CONTENT = 1
_MK_LBUTTON = 0x0001


def _guid_bytes(d1, d2, d3, d4):
    return struct.pack("<IHH", d1, d2, d3) + bytes(d4)


_TAIL = (0xC0, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x46)
_IID_IUNKNOWN = _guid_bytes(0x00000000, 0x0000, 0x0000, _TAIL)
_IID_IDATAOBJECT = _guid_bytes(0x0000010E, 0x0000, 0x0000, _TAIL)
_IID_IDROPSOURCE = _guid_bytes(0x00000121, 0x0000, 0x0000, _TAIL)
_IID_IENUMFORMATETC = _guid_bytes(0x00000103, 0x0000, 0x0000, _TAIL)


def _do_drag_drop(formats):
    import ctypes
    from ctypes import wintypes

    ole32 = ctypes.WinDLL("ole32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

    class FORMATETC(ctypes.Structure):
        _fields_ = [("cfFormat", wintypes.WORD), ("ptd", ctypes.c_void_p),
                    ("dwAspect", wintypes.DWORD), ("lindex", wintypes.LONG),
                    ("tymed", wintypes.DWORD)]

    class STGMEDIUM(ctypes.Structure):
        _fields_ = [("tymed", wintypes.DWORD), ("hGlobal", ctypes.c_void_p),
                    ("pUnkForRelease", ctypes.c_void_p)]

    # 回调签名：this 一律按 void* 收，返回值 HRESULT/ULONG
    HR = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, ctypes.c_void_p,
                            ctypes.c_void_p)
    HR1 = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, ctypes.c_void_p)
    HR0 = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p)
    UL0 = ctypes.WINFUNCTYPE(wintypes.ULONG, ctypes.c_void_p)
    HR_DWORD_DWORD = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p,
                                        wintypes.DWORD, wintypes.DWORD)
    HR_DWORD = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, wintypes.DWORD)
    HR_NEXT = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, wintypes.ULONG,
                                 ctypes.c_void_p, ctypes.c_void_p)

    def make_vtbl(callbacks):
        fields = [("f%d" % i, ctypes.c_void_p) for i in range(len(callbacks))]
        vtbl_cls = type("Vtbl", (ctypes.Structure,), {"_fields_": fields})
        vtbl = vtbl_cls()
        for i, cb in enumerate(callbacks):
            setattr(vtbl, "f%d" % i, ctypes.cast(cb, ctypes.c_void_p))
        return vtbl

    class ComObject:
        """一个 COM 对象：结构体只有 vtbl 指针，状态留在 Python 侧。
        callbacks/vtbl 必须被本对象引用住，拖放期间不能被回收。"""

        def __init__(self, iid, extra_callbacks):
            self.iid = iid
            self.refcount = 1
            self.keepalive = []

            def query_interface(_this, riid, ppv):
                try:
                    want = ctypes.string_at(riid, 16)
                    if want in (_IID_IUNKNOWN, self.iid):
                        ctypes.cast(ppv, ctypes.POINTER(ctypes.c_void_p))[0] = \
                            ctypes.addressof(self.struct)
                        self.refcount += 1
                        return _S_OK
                    ctypes.cast(ppv, ctypes.POINTER(ctypes.c_void_p))[0] = None
                    return _E_NOINTERFACE
                except Exception:
                    return _E_NOINTERFACE

            def add_ref(_this):
                self.refcount += 1
                return self.refcount

            def release(_this):
                self.refcount = max(0, self.refcount - 1)
                return self.refcount

            self.callbacks = [HR(query_interface), UL0(add_ref),
                              UL0(release)] + list(extra_callbacks)
            self.vtbl = make_vtbl(self.callbacks)
            struct_cls = type("Obj", (ctypes.Structure,),
                              {"_fields_": [("lpVtbl", ctypes.c_void_p)]})
            self.struct = struct_cls(ctypes.addressof(self.vtbl))

        @property
        def ptr(self):
            return ctypes.addressof(self.struct)

    # ---- IEnumFORMATETC
    def make_enum(fmt_list, index=0):
        state = {"i": index}

        def fill(fe, cf):
            fe.cfFormat = cf
            fe.ptd = None
            fe.dwAspect = _DVASPECT_CONTENT
            fe.lindex = -1
            fe.tymed = _TYMED_HGLOBAL

        def next_(_this, celt, rgelt, pcelt_fetched):
            try:
                fetched = 0
                while fetched < celt and state["i"] < len(fmt_list):
                    fe = FORMATETC()
                    fill(fe, fmt_list[state["i"]][0])
                    ctypes.memmove(rgelt + fetched * ctypes.sizeof(FORMATETC),
                                   ctypes.addressof(fe), ctypes.sizeof(FORMATETC))
                    state["i"] += 1
                    fetched += 1
                if pcelt_fetched:
                    ctypes.cast(pcelt_fetched,
                                ctypes.POINTER(wintypes.ULONG))[0] = fetched
                return _S_OK if fetched == celt else _S_FALSE
            except Exception:
                return _E_NOTIMPL

        def skip(_this, celt):
            state["i"] = min(len(fmt_list), state["i"] + celt)
            return _S_OK if state["i"] <= len(fmt_list) else _S_FALSE

        def reset(_this):
            state["i"] = 0
            return _S_OK

        def clone(_this, ppenum):
            try:
                other = make_enum(fmt_list, state["i"])
                enum_obj.keepalive.append(other)
                ctypes.cast(ppenum, ctypes.POINTER(ctypes.c_void_p))[0] = other.ptr
                return _S_OK
            except Exception:
                return _E_NOTIMPL

        enum_obj = ComObject(_IID_IENUMFORMATETC,
                             [HR_NEXT(next_), HR_DWORD(skip), HR0(reset),
                              HR1(clone)])
        return enum_obj

    # ---- IDataObject
    def find_format(pformatetc):
        fe = ctypes.cast(pformatetc, ctypes.POINTER(FORMATETC)).contents
        if fe.dwAspect != _DVASPECT_CONTENT:
            return None, _DV_E_DVASPECT
        for cf, blob in formats:
            if fe.cfFormat == cf:
                if not (fe.tymed & _TYMED_HGLOBAL):
                    return None, _DV_E_TYMED
                return blob, _S_OK
        return None, _DV_E_FORMATETC

    def get_data(_this, pformatetc, pmedium):
        try:
            blob, hr = find_format(pformatetc)
            if blob is None:
                return hr
            # GMEM_MOVEABLE | GMEM_ZEROINIT
            handle = kernel32.GlobalAlloc(0x0002 | 0x0040, len(blob))
            if not handle:
                return _E_NOTIMPL
            locked = kernel32.GlobalLock(handle)
            if not locked:
                kernel32.GlobalFree(handle)
                return _E_NOTIMPL
            ctypes.memmove(locked, blob, len(blob))
            kernel32.GlobalUnlock(handle)
            medium = ctypes.cast(pmedium, ctypes.POINTER(STGMEDIUM)).contents
            medium.tymed = _TYMED_HGLOBAL
            medium.hGlobal = handle
            medium.pUnkForRelease = None
            return _S_OK
        except Exception:
            return _E_NOTIMPL

    def query_get_data(_this, pformatetc):
        try:
            _blob, hr = find_format(pformatetc)
            return hr
        except Exception:
            return _DV_E_FORMATETC

    def enum_format_etc(_this, direction, ppenum):
        try:
            if direction != 1:  # DATADIR_GET
                return _E_NOTIMPL
            enum_obj = make_enum(formats)
            data_obj.keepalive.append(enum_obj)
            ctypes.cast(ppenum, ctypes.POINTER(ctypes.c_void_p))[0] = enum_obj.ptr
            return _S_OK
        except Exception:
            return _E_NOTIMPL

    data_obj = ComObject(_IID_IDATAOBJECT, [
        HR(get_data),                       # GetData
        HR(lambda t, a, b: _E_NOTIMPL),     # GetDataHere
        HR1(query_get_data),                # QueryGetData
        HR(lambda t, a, b: _E_NOTIMPL),     # GetCanonicalFormatEtc
        ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, ctypes.c_void_p,
                           ctypes.c_void_p, wintypes.BOOL)(
            lambda t, a, b, c: _E_NOTIMPL),  # SetData
        HR(enum_format_etc),                # EnumFormatEtc
        ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, ctypes.c_void_p,
                           wintypes.DWORD, ctypes.c_void_p, ctypes.c_void_p)(
            lambda t, a, b, c, d: _OLE_E_ADVISENOTSUPPORTED),  # DAdvise
        HR_DWORD(lambda t, a: _OLE_E_ADVISENOTSUPPORTED),      # DUnadvise
        HR1(lambda t, a: _OLE_E_ADVISENOTSUPPORTED),           # EnumDAdvise
    ])

    # ---- IDropSource
    def query_continue_drag(_this, f_escape, grf_key_state):
        if f_escape:
            return _DRAGDROP_S_CANCEL
        if not (grf_key_state & _MK_LBUTTON):
            return _DRAGDROP_S_DROP
        return _S_OK

    source_obj = ComObject(_IID_IDROPSOURCE, [
        HR_DWORD_DWORD(query_continue_drag),       # QueryContinueDrag
        HR_DWORD(lambda t, a: _DRAGDROP_S_USEDEFAULTCURSORS),  # GiveFeedback
    ])

    kernel32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
    kernel32.GlobalAlloc.restype = ctypes.c_void_p
    kernel32.GlobalLock.argtypes = [ctypes.c_void_p]
    kernel32.GlobalLock.restype = ctypes.c_void_p
    kernel32.GlobalUnlock.argtypes = [ctypes.c_void_p]
    kernel32.GlobalFree.argtypes = [ctypes.c_void_p]
    ole32.OleInitialize.argtypes = [ctypes.c_void_p]
    ole32.OleInitialize.restype = ctypes.c_long
    ole32.DoDragDrop.argtypes = [ctypes.c_void_p, ctypes.c_void_p,
                                 wintypes.DWORD,
                                 ctypes.POINTER(wintypes.DWORD)]
    ole32.DoDragDrop.restype = ctypes.c_long

    # Tk 按下时可能抓着鼠标捕获，先放开，OLE 才能正常跟踪拖拽
    try:
        ctypes.WinDLL("user32").ReleaseCapture()
    except Exception:
        pass
    hr = ole32.OleInitialize(None)
    if hr < 0:
        raise DragOutError("系统拖放初始化失败")
    effect = wintypes.DWORD(0)
    try:
        hr = ole32.DoDragDrop(data_obj.ptr, source_obj.ptr,
                              _DROPEFFECT_COPY, ctypes.byref(effect))
    except Exception as e:
        raise DragOutError("拖出失败") from e
    # data_obj/source_obj 在此之前一直被本地变量引用，回调不会被回收
    if hr == _DRAGDROP_S_DROP and effect.value != 0:
        return "drop"
    if hr in (_DRAGDROP_S_DROP, _DRAGDROP_S_CANCEL):
        return "cancel"
    raise DragOutError("拖出失败（0x%08X）" % (hr & 0xFFFFFFFF))
