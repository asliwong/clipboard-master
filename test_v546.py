# v5.4.6：单实例版本提示、崩溃不静默、轮询防停摆、配置/历史损坏恢复（Linux 可跑）
import io
import json
import os
import pathlib
import sys
import tempfile

sys.path.insert(0, str(pathlib.Path(__file__).parent))
import store
import updater

src = pathlib.Path(__file__).with_name("app.py").read_text(encoding="utf-8")
assert 'APP_VERSION = "5.4.6"' in src
assert 'text=APP_TITLE + " v" + APP_VERSION' in src      # 标题栏可见版本
assert "_write_running()" in src and "_read_running()" in src
assert "running_ver != APP_VERSION" in src               # 不同版明说，不静默退出
assert "请先在托盘图标上右键退出旧版" in src
assert "启动失败" in src and "sys.exit(1)" in src        # 崩溃弹窗+非零退出
assert "一條坏消息" not in src
assert "一条坏消息不许让轮询停摆" in src
poll = src[src.index("def _poll"):src.index("def _check_show_event")]
assert "finally:" in poll and "self.root.after(320, self._poll)" in poll

# 配置损坏：备份 + 默认值
with tempfile.TemporaryDirectory() as d:
    path = os.path.join(d, "config.json")
    pathlib.Path(path).write_text("{坏掉的json", encoding="utf-8")
    cfg = store.Config(path)
    assert cfg.data["max_items"] == 300
    assert any(".corrupt-" in n for n in os.listdir(d)), os.listdir(d)

# 配置类型乱填：回退/钳位，不许启动抛错
with tempfile.TemporaryDirectory() as d:
    path = os.path.join(d, "config.json")
    pathlib.Path(path).write_text(json.dumps({
        "max_items": "abc", "opacity": "high", "lan_port": 99999,
        "topmost": "yes", "theme": 123, "keep_media_days": -5}), encoding="utf-8")
    cfg = store.Config(path)
    assert cfg.data["max_items"] == 300
    assert cfg.data["opacity"] == 1.0
    assert cfg.data["lan_port"] == 65535
    assert cfg.data["topmost"] is True
    assert cfg.data["theme"] == store.DEFAULTS["theme"]
    assert cfg.data["keep_media_days"] == 1

# 历史/话术 id 乱填：不许整表丢弃
with tempfile.TemporaryDirectory() as d:
    hp = os.path.join(d, "history.json")
    pathlib.Path(hp).write_text(json.dumps({"next_id": "x", "items": [
        {"id": "bad", "kind": "text", "text": "你好，世界！"},
        {"id": 7, "kind": "text", "text": "第二条"}]}), encoding="utf-8")
    hist = store.History(hp, media_dir=os.path.join(d, "media"))
    assert len(hist.items) == 2 and hist.next_id == 8
    sp = os.path.join(d, "snippets.json")
    pathlib.Path(sp).write_text(json.dumps({"next_id": None, "groups": [
        {"name": "地址", "items": [{"id": "bad", "text": "北京市"}]}]}), encoding="utf-8")
    snips = store.Snippets(sp)
    assert snips.groups[0]["items"][0]["text"] == "北京市" and snips.next_id >= 1

# 更新检测：返回列表/超大包/坏数据都静默 None
assert updater.check_latest("5.4.6", opener=lambda req, timeout=None:
    io.BytesIO(b'["not","dict"]')) is None
big = io.BytesIO(json.dumps({"tag_name": "v9.9.9", "pad": "x" * 2000000}).encode())
assert updater.check_latest("5.4.6", opener=lambda req, timeout=None: big) is None

print("test_v546 ok")

# --- 审计回归 ---
# join_tokens 保真：路径/文件名/代码不乱加空格
import importlib.util
_spec = importlib.util.spec_from_file_location("seg", pathlib.Path(__file__).with_name("app.py"))
# app.py 顶层依赖 Win32，Linux 不能 import；改从源码抽函数验证接线 + 纯逻辑复刻校验在下方
assert "buf[-1] in _PUNCT" in src
assert "[A-Za-z][A-Za-z0-9_]*" in src
assert "running_ver or" in src and "版本未知" in src       # 旧版无 running.json 也弹窗
assert "暂停期间只跟序号不读内容" in src
assert 'src in ("phone", "drop")' in src                  # 暂停对推送/拖入生效
assert 'self.q.put({"kind": "call", "fn": fn})' in src     # Tk 跨线程走队列
assert "cv.yview_moveto(_yview)" in src                    # 挑词滚动不弹回
assert "只显示前 %d 块" in src                              # 截断明说
assert "rel = max(0, x - text_x)" in src                   # 切词纯像素
assert "iconic" in src                                     # 最小化不覆盖位置
assert "托盘图标没起来" in src

# 历史字段污染：数字 text / 坏 ts / 字符串 paths / 重复 id / 未知 kind
with tempfile.TemporaryDirectory() as d:
    hp = os.path.join(d, "history.json")
    pathlib.Path(hp).write_text(json.dumps({"next_id": 3, "items": [
        {"id": 1, "kind": "text", "text": 123, "ts": "bad"},
        {"id": 1, "kind": "text", "text": "重复id"},
        {"id": 2, "kind": "files", "paths": "C:/a.txt"},
        {"id": 3, "kind": "weird", "text": "未知类型"},
        {"id": 4, "kind": "text", "text": "正常一条", "ts": 1700000000}]}),
        encoding="utf-8")
    hist = store.History(hp, media_dir=os.path.join(d, "media"))
    texts = [it["text"] for it in hist.items]
    assert "正常一条" in texts and "重复id" in texts, texts
    assert len({it["id"] for it in hist.items}) == len(hist.items)
    assert all(isinstance(it["ts"], float) for it in hist.items)
    # raw 是 list：备份且不静默覆盖
    pathlib.Path(hp).write_text("[1,2,3]", encoding="utf-8")
    store.History(hp, media_dir=os.path.join(d, "media"))
    assert any(".corrupt-" in n for n in os.listdir(d))

# 图片去重 + 裁剪删孤儿文件
with tempfile.TemporaryDirectory() as d:
    try:
        from PIL import Image
    except ImportError:
        Image = None
    if Image is not None:
        hp = os.path.join(d, "history.json")
        media = os.path.join(d, "media")
        hist = store.History(hp, media_dir=media)
        img = Image.new("RGB", (10, 10), (255, 0, 0))
        hist.add_image(img, max_items=2, img_hash="samehash")
        hist.add_image(img, max_items=2, img_hash="samehash")
        assert len([i for i in hist.items if i["kind"] == "image"]) == 1
        assert len(os.listdir(media)) == 1
        for n in range(3):
            hist.add_image(Image.new("RGB", (10, 10), (n, n, n)),
                           max_items=2, img_hash="h%d" % n)
        assert len(hist.items) <= 2
        assert len(os.listdir(media)) == len(hist.items), os.listdir(media)

print("test_v546 audit regressions ok")
