# -*- coding: utf-8 -*-
"""纯逻辑自测：分词 / 拼接 / 话术库与历史数据层。不碰窗口，Windows 下直接跑。

    python tests\test_core.py
"""
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import app  # noqa: E402
import store  # noqa: E402

FAIL = []


def check(name, ok, extra=""):
    print(("  ok   " if ok else "  FAIL ") + name + (("  -> " + extra) if extra and not ok else ""))
    if not ok:
        FAIL.append(name)


def test_segment():
    print("[分词]")
    toks = app.segment("这台本田Square X125跑了两万公里，报价9800，能贷款。", mode="smart")
    check("智能分词有结果", len(toks) > 4, str(toks))
    check("不吐空字符串", all(t.strip() for t in toks), str(toks))
    check("不吞英数字", any("X125" in t or "125" in t for t in toks), str(toks))

    simple = app.segment("首付3000，月供268", mode="simple", filter_single=False)
    check("单字模式保号", any("3000" in t for t in simple), str(simple))

    # 单字模式本来就是一个字一个 token；把它自己的汉字过滤掉等于什么都剩不下，
    # 所以这里只要求「单字模式滤标点」，汉字单字要留着。
    single = app.segment("，。！？", mode="simple", filter_single=True)
    check("单字模式滤掉标点", single == [], str(single))
    smart_single = app.segment("的了吗呢", mode="smart", filter_single=True)
    check("智能模式滤掉单个汉字", smart_single == [], str(smart_single))

    long_text = "车" * 500
    check("长文本有上限", len(app.segment(long_text, mode="simple")) <= app.MAX_CHIPS)

    check("空文本安全", app.segment("") == [] and app.segment(None) == [])


def test_join():
    print("[拼接]")
    check("中文直接相连", app.join_tokens(["今天", "提车"]) == "今天提车")
    check("英文加空格", app.join_tokens(["hello", "world"]) == "hello world")
    check("标点不带空格", app.join_tokens(["9800", "。", "包过户"]) == "9800。包过户")
    check("空列表", app.join_tokens([]) == "")


def test_store():
    print("[数据层]")
    tmp = tempfile.mkdtemp(prefix="cm_test_")
    cfg = store.Config(os.path.join(tmp, "config.json"))
    cfg.data["max_items"] = 5
    cfg.save()
    check("配置回读", store.Config(os.path.join(tmp, "config.json")).data["max_items"] == 5)

    hist = store.History(os.path.join(tmp, "history.json"), os.path.join(tmp, "media"))
    hist.add_text("第一条", 5)
    hist.add_text("第二条", 5)
    hist.add_text("第一条", 5)  # 重复内容应提到最前而不是插两条
    check("去重后长度不变", len(hist.items) == 2, str([i.get("text") for i in hist.items]))
    check("最新在最前", hist.items[0].get("text") == "第一条", str(hist.items[0]))
    for i in range(10):
        hist.add_text("填充%d" % i, 5)
    check("超出条数上限被裁掉", len(hist.items) <= 5, str(len(hist.items)))
    hist.items[0]["fav"] = True
    hist.save()
    hist.clear(keep_fav=True)
    check("清空保留收藏", len(hist.items) == 1 and hist.items[0].get("fav"), str(hist.items))
    if hist.items:
        hist.delete(hist.items[0].get("id"))
    check("删除后为空", hist.items == [])

    sn = store.Snippets(os.path.join(tmp, "snippets.json"))
    check("默认分组", "地址" in sn.names(), str(sn.names()))
    item = sn.add_item("报价", "首付话术", "首付三千，月供二百六十八")
    check("新增话术", bool(item and item.get("id")), str(item))
    check("按分组过滤", [i["title"] for i in sn.all_items("报价")] == ["首付话术"])
    sn.update_item(item["id"], "贷款", "首付话术v2", "内容改成贷款版")
    got = sn.all_items("贷款")
    check("编辑后换组", len(got) == 1 and got[0]["title"] == "首付话术v2", str(sn.groups))
    sn.delete_item(got[0]["id"])
    check("删除话术", sn.all_items("贷款") == [])
    check("空内容不入库", sn.add_item("报价", "空", "   ") is None)


def main():
    test_segment()
    test_join()
    test_store()
    print()
    if FAIL:
        print("失败 %d 项：%s" % (len(FAIL), "、".join(FAIL)))
        return 1
    print("全部通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())
