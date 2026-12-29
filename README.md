# Traefik 云原生实验室

[![实验验证](https://github.com/CacinieP/traefik-cloud-native-lab/actions/workflows/labs.yml/badge.svg)](https://github.com/CacinieP/traefik-cloud-native-lab/actions/workflows/labs.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

> **English summary:** A hands-on Chinese lab for learning Traefik v3 and cloud-native gateways by tracing one order request from Docker Compose to Prometheus observability, Kubernetes Gateway API, Traefik CRDs (`IngressRoute` / `Middleware`), and core middlewares (`forwardAuth`, header-alias rejection, timeout, and retry) — plus an offline zero-dependency routing playground (`playground/index.html`). Every lesson starts with an observable HTTP response or failure, shares a test suite across environments, binds ports to `127.0.0.1` only, and verifies everything end-to-end in GitHub Actions. Code and docs are released under the [MIT License](LICENSE).

**给同一个订单请求加一行请求头，为什么就换了一个后端？** 从这里出发，亲手把一条 Traefik 路由从 Docker Compose 迁到 Kubernetes Gateway API，再用日志和 Prometheus 解释每一次响应。

这里用两个 whoami 实例模拟订单服务的蓝版和绿版，直接回显收到的路径、请求头和实例名。每个实验都有可运行的配置、验证方法和复原步骤。全程可在本地完成，无需云账号、公网域名或付费负载均衡器。

## 先跑一次请求

准备好 Docker、Docker Compose v2.24.4+、Bash、Make、curl、OpenSSL 和 Python 3.9+。Windows 请在 WSL2 中运行。[环境与端口说明](docs/00-setup.md)

```bash
git clone https://github.com/CacinieP/traefik-cloud-native-lab.git
cd traefik-cloud-native-lab
make up

curl --noproxy '*' -sS -H 'Host: shop.localhost' \
  -H 'X-Preview: green' 'http://127.0.0.1:18080/api/orders?id=42'
```

在输出中找这三行。删掉 `-H 'X-Preview: green'` 再试，只有第一行里的版本会变成 `blue`。

```text
Name: green
GET /orders?id=42 HTTP/1.1
X-Forwarded-Prefix: /api
```

```bash
make test     # 验证路由、改写、分流、HTTPS、限流和管理入口
make logs     # 对照 Router、Service 和响应码
make down     # 学完后清理当前 Compose 实验
```

**还没装 Docker？** 下载或克隆仓库，双击 [playground/index.html](playground/index.html) 就能离线推演。试着把 `green` 改成 `Green`，或把 `/api/orders` 切到 `/apiary`。页面根据仓库默认规则预测结果，复制命令后可以在真实网关上核对。

[![离线路由练习页，展示预览请求匹配、路径改写和 curl 命令](docs/images/routing-lab.png)](playground/index.html)

## 选一条学习路线

初次接触网关可以按 01 到 04 顺序完成。已经会用 Compose，可以直接从 05 或 08 开始。06 需要独立的 Docker 实验机，09 是独立运行的中间件进阶实验。

| 实验 | 你要回答的问题 | 验收 |
| --- | --- | --- |
| [00 · 准备环境](docs/00-setup.md) | 哪些端口属于宿主机，哪些只在容器内可用？ | `make up` |
| [01 · 请求路由](docs/01-routing.md) | 为什么 `/api` 命中，`/apiary` 却是 404？ | `make test` |
| [02 · 版本发布与限流](docs/02-delivery.md) | 如何让测试人员固定访问绿版，再分配 20% 流量？ | `make split` |
| [03 · 本地 HTTPS](docs/03-tls.md) | 为什么改了 Host 仍然会在 TLS 握手时失败？ | 带证书校验的 curl |
| [04 · 日志与 Prometheus](docs/04-observability.md) | 怎么判断 429 和 502 各发生在哪一层？ | `make metrics-test`、`make drill` |
| [05 · Kubernetes Gateway API](docs/05-gateway-api.md) | 为什么路由被接纳了，后端却找不到？ | `make k8s-test`、`make k8s-drill` |
| [06 · Docker 服务发现](docs/06-discovery.md) | 扩容后，谁把第二个容器加入负载均衡？ | 从 1 个实例扩到 2 个 |
| [07 · 独立练习](docs/07-challenge.md) | 能否在两个环境里实现同一条新规则并安全回滚？ | 先做题，再对照参考配置 |
| [08 · Traefik 原生 CRD](docs/08-crd.md) | `IngressRoute` / `Middleware` 与 `HTTPRoute` 有哪些逐条差异？ | `make k8s-crd-test` |
| [09 · 鉴权、超时与重试](docs/09-middlewares.md) | `forwardAuth`、头别名拦截、`504` 超时与 `503` 重试如何验证？ | `python3 tests/middlewares.py` |

遇到问题先看 [排障速查](docs/troubleshooting.md)。想扩充实验可参考 [贡献与验证方法](CONTRIBUTING.md)。

## 从一次请求找到配置

```mermaid
flowchart LR
  C["GET /api/orders"] --> E["入口 web"]
  E --> R{"Host 与路径匹配？"}
  R -->|否| N["404"]
  R -->|是| H{"X-Preview 为 green？"}
  H -->|是| P["preview · 优先级 20"]
  H -->|否| A["api · 优先级 10"]
  P --> G["去掉 /api → green"]
  A --> B["去掉 /api → blue"]
```

- [启动配置](labs/compose/traefik.yaml) 定义监听端口、配置来源和可观测性。[路由配置](labs/compose/dynamic/routes.yaml) 决定请求去向。
- [Kubernetes 清单](labs/kubernetes/) 将同一业务拆成 Gateway、HTTPRoute、Service 和 Deployment；[CRD 对照实验](labs/kubernetes-crd/) 在同一集群用 `IngressRoute` 与 `Middleware` 复现同样规则。[共用的端到端测试](tests/smoke.py) 验证三套环境在关键路径上的行为。
- [中间件进阶实验](labs/middlewares/) 独立演示 `forwardAuth`、下划线头别名伪造拦截、上游超时与按状态码重试，并附熔断器、TCP/UDP 与 gRPC 延伸地图。
- [GitHub Actions](.github/workflows/labs.yml) 同时检查文件挂载、数据卷复制、Docker 标签发现、中间件实验与临时 kind 集群（含 Gateway API 与 Traefik CRD），并由每周定时 CI 与 [Dependabot](.github/dependabot.yml) 持续保活。`make help` 列出常用命令。

## 使用边界

基础实验只向 `127.0.0.1` 发布端口，不挂载 Docker 套接字。Dashboard、Prometheus 和会回显请求信息的 whoami 仅供本机学习，别带真实凭据做实验。选修的 Docker Provider 实验有单独的权限说明。证书与集群凭据放在被 Git 忽略的 `.lab/` 中。

## 许可证

本仓库代码、配置与文档均采用 [MIT License](LICENSE)，欢迎引用、fork 与改写。
