# 06 · 选修，用 Docker 标签发现服务

[首页](../README.md) · [上一节](05-gateway-api.md) · [下一节，独立练习 →](07-challenge.md)

**目标**　只改变后端副本数量，验证 Traefik 能自动发现新实例。可直接阅读配置和 [Actions 中的 Docker provider 检查](https://github.com/CacinieP/traefik-cloud-native-lab/actions/workflows/labs.yml)，无需在日常工作电脑上运行。

> **仅在独立、可丢弃、没有敏感容器的 Linux Docker 实验机上实操。** 这一节的代理容器能访问 Docker 套接字。把套接字挂成 `:ro` 无法限制发给 Docker API 的请求。即使仅开放部分读取接口，容器详情也可能含敏感环境变量。不要把代理端口发布到主机或公网。

## 看清发现链路

[独立 Compose 文件](../labs/discovery/compose.yaml) 有三个服务。

1. `proxy` 是唯一挂载 Docker 套接字的组件。它通过内部网络提供受限的 Docker API，禁用 POST，开放识别容器和监听事件等所需的读取接口。
2. `gateway` 从 `tcp://proxy:2375` 接收变更。它同时加入业务网络和内部控制网络，默认关闭自动暴露，再按 `lab.discovery=true` 筛选路由。这些条件控制路由创建，不能代替 Docker API 授权。
3. `echo` 只在业务网络中。标签 `traefik.enable=true` 允许为它生成路由，`routers.echo.rule` 匹配域名，`server.port=8080` 说明后端在容器内监听的端口。

与 [第一节](01-routing.md) 的文件配置对比，原先手写的 `servers[].url` 现在由 Provider 根据容器地址和标签生成。后端没有向宿主机发布端口，也没有固定 `container_name`，因此可以扩成多个副本。

## 从一台扩到两台

请确认当前 Docker 上下文是实验机，并且它使用标准 Unix 套接字 `/var/run/docker.sock`。以下命令从仓库根目录运行。

```bash
docker compose -f labs/discovery/compose.yaml up -d --wait
python3 tests/discovery.py 1

docker compose -f labs/discovery/compose.yaml up -d --wait --scale echo=2
python3 tests/discovery.py 2
```

[验证脚本](../tests/discovery.py) 按响应里的 `Hostname` 去重，同时确认错误的 Host 返回 404。也可手动查看计数。

```bash
for i in {1..10}; do
  curl --noproxy '*' -fsS -H 'Host: labels.localhost' \
    http://127.0.0.1:18082/ | grep '^Hostname:'
done | sort | uniq -c
```

若只有一个实例，先看 `docker compose -f labs/discovery/compose.yaml ps` 中的副本数，再检查 `gateway` 日志。若返回 403 或套接字不可用，检查代理配置和实验环境，不要直接放开所有接口。

## 清理

```bash
docker compose -f labs/discovery/compose.yaml down
```

选修实验的项目名和网络独立于主实验。`make down` 只清理主实验。

**延伸阅读**　[Traefik Docker Provider](https://doc.traefik.io/traefik/reference/install-configuration/providers/docker/) · [Docker 标签配置](https://doc.traefik.io/traefik/reference/routing-configuration/other-providers/docker/) · [Docker Engine 安全说明](https://docs.docker.com/engine/security/) · [Docker Socket Proxy](https://github.com/Tecnativa/docker-socket-proxy)
