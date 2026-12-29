# 08 · Traefik 原生 CRD：IngressRoute 与 Middleware

[首页](../README.md) · [上一节](07-challenge.md) · [下一节，鉴权、超时与重试 →](09-middlewares.md)

**目标**　在同一个 kind 集群里用 Traefik 原生 CRD（`IngressRoute` 与 `Middleware`）实现与第 05 节相同的路由规则，看清它与 Kubernetes Gateway API（`HTTPRoute`）各自的边界。

## 为什么还需要知道 CRD

[第 05 节](05-gateway-api.md) 只启用了 Gateway API，这是可移植的 Kubernetes 标准接口。但真实生产里仍有大量团队使用 Traefik 自有的 `traefik.io/v1alpha1` CRD，原因很实际：

- **规则表达与 File Provider 完全一致**：`Host()`、`Path()`、`PathPrefix()`、`Header()`、`priority` 都能直接平移，迁移 Compose 配置成本最低。
- **内置中间件能力更全**：`rateLimit`、`forwardAuth`、`circuitBreaker`、`stripPrefix` 都可以写成独立 `Middleware` 对象复用；而标准 Gateway API `HTTPRoute` 目前仍需依赖实现扩展或额外策略对象来覆盖鉴权、熔断、限流等能力（注：Traefik `v3.8.0` 已为 `HTTPRoute` 补齐 `retry` 和 `RequestMirror` 支持）。
- **四层协议入口**：需要代理 TCP/UDP（例如数据库或自定义协议）时，`IngressRouteTCP` / `IngressRouteUDP` 是常见入口。

## 在现有集群启用并验证

本节复用第 05 节创建的 kind 集群、`shop-blue` / `shop-green` 服务以及已校验 SHA-256 的 Traefik Helm Chart，改用独立域名 `crd.localhost`，因此可以和 `shop.localhost` 的 Gateway API 路由并存，互不干扰。

```bash
make k8s-up          # 若尚未创建集群，先执行此步
make k8s-crd-up      # 安装 Traefik CRD、开启 kubernetesCRD Provider 并部署清单
make k8s-crd-test    # 复用 smoke.py 校验路由、改写、X-Forwarded-Prefix、权重与限流
make k8s-crd-status  # 查看 IngressRoute 与 Middleware 对象状态
```

一次 CI 实测的 `make k8s-crd-up` 与 `make k8s-crd-test` 输出如下：

```text
ingressroute.traefik.io/crd-shop created
middleware.traefik.io/mark-route created
middleware.traefik.io/slow-down created
middleware.traefik.io/strip-api created
Traefik CRD 实验已就绪。运行 make k8s-crd-test 自动验证。
✓ 默认后端、路径改写、查询参数、响应头、预览与大小写
✓ 错误域名、路径边界与管理面隔离
  /split 共 50 次，blue 40，green 10
✓ 两个版本均收到流量，分布符合预期
✓ 限流与 Retry-After
```

`make k8s-crd-up` 做三件事：

1. 用 `helm show crds` 从本地校验过的 Chart 压缩包导出并服务端应用 Traefik CRD，等待 `ingressroutes.traefik.io` 与 `middlewares.traefik.io` 就绪。
2. 用 [CRD 版 Helm values](../labs/kubernetes-crd/values.yaml) 升级 Traefik，同时保留 `kubernetesGateway: true` 并开启 `kubernetesCRD: true`。
3. 通过 [Kustomize 清单](../labs/kubernetes-crd/kustomization.yaml) 部署 [middlewares.yaml](../labs/kubernetes-crd/middlewares.yaml) 和 [ingressroute.yaml](../labs/kubernetes-crd/ingressroute.yaml)。

也可以在 `make k8s-forward` 开启后手工对照两个域名。

