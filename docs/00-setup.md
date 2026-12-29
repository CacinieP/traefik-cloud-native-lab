# 00 · 准备环境

[首页](../README.md) · [下一节，请求路由 →](01-routing.md)

有浏览器就能先做 [离线推演](../playground/index.html)。下载这个 HTML 文件后在本机打开即可，页面没有第三方依赖。GitHub 文件预览只展示源代码。

## 选好环境

| 用途 | 工具 |
| --- | --- |
| 基础实验 | Docker Engine 或 Docker Desktop、Compose v2.24.4+、GNU Make、Bash、curl、OpenSSL、tar |
| 自动验证与日志 | Python 3.9+，仅标准库 |
| Kubernetes | 另装 kind、kubectl、Helm 和 shasum，参考 [05](05-gateway-api.md) |
| 贡献代码 | `make check` 还需要 Git、Node.js 20+、shellcheck 与 kubectl。它不会启动容器或创建集群 |

在 macOS 或 Linux 终端运行。Windows 使用 WSL2 的 Linux 终端和 Docker Desktop 的 WSL 集成。请使用本机 Docker 上下文，首次启动需要从 Docker Hub 拉镜像。

```bash
docker context show
docker version
docker compose version
make --version
python3 --version
openssl version
```

`docker version` 应同时显示 Client 和 Server。若只有 Client，先启动本机 Docker 服务。后面的命令都在仓库根目录执行。

## 启动与清理

```bash
make up
curl --noproxy '*' -fsS http://127.0.0.1:18081/ping
make test
```

健康检查返回 `OK`。`make test` 还会实际发送请求，覆盖后端、路由、限流与证书。检查通过后可以保留容器完成下一节。

| 本机地址 | 对应目标 | 开启方式 |
| --- | --- | --- |
| `127.0.0.1:18080` | Traefik `web:8000` | `make up` |
| `127.0.0.1:18443` | Traefik `websecure:8443` | `make up` |
| [Dashboard](http://127.0.0.1:18081/dashboard/) | Traefik `admin:8080`，还提供 `/ping` 和 `/metrics` | `make up` |
| [Prometheus](http://127.0.0.1:19090/) | Prometheus `9090` | `make metrics` |
| `127.0.0.1:18090` | kind 内的 Traefik Service `80` | `make k8s-forward` |
| `127.0.0.1:18082` | 单独的 Docker Provider 网关 | [选修 06](06-discovery.md) |
| `127.0.0.1:18083` | 独立的中间件进阶网关（`forwardAuth` / 超时 / 重试） | [实验 09](09-middlewares.md) |

两个 whoami 后端都监听各自容器内的 `8080`，不向主机发布。浏览器直接打开 `127.0.0.1:18080` 得到 404 很正常，接下来会给请求指定正确的 Host。浏览器支持本地通配域名时也可打开 [shop.localhost](http://shop.localhost:18080/api/orders)。

```bash
make down       # 移除本项目的 Compose 容器、网络与实验数据卷
make k8s-down   # 如果创建过 kind 实验集群，单独清理
```

`make down` 不会删除源代码和 `.lab/tls` 中的临时证书。请先清理 kind 集群再移走 `.lab/`，脚本靠这里的节点标识判断哪些资源归当前副本所有。

## 为什么有两种文件模式

[compose.yaml](../compose.yaml) 让 Traefik 读取同一组 YAML。文件进入容器的方式有两种。

- Linux 默认 `bind`。容器以当前用户的 UID/GID 读取只读挂载的配置和证书，修改动态配置后目录监听会触发更新。
- macOS 默认 `copy`。一个没有网络的临时容器将指定文件复制到命名卷。配置和私钥无需通过 Docker Desktop 的宿主目录共享。改完动态配置要执行 `make sync`。

可以在当前终端用 `export MODE=copy` 或 `export MODE=bind` 覆盖默认值。切换前先用原模式执行 `make down`。动态文件修改后等待几秒再观察。改了启动配置或需要删掉已复制的配置文件时，执行 `make down && make up`，需要 Prometheus 时再运行 `make metrics`。

## 本仓库固定的主要版本

| 工具或组件 | 实验版本 |
| --- | --- |
| Traefik Proxy / whoami | [v3.8.3](https://github.com/traefik/traefik/releases/tag/v3.8.3) / [v1.12.0](https://github.com/traefik/whoami/releases/tag/v1.12.0) |
| Prometheus | [v3.17.0](https://github.com/prometheus/prometheus/releases/tag/v3.17.0) |
| kind / Kubernetes | [v0.33.0](https://github.com/kubernetes-sigs/kind/releases/tag/v0.33.0) / v1.35.8 |
| Helm / Traefik Chart | [v3.22.2](https://github.com/helm/helm/releases/tag/v3.22.2) / [43.4.0](https://github.com/traefik/traefik-helm-chart/releases/tag/v43.4.0) |
| Gateway API 标准通道 | [v1.7.0](https://github.com/kubernetes-sigs/gateway-api/releases/tag/v1.7.0) |
| Python（仅实验 09 辅助服务） | `python:3.13-alpine` |

首次使用可查 [Docker Compose 安装说明](https://docs.docker.com/compose/install/)、[Compose 合并规则](https://docs.docker.com/reference/compose-file/merge/) 和 [Docker 端口发布](https://docs.docker.com/engine/network/port-publishing/)。
