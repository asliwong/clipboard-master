# v5.4.4 置顶开关与钉死桌面解耦
# 置顶开 = always on top；置顶关 = 只钉桌面（Win+D 不消失，普通窗口可盖住）
import json
import os
import pathlib
import sys
import tempfile

sys.path.insert(0, str(pathlib.Path(__file__).parent))
import store

# 1) 四种组合：置顶只由 topmost 决定，pin_desktop 不得参与
assert store.effective_topmost({"topmost": True, "pin_desktop": True}) is True
assert store.effective_topmost({"topmost": True, "pin_desktop": False}) is True
assert store.effective_topmost({"topmost": False, "pin_desktop": True}) is False  # 本次 bug
assert store.effective_topmost({"topmost": False, "pin_desktop": False}) is False
assert store.effective_topmost({}) is True       # 缺省与 DEFAULTS 一致
assert store.effective_topmost(None) is True

# 2) 配置持久化：关置顶 + 开钉桌面，重启（重新 load）后保持
with tempfile.TemporaryDirectory() as d:
    path = os.path.join(d, "config.json")
    cfg = store.Config(path)
    cfg.data["topmost"] = False
    cfg.data["pin_desktop"] = True
    cfg.save()
    raw = json.loads(pathlib.Path(path).read_text(encoding="utf-8"))
    assert raw["topmost"] is False and raw["pin_desktop"] is True
    cfg2 = store.Config(path)  # 模拟重启
    assert cfg2.data["topmost"] is False and cfg2.data["pin_desktop"] is True
    assert store.effective_topmost(cfg2.data) is False
    cfg2.data["topmost"] = True
    cfg2.save()
    assert store.effective_topmost(store.Config(path).data) is True

# 3) 源码接线：所有应用置顶的路径都走解耦后的判定，不得再 OR pin_desktop
src = pathlib.Path(__file__).with_name("app.py").read_text(encoding="utf-8")
assert "APP_VERSION = " in src
assert 'or self.cfg.data.get("pin_desktop"' not in src
assert "store.effective_topmost(self.cfg.data)" in src          # 初始化 + _effective_topmost
assert 'win.attributes("-topmost", on)' in src                   # 主窗 + 折叠条统一应用
assert "HWND_NOTOPMOST" in src and "HWND_TOPMOST" in src         # Win32 兜底显式取消置顶
assert "SetWindowPos" in src
# 开关切换立即生效：写配置 -> save -> _apply_topmost
seg = src[src.index("def _set_topmost"):src.index("def _set_show_category")]
assert 'self.cfg.data["topmost"] = bool(on)' in seg
assert "self.cfg.save()" in seg and "self._apply_topmost()" in seg
assert "钉死桌面仍在最前面" not in src and "永远最前面" not in src
# 钉桌面机制保留：拦截最小化 + 巡检恢复，且不强制置顶
assert "SC_MINIMIZE" in src and "_pin_desktop_watch" in src
watch = src[src.index("def _pin_desktop_watch"):src.index("def _prune_media")]
assert "deiconify" in watch and "_apply_topmost" in watch
assert '"-topmost", True' not in src  # 没有任何路径无条件置顶（含打赏弹窗）

print("test_v544 ok")
