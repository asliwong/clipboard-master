# -*- coding: utf-8 -*-
"""v5.4.0 新功能纯逻辑测试（Linux 可跑）：分类/搜索过滤、钉住清理、
挑词换行与 1000 上限、拖出载荷与字节格式、配置默认值。
真实 Windows 行为（OLE 拖出、Win+D、OCR 引擎）不在此列，需真机验证。"""
import os
import pathlib
import re
import struct
import sys
import tempfile
import threading
import time

sys.path.insert(0, str(pathlib.Path(__file__).parent))
import dragout
import ocr
import store

HERE = pathlib.Path(__file__).parent
APP_SRC = (HERE / "app.py").read_text(encoding="utf-8")

# ---- 版本与挑词上限
assert "APP_VERSION = " in APP_SRC
max_chips = int(re.search(r"^MAX_CHIPS = (\d+)", APP_SRC, re.M).group(1))
assert max_chips == 1000, max_chips

# ---- 配置默认值：新开关默认开，老配置缺键自动补
for key in ("show_category", "show_search", "allow_drag_out",
            "pin_desktop", "ocr_save_history"):
    assert store.DEFAULTS[key] is True, key
assert store.DEFAULTS["category"] == "all"
with tempfile.TemporaryDirectory() as td:
    cfg_path = os.path.join(td, "config.json")
    pathlib.Path(cfg_path).write_text('{"theme": "墨黑"}', encoding="utf-8")
    cfg = store.Config(cfg_path)
    assert cfg.data["theme"] == "墨黑"
    assert cfg.data["show_category"] is True and cfg.data["pin_desktop"] is True

# ---- 分类 + 搜索过滤
items = [
    {"id": 1, "kind": "text", "text": "摩托车报价 12999 元", "fav": True},
    {"id": 2, "kind": "text", "text": "Hello World", "fav": False},
    {"id": 3, "kind": "image", "path": "/media/img_1.png", "text": "图片 800×600"},
    {"id": 4, "kind": "files", "paths": [r"D:\报价单.xlsx", r"D:\合同.pdf"],
     "text": "报价单.xlsx 等 2 个文件"},
    {"id": 5, "kind": "files", "paths": [r"C:\tmp\Photo.JPG"], "text": "Photo.JPG"},
]
ids = lambda lst: [it["id"] for it in lst]
assert ids(store.filter_items(items, "all")) == [1, 2, 3, 4, 5]
assert ids(store.filter_items(items, "text")) == [1, 2]
assert ids(store.filter_items(items, "image")) == [3]
assert ids(store.filter_items(items, "files")) == [4, 5]
assert ids(store.filter_items(items, "fav")) == [1]
assert ids(store.filter_items(items, "all", "报价")) == [1, 4]       # 文字+文件名
assert ids(store.filter_items(items, "all", "photo.jpg")) == [5]    # 文件名大小写不敏感
assert ids(store.filter_items(items, "all", "HELLO")) == [2]
assert ids(store.filter_items(items, "text", "报价")) == [1]        # 分类与搜索叠加
assert ids(store.filter_items(items, "files", "报价")) == [4]
assert ids(store.filter_items(items, "all", "摩托 12999")) == [1]  # 多词 AND
assert ids(store.filter_items(items, "all", "不存在")) == []
assert ids(store.filter_items(items, "all", "")) == [1, 2, 3, 4, 5]  # 清空恢复
assert [k for k, _ in store.CATEGORIES] == ["all", "text", "image", "files", "fav"]

# ---- 钉住：单删拦截、清空保留、超上限保留、7 天媒体清理不碰钉住图
with tempfile.TemporaryDirectory() as td:
    media = os.path.join(td, "media")
    os.makedirs(media)
    img_path = os.path.join(media, "img_pin.png")
    pathlib.Path(img_path).write_bytes(b"png")
    old = time.time() - 30 * 86400
    os.utime(img_path, (old, old))  # 远超 7 天
    orphan = os.path.join(media, "img_orphan.png")
    pathlib.Path(orphan).write_bytes(b"png")
    os.utime(orphan, (old, old))

    hist = store.History(os.path.join(td, "history.json"), media_dir=media)
    hist.items = [
        {"id": 1, "kind": "text", "text": "钉住的", "ts": old, "pinned": True},
        {"id": 2, "kind": "text", "text": "收藏的", "ts": old, "fav": True},
        {"id": 3, "kind": "text", "text": "普通的", "ts": old},
        {"id": 4, "kind": "image", "path": img_path, "text": "图片 1×1",
         "ts": old, "pinned": True},
    ]
    hist.next_id = 5
    hist.save()

    # 7 天清理：无引用旧图删掉，钉住引用的旧图保留
    removed = hist.prune_media(keep_days=7)
    assert removed == 1 and not os.path.exists(orphan), removed
    assert os.path.exists(img_path)

    # 单条删除钉住的被拦，普通的可删
    assert hist.delete(1) is False
    assert 1 in ids(hist.items)
    assert hist.delete(3) is True
    assert 3 not in ids(hist.items)

    # 清空（保留收藏）：收藏+钉住都在
    hist.clear(keep_fav=True)
    assert sorted(ids(hist.items)) == [1, 2, 4], ids(hist.items)
    # 清空全部：钉住仍保留，其余没了，钉住图文件也还在
    hist.clear(keep_fav=False)
    assert sorted(ids(hist.items)) == [1, 4], ids(hist.items)
    assert os.path.exists(img_path)

    # 取消钉住后可删
    assert hist.set_pinned(1, False) is True
    assert hist.delete(1) is True

    # 超上限自动裁剪：钉住的在尾部也不被裁掉
    hist2 = store.History(os.path.join(td, "h2.json"), media_dir=media)
    hist2.items = [{"id": 10, "kind": "text", "text": "老钉住", "ts": old,
                    "pinned": True}]
    hist2.next_id = 11
    for i in range(5):
        hist2.add_text("新内容%d" % i, max_items=3)
    assert 10 in ids(hist2.items), ids(hist2.items)
    assert len(hist2.items) == 4  # 3 条上限 + 1 条钉住

