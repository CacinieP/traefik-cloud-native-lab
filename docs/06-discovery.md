# 06 · 选修，用 Docker 标签发现服务

[首页](../README.md) · [上一节](05-gateway-api.md) · [下一节，独立练习 →](07-challenge.md)

**目标**　只改变后端副本数量，验证 Traefik 能自动发现新实例并参与负载均衡，同时理解为什么生产里通常不把 `/var/run/docker.sock` 直接挂给网关。可直接阅读配置和 [Actions 中的 Docker provider 检查](https://github.com/CacinieP/traefik-cloud-native-lab/actions/workflows/labs.yml)，无需在日常工作电脑上运行。

> **仅在独立、可丢弃、没有敏感容器的 Linux Docker 实验机上实操。** 这一节的代理容器能访问 Docker 套接字。把套接字挂成 `:ro` **无法限制发给 Docker API 的请求**——它只防止你在容器文件系统里重命名或删除这个套接字文件，客户端仍可通过它发出 `POST /containers/create` 等写请求。即使仅开放部分读取接口，容器详情也可能含敏感环境变量。不要把代理端口发布到主机或公网。

## 看清发现链路与权限边界

[独立 Compose 文件](../labs/discovery/compose.yaml) 有三个服务，按最小权限拆分为两个网络（`control` 为 `internal: true`，`apps` 为业务网络）：

1. `proxy`（`tecnativa/docker-socket-proxy`）是唯一挂载 Docker 套接字的组件，通过 `control` 内网暴露受限 API。
   - `CONTAINERS: "1"`、`EVENTS: "1"`、`PING: "1"`、`VERSION: "1"`：允许 Traefik 枚举容器、订阅启停事件、检查连通性与 API 版本。
   - `POST: "0"`：拦截创建容器、exec、启停等写入操作，但读取容器环境变量的权限仍需依赖独立的实验机边界。
2. `gateway` 从 `tcp://proxy:2375` 接收变更，不直接触碰套接字。它默认关闭自动暴露（`exposedbydefault=false`），再用 `constraints=Label(\`lab.discovery\`,\`true\`)` 只接收带标记的容器。**注意**：这两个参数只决定“生成哪些路由”，不能代替 Docker API 授权。
3. `echo` 只加入 `apps` 网络。标签 `traefik.enable=true` 允许为它生成路由，`routers.echo.rule` 匹配 `labels.localhost`，`server.port=8080` 指明后端在容器内的监听端口。

| 对比维度 | File Provider（01 节） | Docker Provider（本节） |
| --- | --- | --- |
| 后端地址来源 | 手写 `servers[].url` | 由容器标签与运行时事件动态生成 |
| 扩容动作 | 改 YAML 或依赖 Compose DNS | 直接 `--scale echo=2`，无需改网关配置 |
| 权限面 | 只需只读配置文件 | 需要读取容器元数据与事件流 |

后端没有向宿主机发布端口，也没有固定 `container_name`，这是 `--scale echo=2` 能直接起第二个容器的前提。

## 从一台扩到两台

请确认当前 Docker 上下文是实验机，并且它使用标准 Unix 套接字 `/var/run/docker.sock`。以下命令从仓库根目录运行。

```bash
docker compose -f labs/discovery/compose.yaml up -d --wait
python3 tests/discovery.py 1

docker compose -f labs/discovery/compose.yaml up -d --wait --scale echo=2
python3 tests/discovery.py 2
```

[验证脚本](../tests/discovery.py) 连发 10 次请求，按响应里的 `Hostname` 去重统计不同容器数，并确认 `other.localhost` 返回 `404`。一次 CI 实测输出如下：

```text
✓ 从响应中识别出 1 个不同的后端实例
✓ 从响应中识别出 2 个不同的后端实例
```

也可手动观察请求在两个容器之间的分配：

```bash
for i in {1..10}; do
  curl --noproxy '*' -fsS -H 'Host: labels.localhost' \
    http://127.0.0.1:18082/ | grep '^Hostname:'
done | sort | uniq -c
```

输出会看到两行不同的容器短 ID 各自计数，合计 10。

## 排障提示

- **扩容后仍只看到 1 个实例**：先看 `docker compose -f labs/discovery/compose.yaml ps` 确认副本数确实为 2，再检查 `gateway` 日志是否收到了 `proxy` 推送的事件。若在 10 次抽样里碰巧全落到同一台（概率约 $2^{-9}$），重跑一次即可。
- **返回 403 或连接 `proxy:2375` 失败**：核对 `CONTAINERS`/`EVENTS`/`PING`/`VERSION` 是否为 `"1"`，以及实验机套接字路径是否为 `/var/run/docker.sock`。不要为了省事直接给 `gateway` 挂原始套接字或放开 `POST=1`。
- **端口冲突**：本实验单独绑定 `127.0.0.1:18082`，与主实验 `18080`、中间件实验 `18083` 互不占用。

## 清理

```bash
docker compose -f labs/discovery/compose.yaml down
```

选修实验的项目名和网络独立于主实验。`make down` 只清理主实验。

**延伸阅读**　[Traefik Docker Provider](https://doc.traefik.io/traefik/reference/install-configuration/providers/docker/) · [Docker 标签配置](https://doc.traefik.io/traefik/reference/routing-configuration/other-providers/docker/) · [Docker Engine 安全说明](https://docs.docker.com/engine/security/) · [Docker Socket Proxy](https://github.com/Tecnativa/docker-socket-proxy)
