# -*- coding: utf-8 -*-
"""数据层：配置、历史（文本/图片/文件）、话术库。全部 JSON，UTF-8 无 BOM。"""
import json
import os
import shutil
import threading
import time

APP_ID = "ClipboardMaster"
DATA_DIR = os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~"), APP_ID)
MEDIA_DIR = os.path.join(DATA_DIR, "media")
HISTORY_FILE = os.path.join(DATA_DIR, "history.json")
CONFIG_FILE = os.path.join(DATA_DIR, "config.json")
SNIPPET_FILE = os.path.join(DATA_DIR, "snippets.json")

DEFAULTS = {
    "max_items": 300,
    "pause": False,
    "topmost": True,
    "opacity": 1.0,
    "theme": "纸白",
    "start_hidden": False,
    "segment_mode": "smart",
    "filter_single": False,
    "geo": "",
    "view": "history",
    "lan_enabled": False,
    "lan_port": 8765,
    "lan_token": "",
    "keep_media_days": 7,
    # v5.4.0 功能开关（关了恢复原样）
    "show_category": True,
    "show_search": True,
    "allow_drag_out": True,
    "pin_desktop": True,
    "ocr_save_history": True,
    "check_update": True,   # 启动时后台查 GitHub 新版（可关，关了不联网）
    "category": "all",
    "bar_geo": "",
}

# 分类签：key -> 界面文字。话术库不走这里，独立不变。
def effective_topmost(data):
    """窗口是否 always-on-top：只看「置顶显示」(topmost) 开关。

    pin_desktop（钉死桌面）与置顶是两件事：它只保证 Win+D 时不消失，
    不能让窗口压在普通窗口上面。v5.4.3 把两者 OR 在一起，导致关掉
    置顶后仍置顶；v5.4.4 起解耦，普通窗口可以盖住只钉桌面的窗口。
    """
    return bool((data or {}).get("topmost", True))


CATEGORIES = (("all", "全部"), ("text", "文字"), ("image", "图片"),
              ("files", "文件"), ("fav", "收藏"))


def filter_items(items, category="all", query=""):
    """按分类 + 搜索词过滤历史。搜索匹配文字内容与文件路径（含文件名），
    多个词以空格分隔、全部命中才算（AND），大小写不敏感。"""
    out = list(items or [])
    if category == "fav":
        out = [it for it in out if it.get("fav")]
    elif category in ("text", "image", "files"):
        out = [it for it in out if it.get("kind", "text") == category]
    terms = (query or "").strip().lower().split()
    if terms:
        def hay(it):
            parts = [it.get("text") or ""]
            parts.extend(it.get("paths") or [])
            if it.get("path"):
                parts.append(it["path"])
            return "\n".join(parts).lower()
        out = [it for it in out if all(t in hay(it) for t in terms)]
    return out


DEFAULT_GROUPS = ["地址", "报价", "车型", "贷款"]


def _backup_corrupt(path):
    try:
        if os.path.exists(path):
            shutil.copy2(path, path + ".corrupt-%s" % time.strftime("%Y%m%d%H%M%S"))
    except OSError:
        pass


def _safe_int(v, default=0):
    try:
        return int(v)
    except (TypeError, ValueError):
        return default


def _dump(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)
    os.replace(tmp, path)


class Config:
    def __init__(self, path=None):
        self.path = path or CONFIG_FILE
        self.data = dict(DEFAULTS)
        self.load()

    def load(self):
        try:
            with open(self.path, "r", encoding="utf-8") as f:
                raw = json.load(f)
            if isinstance(raw, dict):
                for k, v in DEFAULTS.items():
                    self.data[k] = raw.get(k, v)
                self._sanitize()
        except FileNotFoundError:
            pass
        except Exception:
            # 配置损坏先备份再用默认值，不能静默丢掉用户设置还无迹可查
            _backup_corrupt(self.path)

    def _sanitize(self):
        """类型不对的配置值回退默认，避免启动时 float()/int() 抛错起不来。"""
        d = self.data
        d["max_items"] = min(5000, max(10, _safe_int(d.get("max_items"), 300)))
        d["lan_port"] = min(65535, max(1024, _safe_int(d.get("lan_port"), 8765)))
        try:
            d["opacity"] = min(1.0, max(0.3, float(d.get("opacity", 1.0))))
        except (TypeError, ValueError):
            d["opacity"] = 1.0
        d["keep_media_days"] = min(365, max(1, _safe_int(d.get("keep_media_days"), 7)))
        for k, v in DEFAULTS.items():
            if isinstance(v, bool) and not isinstance(d.get(k), bool):
                d[k] = v
            elif isinstance(v, str) and not isinstance(d.get(k), str):
                d[k] = v

    def save(self):
        _dump(self.path, self.data)


