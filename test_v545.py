# v5.4.5 更新检测：版本比较、静默失败、配置开关、界面接线（Linux 可跑）
import io
import json
import os
import pathlib
import sys
import tempfile

sys.path.insert(0, str(pathlib.Path(__file__).parent))
import store
import updater

# 1) 版本解析与比较
assert updater.parse_version("v5.4.5") == (5, 4, 5)
assert updater.parse_version("5.4.5") == (5, 4, 5)
assert updater.parse_version("v5.5") == (5, 5)
assert updater.parse_version("v5.4.5-beta") == (5, 4, 5)
assert updater.parse_version("") is None
assert updater.parse_version(None) is None
assert updater.parse_version("abc") is None
assert updater.is_newer("v5.4.6", "5.4.5") is True
assert updater.is_newer("v5.5", "5.4.9") is True
assert updater.is_newer("v6.0.0", "5.9.9") is True
assert updater.is_newer("v5.4.5", "5.4.5") is False
assert updater.is_newer("v5.4.4", "5.4.5") is False
assert updater.is_newer("v5.4", "5.4.0") is False
assert updater.is_newer("垃圾", "5.4.5") is False
assert updater.is_newer("v9.9.9", "垃圾") is False


def fake_opener(payload):
    def _open(req, timeout=None):
        assert req.full_url == updater.API_URL
        assert req.get_header("User-agent")  # GitHub API 没 UA 会 403
        return io.BytesIO(json.dumps(payload).encode("utf-8"))
    return _open


# 2) 有新版 -> 返回 tag + Release 页
info = updater.check_latest("5.4.5", opener=fake_opener({
    "tag_name": "v5.4.6",
    "html_url": "https://github.com/asliwong/clipboard-master/releases/tag/v5.4.6",
}))
assert info == {"tag": "v5.4.6",
                "url": "https://github.com/asliwong/clipboard-master/releases/tag/v5.4.6"}

# tag 没带 v 也认，显示时补上
info = updater.check_latest("5.4.5", opener=fake_opener({"tag_name": "5.5.0"}))
assert info["tag"] == "v5.5.0" and info["url"] == updater.RELEASES_URL

# 接口返回外站地址不跟，退回本仓库 Releases 页
info = updater.check_latest("5.4.5", opener=fake_opener({
    "tag_name": "v9.9.9", "html_url": "https://evil.example.com/x"}))
assert info["url"] == updater.RELEASES_URL

# 3) 已是最新 / 更旧 -> None（不提示）
assert updater.check_latest("5.4.5", opener=fake_opener({"tag_name": "v5.4.5"})) is None
assert updater.check_latest("5.4.5", opener=fake_opener({"tag_name": "v5.4.4"})) is None
assert updater.check_latest("5.4.5", opener=fake_opener({})) is None


# 4) 无网 / 超时 / 坏 JSON -> 静默 None，绝不抛
def boom(req, timeout=None):
    raise OSError("no network")
assert updater.check_latest("5.4.5", opener=boom) is None
assert updater.check_latest(
    "5.4.5", opener=lambda req, timeout=None: io.BytesIO(b"not json")) is None

# 5) 配置：默认开，关掉能持久化（重启后保持关）
assert store.DEFAULTS["check_update"] is True
with tempfile.TemporaryDirectory() as d:
    path = os.path.join(d, "config.json")
    cfg = store.Config(path)
    assert cfg.data["check_update"] is True
    cfg.data["check_update"] = False
    cfg.save()
    assert store.Config(path).data["check_update"] is False

# 6) 源码接线：版本、启动后台查、横幅可点、设置开关、失败静默
src = pathlib.Path(__file__).with_name("app.py").read_text(encoding="utf-8")
assert 'APP_VERSION = "' in src  # 版本号随版更新，见 test_v546
assert "import updater" in src and "import webbrowser" in src
assert 'self.cfg.data.get("check_update", True)' in src          # 启动前先看开关
assert "threading.Thread(target=self._check_update_bg" in src   # 后台线程不卡界面
assert "updater.check_latest(APP_VERSION)" in src
assert 'self.q.put({"kind": "update"' in src                     # 回主线程走队列
assert 'kind == "update"' in src and "self._show_update(snap)" in src
assert "webbrowser.open(url)" in src                             # 点横幅打开 Release 页
assert '("检查更新", "check_update", self._set_check_update)' in src
seg = src[src.index("def _set_check_update"):src.index("def _set_pause")]
assert 'self.cfg.data["check_update"] = bool(on)' in seg and "self.cfg.save()" in seg
assert "update_wrap.pack_forget()" in seg                        # 关掉立刻收起横幅

print("test_v545 ok")
