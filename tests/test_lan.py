# -*- coding: utf-8 -*-
"""手机推送自测：起一个桥，用 HTTP 假装手机发文字/图片，验证口令与载荷。

    python tests\test_lan.py
"""
import io
import json
import os
import sys
import time
import urllib.error
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import lan  # noqa: E402

FAIL = []
GOT = []


def check(name, ok, extra=""):
    print(("  ok   " if ok else "  FAIL ") + name + (("  -> " + extra) if extra and not ok else ""))
    if not ok:
        FAIL.append(name)


def req(url, payload=None):
    data = None
    headers = {}
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"
    r = urllib.request.Request(url, data=data, headers=headers)
    try:
        with urllib.request.urlopen(r, timeout=5) as resp:
            return resp.status, resp.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


def main():
    b = lan.Bridge(port=18765, on_payload=GOT.append, token="testtoken123456")
    ok = b.start()
    check("桥能启动", ok, b.last_error)
    if not ok:
        print("全部失败：端口起不来")
        return 1
    try:
        base = "http://127.0.0.1:%d" % b.port

        print("[口令]")
        code, _ = req(base + "/ping")
        check("没口令被拒", code == 403, str(code))
        code, body = req(base + "/ping?k=wrong")
        check("错口令被拒", code == 403, str(code))
        code, body = req(base + "/ping?k=testtoken123456")
        check("对口令能通", code == 200 and b"ClipboardMaster" in body, "%s %s" % (code, body[:60]))

        print("[页面]")
        code, body = req(base + "/t/testtoken123456")
        check("手机页面能打开", code == 200 and "发到电脑" in body.decode("utf-8", "ignore"), str(code))
        check("页面里带口令", b"testtoken123456" in body)

        print("[发文字]")
        code, body = req(base + "/push?k=testtoken123456", {"type": "text", "text": " 首付三千 "})
        check("文字推送成功", code == 200, "%s %s" % (code, body[:80]))
        time.sleep(0.2)
        check("回调收到文字", any(p.get("kind") == "text" and p.get("text") == "首付三千" for p in GOT),
              str(GOT))

        print("[发空内容]")
        code, _ = req(base + "/push?k=testtoken123456", {"type": "text", "text": "   "})
        check("空文字被拒", code == 400, str(code))

        print("[发图片]")
        from PIL import Image
        buf = io.BytesIO()
        Image.new("RGB", (32, 24), (47, 72, 88)).save(buf, "PNG")
        import base64
        payload = {"type": "image", "name": "a.png",
                   "data": base64.b64encode(buf.getvalue()).decode("ascii")}
        code, body = req(base + "/push?k=testtoken123456", payload)
        check("图片推送成功", code == 200, "%s %s" % (code, body[:80]))
        time.sleep(0.2)
        imgs = [p for p in GOT if p.get("kind") == "image"]
        check("回调收到图片", bool(imgs) and imgs[0]["image"].size == (32, 24), str(len(imgs)))

        print("[坏数据]")
        code, _ = req(base + "/push?k=testtoken123456", {"type": "image", "data": "bm90YW4gaW1hZ2U="})
        check("坏图片被拒", code == 400, str(code))
        code, _ = req(base + "/push?k=testtoken123456", {"type": "video"})
        check("未知类型被拒", code == 400, str(code))

        print("[二维码]")
        qr = b.qr_image()
        check("能生成二维码", qr is not None)

    finally:
        b.stop()

    print()
    if FAIL:
        print("失败 %d 项：%s" % (len(FAIL), "、".join(FAIL)))
        return 1
    print("全部通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())
