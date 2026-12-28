# 03 · 带证书校验的本地 HTTPS

[首页](../README.md) · [上一节](02-delivery.md) · [下一节，可观测性 →](04-observability.md)

**目标**　区分连接地址、TLS 握手时发送的 SNI 和握手后的 HTTP Host。

## 成功请求

```bash
make up
openssl x509 -in .lab/tls/shop.crt -noout -subject -dates
curl --noproxy '*' -i --cacert .lab/tls/shop.crt \
  --resolve shop.localhost:18443:127.0.0.1 \
  -H 'X-Preview: green' 'https://shop.localhost:18443/api/orders?id=42'
```

预期看到 `Name: green`、`GET /orders?id=42` 和 `X-Forwarded-Proto: https`。Traefik 在入口终止 TLS，随后在实验网络里使用 HTTP 访问 whoami。这里的 TLS 保护从客户端到网关这一段。

| 信息 | 本实验的值 | 起作用的时刻 |
| --- | --- | --- |
| TCP 连接目标 | `127.0.0.1:18443` | `--resolve` 把 URL 中的域名和端口指向本机 |
| SNI 与证书校验名称 | `shop.localhost` | TLS 握手中，网关选择证书，客户端核对证书名称及信任关系 |
| HTTP Host | `shop.localhost:18443` | 握手成功后，网关匹配业务路由 |

[生成脚本](../scripts/cert.sh) 创建仅适用于 `shop.localhost` 的 14 天自签证书，私钥留在 `.lab/tls`。`--cacert` 只给该次 curl 提供信任材料。整个过程不需要改 hosts 文件、安装系统根证书或跳过校验。

## 让握手在 HTTP 之前失败

把 URL 和 `--resolve` 中的名字换成 `other.localhost`，同时保留正确的 HTTP Host。

```bash
curl --noproxy '*' -i --cacert .lab/tls/shop.crt \
  --resolve other.localhost:18443:127.0.0.1 \
  -H 'Host: shop.localhost' 'https://other.localhost:18443/api/orders'
```

这条命令**预期失败**。在 [TLS 配置](../labs/compose/dynamic/tls.yaml) 中开启了 `sniStrict`，网关找不到对应证书时会拒绝握手。不同的 curl / TLS 库可能显示不同错误。此时还没有发送 HTTP 请求，因此没有可供排查的 HTTP 404。

把命令改回第一组，执行 `make logs`。HTTPS 预览流量对应 `websecure-preview@file`，HTTP 预览流量对应 `preview@file`。同一条路由配置在不同入口上生效。

## 证书过期怎么办

`make down && make up` 会重新读取证书。生成脚本在有效期不足一天时自动换发。若人为改坏了证书或配对私钥，可先停止实验，将整个 `.lab/tls` 目录移走备份，再执行 `make up`。用完执行 `make down`。

公共服务需要匹配真实域名的证书并管理续期，可进一步了解 [Traefik TLS 证书](https://doc.traefik.io/traefik/reference/routing-configuration/http/tls/tls-certificates/) 和 [ACME 解析器](https://doc.traefik.io/traefik/reference/install-configuration/tls/certificate-resolvers/acme/)。curl 的参数见 [--resolve](https://curl.se/docs/manpage.html#--resolve) 与 [--cacert](https://curl.se/docs/manpage.html#--cacert)。
