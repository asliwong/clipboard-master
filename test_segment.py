# -*- coding: utf-8 -*-
"""分词测试：不依赖 tkinter/jieba，直接抽 app.py 分词段执行。"""
import re, threading, pathlib
src = pathlib.Path(__file__).with_name("app.py").read_text(encoding="utf-8")
seg = src[src.index("_jieba = None"):src.index("# ---------------------------------------------------------------- 自绘控件")]
ns = {"re": re, "threading": threading, "MAX_CHIPS": 240,
      "CJK_RE": re.compile(r"^[\u3400-\u9fff]$"), "log_exc": lambda: None}
exec(seg, ns)
segment, join_tokens = ns["segment"], ns["join_tokens"]

cases = [
    "你好，世界！今天天气不错？",
    "他说：「明天见。」然后走了；我点了点头。",
    "《三体》很好看、值得推荐：评分9.5分！",
    "价格是1,299元，优惠20%，到手1039.2元。",
    "Hello, world! How are you? I'm fine.",
    "电话13812345678，网址https://example.com/a?b=1，邮箱a.b@test.com。",
    "时间12:30，日期2026-12-25（周五）【重要】",
    "真的吗？！太好了……——就这么定了～",
]
for text in cases:
    for mode in ("smart", "simple"):
        for filt in (False, True):
            toks = segment(text, mode=mode, filter_single=filt)
            punct_in = [c for c in text if c in "，。！？、；：「」《》【】（）"]
            punct_out = [c for t in toks for c in t if c in "，。！？、；：「」《》【】（）"]
            assert punct_out == punct_in, (text, mode, filt, toks)
            if not filt:
                joined = join_tokens(toks)
                assert joined.replace(" ", "") == text.replace(" ", ""), (text, mode, toks, joined)
    print("OK", text, "->", segment(text, mode="simple"))

# 假 jieba 把词和标点粘一起时也要拆开保留
class FakeJieba:
    @staticmethod
    def lcut(t): return ["你好。", "世界", "！", "价格", "9.5", "元", "，"]
ns["_jieba"] = FakeJieba
toks = segment("你好。世界！价格9.5元，", mode="smart", filter_single=True)
assert toks == ["你好", "。", "世界", "！", "价格", "9.5", "，"], toks
assert join_tokens(toks) == "你好。世界！价格9.5，"
print("ALL PASS")
