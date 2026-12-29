# 02 · 预览、灰度与限流

[首页](../README.md) · [上一节](01-routing.md) · [下一节，HTTPS →](03-tls.md)

**目标**　分别控制“谁固定访问绿版”“多少流量访问绿版”和“同一来源多久可以再请求”。三组规则刻意使用独立路径，便于单独观察。

## 固定访问一个版本

```bash
make up
for preview in none green Green; do
  curl --noproxy '*' -sS -H 'Host: shop.localhost' \
    -H "X-Preview: $preview" http://127.0.0.1:18080/api/orders | grep '^Name:'
done
```

输出依次为 blue、green、blue。请求头的字段名大小写不影响匹配，示例中的字段值采用精确匹配。传 `green` 时，`api` 和 `preview` 同时符合条件。[路由配置](../labs/compose/dynamic/routes.yaml) 显式指定优先级 10 和 20，优先级高的 `preview` 接手请求。

试着将 `preview` 的 `priority` 从 20 改为 5，运行 `make sync`，等几秒再试。此时三次请求都应命中蓝版。将数值恢复到 20，重新同步。这一步不会改变蓝版和绿版容器。

> 任何调用者都能自己设置这个请求头。这里用它选择版本。真正的访问权限需要独立的身份验证和授权策略。

## 按权重分配流量

```bash
make split
```

脚本向 `/split` 连发 20 次请求，按响应中的 `Name` 计数。这里使用了 Traefik 的加权服务 `rollout`。

```yaml
rollout:
  weighted:
    services:
      - {name: blue, weight: 4}
      - {name: green, weight: 1}
```

绿版份额为 `1 ÷ (4 + 1) = 20%`。权重 80 和 20 也会给出相同的目标比例。在 CI 实测的 `make test`（50 次采样）中得到：

```text
  /split 共 50 次，blue 40，green 10
✓ 两个版本均收到流量，分布符合预期
```

短窗口中有其他请求、多个网关副本或后端状态变化时，计数可能不同。规则按请求分流，同一个用户的连续请求可以落到不同版本。

**动手改流量**　将上面蓝版权重从 4 改为 1，运行 `make sync`，等几秒后重复 `make split`。预期接近 10 比 10。再访问 `/api/orders`，确认它仍按请求头选择版本。把权重恢复为 4，重新同步，再运行 `make test`。测试按照默认配置验收。

## 为什么第二个请求是 429

```bash
for i in 1 2; do
  curl --noproxy '*' -sS -D - -o /dev/null -H 'Host: shop.localhost' \
    http://127.0.0.1:18080/limited | grep -Ei '^(HTTP/|Retry-After:)'
done
make logs
```

`slow-down` 的 `average: 1`、`period: 1s` 表示每 1 秒补充一个令牌。`burst: 1` 表示最多储存一个令牌。令牌桶起初有余量时，第一个请求成功，紧接着的请求被拒绝。看 `Retry-After` 并等待约 1 秒后重试。刚运行过 `make test` 时第一个请求也可能已被限流。

本实验用单个网关实例的本地计数。扩成多个副本后，不能把每个副本的本地限额直接当成全局配额。

<details>
<summary>自测 · 给 /split 加 X-Preview: green，会全部进入绿版吗？</summary>

不会。`preview` 还要求路径属于 `/api`，因此 `/split` 仍然使用权重规则。把请求头去掉后再次抽样，观察比例。

</details>

完成后执行 `make down`，或者直接进入下一节。

**延伸阅读**　[Traefik HTTP 服务与加权调度](https://doc.traefik.io/traefik/reference/routing-configuration/http/load-balancing/service/) · [RateLimit](https://doc.traefik.io/traefik/reference/routing-configuration/http/middlewares/ratelimit/)
