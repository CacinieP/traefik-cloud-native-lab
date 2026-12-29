# 05 · 把订单网关迁到 Kubernetes

[首页](../README.md) · [上一节](04-observability.md) · [下一节，Docker 服务发现 →](06-discovery.md)

**目标**　让同一组 HTTP 请求在 Kubernetes 里得到与 Compose 一致的业务结果，并能从资源状态中区分“规则被接纳”和“后端存在”。

## 创建独立集群

这里使用本地 Docker、[kind](https://kind.sigs.k8s.io/docs/user/quick-start/)、[kubectl](https://kubernetes.io/docs/tasks/tools/)、[Helm](https://helm.sh/docs/intro/install/)、OpenSSL、curl、shasum 和 Python 3。参考 [实验版本](00-setup.md)，建议 kubectl 使用 1.35.x。脚本不会调用云服务。

```bash
kind version
kubectl version --client
helm version --short
make k8s-up
make k8s-test
```

第一次需要拉取节点镜像并下载标准 Gateway API CRD 和 Helm Chart。[集群脚本](../scripts/kind.sh) 随机生成 `tcn-xxxxxxxx` 集群名，记录控制平面容器 ID，把独立的 kubeconfig 保存在 `.lab/kubeconfig`。所有后续命令只针对这个文件，不需要切换默认 kubectl 上下文。

[部署脚本](../scripts/kubernetes.sh) 分四步完成工作。

1. 校验清单和 Chart 的 SHA-256，在 Docker 中创建单节点 kind 集群，预载后端与 Traefik 镜像。
2. 安装 Gateway API 标准通道 CRD。CRD 给 API Server 增加对象类型，单独安装 CRD 还不会处理流量。
3. 用 [Helm values](../labs/kubernetes/values.yaml) 启动 Traefik，启用 Gateway Provider，创建 `traefik` GatewayClass，关闭这节用不到的 Ingress 和 Traefik CRD Provider。
4. 用 Kustomize 渲染两套后端、Gateway 和 HTTPRoute，等待 Deployment 就绪、Gateway 已编程、HTTPRoute 已接纳且引用可解析。

## 分清控制面和数据面

```mermaid
flowchart TB
  subgraph control["控制面 · 声明配置"]
    GC["GatewayClass / traefik"] --- GW["Gateway / shop"]
    HR["HTTPRoute / shop"] -->|parentRefs| GW
    HR -->|backendRefs| S["Service / shop-blue 与 shop-green"]
    S --- ES["EndpointSlice / 就绪的 Pod 地址"]
  end
  GW -.-> T
  ES -.-> T
  C["curl / 127.0.0.1:18090"] -->|port-forward| T["Traefik Pod / web:8000"]
  T --> B["blue Pod / 8080"]
  T --> G["green Pod / 8080"]
```

Gateway 指定监听器和允许绑定路由的命名空间。[HTTPRoute](../labs/kubernetes/route.yaml) 指定主机名、路径、请求头、过滤器与后端引用。Traefik 读取这些对象，按本实验的默认负载均衡方式将流量发到后端 Pod。Gateway 和 HTTPRoute 本身不会逐跳转发数据包。

| 端口 | 含义 |
| --- | --- |
| `18090` | 手工调试时打开的本机端口 |
| `80` | Traefik Service 的端口。`kubectl port-forward svc/traefik 18090:80` 通过它找到 Pod 的目标端口 |
| `8000` | [Gateway 监听器](../labs/kubernetes/gateway.yaml) 对应 Traefik Pod 的 web EntryPoint |
| `80 → 8080` | `backendRefs.port` 写后端 Service 的端口 80，Service 的 `targetPort: http` 指向 whoami 容器的 8080 |

Traefik Service 的类型是 ClusterIP，实验不创建公网负载均衡器。`kubectl get gateway` 的 ADDRESS 为空时，仍然可以通过端口转发验证路由。

## 手动对比两边的行为

第一个终端运行 `make k8s-forward` 并保持开启。另开终端在仓库根目录运行以下命令。

```bash
curl --noproxy '*' -i -H 'Host: shop.localhost' -H 'X-Preview: green' \
  'http://127.0.0.1:18090/api/orders?id=42'
curl --noproxy '*' -i -H 'Host: shop.localhost' \
  'http://127.0.0.1:18090/apiary'
```

第一条应显示 `Name: green` 和 `GET /orders?id=42`，第二条应为 404。也可以直接执行 `make k8s-test`，测试脚本会自动选择空闲端口，完成后关闭转发。

| 需求 | Traefik File Provider | Kubernetes Gateway API |
| --- | --- | --- |
| 匹配 `/api` 和子路径 | `Path` 与带尾斜杠的 `PathPrefix` 组合 | `PathPrefix: /api` 按路径段匹配 |
| 预览头优先 | `priority: 20` 高于 10 | 相同路径下，带额外 Header 匹配的规则优先 |
| 去掉前缀 | `StripPrefix` 同时设置 `X-Forwarded-Prefix` | `URLRewrite` 使用 `ReplacePrefixMatch`，本例不额外设置此前缀头 |
| 4∶1 分流 | `weighted.services` | `backendRefs[].weight` |
| TLS 与 `/limited` | 已配置 | 本节只迁移 HTTP 业务路径 |

## 从标签找到真正的后端

```bash
kubectl kustomize labs/kubernetes
kubectl --kubeconfig .lab/kubeconfig -n edge-lab get pods -L app,track
kubectl --kubeconfig .lab/kubeconfig -n edge-lab get svc shop-green -o yaml
kubectl --kubeconfig .lab/kubeconfig -n edge-lab get endpointslice \
  -l kubernetes.io/service-name=shop-green -o wide
```

[基础工作负载](../labs/kubernetes/base/workload.yaml) 只写了一次。两个变体通过 [blue](../labs/kubernetes/blue/kustomization.yaml) 和 [green](../labs/kubernetes/green/kustomization.yaml) 添加名称后缀和 `track` 标签，同时更新 Service 与 Deployment 的 selector。若只改名字，两个 Service 仍可能选中相同的 Pod。

练习扩容，比较变更前后的 EndpointSlice。扩容改变的是同一版本内部的实例数，`/split` 里两个 Service 之间的权重仍为 4 和 1。

```bash
kubectl --kubeconfig .lab/kubeconfig -n edge-lab scale deployment/shop-green --replicas=2
kubectl --kubeconfig .lab/kubeconfig -n edge-lab rollout status deployment/shop-green
kubectl --kubeconfig .lab/kubeconfig -n edge-lab get endpointslice \
  -l kubernetes.io/service-name=shop-green -o wide
kubectl --kubeconfig .lab/kubeconfig -n edge-lab scale deployment/shop-green --replicas=1
```

## 排查引用错误

```bash
make k8s-status
make k8s-drill
```

[演练](../scripts/k8s-drill.sh) 会创建一条独立的 `/drill` 路由，故意引用不存在的 `shop-missing`，再修正为 `shop-green` 并删除临时对象。一次 CI 实测输出如下：

```text
1. 引用 shop-missing，观察 Accepted 和 ResolvedRefs
Accepted=True  Accepted
ResolvedRefs=False  BackendNotFound
2. 将后端改为已存在的 shop-green
Accepted=True  Accepted
ResolvedRefs=True  ResolvedRefs
3. 引用已恢复，删除这条临时路由
```

看到 `Accepted=True` 只能说明该路由已被接纳。若 `ResolvedRefs=False`，先核对 `backendRefs` 的 Service 名称、命名空间和端口。若两个条件都为 True 但流量仍失败，继续查 EndpointSlice、Pod 就绪状态、实际请求与 Traefik 日志。

结束手动转发时按 Ctrl+C，再执行 `make k8s-down`。该命令会删除本副本创建的整个实验集群，包括你在里面额外部署的资源。需要继续完成 [第 07 节](07-challenge.md) 或对照 Traefik 原生 CRD 的 [第 08 节](08-crd.md) 时可以先保留。

**延伸阅读**　[Traefik Gateway Provider](https://doc.traefik.io/traefik/reference/install-configuration/providers/kubernetes/kubernetes-gateway/) · [HTTPRoute](https://gateway-api.sigs.k8s.io/guides/user-guides/http-routing/) · [Gateway API 1.7 规范](https://gateway-api.sigs.k8s.io/reference/api-spec/1.7/spec/) · [Kustomize](https://kubernetes.io/docs/tasks/manage-kubernetes-objects/kustomization/) · [EndpointSlice](https://kubernetes.io/docs/concepts/services-networking/endpoint-slices/)
