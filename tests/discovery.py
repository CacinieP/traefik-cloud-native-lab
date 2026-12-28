"""只对独立 Docker 实验机上的可选发现实验发请求。"""
import sys
from smoke import check, eventually, request


def count_targets(expected):
    hosts = set()
    for _ in range(10):
        code, _, body = request(18082, "/", host="labels.localhost")
        check(code == 200 and "Name: discovery" in body, f"等待 Docker 路由，HTTP {code}")
        hosts.update(x for x in body.splitlines() if x.startswith("Hostname: "))
    check(len(hosts) == expected, f"期待 {expected} 个实例，看到 {len(hosts)} 个")
    print(f"✓ 从响应中识别出 {expected} 个不同的后端实例")


if __name__ == "__main__":
    eventually(lambda: count_targets(int(sys.argv[1])), timeout=50)
    check(request(18082, "/", host="other.localhost")[0] == 404, "错误的域名也命中了路由")
