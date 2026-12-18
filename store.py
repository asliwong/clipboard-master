# -*- coding: utf-8 -*-
"""数据层：配置、历史（文本/图片/文件）、话术库。全部 JSON，UTF-8 无 BOM。"""
import json
import os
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
    "filter_single": True,
    "geo": "",
    "view": "history",
    "lan_enabled": False,
    "lan_port": 8765,
    "lan_token": "",
    "keep_media_days": 7,
}

DEFAULT_GROUPS = ["地址", "报价", "车型", "贷款"]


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
        except FileNotFoundError:
            pass
        except Exception:
            pass

    def save(self):
        _dump(self.path, self.data)


class History:
    """item: {id, kind: text|image|files, text, path, w, h, paths, ts, fav, src}"""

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
            items = raw.get("items", []) if isinstance(raw, dict) else []
            out = []
            for it in items:
                if not isinstance(it, dict):
                    continue
                if not it.get("kind"):
                    it["kind"] = "text"
                if it["kind"] == "text" and not it.get("text"):
                    continue
                if it["kind"] == "image" and not (it.get("path") and os.path.exists(it["path"])):
                    continue
                if it["kind"] == "files" and not it.get("paths"):
                    continue
                out.append(it)
            self.items = out
            self.next_id = int(raw.get("next_id", 1)) if isinstance(raw, dict) else 1
            top = max([int(it.get("id", 0)) for it in self.items] or [0])
            if self.next_id <= top:
                self.next_id = top + 1
        except FileNotFoundError:
            pass
        except Exception:
            pass

    def save(self):
        with self._lock:
            _dump(self.path, {"items": self.items, "next_id": self.next_id})

    # ---- 写入
    def _dedupe_key(self, item):
        if item["kind"] == "text":
            return ("t", item.get("text"))
        if item["kind"] == "files":
            return ("f", tuple(item.get("paths") or ()))
        return ("i", item.get("path"))

    def _insert(self, item, max_items):
        key = self._dedupe_key(item)
        for idx, it in enumerate(self.items):
            if self._dedupe_key(it) == key:
                if idx == 0:
                    it["ts"] = item["ts"]
                    return None
                self.items.pop(idx)
                it["ts"] = item["ts"]
                self.items.insert(0, it)
                return it
        item["id"] = self.next_id
        self.next_id += 1
        self.items.insert(0, item)
        if len(self.items) > max_items:
            keep = self.items[:max_items]
            favs = [it for it in self.items[max_items:] if it.get("fav")]
            self.items = keep + favs
        self.save()
        return item

    def add_text(self, text, max_items=300, src="pc"):
        text = (text or "").strip()
        if not text:
            return None
        return self._insert({"kind": "text", "text": text, "ts": time.time(),
                             "fav": False, "src": src}, max_items)

    def add_image(self, pil_img, max_items=300, src="pc", caption=None):
        if pil_img is None:
            return None
        os.makedirs(self.media_dir, exist_ok=True)
        name = "img_%s_%03d.png" % (time.strftime("%Y%m%d_%H%M%S"), int(time.time() * 1000) % 1000)
        path = os.path.join(self.media_dir, name)
        pil_img.convert("RGB").save(path, "PNG")
        w, h = pil_img.size
        return self._insert({"kind": "image", "path": path, "w": w, "h": h,
                             "text": caption or ("图片 %d×%d" % (w, h)),
                             "ts": time.time(), "fav": False, "src": src}, max_items)

    def add_files(self, paths, max_items=300, src="pc"):
        paths = [p for p in (paths or []) if p]
        if not paths:
            return None
        base = os.path.basename(paths[0])
        text = base if len(paths) == 1 else "%s 等 %d 个文件" % (base, len(paths))
        return self._insert({"kind": "files", "paths": paths, "text": text,
                             "ts": time.time(), "fav": False, "src": src}, max_items)

    # ---- 维护
    def delete(self, item_id):
        doomed = [it for it in self.items if it.get("id") == item_id]
        self.items = [it for it in self.items if it.get("id") != item_id]
        for it in doomed:
            self._drop_media(it)
        self.save()

    def clear(self, keep_fav=False, drop_media=True):
        doomed = [it for it in self.items if not (keep_fav and it.get("fav"))]
        self.items = [it for it in self.items if keep_fav and it.get("fav")]
        if drop_media:
            for it in doomed:
                self._drop_media(it)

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
            groups = []
            for g in raw.get("groups", []):
                if not isinstance(g, dict) or not g.get("name"):
                    continue
                items = [i for i in g.get("items", []) if isinstance(i, dict) and i.get("text")]
                groups.append({"name": g["name"], "items": items})
            self.groups = groups
            self.next_id = int(raw.get("next_id", 1))
            self._fix_ids()
        except FileNotFoundError:
            self.groups = [{"name": g, "items": []} for g in DEFAULT_GROUPS]
        except Exception:
            self.groups = [{"name": g, "items": []} for g in DEFAULT_GROUPS]

    def _fix_ids(self):
        top = 0
        for g in self.groups:
            for i in g["items"]:
                top = max(top, int(i.get("id", 0)))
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
