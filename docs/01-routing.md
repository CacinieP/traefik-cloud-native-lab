# 01 · 跟踪一条 HTTP 请求

[首页](../README.md) · [上一节](00-setup.md) · [下一节，版本发布与限流 →](02-delivery.md)

**目标**　解释一个可以连接的端口为什么会返回 404，并指出哪一步改变了后端看到的路径。

## 先让请求失败

```bash
make up
curl --noproxy '*' -i 'http://127.0.0.1:18080/api/orders?id=42'
```

预期 `404 page not found`。已经收到了 HTTP 响应，说明请求抵达了网关。curl 此时发送的 Host 来自 URL，值为 `127.0.0.1:18080`，与路由要求的 `shop.localhost` 不符。

只改变 Host，保持连接地址、端口和路径不动。

```bash
curl --noproxy '*' -i -H 'Host: shop.localhost' \
  'http://127.0.0.1:18080/api/orders?id=42'
```

对照响应的四处证据。

| 输出 | 能推出什么 |
| --- | --- |
| `X-Lab-Route: shop-api` | 响应头中间件执行了。这一行在响应正文前 |
| `Name: blue` | whoami 回显命中的后端版本 |
| `GET /orders?id=42 HTTP/1.1` | 后端收到去掉前缀的路径，查询参数仍在 |
| `X-Forwarded-Prefix: /api` | 正文回显后端收到的请求头，记录被移除的前缀 |

## 在配置里走一遍

1. [Compose](../compose.yaml) 把宿主机 `18080` 映射到 Traefik 容器的 `8000`。
2. [启动配置](../labs/compose/traefik.yaml) 的 EntryPoint `web` 在 `:8000` 监听，File Provider 读取动态配置目录。
3. [路由表](../labs/compose/dynamic/routes.yaml) 中，Router `api` 要求 Host 匹配，并且路径是 `/api` 或以 `/api/` 开头。
4. Middleware `strip-api` 修改上游请求，`mark-route` 增加返回给客户端的响应头。匹配使用的是改写前的路径。
5. Service `blue` 将请求送到 `http://blue:8080`。这里的 `blue` 是 Compose 网络里的服务名。本机 DNS 无需知道它的地址。

在 [Dashboard](http://127.0.0.1:18081/dashboard/) 的 HTTP Routers 中查找 `api@file`。后缀 `@file` 表示路由来自文件。再用 `make logs` 验证 `RouterName` 和 `ServiceName`。Dashboard 地址末尾的斜杠要保留。

运行 `make test` 后，一次 CI 实测输出如下：

```text
✓ 默认后端、路径改写、查询参数、响应头、预览与大小写
✓ 错误域名、路径边界与管理面隔离
  /split 共 50 次，blue 40，green 10
✓ 两个版本均收到流量，分布符合预期
✓ TLS 证书、SNI 与 HTTPS 转发
✓ 限流与 Retry-After
✓ 健康检查、Dashboard、路由状态与指标端点
```

## 做三个边界测试

```bash
for path in /api /api/orders /apiary; do
  curl --noproxy '*' -sS -o /dev/null -H 'Host: shop.localhost' \
    -w "$path → %{http_code}\n" "http://127.0.0.1:18080$path"
done
```

应该依次得到 `200、200、404`。如果把条件简写成 `` PathPrefix(`/api`) ``，Traefik 会按字符串前缀匹配，`/apiary` 也会进入规则。当前写法用 `Path` 处理根路径，用带斜杠的 `PathPrefix` 处理子路径。

<details>
<summary>练习 · 为什么有时在 18080 访问 /api/http/routers 也返回 200？</summary>

使用 Host `shop.localhost` 时，这个 URL 会命中业务 API。看正文里的 `Name: blue` 和 `GET /http/routers` 就能分辨。真正的管理 API 只配置在 `admin` 入口，可从本机 `http://127.0.0.1:18081/api/http/routers` 读取 JSON。状态码相同不代表访问了同一个服务。

</details>

继续下一节可保留环境，结束时执行 `make down`。

**延伸阅读**　[Traefik 路由规则和优先级](https://doc.traefik.io/traefik/reference/routing-configuration/http/routing/rules-and-priority/) · [StripPrefix](https://doc.traefik.io/traefik/reference/routing-configuration/http/middlewares/stripprefix/) · [File Provider](https://doc.traefik.io/traefik/reference/install-configuration/providers/others/file/)
