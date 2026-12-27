# -*- coding: utf-8 -*-
"""手机 → 电脑：局域网推送桥。

只在本机 Wi-Fi/局域网内可见，用一段随机 token 当口令；不经过任何服务器。
手机浏览器打开二维码里的地址，粘贴文字或选图片，点发送，电脑端立刻收到。
"""
import base64
import hmac
import io
import json
import os
import secrets
import socket
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PAGE = """<!DOCTYPE html>
<html lang="zh-CN"><head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>发到电脑</title>
<style>
  :root { --ink:#15161A; --sub:#8B8B84; --line:#ECECE7; --accent:#2F4858; --soft:#F5F5F1; }
  * { box-sizing:border-box; -webkit-tap-highlight-color:transparent; }
  body { margin:0; background:#fff; color:var(--ink);
         font:16px/1.6 -apple-system, "PingFang SC", "Microsoft YaHei", sans-serif; }
  header { padding:18px 20px 10px; }
  h1 { font-size:17px; font-weight:600; margin:0 0 4px; letter-spacing:.2px; }
  .hint { font-size:13px; color:var(--sub); }
  main { padding:8px 20px 96px; }
  textarea { width:100%; min-height:180px; padding:14px; font:inherit; color:inherit;
             border:1px solid var(--line); border-radius:14px; outline:none; resize:vertical;
             background:#fff; }
  textarea:focus { border-color:var(--accent); }
  .row { display:flex; gap:10px; margin-top:14px; align-items:center; }
  button { font:inherit; border:0; border-radius:12px; padding:13px 20px; cursor:pointer; }
  .primary { background:var(--accent); color:#fff; flex:1; font-weight:600; }
  .ghost { background:var(--soft); color:var(--ink); }
  .pick { display:none; }
  .meta { margin-top:18px; font-size:13px; color:var(--sub); word-break:break-all; }
  .toast { position:fixed; left:50%; bottom:28px; transform:translateX(-50%) translateY(20px);
           background:var(--ink); color:#fff; font-size:14px; padding:10px 18px;
           border-radius:999px; opacity:0; transition:.22s; pointer-events:none; }
  .toast.on { opacity:1; transform:translateX(-50%) translateY(0); }
  .thumb { margin-top:14px; display:none; }
  .thumb img { max-width:100%; border-radius:12px; border:1px solid var(--line); }
</style></head>
<body>
<header>
  <h1>发到电脑</h1>
  <div class="hint">同一 Wi-Fi 下，粘文字或选张图，点发送</div>
</header>
<main>
  <textarea id="t" placeholder="在这里粘贴要从手机发到电脑的内容……"></textarea>
  <div class="row">
    <button class="ghost" onclick="document.getElementById('f').click()">选图片</button>
    <button class="primary" onclick="sendText()">发送到电脑</button>
  </div>
  <input class="pick" id="f" type="file" accept="image/*" onchange="sendImage(this)">
  <div class="thumb" id="thumb"><img id="ti" alt=""></div>
  <div class="meta" id="meta"></div>
</main>
<div class="toast" id="toast"></div>
<script>
const TOKEN = "__TOKEN__";
function toast(msg){ const el=document.getElementById('toast'); el.textContent=msg;
  el.classList.add('on'); clearTimeout(el._t); el._t=setTimeout(()=>el.classList.remove('on'),1600); }
async function post(payload){
  const r = await fetch('/push?k=' + TOKEN, {method:'POST', headers:{'Content-Type':'application/json'},
                                            body: JSON.stringify(payload)});
  if(!r.ok) throw new Error('HTTP ' + r.status);
  return r.json();
}
async function sendText(){
  const el = document.getElementById('t'); const text = el.value.trim();
  if(!text){ toast('先粘点内容'); return; }
  try { await post({type:'text', text}); el.value=''; toast('已发送'); document.getElementById('meta').textContent='刚刚发送了一段文字'; }
  catch(e){ toast('发送失败，检查是否同一 Wi-Fi'); }
}
async function sendImage(input){
  const file = input.files[0]; if(!file) return;
  const reader = new FileReader();
  reader.onload = async () => {
    const b64 = String(reader.result).split(',')[1];
    document.getElementById('ti').src = reader.result;
    document.getElementById('thumb').style.display = 'block';
    try { await post({type:'image', name:file.name, data:b64}); toast('图片已发送'); }
    catch(e){ toast('发送失败'); }
  };
  reader.readAsDataURL(file);
  input.value = '';
}
fetch('/ping?k=' + TOKEN).then(r=>r.json()).then(()=>{}).catch(()=>{});
</script>
</body></html>
"""


def local_ips():
    ips = []
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ips.append(s.getsockname()[0])
        s.close()
    except Exception:
        pass
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ip = info[4][0]
            if ip not in ips and not ip.startswith("127."):
                ips.append(ip)
    except Exception:
        pass
    return [ip for ip in ips if not ip.startswith("127.")] or ["127.0.0.1"]


