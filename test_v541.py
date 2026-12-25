# 回归：横条展开闪退。_hwnd 不得选中横条窗；横条期间不补挂拖放钩子。
import pathlib
src = pathlib.Path(__file__).with_name("app.py").read_text(encoding="utf-8")
hwnd_src = src.split('def _hwnd')[1].split('def _dbg')[0]
assert 'FindWindowW' not in hwnd_src and 'best' not in hwnd_src, '_hwnd 不得兜底选中横条'
assert "横条期间不补挂" in src
assert "was_collapsed" in src, "展开须先 deiconify 主窗再 withdraw 横条"
print("test_v541 ok")