class History:
    """item: {id, kind: text|image|files, text, path, w, h, paths, ts, fav, pinned, src}"""

    def __init__(self, path=None, media_dir=None):
        self.path = path or HISTORY_FILE
        self.media_dir = media_dir or MEDIA_DIR
        self.items = []
        self.next_id = 1
        self._lock = threading.Lock()
        self.load()

    def load(self):
        try:
            with open(self.path, "r", encoding="utf-8") as f:
                raw = json.load(f)
            if not isinstance(raw, dict):
                _backup_corrupt(self.path)
                return
            items = raw.get("items", [])
            if not isinstance(items, list):
                items = []
            out, seen_ids = [], set()
            for it in items:
                if not isinstance(it, dict):
                    continue
                kind = it.get("kind") or "text"
                if kind not in ("text", "image", "files"):
                    continue
                it["kind"] = kind
                if not isinstance(it.get("text"), str):
                    it["text"] = "" if it.get("text") is None else str(it["text"])
                try:
                    it["ts"] = float(it.get("ts") or 0)
                except (TypeError, ValueError):
                    it["ts"] = 0.0
                it["fav"] = bool(it.get("fav"))
                it["pinned"] = bool(it.get("pinned"))
                if kind == "text" and not it["text"]:
                    continue
                if kind == "image" and not (isinstance(it.get("path"), str)
                                            and os.path.exists(it["path"])):
                    continue
                if kind == "files":
                    paths = it.get("paths")
                    it["paths"] = [p for p in paths if isinstance(p, str)] \
                        if isinstance(paths, list) else []
                    if not it["paths"]:
                        continue
                iid = _safe_int(it.get("id"))
                if iid <= 0 or iid in seen_ids:
                    iid = max(seen_ids or {0}) + 1
                it["id"] = iid
                seen_ids.add(iid)
                out.append(it)
            self.items = out
            self.next_id = _safe_int(raw.get("next_id"), 1) if isinstance(raw, dict) else 1
            top = max([_safe_int(it.get("id")) for it in self.items] or [0])
            if self.next_id <= top:
                self.next_id = top + 1
        except FileNotFoundError:
            pass
        except Exception:
            _backup_corrupt(self.path)

    def save(self):
        with self._lock:
            _dump(self.path, {"items": self.items, "next_id": self.next_id})

    # ---- 写入
    def _dedupe_key(self, item):
        if item["kind"] == "text":
            return ("t", item.get("text"))
        if item["kind"] == "files":
            return ("f", tuple(item.get("paths") or ()))
        return ("i", item.get("hash") or item.get("path"))

    def _insert(self, item, max_items):
        key = self._dedupe_key(item)
        for idx, it in enumerate(self.items):
            if self._dedupe_key(it) == key:
                if idx == 0:
                    it["ts"] = item["ts"]
                    self.save()
                    return None
                self.items.pop(idx)
                it["ts"] = item["ts"]
                self.items.insert(0, it)
                self.save()
                return it
        item["id"] = self.next_id
        self.next_id += 1
        self.items.insert(0, item)
        if len(self.items) > max_items:
            keep = self.items[:max_items]
            # 超上限自动裁剪时，收藏和钉住的都不删
            favs = [it for it in self.items[max_items:]
                    if it.get("fav") or it.get("pinned")]
            for it in self.items[max_items:]:
                if it not in favs:
                    self._drop_media(it)   # 裁掉的图片文件一起删，不留孤儿
            self.items = keep + favs
        self.save()
        return item

    def add_text(self, text, max_items=300, src="pc"):
        text = (text or "").strip()
        if not text:
            return None
        return self._insert({"kind": "text", "text": text, "ts": time.time(),
                             "fav": False, "pinned": False, "src": src}, max_items)

    def add_image(self, pil_img, max_items=300, src="pc", caption=None, img_hash=None):
        if pil_img is None:
            return None
        if img_hash:
            for it in self.items:
                if it.get("kind") == "image" and it.get("hash") == img_hash:
                    return self._insert(dict(it, ts=time.time()), max_items)
        os.makedirs(self.media_dir, exist_ok=True)
        name = "img_%s_%s.png" % (time.strftime("%Y%m%d_%H%M%S"), __import__("secrets").token_hex(4))
        path = os.path.join(self.media_dir, name)
        pil_img.convert("RGB").save(path, "PNG")
        w, h = pil_img.size
        return self._insert({"kind": "image", "path": path, "w": w, "h": h,
                             "hash": img_hash or "",
                             "text": caption or ("图片 %d×%d" % (w, h)),
                             "ts": time.time(), "fav": False, "pinned": False, "src": src}, max_items)

    def add_files(self, paths, max_items=300, src="pc"):
        paths = [p for p in (paths or []) if p]
        if not paths:
            return None
        base = os.path.basename(paths[0])
        text = base if len(paths) == 1 else "%s 等 %d 个文件" % (base, len(paths))
        return self._insert({"kind": "files", "paths": paths, "text": text,
                             "ts": time.time(), "fav": False, "pinned": False, "src": src}, max_items)

    # ---- 维护
    def set_pinned(self, item_id, pinned):
        for it in self.items:
            if it.get("id") == item_id:
                it["pinned"] = bool(pinned)
                self.save()
                return True
        return False

    def delete(self, item_id):
        # 钉住 = 不删：单条删除也拦下，先取消钉住才能删
        if any(it.get("id") == item_id and it.get("pinned") for it in self.items):
            return False
        doomed = [it for it in self.items if it.get("id") == item_id]
        self.items = [it for it in self.items if it.get("id") != item_id]
        for it in doomed:
            self._drop_media(it)
        self.save()
        return True

    def clear(self, keep_fav=False, drop_media=True):
        # 钉住的在任何清空下都保留；keep_fav 再额外保留收藏
        def keep(it):
            return bool(it.get("pinned")) or (keep_fav and bool(it.get("fav")))
        doomed = [it for it in self.items if not keep(it)]
        self.items = [it for it in self.items if keep(it)]
        if drop_media:
            for it in doomed:
                self._drop_media(it)
        self.save()

    def _drop_media(self, item):
        if item.get("kind") != "image" or not item.get("path"):
            return
        p = item["path"]
        if os.path.dirname(os.path.abspath(p)) != os.path.abspath(self.media_dir):
            return
        try:
            os.remove(p)
        except OSError:
            pass

    def prune_media(self, keep_days=7):
        """清掉不再被引用、且超过保留期的图片文件。"""
        # 仍被历史引用的图不清——钉住的图片自然在内，7 天清理碰不到它
        referenced = {os.path.abspath(it["path"]) for it in self.items
                      if it.get("kind") == "image" and it.get("path")}
        if not os.path.isdir(self.media_dir):
            return 0
        cutoff = time.time() - keep_days * 86400
        removed = 0
        for name in os.listdir(self.media_dir):
            if not name.lower().endswith(".png"):
                continue
            p = os.path.abspath(os.path.join(self.media_dir, name))
            if p in referenced:
                continue
            try:
                if os.path.getmtime(p) < cutoff:
                    os.remove(p)
                    removed += 1
            except OSError:
                pass
        return removed


