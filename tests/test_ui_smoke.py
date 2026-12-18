# -*- coding: utf-8 -*-
"""窗口自测（只在 Windows 跑）：视图切换、右键菜单、话术分词、抽屉开合、双击行为。

    python tests\test_ui_smoke.py

会用一个临时 APPDATA，不碰你真实的历史和话术。
"""
import os
import sys
import tempfile
import time

TMP = tempfile.mkdtemp(prefix="cm_ui_")
os.environ["APPDATA"] = TMP          # store 在 import 时就定路径，必须先设
os.environ["CM_NO_DROP"] = "1"       # 自测不挂拖放钩子

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import app  # noqa: E402

FAIL = []


def check(name, ok, extra=""):
    print(("  ok   " if ok else "  FAIL ") + name + (("  -> " + extra) if extra and not ok else ""))
    if not ok:
        FAIL.append(name)


class Ev:
    def __init__(self, y, x=60):
        self.x, self.y = x, y
        self.x_root, self.y_root = 200, 200 + y


def labels(menu):
    out = []
    end = menu.index("end")
    if end is None:
        return out
    for i in range(int(end) + 1):
        try:
            out.append(menu.entrycget(i, "label"))
        except Exception:
            out.append("---")
    return out


def pump(a, ms=400):
    end = time.time() + ms / 1000.0
    while time.time() < end:
        a.root.update()
        time.sleep(0.01)


def main():
    a = app.App()
    a.root.update()
    try:
        print("[启动]")
        check("窗口存在", bool(a.root.winfo_exists()))
        check("标题正确", a.root.title() == "剪贴板助手")

        print("[视图]")
        a.set_view("history")
        pump(a)
        check("历史视图按钮是「挑词」", a.btn_action.cget("text") == "挑词",
              a.btn_action.cget("text"))

        print("[话术库]")
        a.snips.add_item("报价", "首付话术", "首付三千，月供二百六十八，能贷款。")
        a.snips.add_item("地址", "门店地址", "北京市平谷区某路 8 号，导航搜轻墨车行。")
        a.set_view("snippets")
        pump(a, 600)
        check("切入话术视图", a.view == "snippets")
        check("列表有 2 条", len(a.items) == 2, str(len(a.items)))
        check("按钮变「＋ 新增」", a.btn_action.cget("text") == "＋ 新增",
              a.btn_action.cget("text"))

        # 右键菜单：不真弹菜单，只取内容
        a._menu.tk_popup = lambda *x, **k: None
        a._list_right(Ev(20))
        got = labels(a._menu)
        check("右键有复制", "复制这条话术" in got, str(got))
        check("右键有分词", "分词（挑词）" in got, str(got))
        check("右键有编辑", "编辑" in got, str(got))
        check("右键有删除", "删除" in got, str(got))

        print("[话术分词]")
        idx = a._menu.index("分词（挑词）")
        a._menu.invoke(idx)
        pump(a, 700)
        check("抽屉打开", a._drawer_open)
        check("分出词来了", len(a.tokens) >= 4, str(a.tokens))
        check("按钮变「收起」", a.btn_action.cget("text") == "收起", a.btn_action.cget("text"))
        a._action_click()
        pump(a, 200)
        check("点收起能关掉抽屉", not a._drawer_open)
        check("关掉后按钮回「＋ 新增」", a.btn_action.cget("text") == "＋ 新增",
              a.btn_action.cget("text"))

        print("[话术双击不再进编辑器]")
        a._list_double(Ev(20))
        pump(a, 150)
        check("双击不弹编辑器", not a._editor_open)

        print("[编辑器]")
        a.open_editor()
        pump(a, 250)
        check("编辑器能打开", a._editor_open)
        heads = []

        def walk(w):
            for c in w.winfo_children():
                try:
                    heads.append(c.cget("text"))
                except Exception:
                    pass
                walk(c)

        walk(a.editor)
        check("编辑提示已改成右键", any("右键" in str(h) for h in heads), str(heads[:6]))
        a._on_escape()
        pump(a, 150)
        check("Esc 只关键辑器", not a._editor_open and a.root.state() != "withdrawn",
              a.root.state())
        a.close_editor()

        print("[历史视图回归]")
        a.hist.add_text("测试一段历史文字，比如这台车报价九千八")
        a.set_view("history")
        pump(a, 500)
        check("历史有条目", len(a.items) >= 1, str(len(a.items)))
        a._list_right(Ev(20))
        hist_menu = labels(a._menu)
        check("历史右键仍是复制/挑词", "复制（写回剪贴板）" in hist_menu and "挑词复制" in hist_menu,
              str(hist_menu))
        a._list_double(Ev(20))
        pump(a, 600)
        check("历史双击能开抽屉", a._drawer_open)
        a.close_drawer()

        print("[设置面板]")
        a.toggle_panel()
        pump(a, 300)
        check("面板打开", a._panel_open)
        a.close_panel()

        print("[缩略图缓存]")
        for i in range(120):
            a._thumbs[("x%d" % i, 30)] = None
        a._thumb("no_such_file.png", 30)
        check("缓存有上限", len(a._thumbs) <= 100, str(len(a._thumbs)))

        print("[空话术分词不串历史]")
        a.snips.add_item("报价", "有字的话术", "能贷款，能分期，包过户")
        a.set_view("snippets")
        pump(a, 400)
        a._open_drawer_for(a.items[0])
        pump(a, 500)
        check("分词用的是这条话术", a.current_text == a.items[0].get("text"),
              str(a.current_text)[:20])
        a.close_drawer()

    finally:
        print()
        if FAIL:
            print("失败 %d 项：%s" % (len(FAIL), "、".join(FAIL)))
        else:
            print("全部通过")
        try:
            a._stop.set()
            if a.icon is not None:
                a.icon.stop()
        except Exception:
            pass
        try:
            a.root.destroy()
        except Exception:
            pass
        sys.stdout.flush()
        os._exit(1 if FAIL else 0)


if __name__ == "__main__":
    main()
