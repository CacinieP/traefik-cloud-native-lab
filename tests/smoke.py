#!/usr/bin/env python3
"""同一组真实 HTTP 请求用于 Compose、kind。只使用 Python 标准库和 curl。"""
import json
import subprocess
import sys
import time
from collections import Counter
from http.client import HTTPConnection
from urllib.parse import urlencode

HOST = "shop.localhost"


def check(condition, message):
    if not condition:
        raise AssertionError(message)


def request(port, path, *, host=HOST, preview=None):
    headers = {"Host": host}
    if preview is not None:
        headers["X-Preview"] = preview
    connection = HTTPConnection("127.0.0.1", port, timeout=5)
    try:
        connection.request("GET", path, headers=headers)
        response = connection.getresponse()
        return response.status, response.headers, response.read().decode()
    finally:
        connection.close()


def eventually(fn, timeout=25):
    deadline = time.monotonic() + timeout
    while True:
        try:
            return fn()
        except (AssertionError, OSError, ValueError) as error:
            if time.monotonic() >= deadline:
                raise AssertionError(f"等待 {timeout} 秒后仍失败，{error}") from error
            time.sleep(0.5)


def backend(port, path, expected, *, preview=None, rewritten=None):
    status, headers, body = request(port, path, preview=preview)
    check(status == 200, f"{path} 应为 200，实际 {status}")
    check(f"Name: {expected}" in body.splitlines(), f"{path} 期待 {expected}，收到 {body[:100]}")
    if rewritten:
        check(f"GET {rewritten} HTTP/" in body, f"{path} 未改写成 {rewritten}")
        check(headers.get("X-Lab-Route") == "shop-api", f"{path} 缺少响应头 X-Lab-Route")
    return body


def split(port, count):
    hits = Counter()
    for _ in range(count):
        status, _, body = request(port, "/split")
        name = body.splitlines()[0] if body else ""
        check(status == 200 and name in ("Name: blue", "Name: green"),
              f"分流请求失败，HTTP {status} {name}")
        hits[name[6:]] += 1
    print(f"  /split 共 {count} 次，blue {hits['blue']}，green {hits['green']}")
    return hits


def common(port, compose):
    eventually(lambda: backend(port, "/", "blue"))
    backend(port, "/api", "blue", rewritten="/")
    body = backend(port, "/api/orders?id=42", "blue", rewritten="/orders?id=42")
    if compose:
        check("X-Forwarded-Prefix: /api" in body, "StripPrefix 未转发原始前缀")
    eventually(lambda: backend(port, "/api/orders", "green", preview="green", rewritten="/orders"), timeout=8)
    backend(port, "/api/orders", "blue", preview="Green", rewritten="/orders")
    print("✓ 默认后端、路径改写、查询参数、响应头、预览与大小写")
    for host, path in [("other.localhost", "/api/orders"), (HOST, "/apiary"),
                       (HOST, "/dashboard/"), (HOST, "/metrics"), (HOST, "/split/")]:
        status, _, _ = request(port, path, host=host)
        check(status == 404, f"{host}{path} 应为 404，实际 {status}")
    print("✓ 错误域名、路径边界与管理面隔离")
    hits = split(port, 50)
    check(7 <= hits["green"] <= 13, "绿版命中数偏离默认 4∶1，检查权重、其他流量与后端状态")
    print("✓ 两个版本均收到流量，分布符合预期")


def compose_only():
    # curl 同时校验证书链和主机名，不修改本机信任库。
    body = subprocess.check_output([
        "curl", "-q", "-fsS", "--max-time", "8", "--noproxy", "*",
        "--cacert", ".lab/tls/shop.crt", "--resolve", f"{HOST}:18443:127.0.0.1",
        "-H", "X-Preview: green", f"https://{HOST}:18443/api/orders"
    ], text=True)
    check("Name: green" in body and "X-Forwarded-Proto: https" in body, "HTTPS 转发异常")
    print("✓ TLS 证书、SNI 与 HTTPS 转发")

    def allowed():
        code = request(18080, "/limited")[0]
        check(code == 200, f"等待限流令牌，HTTP {code}")

    eventually(allowed, timeout=8)
    status, headers, _ = request(18080, "/limited")
    check(status == 429 and headers.get("Retry-After"), "第二次请求应为 429 并提示重试时间")
    print("✓ 限流与 Retry-After")
    for path in ["/ping", "/dashboard/", "/api/http/routers", "/metrics"]:
        status, _, body = request(18081, path, host="127.0.0.1")
        check(status == 200, f"管理入口 {path} 返回 {status}")
        if path == "/api/http/routers":
            routers = {r["name"]: r["status"] for r in json.loads(body)}
            for name in ["api@file", "preview@file", "split@file", "websecure-api@file"]:
                check(routers.get(name) == "enabled", f"{name} 未启用")
        if path == "/metrics":
            check("traefik_router_requests_total" in body, "网关未输出 Router 指标")
    print("✓ 健康检查、Dashboard、路由状态与指标端点")


def metrics():
    eventually(lambda: backend(18080, "/api/orders", "green", preview="green", rewritten="/orders"))

    def query(expr):
        url = "/api/v1/query?" + urlencode({"query": expr})
        status, _, body = request(19090, url, host="127.0.0.1")
        check(status == 200, f"Prometheus 返回 {status}")
        result = json.loads(body)["data"]["result"]
        check(result and float(result[0]["value"][1]) > 0, f"尚未采到 {expr}")

    for expr in ['up{job="traefik"}', 'traefik_router_requests_total{router="preview@file",code="200"}']:
        eventually(lambda: query(expr), timeout=45)
        print(f"✓ Prometheus 已采到 {expr}")


if __name__ == "__main__":
    try:
        mode = sys.argv[1] if len(sys.argv) > 1 else "compose"
        if mode == "metrics":
            metrics()
        elif mode == "split":
            split(18080, 20)
        elif mode == "k8s":
            common(int(sys.argv[2]), False)
        elif mode == "compose":
            common(18080, True)
            compose_only()
        else:
            sys.exit("用法：smoke.py compose|split|metrics|k8s PORT")
    except (AssertionError, OSError, subprocess.CalledProcessError) as exc:
        sys.exit(f"✗ {exc}")
