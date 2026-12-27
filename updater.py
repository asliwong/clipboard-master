# -*- coding: utf-8 -*-
"""更新检测：启动时后台查一次 GitHub 最新 Release，有新版才提示。

原则：无网 / 超时 / 接口异常一律静默返回 None，绝不打扰、不弹窗报错；
只读公开接口，不上传任何数据。设置里关掉「检查更新」后完全不联网。
"""
import json
import re
import urllib.request

API_URL = "https://api.github.com/repos/asliwong/clipboard-master/releases/latest"
RELEASES_URL = "https://github.com/asliwong/clipboard-master/releases"
# 只允许打开本仓库的 Release 页，接口返回什么奇怪地址都不跟
_URL_OK = re.compile(r"^https://github\.com/asliwong/clipboard-master/releases(/.*)?$")


def parse_version(s):
    """'v5.4.5' / '5.4.5' / 'v5.5' -> (5, 4, 5)；解析不了返回 None。

    带后缀的 tag（'v5.4.5-beta'）只取数字部分。"""
    if not s:
        return None
    s = str(s).strip().lstrip("vV")
    parts = []
    for seg in s.split("."):
        m = re.match(r"\d+", seg)
        if not m:
            break
        parts.append(int(m.group()))
        if m.group() != seg:
            break
    return tuple(parts) if parts else None


def is_newer(tag, current):
    """tag 是否比当前版本新。任一解析不了都当作没有新版。"""
    a, b = parse_version(tag), parse_version(current)
    if a is None or b is None:
        return False
    n = max(len(a), len(b))
    return a + (0,) * (n - len(a)) > b + (0,) * (n - len(b))


def check_latest(current, timeout=6, opener=None):
    """查最新 Release。比 current 新返回 {'tag': 'vX.Y.Z', 'url': ...}，
    否则（已是最新 / 无网 / 任何失败）返回 None，调用方什么都不用做。"""
    try:
        req = urllib.request.Request(API_URL, headers={
            # GitHub API 要求带 User-Agent，不带会被 403
            "User-Agent": "ClipboardMaster/%s" % current,
            "Accept": "application/vnd.github+json",
        })
        open_fn = opener or urllib.request.urlopen
        with open_fn(req, timeout=timeout) as resp:
            # 限读 1MB：接口返回异常大包时不把内存吃光
            data = json.loads(resp.read(1024 * 1024).decode("utf-8", "replace"))
        if not isinstance(data, dict):
            return None
        tag = str(data.get("tag_name") or "").strip()
        if not is_newer(tag, current):
            return None
        url = str(data.get("html_url") or "").strip()
        if not _URL_OK.match(url):
            url = RELEASES_URL
        if not tag.lower().startswith("v"):
            tag = "v" + tag
        return {"tag": tag, "url": url}
    except Exception:
        return None
