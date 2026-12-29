#!/usr/bin/env python3
"""验证 labs/middlewares 实验：forwardAuth、头别名拦截、超时 504 与 503 重试。"""
import sys
import time
from http.client import HTTPConnection

HOST = "mw.localhost"
PORT = 18083


def check(condition, message):
    if not condition:
        raise AssertionError(message)


def request(path, *, host=HOST, headers=None):
    req_headers = {"Host": host}
    if headers:
        req_headers.update(headers)
    conn = HTTPConnection("127.0.0.1", PORT, timeout=5)
    try:
        conn.request("GET", path, headers=req_headers)
        resp = conn.getresponse()
        return resp.status, resp.headers, resp.read().decode("utf-8", errors="replace")
    finally:
        conn.close()


def wait_ready(timeout=20):
    deadline = time.monotonic() + timeout
    while True:
        try:
            code, _, _ = request("/slow?wait=10ms")
            if code == 200:
                return
        except OSError:
            pass
        if time.monotonic() >= deadline:
            raise AssertionError("等待中间件实验网关就绪超时")
        time.sleep(0.5)


def main():
    wait_ready()

    code, _, _ = request("/auth-demo/orders")
    check(code == 401, f"无令牌应返回 401，实际 {code}")
    code, _, _ = request("/auth-demo/orders", headers={"X-Lab-Token": "wrong"})
    check(code == 401, f"错误令牌应返回 401，实际 {code}")
    print("✓ forwardAuth 拒绝缺少或错误的演示令牌（401）")

    code, _, body = request(
        "/auth-demo/orders",
        headers={"X-Lab-Token": "lab-pass", "X-Auth-User": "spoofed"},
    )
    check(code == 200, f"有效令牌应返回 200，实际 {code}")
    check("Name: protected" in body.splitlines(), f"未到达后端 app：{body[:120]}")
    check("GET /orders HTTP/" in body, f"路径未改写为 /orders：{body[:120]}")
    check("X-Auth-User: alice" in body.splitlines(), f"未透传或覆盖 X-Auth-User：{body}")
    check("X-Auth-User: spoofed" not in body, "客户端伪造的 X-Auth-User 未被覆盖")
    print("✓ forwardAuth 放行并覆盖注入 X-Auth-User: alice（200）")

    code, _, _ = request(
        "/auth-demo/orders",
        headers={"X-Lab-Token": "lab-pass", "X_Auth_User": "admin"},
    )
    check(code == 400, f"下划线别名头 X_Auth_User 应被 reject 返回 400，实际 {code}")
    print("✓ global.aliasHeadersStrategy=reject 拦截下划线头伪造（400）")

    code, _, _ = request("/slow?wait=50ms")
    check(code == 200, f"50ms 响应应为 200，实际 {code}")
    code, _, _ = request("/slow?wait=600ms")
    check(code == 504, f"600ms 超过 250ms responseHeaderTimeout 应为 504，实际 {code}")
    print("✓ serversTransport.forwardingTimeouts 正常放行 50ms、超时拦截 600ms（504）")

    retry_key = f"smoke-{int(time.time() * 1000)}"
    code, headers, body = request("/retry", headers={"X-Retry-Key": retry_key})
    check(code == 200, f"retry 应在第二次尝试返回 200，实际 {code}")
    check(headers.get("X-Upstream-Attempt") == "2",
          f"期待 X-Upstream-Attempt=2，实际 {headers.get('X-Upstream-Attempt')} ({body.strip()})")
    print("✓ retry 遇到 503 自动重试并在第 2 次成功（200）")

    code, _, _ = request("/auth-demo/orders", host="other.localhost")
    check(code == 404, f"错误 Host 应返回 404，实际 {code}")
    print("✓ 错误 Host 隔离（404）")


if __name__ == "__main__":
    try:
        main()
    except (AssertionError, OSError) as exc:
        sys.exit(f"✗ {exc}")
