# -*- coding: utf-8 -*-
"""OCR 清理 + 炸词测试：不依赖 Windows/jieba，只测纯逻辑。"""
import pathlib, re, sys, threading
sys.path.insert(0, str(pathlib.Path(__file__).parent))
import ocr

# 汉字间空格去掉，标点保留
assert ocr.clean_ocr_line("摩 托 车 ， 好 ！") == "摩托车，好！"
assert ocr.clean_ocr_line("他 说 ： 「 明 天 见 。 」") == "他说：「明天见。」"
# 英文词间空格保留
assert ocr.clean_ocr_line("Hello world , this is fine .") == "Hello world, this is fine."
assert ocr.clean_ocr_line("价格 1,299 元 ， 优惠 20%") == "价格 1,299 元，优惠 20%"
# 多行拼接、空行丢弃
assert ocr.clean_ocr_text(["你好，世界！", "", "  ", "第二行。"]) == "你好，世界！\n第二行。"
assert ocr.clean_ocr_text([]) == ""
assert ocr.clean_ocr_text(None) == ""

# 文件不存在 / 非 Windows 给中文提示不崩
try:
    ocr.recognize_image_text("/不存在的图.png")
    raise AssertionError("should raise")
except ocr.OcrError as e:
    assert "不在" in str(e), e

# 识别文字进现有 segment()：标点成独立词块
src = pathlib.Path(__file__).with_name("app.py").read_text(encoding="utf-8")
seg = src[src.index("_jieba = None"):src.index("# ---------------------------------------------------------------- 自绘控件")]
ns = {"re": re, "threading": threading, "MAX_CHIPS": 240,
      "CJK_RE": re.compile(r"^[\u3400-\u9fff]$"), "log_exc": lambda: None}
exec(seg, ns)
text = ocr.clean_ocr_text(["你 好 ， 世 界 ！", "电 话 13812345678 。"])
toks = ns["segment"](text, mode="simple", filter_single=False)
for p in "，。！":
    assert p in toks, toks
assert "13812345678" in toks, toks
print("OK", text, "->", toks)
print("ALL PASS")
