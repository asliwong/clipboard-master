# -*- coding: utf-8 -*-
"""v5 配色：一屏只有一个彩色点。深色不是反色，是独立设计的一套。"""

import re

THEMES = {
    # 纸白：默认。纯白纸面 + 墨青强调，除强调外无彩色
    "纸白": dict(dark=False, bg="#FFFFFF", bar="#2F4858", line="#ECECE7", text="#15161A",
                 sub="#8B8B84", accent="#2F4858", soft="#F5F5F1", hover="#F8F8F5"),
    # 墨黑：夜间用，底不纯黑，强调提亮一档
    "墨黑": dict(dark=True, bg="#141517", bar="#8FB0C0", line="#26272B", text="#E9E9E4",
                 sub="#8A8A85", accent="#8FB0C0", soft="#1D1E22", hover="#1A1B1F"),
    # 雾蓝：降饱和版，仍留一点冷暖
    "雾蓝": dict(dark=False, bg="#FCFDFE", bar="#3E5C70", line="#E7EAEC", text="#1B2027",
                 sub="#828B94", accent="#3E5C70", soft="#F2F5F7", hover="#F6F9FA"),
    # 暖砂：偏纸感，适合长时间看
    "暖砂": dict(dark=False, bg="#FDFBF7", bar="#8A6A45", line="#EFEAE1", text="#25211C",
                 sub="#8F887B", accent="#8A6A45", soft="#F7F1E7", hover="#FAF6EF"),
}

ORDER = ["纸白", "墨黑", "雾蓝", "暖砂"]
DEFAULT = "纸白"

# v4 旧主题名 -> v5 最近的替代
LEGACY = {"石墨": "纸白", "雪松": "纸白", "藕粉": "暖砂", "黛紫": "雾蓝"}


def resolve(name):
    if name in THEMES:
        return name
    return LEGACY.get(name, DEFAULT)

def bar_text_color(bg):
    """按背景亮度选黑/白字，保证横条文字看得清。"""
    bg = bg if re.fullmatch(r"#[0-9a-fA-F]{6}", bg or "") else "#FFFFFF"
    r, g, b = (int(bg[i:i + 2], 16) for i in (1, 3, 5))
    lum = 0.299 * r + 0.587 * g + 0.114 * b
    return "#15161A" if lum > 150 else "#FFFFFF"
