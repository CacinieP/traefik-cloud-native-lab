# 07 · 为 QA 增加一条目录预览路由

[首页](../README.md) · [上一节](06-discovery.md) · [排障速查](troubleshooting.md)

**需求**　测试人员希望提前查看新版目录。保持现有订单路由不变，在两个环境都实现下列行为。可以只做 Compose 部分。这里的 `X-Team` 只用于演示匹配，不能用来证明访问者的身份。

| Host | 请求路径 | X-Team | 预期 |
| --- | --- | --- | --- |
| `shop.localhost` | `/catalog?p=7` | `qa` | 绿版收到 `/inventory?p=7` |
| `shop.localhost` | `/catalog` | 缺少或值为 `QA` | 404 |
| `shop.localhost` | `/catalog/private` | `qa` | 404 |
| `other.localhost` | `/catalog` | `qa` | 404 |
| `shop.localhost` | `/api/orders` | `qa` | 蓝版仍收到 `/orders` |

## 先看到失败，再实现

```bash
make up
python3 tests/challenge.py 18080
```

第一次应该在第一项失败。完成后，六项都要通过。测试只读 HTTP 响应，能在 [源码](../tests/challenge.py) 中查看验收条件。

- **Compose**　在 `labs/compose/dynamic/catalog.yaml` 新增一个 Router 和一个改写路径的 Middleware。复用现有服务 `green`。执行 `make sync`，等几秒再测试。
- **Gateway API**　先执行 `make k8s-up`，在另一个终端执行 `make k8s-forward`。将新 HTTPRoute 保存为 `.lab/catalog-route.yaml`，指定命名空间 `edge-lab` 和父网关 `shop`，然后运行下列命令。

```bash
kubectl --kubeconfig .lab/kubeconfig apply -f .lab/catalog-route.yaml
kubectl --kubeconfig .lab/kubeconfig -n edge-lab describe httproute catalog
python3 tests/challenge.py 18090
```

<details>
<summary>提示 · 哪些条件需要同时满足？</summary>

路径要精确匹配，避免把子路径也暴露出去。Gateway API 中把 `path` 和 `headers` 写在同一个 `matches` 元素内，多个元素之间是“或”。把路径改成另一个完整路径时，选择 `ReplacePath` 或 `ReplaceFullPath`。

</details>

<details>
<summary>参考答案与验证命令</summary>

对照 [File Provider 参考配置](../labs/challenge/catalog-file.yaml) 和 [HTTPRoute 参考配置](../labs/challenge/catalog-route.yaml)。在没有创建自己答案的干净环境里，可以直接加载参考答案。

```bash
cp -n labs/challenge/catalog-file.yaml labs/compose/dynamic/catalog.yaml
make sync
# 等待配置生效
python3 tests/challenge.py 18080
make test

kubectl --kubeconfig .lab/kubeconfig create -f labs/challenge/catalog-route.yaml
# 等待 HTTPRoute 的 ResolvedRefs 为 True，保持端口转发开启
python3 tests/challenge.py 18090
make k8s-test
```

</details>

## 回滚也是验收的一部分

将新加的 `catalog.yaml` 移出动态配置目录，保留自己的答案。下列清理命令只在相应环境做过练习时执行。

```bash
mv -i labs/compose/dynamic/catalog.yaml .lab/catalog-answer.yaml
make down && make up
make test

kubectl --kubeconfig .lab/kubeconfig -n edge-lab delete httproute catalog
make k8s-test
```

再向 `/catalog?p=7` 发送带 `X-Team: qa` 的请求，确认恢复为 404，原订单业务仍能访问。结束端口转发后运行 `make k8s-down` 和 `make down`。
