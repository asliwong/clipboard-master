# v5.4.2 横条颜色跟随主题，无单独颜色设置
import pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).parent))
import theme as th
for name, t in th.THEMES.items():
    assert t["bar"] == t["accent"], name
    assert th.bar_text_color(t["bar"]) in ("#15161A", "#FFFFFF")
src = pathlib.Path(__file__).with_name("app.py").read_text(encoding="utf-8")
assert "横条颜色" not in src and "colorchooser" not in src
assert 't.get("bar")' in src and "APP_VERSION = " in src
print("test_v542 ok")
