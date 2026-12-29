# 09 · 生产网关常用中间件：鉴权、超时与重试

[首页](../README.md) · [上一节](08-crd.md) · [排障速查](troubleshooting.md)

**目标**　在独立实验环境里用可观测 HTTP 响应验证三类高频网关能力：外部鉴权（`forwardAuth`）、上游响应头超时（`serversTransport`）与按状态码重试（`retry`），并顺手验证主实验一直在用的 `global.aliasHeadersStrategy: reject` 到底防什么。

## 启动独立实验

本节不修改主实验 `compose.yaml`，使用独立项目名 `traefik-middlewares-lab` 并只监听 `127.0.0.1:18083`。所有容器继续保持非 root（`65532:65532`）、只读根文件系统、`cap_drop: [ALL]` 和 `no-new-privileges`。

```bash
docker compose -f labs/middlewares/compose.yaml up -d --wait
python3 tests/middlewares.py
```

一次 CI 实测输出（含 `helper` 容器日志）如下：

```text
✓ forwardAuth 拒绝缺少或错误的演示令牌（401）
✓ forwardAuth 放行并覆盖注入 X-Auth-User: alice（200）
✓ global.aliasHeadersStrategy=reject 拦截下划线头伪造（400）
✓ serversTransport.forwardingTimeouts 正常放行 50ms、超时拦截 600ms（504）
✓ retry 遇到 503 自动重试并在第 2 次成功（200）
✓ 错误 Host 隔离（404）
helper-1  | [auth] 401 missing or invalid X-Lab-Token
helper-1  | [auth] 401 missing or invalid X-Lab-Token
helper-1  | [auth] 200 -> X-Auth-User: alice
helper-1  | [flaky] key=smoke-1798569879664 attempt=1 -> 503
helper-1  | [flaky] key=smoke-1798569879664 attempt=2 -> 200
```

注意下划线别名头 `X_Auth_User` 的请求根本没有出现在 `helper` 日志里——它在 EntryPoint 层就被直接拒绝了。

[辅助服务 helper.py](../labs/middlewares/helper.py) 使用 Python 标准库实现两个端点：`/auth`（检查演示头 `X-Lab-Token: lab-pass`，**并非真实密钥**）和 `/flaky`（同一个 `X-Retry-Key` 第 1 次返回 `503`，第 2 次返回 `200`）。

## 1. forwardAuth 与头别名伪造防护

```bash
# 缺少令牌：在进入后端 app 之前被拦截为 401
curl --noproxy '*' -i -H 'Host: mw.localhost' \
  'http://127.0.0.1:18083/auth-demo/orders'

# 有效令牌 + 客户端伪造 X-Auth-User：网关用鉴权服务返回的 alice 覆盖
curl --noproxy '*' -i -H 'Host: mw.localhost' \
  -H 'X-Lab-Token: lab-pass' -H 'X-Auth-User: spoofed' \
  'http://127.0.0.1:18083/auth-demo/orders'

# 下划线头伪造：入口级 aliasHeadersStrategy=reject 直接返回 400 Bad Request
curl --noproxy '*' -i -H 'Host: mw.localhost' \
  -H 'X-Lab-Token: lab-pass' -H 'X_Auth_User: admin' \
  'http://127.0.0.1:18083/auth-demo/orders'
```

第二条响应体里会出现 `X-Auth-User: alice` 且不会保留 `spoofed`；第三条请求甚至不会到达 `helper`，直接在 EntryPoint 被拒。这就是为什么主实验 [traefik.yaml](../labs/compose/traefik.yaml)（Traefik `v3.8.0+`）默认打开了 `aliasHeadersStrategy: reject`：防止下游 CGI/PHP/Python/NGINX 把 `X_Auth_User` 和 `X-Auth-User` 归一化成同一个变量。

## 2. 上游超时（504）

[routes.yaml](../labs/middlewares/dynamic/routes.yaml) 在 `serversTransports.short-timeout` 中将 `responseHeaderTimeout` 设为 `250ms`，并绑定到 `slow-app`。利用 whoami 内置的 `/?wait=` 参数直接制造快、慢两组请求：

```bash
curl --noproxy '*' -sS -o /dev/null -w '50ms  -> %{http_code}\n' \
  -H 'Host: mw.localhost' 'http://127.0.0.1:18083/slow?wait=50ms'
curl --noproxy '*' -sS -o /dev/null -w '600ms -> %{http_code}\n' \
  -H 'Host: mw.localhost' 'http://127.0.0.1:18083/slow?wait=600ms'
```

预期依次输出 `200` 和 `504`。

## 3. 按状态码重试（503 → 200）

```bash
curl --noproxy '*' -i -H 'Host: mw.localhost' \
  -H 'X-Retry-Key: demo-1' 'http://127.0.0.1:18083/retry'
docker compose -f labs/middlewares/compose.yaml logs helper
```

客户端直接拿到 `200 OK` 和响应头 `X-Upstream-Attempt: 2`，而 `helper` 日志会清晰打印 `attempt=1 -> 503` 与 `attempt=2 -> 200` 两条记录。

> 默认情况下，Traefik 的 `retry` 只对底层网络/传输错误重试；如果希望像本例一样对 `503` 等 HTTP 状态码重试，必须显式配置 `status`。同时要注意**幂等性**：对非幂等 `POST` 请求盲目重试可能导致重复扣款或重复创建订单。

## 4. 其余生产能力地图（延伸参考）

为了保持实验精简，以下能力暂未纳入自动容器演练，可按需求查阅上游文档：

- **熔断器（CircuitBreaker）**：在后端错误率过高时短时间快速失败，避免雪崩。
  ```yaml
  http:
    middlewares:
      protect-backend:
        circuitBreaker:
          expression: NetworkErrorRatio() > 0.30
          checkPeriod: 5s
          fallbackDuration: 10s
          recoveryDuration: 10s
  ```
- **TCP / UDP 四层代理**：在 `entryPoints` 打开对应端口，改用 `tcp.routers` / `udp.routers`（Kubernetes 下为 `IngressRouteTCP` / `IngressRouteUDP`），TLS 可配合 HostSNI 路由或透传。
- **gRPC**：使用 HTTP/2，后端为明文 HTTP/2 时服务 URL 写 `h2c://service:50051`。

## 清理

```bash
docker compose -f labs/middlewares/compose.yaml down
```

**延伸阅读**　[ForwardAuth](https://doc.traefik.io/traefik/reference/routing-configuration/http/middlewares/forwardauth/) · [ServersTransport](https://doc.traefik.io/traefik/reference/routing-configuration/http/load-balancing/serverstransport/) · [Retry](https://doc.traefik.io/traefik/reference/routing-configuration/http/middlewares/retry/) · [CircuitBreaker](https://doc.traefik.io/traefik/reference/routing-configuration/http/middlewares/circuitbreaker/) · [TCP 路由](https://doc.traefik.io/traefik/reference/routing-configuration/tcp/router/rules-and-priority/) · [gRPC 示例](https://doc.traefik.io/traefik/expose/kubernetes/basic-example/)