```bash
# Gateway API（05 节）：响应头有 X-Lab-Route，默认不额外设置 X-Forwarded-Prefix
curl --noproxy '*' -i -H 'Host: shop.localhost' -H 'X-Preview: green' \
  'http://127.0.0.1:18090/api/orders?id=42'

# Traefik CRD（本节）：StripPrefix 中间件会同时带上 X-Forwarded-Prefix: /api
curl --noproxy '*' -i -H 'Host: crd.localhost' -H 'X-Preview: green' \
  'http://127.0.0.1:18090/api/orders?id=42'

# 标准 HTTPRoute 未配置的 /limited，在 IngressRoute 上可直接返回 200 → 429
for i in 1 2; do
  curl --noproxy '*' -sS -D - -o /dev/null -H 'Host: crd.localhost' \
    http://127.0.0.1:18090/limited | grep -Ei '^(HTTP/|Retry-After:)'
done
```

## 逐条对照：IngressRoute 与 HTTPRoute

| 维度 | Traefik CRD（`IngressRoute` / `Middleware`） | Gateway API（`Gateway` / `HTTPRoute`） |
| --- | --- | --- |
| API 组与可移植性 | `traefik.io/v1alpha1`，绑定 Traefik | `gateway.networking.k8s.io/v1`，跨实现标准（Envoy Gateway、Cilium 等） |
| 角色拆分 | 单一 `IngressRoute` 直接绑定 `entryPoints` | 拆成 `GatewayClass`、`Gateway`（运维）与 `HTTPRoute`（应用） |
| 路由匹配语法 | `match` 字符串，`Path` 与 `PathPrefix('/api/')` 需显式防 `/apiary` | 结构化 `matches` 列表，`PathPrefix: /api` 按路径段匹配 |
| 优先级控制 | 显式 `priority: 20` 高于 `10` | 按匹配具体程度隐式裁决（多一个 Header 条件更优先） |
| 去前缀行为 | `Middleware.stripPrefix`，会写 `X-Forwarded-Prefix: /api` | `URLRewrite.ReplacePrefixMatch`，本例不额外写此前缀头 |
| 加权灰度 | `services[].weight`（也可引用 `TraefikService`） | `backendRefs[].weight` |
| 限流 / 外部鉴权 / 熔断 | 原生 `Middleware`（`rateLimit`、`forwardAuth`、`circuitBreaker`） | 标准规范未内置，需依赖实现扩展或外置策略 |
| 重试 / 流量镜像 | 原生 `Middleware.retry` / `TraefikService.mirroring` | Traefik `v3.8.0+` 已支持 `HTTPRoute` `retry` 与 `RequestMirror` |
| TCP / UDP | `IngressRouteTCP` / `IngressRouteUDP` | 对应资源仍在扩展通道，普及度不及 HTTP |
| 对象级引用诊断 | 默认不提供 `ResolvedRefs` 状态条件，需结合日志和 Dashboard | 内置 `Accepted`、`ResolvedRefs` 等标准 `status.conditions` |

最后一行是排障体验里最明显的差异：`HTTPRoute` 写错 Service 名字时，`kubectl describe` 会直接给出 `ResolvedRefs=False / BackendNotFound`；`IngressRoute` 更依赖控制器日志与真实 HTTP 响应来发现拼写错误。

## 怎么选

- 新建多团队平台或希望保留切换网关实现的能力：优先 **Gateway API**。
- 需要快速迁移现有 Traefik File/Docker 规则，或立刻用到 `forwardAuth`、`circuitBreaker`、`rateLimit`、TCP/UDP：使用 **Traefik CRD**（也可像本节一样与 Gateway API 并行运行，按域名逐步迁移）。

## 回滚与清理

```bash
make k8s-crd-down    # 删除本节 CRD 对象并将 Traefik 恢复为仅开启 Gateway API
make k8s-test        # 确认第 05 节的 Gateway API 路由不受影响
make k8s-down        # 如全部实验结束，删除 kind 集群
```

**延伸阅读**　[Traefik Kubernetes CRD Provider](https://doc.traefik.io/traefik/reference/install-configuration/providers/kubernetes/kubernetes-crd/) · [IngressRoute 参考](https://doc.traefik.io/traefik/reference/routing-configuration/kubernetes/crd/http/ingressroute/) · [Middleware CRD 参考](https://doc.traefik.io/traefik/reference/routing-configuration/kubernetes/crd/http/middleware/) · [Traefik v3.8 Gateway API 支持说明](https://doc.traefik.io/traefik/reference/install-configuration/providers/kubernetes/kubernetes-gateway/)
