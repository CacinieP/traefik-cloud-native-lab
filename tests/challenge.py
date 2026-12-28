"""第 07 节的黑盒验收。默认配置应在第一项失败。"""
import sys
from http.client import HTTPConnection

if len(sys.argv) != 2 or sys.argv[1] not in {"18080", "18090"}:
    sys.exit("用法：python3 tests/challenge.py 18080 或 18090")

for path, team, host, expected in [
    ("/catalog?p=7", "qa", "shop.localhost", 200),
    ("/catalog", None, "shop.localhost", 404),
    ("/catalog", "QA", "shop.localhost", 404),
    ("/catalog/private", "qa", "shop.localhost", 404),
    ("/catalog", "qa", "other.localhost", 404),
    ("/api/orders", "qa", "shop.localhost", 200),
]:
    connection = HTTPConnection("127.0.0.1", int(sys.argv[1]), timeout=5)
    headers = {"Host": host}
    if team:
        headers["X-Team"] = team
    connection.request("GET", path, headers=headers)
    response = connection.getresponse()
    body = response.read().decode()
    connection.close()
    if response.status != expected:
        sys.exit(f"✗ {host}{path} X-Team={team} 期待 {expected}，实际 {response.status}")
    if expected == 200:
        name, uri = ("blue", "/orders") if path == "/api/orders" else ("green", "/inventory?p=7")
        if f"Name: {name}" not in body or f"GET {uri} HTTP/" not in body:
            sys.exit(f"✗ 请检查后端版本或路径改写，期待 {name} 和 {uri}")
    print(f"✓ {host}{path} X-Team={team} → {expected}")