class Snippets:
    """话术库：分组 + 条目。{groups:[{name, items:[{id,title,text}]}], next_id}"""

    def __init__(self, path=None):
        self.path = path or SNIPPET_FILE
        self.groups = []
        self.next_id = 1
        self.load()

    def load(self):
        try:
            with open(self.path, "r", encoding="utf-8") as f:
                raw = json.load(f)
            if not isinstance(raw, dict):
                _backup_corrupt(self.path)
                self.groups = [{"name": g, "items": []} for g in DEFAULT_GROUPS]
                return
            groups = []
            for g in raw.get("groups", []) if isinstance(raw.get("groups"), list) else []:
                if not isinstance(g, dict) or not isinstance(g.get("name"), str) \
                        or not g["name"]:
                    continue
                items = []
                for i in g.get("items", []) if isinstance(g.get("items"), list) else []:
                    if not isinstance(i, dict) or not isinstance(i.get("text"), str) \
                            or not i["text"]:
                        continue
                    i["title"] = i["title"] if isinstance(i.get("title"), str) \
                        else i["text"][:12]
                    i["id"] = _safe_int(i.get("id"))
                    items.append(i)
                groups.append({"name": g["name"], "items": items})
            self.groups = groups
            self.next_id = _safe_int(raw.get("next_id"), 1)
            self._fix_ids()
        except FileNotFoundError:
            self.groups = [{"name": g, "items": []} for g in DEFAULT_GROUPS]
        except Exception:
            _backup_corrupt(self.path)
            self.groups = [{"name": g, "items": []} for g in DEFAULT_GROUPS]

    def _fix_ids(self):
        top = 0
        for g in self.groups:
            for i in g["items"]:
                top = max(top, _safe_int(i.get("id")))
        if self.next_id <= top:
            self.next_id = top + 1

    def save(self):
        _dump(self.path, {"groups": self.groups, "next_id": self.next_id})

    # ---- 查询
    def names(self):
        return [g["name"] for g in self.groups]

    def all_items(self, group=None):
        out = []
        for g in self.groups:
            if group and g["name"] != group:
                continue
            for i in g["items"]:
                out.append(dict(i, group=g["name"]))
        return out

    def add_group(self, name):
        name = (name or "").strip()
        if not name:
            return False
        if name in self.names():
            return False
        self.groups.append({"name": name, "items": []})
        self.save()
        return True

    def add_item(self, group, title, text):
        text = (text or "").strip()
        if not text:
            return None
        if group not in self.names():
            self.groups.append({"name": group, "items": []})
        item = {"id": self.next_id, "title": (title or "").strip() or text[:12],
                "text": text}
        self.next_id += 1
        for g in self.groups:
            if g["name"] == group:
                g["items"].insert(0, item)
        self.save()
        return item

    def update_item(self, item_id, group, title, text):
        for g in self.groups:
            for idx, i in enumerate(g["items"]):
                if i.get("id") == item_id:
                    g["items"].pop(idx)
                    break
        return self.add_item(group, title, text)

    def delete_item(self, item_id):
        for g in self.groups:
            g["items"] = [i for i in g["items"] if i.get("id") != item_id]
        self.save()

    def delete_group(self, name):
        self.groups = [g for g in self.groups if g["name"] != name]
        self.save()
