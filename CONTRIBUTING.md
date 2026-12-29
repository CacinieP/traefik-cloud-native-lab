# 贡献指南

[返回实验室](README.md)

欢迎补充能复现的实验、修正文档或报告配置在不同平台上的差异。新增实验请说明目标、前提、操作、可观察的成功与失败结果，以及如何恢复原状。

## 改动后怎样检查

在仓库根目录执行。`make check` 需要 Git、Bash、Make、Docker Compose v2.24.4+、shellcheck、kubectl、Node.js 20+ 和 Python 3.9+。它会渲染配置，不会创建实验集群。

```bash
make check
git diff --check
```

改到哪个环境，就在对应环境做一次端到端验证。

```bash
make up
make test
make metrics
make metrics-test
make drill
make down
```

```bash
make k8s-up
make k8s-test
make k8s-drill
make k8s-down
```

[CI](.github/workflows/labs.yml) 分别运行 bind 与 copy 两种 Compose 模式、独立的 Docker 服务发现实验、kind 上的 Gateway API 验证，并检查第 07 节的两份参考答案和动态更新后的 HTTPS 访问。不要把需要读取 Docker 套接字的选修实验放入普通启动流程。在 Linux 上复现时请使用独立、可丢弃的实验环境。

## 让代码和教材一起更新

- 修改路径、请求头或默认权重时，同时更新 [File Provider](labs/compose/dynamic/routes.yaml)、[HTTPRoute](labs/kubernetes/route.yaml)、[端到端测试](tests/smoke.py) 和 [离线练习页](playground/index.html) 中相关的部分。`python3 tests/check.py` 会直接从 `routes.yaml` 与 `route.yaml` 解析优先级、前缀、响应头、权重和限流参数，校验它们与练习页引擎及 [第 02 节文档](docs/02-delivery.md) 是否一致。保留两套环境的已知差异说明。
- 修改 Helm Chart 或 Gateway API 版本时，从上游索引或发行页独立核对 SHA-256，更新 [下载脚本](scripts/kubernetes.sh) 和 [版本表](docs/00-setup.md)，再用新集群验收。`.github/dependabot.yml` 自动跟踪 GitHub Actions 和 Compose 镜像，kind / Helm Chart / Gateway API 仍需手工核对校验和后升级。
- 新例子默认只监听本机。避免把真实域名、令牌、私钥、原始日志、个人目录或集群凭据写进配置、截图和提交历史。
- 如果报告故障，请给出组件版本、最小复现步骤和脱敏后的结果。[排障速查](docs/troubleshooting.md) 列出了常用观察点。
