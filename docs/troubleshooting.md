# 排障速查

[首页](../README.md) · [环境说明](00-setup.md) · [日志实验](04-observability.md) · [Kubernetes 实验](05-gateway-api.md)

先记录**哪一个 URL、哪一个 Host、哪个入口、什么响应**。不要一开始就重建环境，先保留现场。

## Compose 的最短诊断路径

```bash
scripts/compose.sh --profile metrics ps
curl --noproxy '*' -i http://127.0.0.1:18081/ping
curl --noproxy '*' -i -H 'Host: shop.localhost' http://127.0.0.1:18080/api/orders
make logs
```

| 现象 | 优先检查 | 修复或验证 |
| --- | --- | --- |
| `Cannot connect to the Docker daemon` | `docker context show`、`docker version` | 启动本机 Docker，确认 Server 有响应 |
| 拉取镜像超时 | `docker pull traefik:v3.8.3` | 检查网络、Docker 的代理和镜像仓库访问能力。不要把拉取失败当成路由故障 |
| `port is already allocated` | `docker ps` 或 `lsof -nP -iTCP:18080 -sTCP:LISTEN` | 核对占用者。仅停止自己确认可停止的实验。测试使用固定端口，改映射要同步改测试 |
| 启动停在创建容器、目录无法共享 | Docker Desktop 的目录共享与 Compose 版本 | 先退出当前启动并执行 `make down`，再用 `export MODE=copy` 和 `make up` |
| `!override` 无法解析 | `docker compose version` | 使用支持该合并标签的 Compose v2.24.4+ |
| 连接被拒绝 | `scripts/compose.sh ps`、`scripts/compose.sh logs --tail 40 traefik` | 检查容器、端口映射和启动配置语法 |
| `/ping` 返回 200，业务返回 404 | Host、入口、大小写、路径边界 | 用上面的基准请求对照 [路由表](../labs/compose/dynamic/routes.yaml) |
| 返回 429 | `Retry-After`、`RouterName` | `/limited` 是限流实验。等待约 1 秒后重试 |
| 返回 502 或 504 | `make logs` 中的 Service、后端进程和端口 | `make up` 启动之前停掉的服务。客户端能连接网关不代表网关能连接后端 |
| TLS 握手失败 | URL 域名、SNI、证书有效期 | 使用 [03 的完整命令](03-tls.md)，检查 `.lab/tls/shop.crt`，别用 `-k` 隐藏原因 |
| 修改 YAML 后行为没变 | 哪个文件、文件模式、日志中的解析错误 | 动态配置用 `make sync`，等几秒。启动配置或删除复制的文件需 `make down && make up` |
| Dashboard 返回 404 或 405 | 端口、末尾斜杠、HTTP 方法 | 用 GET 访问 [完整 URL](http://127.0.0.1:18081/dashboard/)，`curl -I` 发的是 HEAD |
| Prometheus 查询为空 | [Targets](http://127.0.0.1:19090/targets)、抓取间隔、是否产生流量 | `make metrics && make metrics-test`，先查 `up` 再查 `rate` |

## Kubernetes 的最短诊断路径

```bash
make k8s-status
kubectl --kubeconfig .lab/kubeconfig -n edge-lab describe gateway shop
kubectl --kubeconfig .lab/kubeconfig -n edge-lab describe httproute shop
kubectl --kubeconfig .lab/kubeconfig -n edge-lab get endpointslice -o wide
kubectl --kubeconfig .lab/kubeconfig -n edge-lab logs deploy/traefik --tail 40
```

- **没有 Gateway 资源类型**　确认标准 CRD 已安装且 Established。`make k8s-up` 会在安装 Helm Chart 之前处理这一步。
- **Gateway 没有 Programmed**　确认 `gatewayClassName: traefik`，监听器端口是 8000，Provider 已启用。检查控制器日志。
- **HTTPRoute 没有父级状态**　检查 `parentRefs.name`、`sectionName`、命名空间和 `allowedRoutes`。同时看状态的 `observedGeneration` 是否对应最近一次更改。
- **ResolvedRefs=False**　运行 `make k8s-drill` 对照演练，核对后端 Service 的名称和端口。
- **引用正确但后端不可用**　对照 Pod 的 `track` 标签和 Service 的 selector。检查 EndpointSlice 是否有就绪地址。
- **端口转发断开**　Pod 重启会中断既有连接。重新运行 `make k8s-forward`，或用 `make k8s-test` 让脚本选择端口。
- **集群标识或节点 ID 不符**　先查看 `kind get clusters`、`docker context show` 和当前副本的 `.lab/cluster`。不要把命令改到默认 kubeconfig 上继续执行。
- **镜像导入失败**　新 Docker 上脚本会只导出宿主架构。若强制设置了其他架构的 `DOCKER_DEFAULT_PLATFORM`，在本实验终端恢复原生平台并确认镜像支持该平台。参考 [docker image save](https://docs.docker.com/reference/cli/docker/image/save/)。

## 提问前记录

请保留复现命令、预期结果、实际状态码、关键配置差异和组件版本。日志只截取必要行，先移除凭据、请求参数、内部地址和个人信息。不要上传 `.lab/`、真实请求头、完整 kubeconfig 或证书私钥。
