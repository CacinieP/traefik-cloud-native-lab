# 04 · 从一次 502 追到具体后端

[首页](../README.md) · [上一节](03-tls.md) · [下一节，Gateway API →](05-gateway-api.md)

**目标**　用访问日志定位单次请求，用 Prometheus 判断影响范围。先复现故障，再解释指标。

## 采集第一条时间序列

```bash
make metrics
make metrics-test
make test
make logs
```

打开 [Prometheus](http://127.0.0.1:19090/)，在查询页输入 `up{job="traefik"}`。值为 1 表示上次抓取成功。值为 0 表示抓取失败。完全没有结果时，检查 [抓取配置](../labs/metrics/prometheus.yaml) 和 [Targets](http://127.0.0.1:19090/targets)。

Prometheus 在容器网络里访问 `traefik:8080/metrics`，每 5 秒抓取一次。本机看到的是映射后的 `127.0.0.1:18081/metrics`。在 Prometheus 容器内填 `127.0.0.1` 会指向它自己。

## 只让预览流量失败

```bash
make drill
make logs
```

[演练脚本](../scripts/drill.sh) 暂停当前实验的 green 容器。它先确认默认请求仍能命中 blue，然后检查带预览头的请求是否返回 502 或 504，最后启动 green 并再次验证。脚本正常结束会自动恢复。若被强制终止，执行 `make up && make test`。

一次 CI 实测的 `make drill` 与 `make logs` 输出如下（时间列因机器负载会有波动）：

```text
1. 检查绿版初始状态
Name: green
2. 同一路径，默认请求仍成功
Name: blue
3. 预览请求命中路由，但上游不可达，HTTP 502
启动 green 并等待请求恢复……
Name: green
4. 绿版已恢复。用 make logs 对比这几次请求。
CLIENT ORIGIN       ms  ROUTER                    SERVICE          PATH
   200    200     0.52  websecure-preview@file    green@file       /api/orders
   200    200     0.51  limited@file              blue@file        /limited
   429      0     0.06  limited@file              -                /limited
   200    200     0.66  preview@file              green@file       /api/orders
   200    200     0.63  preview@file              green@file       /api/orders
   200    200     0.67  api@file                  blue@file        /api/orders
   502    502    10.34  preview@file              green@file       /api/orders
   200    200     1.30  preview@file              green@file       /api/orders
```

观察下列几类记录。网关给客户端的状态是 `DownstreamStatus`，上游转发过程记录在 `OriginStatus`，打印工具把纳秒换算为毫秒。

| 客户端 | Origin | Router | Service | 下一步检查 |
| --- | --- | --- | --- | --- |
| 404 | 0 | — | — | 请求没有匹配业务路由，核对 Host 与路径 |
| 429 | 0 | `limited@file` | — | 路由已命中，限流中间件提前返回 |
| 502 | 502 | `preview@file` | `green@file` | 转发失败，检查 green 的运行状态和监听端口 |
| 200 | 200 | `api@file` | `blue@file` | 蓝版仍在服务，故障范围缩小到预览路径 |

`OriginStatus=502` 也可能由代理在连接失败时生成，单看这个数字不能断定业务应用返回了 502。查看原始证据可运行 `scripts/compose.sh logs --tail 15 --no-log-prefix traefik`。原始日志可能包含查询参数，不用真实令牌或个人信息做测试。

## 三个可以直接运行的 PromQL 查询

**哪些请求出现过错误？** 入口计数器保留了没有匹配 Router 的 404。

```promql
sum by (code) (traefik_entrypoint_requests_total{entrypoint="web"})
```

**过去一分钟哪些路由在处理流量？** 先执行几次 `make split` 和 `make test`。至少等待两轮抓取。`rate` 给出每秒平均速率，先按原序列计算，再按路由聚合。

```promql
sum by (router, code) (rate(traefik_router_requests_total[1m]))
```

**入口延迟如何变化？** 用直方图估算过去两分钟的 P95，单位为秒。下面只统计成功请求，避免把快速失败的请求混进来。

```promql
histogram_quantile(
  0.95,
  sum by (le) (
    rate(traefik_entrypoint_request_duration_seconds_bucket{entrypoint="web",code="200"}[2m])
  )
)
```

为了制造一组可观察的慢请求，可在间隔约 5 秒的两次抓取之间开始执行下列命令。`StripPrefix` 将它们送到 whoami 的 `/?wait=350ms`。

```bash
for i in {1..15}; do
  curl --noproxy '*' -fsS -o /dev/null -H 'Host: shop.localhost' \
    'http://127.0.0.1:18080/api/?wait=350ms'
done
```

短时间没有请求时，速率可以为 0，分位数也可能是 `NaN`。直方图按桶估算，结果不必精确等于 350 毫秒。做完后运行 `make down`。本实验把 Prometheus 数据存在内存文件系统，停止容器后历史数据会消失。

**延伸阅读**　[Traefik 访问日志字段](https://doc.traefik.io/traefik/reference/install-configuration/observability/logs-and-accesslogs/) · [Traefik 指标](https://doc.traefik.io/traefik/reference/install-configuration/observability/metrics/) · [PromQL 函数](https://prometheus.io/docs/prometheus/latest/querying/functions/)