class Bridge:
    def __init__(self, port=8765, on_payload=None, token=None):
        self.token = token or secrets.token_urlsafe(6)
        self.on_payload = on_payload or (lambda p: None)
        self.httpd = None
        self.port = None
        self.thread = None
        self.want_port = port
        self.last_error = ""

    # ---- 生命周期
    def start(self):
        if self.httpd:
            return True
        last = None
        for port in [self.want_port] + list(range(self.want_port + 1, self.want_port + 10)) + [0]:
            try:
                self.httpd = ThreadingHTTPServer(("0.0.0.0", port), self._handler())
                self.port = self.httpd.server_address[1]
                break
            except OSError as e:
                last = e
                self.httpd = None
        if not self.httpd:
            self.last_error = str(last or "端口被占用")
            return False
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()
        return True

    def stop(self):
        if self.httpd:
            try:
                self.httpd.shutdown()
                self.httpd.server_close()
            except Exception:
                pass
        self.httpd = None
        self.port = None

    @property
    def running(self):
        return self.httpd is not None

    def url(self, ip=None):
        ip = ip or local_ips()[0]
        return "http://%s:%s/t/%s" % (ip, self.port, self.token)

    def urls(self):
        return [self.url(ip) for ip in local_ips()]

    def qr_image(self, text=None, box=4):
        try:
            import qrcode
        except Exception:
            return None
        try:
            qr = qrcode.QRCode(border=1, box_size=box,
                               error_correction=qrcode.constants.ERROR_CORRECT_M)
            qr.add_data(text or self.url())
            qr.make(fit=True)
            return qr.make_image(fill_color="#15161A", back_color="#FFFFFF").convert("RGB")
        except Exception:
            return None

    # ---- 请求处理
    def _handler(self):
        bridge = self

        class H(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"
            timeout = 10   # 慢连接不许长期占线程

            def log_message(self, *a):
                pass

            def _ok(self, obj, ctype="application/json; charset=utf-8"):
                body = obj if isinstance(obj, bytes) else json.dumps(obj, ensure_ascii=False).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(body)

            def _bad(self, code=403, msg="forbidden"):
                body = json.dumps({"ok": False, "error": msg}).encode("utf-8")
                self.send_response(code)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def _token_ok(self):
                # compare_digest 比 str 时非 ASCII 会抛错，一律比 bytes
                want = str(bridge.token).encode("utf-8", "replace")
                path = self.path.split("?", 1)[0]
                if path.startswith("/t/") and hmac.compare_digest(
                        path[3:].strip("/").encode("utf-8", "replace"), want):
                    return True
                q = self.path.split("?", 1)[1] if "?" in self.path else ""
                for part in q.split("&"):
                    if part.startswith("k="):
                        return hmac.compare_digest(
                            part[2:].encode("utf-8", "replace"), want)
                return False

            def do_GET(self):
                path = self.path.split("?", 1)[0]
                if not self._token_ok():
                    return self._bad()
                if path.startswith("/t/"):
                    html = PAGE.replace("__TOKEN__", bridge.token).encode("utf-8")
                    return self._ok(html, "text/html; charset=utf-8")
                if path == "/ping":
                    return self._ok({"ok": True, "app": "ClipboardMaster"})
                return self._bad(404, "not found")

            def do_POST(self):
                path = self.path.split("?", 1)[0]
                if not self._token_ok():
                    return self._bad()
                if path != "/push":
                    return self._bad(404, "not found")
                try:
                    length = int(self.headers.get("Content-Length") or 0)
                    if length < 0 or length > 24 * 1024 * 1024:
                        return self._bad(413, "too large")
                    raw = self.rfile.read(length)
                    data = json.loads(raw.decode("utf-8"))
                except Exception:
                    return self._bad(400, "bad json")
                if not isinstance(data, dict):
                    return self._bad(400, "bad json")
                kind = data.get("type")
                if kind == "text":
                    if not isinstance(data.get("text"), str):
                        return self._bad(400, "bad text")
                    text = data["text"].strip()[:200000]
                    if not text:
                        return self._bad(400, "empty")
                    bridge.on_payload({"kind": "text", "text": text, "src": "phone"})
                    return self._ok({"ok": True})
                if kind == "image":
                    try:
                        if not isinstance(data.get("data"), str):
                            return self._bad(400, "bad image")
                        img = base64.b64decode(data["data"])
                        from PIL import Image
                        pil = Image.open(io.BytesIO(img))
                        if pil.size[0] * pil.size[1] > 50_000_000:
                            return self._bad(413, "image too large")
                        pil.load()
                    except Exception:
                        return self._bad(400, "bad image")
                    bridge.on_payload({"kind": "image", "image": pil,
                                       "name": data.get("name") or "", "src": "phone"})
                    return self._ok({"ok": True})
                return self._bad(400, "unknown type")

        return H
