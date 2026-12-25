# -*- coding: utf-8 -*-
"""图片文字识别（OCR）：用 Windows 系统自带的 Windows.Media.Ocr。

选型理由：
- 系统自带引擎，离线可用，中文识别好，不用带模型文件；
- 只需 pywinrt 的几个小分包（每个几十 KB），exe 体积几乎不涨；
  对比 rapidocr-onnxruntime 要带 onnxruntime + 模型，体积多几十 MB。
- 缺点：依赖系统装了中文语言包（中文 Windows 默认有）；没有时给中文提示，
  不崩溃。识别结果只在本机处理，不联网。

依赖（Windows，见 requirements.txt）：
  winrt-Windows.Media.Ocr / winrt-Windows.Graphics.Imaging /
  winrt-Windows.Globalization / winrt-Windows.Storage.Streams
也兼容老的 winsdk 包（import 前缀 winsdk.windows.*）。
"""
import asyncio
import os
import re

_CJK = r"\u3400-\u9fff\uf900-\ufaff"
# Windows OCR 常在汉字之间塞空格（如「摩 托 车 ， 好」），拼回时要去掉；
# 英文词间、数字与英文之间的空格保留。
_SPACE_BETWEEN_CJK = re.compile(r"(?<=[%s，。！？、；：「」『』《》【】（）])\s+(?=[%s，。！？、；：「」『』《》【】（）])" % (_CJK, _CJK))
_SPACE_BEFORE_PUNCT = re.compile(r"\s+(?=[，。！？、；：,.!?;:%）】」』》])")
_SPACE_AFTER_OPEN = re.compile(r"(?<=[（【「『《])\s+")


class OcrError(Exception):
    """带中文提示的 OCR 失败，界面直接 flash 这个消息。"""


def clean_ocr_line(line):
    """清理一行 OCR 结果：去汉字间多余空格，标点保留原样。"""
    s = re.sub(r"\s+", " ", (line or "")).strip()
    s = _SPACE_BETWEEN_CJK.sub("", s)
    s = _SPACE_BEFORE_PUNCT.sub("", s)
    s = _SPACE_AFTER_OPEN.sub("", s)
    return s.strip()


def clean_ocr_text(lines):
    """多行结果拼成一段：行与行之间保留换行（挑词抽屉认换行词块）。"""
    parts = [clean_ocr_line(x) for x in (lines or [])]
    return "\n".join(p for p in parts if p).strip()


def _import_winrt():
    """返回 (OcrEngine, SoftwareBitmap, BitmapPixelFormat, BitmapAlphaMode,
    DataWriter, Language)。pywinrt 分包优先，老 winsdk 兜底。"""
    errors = []
    for prefix in ("winrt", "winsdk"):
        try:
            ocr_mod = __import__(prefix + ".windows.media.ocr", fromlist=["OcrEngine"])
            img_mod = __import__(prefix + ".windows.graphics.imaging",
                                 fromlist=["SoftwareBitmap"])
            streams = __import__(prefix + ".windows.storage.streams",
                                 fromlist=["DataWriter"])
            glob_mod = __import__(prefix + ".windows.globalization",
                                  fromlist=["Language"])
            return (ocr_mod.OcrEngine, img_mod.SoftwareBitmap,
                    img_mod.BitmapPixelFormat, img_mod.BitmapAlphaMode,
                    streams.DataWriter, glob_mod.Language)
        except Exception as e:
            errors.append(e)
    raise OcrError("这台电脑缺少系统 OCR 组件，暂时识别不了图片文字") from errors[-1]


def _load_bgra(path):
    """读图并转成 (bytes, w, h) BGRA。小图放大、超大图缩小，提高识别率。"""
    try:
        from PIL import Image
    except Exception as e:
        raise OcrError("图片组件没装好，识别不了") from e
    try:
        img = Image.open(path)
        img.load()
    except Exception as e:
        raise OcrError("这张图片读不出来，识别不了") from e
    img = img.convert("RGBA")
    w, h = img.size
    if w <= 0 or h <= 0:
        raise OcrError("这张图片是空的，没有文字")
    scale = 1.0
    if max(w, h) > 4000:
        scale = 4000.0 / max(w, h)
    elif min(w, h) < 1000:
        scale = min(3.0, 1000.0 / max(1, min(w, h)))
    if scale != 1.0:
        img = img.resize((max(1, int(w * scale)), max(1, int(h * scale))),
                         Image.LANCZOS)
    r, g, b, a = img.split()
    bgra = Image.merge("RGBA", (b, g, r, a))
    return bgra.tobytes(), bgra.width, bgra.height


async def _recognize_async(path):
    (OcrEngine, SoftwareBitmap, BitmapPixelFormat, BitmapAlphaMode,
     DataWriter, Language) = _import_winrt()
    data, w, h = _load_bgra(path)
    writer = DataWriter()
    writer.write_bytes(data)
    bitmap = SoftwareBitmap.create_copy_from_buffer(
        writer.detach_buffer(), BitmapPixelFormat.BGRA8, w, h,
        BitmapAlphaMode.STRAIGHT)
    engine = None
    for tag in ("zh-Hans-CN", "zh-CN", "zh-Hans"):
        try:
            lang = Language(tag)
            if OcrEngine.is_language_supported(lang):
                engine = OcrEngine.try_create_from_language(lang)
                if engine is not None:
                    break
        except Exception:
            continue
    if engine is None:
        try:
            engine = OcrEngine.try_create_from_user_profile_languages()
        except Exception:
            engine = None
    if engine is None:
        raise OcrError("系统没装中文识别语言包，识别不了图片文字"
                       "（设置→时间和语言→语言里添加中文）")
    result = await engine.recognize_async(bitmap)
    lines = []
    if result is not None:
        try:
            lines = [ln.text for ln in result.lines]
        except Exception:
            lines = [getattr(result, "text", "") or ""]
    return clean_ocr_text(lines)


def recognize_image_text(path):
    """同步识别一张图片，返回清理后的文字；失败抛 OcrError（中文提示）。

    在后台线程里调用，别在 UI 线程调（内部跑 asyncio 事件循环）。
    """
    if not path or not os.path.exists(path):
        raise OcrError("图片文件不在了，识别不了")
    if os.name != "nt":
        raise OcrError("图片文字识别只支持 Windows")
    try:
        text = asyncio.run(_recognize_async(path))
    except OcrError:
        raise
    except Exception as e:
        raise OcrError("识别失败，这张图可能太模糊或没有文字") from e
    if not text:
        raise OcrError("这张图里没识别出文字")
    return text