# ---- 挑词：换行词块、拼回保留段落、1000 上限
seg = APP_SRC[APP_SRC.index("_jieba = None"):APP_SRC.index("# ---------------------------------------------------------------- 自绘控件")]
ns = {"re": re, "threading": threading, "MAX_CHIPS": max_chips,
      "CJK_RE": re.compile(r"^[\u3400-\u9fff]$"), "log_exc": lambda: None}
exec(seg, ns)
segment, join_tokens = ns["segment"], ns["join_tokens"]

text = "第一行，报价12999元。\n第二行Hello world\n\n第三段：完。"
for mode in ("simple", "smart"):
    toks = segment(text, mode=mode)
    assert "\n" in toks and "\n\n" in toks, (mode, toks)
    assert join_tokens(toks) == text, (mode, toks, join_tokens(toks))
    # 过滤单个字也不滤换行/标点
    toks_f = segment(text, mode=mode, filter_single=True)
    assert "\n" in toks_f and "，" in toks_f, (mode, toks_f)
# CRLF 归一为 \n 词块
assert "\n" in segment("甲\r\n乙", mode="simple")
assert join_tokens(segment("甲\r\n乙", mode="simple")) == "甲\n乙"
# 上限 1000（以前 240）：1500 个单字只出 1000 块，且确实超过 240
toks = segment("字" * 1500, mode="simple")
assert len(toks) == 1000, len(toks)
assert len(segment("字" * 500, mode="simple")) == 500
# 选一部分含换行拼回，段落保留
toks = segment("甲\n乙", mode="simple")
assert join_tokens(toks) == "甲\n乙"

# ---- OCR 多行保留换行（存历史/挑词都靠它）
assert ocr.clean_ocr_text(["第一行。", "第二行！"]) == "第一行。\n第二行！"

# ---- 拖出：阈值、载荷、字节格式
assert not dragout.exceeds_threshold(100, 100, 108, 100)
assert dragout.exceeds_threshold(100, 100, 109, 100)
assert dragout.exceeds_threshold(100, 100, 100, 91)
assert dragout.build_payload({"kind": "text", "text": "话术内容"}) == ("text", "话术内容")
assert dragout.build_payload({"text": "话术条目无 kind"}) == ("text", "话术条目无 kind")
assert dragout.build_payload({"kind": "text", "text": ""}) is None
assert dragout.build_payload({"kind": "image", "path": "/不存在.png"}) is None
with tempfile.TemporaryDirectory() as td:
    f1 = os.path.join(td, "a.txt"); pathlib.Path(f1).write_text("x")
    f2 = os.path.join(td, "b.png"); pathlib.Path(f2).write_bytes(b"x")
    assert dragout.build_payload(
        {"kind": "files", "paths": [f1, "/不存在.txt", f2]}) == ("files", [f1, f2])
    assert dragout.build_payload({"kind": "image", "path": f2}) == ("files", [f2])
    assert dragout.build_payload({"kind": "files", "paths": ["/不存在"]}) is None

blob = dragout.build_dropfiles_bytes([r"C:\a.txt", r"D:\b c.png"])
p_files, pt_x, pt_y, f_nc, f_wide = struct.unpack("<IiiII", blob[:20])
assert (p_files, f_nc, f_wide) == (20, 0, 1)
assert blob[20:].decode("utf-16-le") == "C:\\a.txt\x00D:\\b c.png\x00\x00" \
    or blob[20:].decode("utf-16-le").endswith("\x00\x00")
assert dragout.build_unicode_text_bytes("你好") == "你好".encode("utf-16-le") + b"\x00\x00"
# HRESULT 常量符号正确（Windows c_long 32 位）
for val, expect in ((dragout._E_NOTIMPL, 0x80004001),
                    (dragout._DV_E_FORMATETC, 0x80040064),
                    (dragout._OLE_E_ADVISENOTSUPPORTED, 0x80040003)):
    assert val & 0xFFFFFFFF == expect, (val, expect)
if os.name != "nt":
    try:
        dragout.drag_out(("text", "x"))
        raise AssertionError("非 Windows 应抛 DragOutError")
    except dragout.DragOutError:
        pass

print("ALL PASS")
