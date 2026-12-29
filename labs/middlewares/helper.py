#!/usr/bin/env python3
"""极简鉴权与偶发失败模拟服务（仅 Python 标准库，仅供本机实验）。"""
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

# 仅用于演示 forwardAuth 请求头校验，并非真实密钥。
DEMO_TOKEN = "lab-pass"
DEMO_USER = "alice"
_lock = threading.Lock()
_attempts = {}


class LabHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def _reply(self, status, body, headers=None):
        data = body.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        for key, value in (headers or {}).items():
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        path = self.path.split("?", 1)[0]
        if path == "/health":
            self._reply(200, "ok\n")
        elif path == "/auth":
            token = self.headers.get("X-Lab-Token", "")
            if token == DEMO_TOKEN:
                print(f"[auth] 200 -> X-Auth-User: {DEMO_USER}", flush=True)
                self._reply(200, "authorized\n", {"X-Auth-User": DEMO_USER})
            else:
                print("[auth] 401 missing or invalid X-Lab-Token", flush=True)
                self._reply(401, "unauthorized\n")
        elif path == "/flaky":
            key = self.headers.get("X-Retry-Key", "default")
            with _lock:
                attempt = _attempts.get(key, 0) + 1
                _attempts[key] = attempt
            if attempt == 1:
                print(f"[flaky] key={key} attempt=1 -> 503", flush=True)
                self._reply(503, "temporary failure\n", {"X-Upstream-Attempt": "1"})
            else:
                print(f"[flaky] key={key} attempt={attempt} -> 200", flush=True)
                self._reply(200, f"recovered on attempt {attempt}\n", {"X-Upstream-Attempt": str(attempt)})
        else:
            self._reply(404, "not found\n")

    def log_message(self, format, *args):
        # 由上面的结构化 print 输出，避免重复记录噪声。
        return


if __name__ == "__main__":
    server = ThreadingHTTPServer(("0.0.0.0", 9000), LabHandler)
    print(f"[helper] listening on 0.0.0.0:9000 at {time.strftime('%H:%M:%S')}", flush=True)
    server.serve_forever()
