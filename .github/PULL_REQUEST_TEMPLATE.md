## 变更说明

关联 Issue：Closes #

- 改了什么、为什么改：

## 验证记录

请勾选实际执行的检查（未涉及的项可留空并说明原因）：

- [ ] `make check` 通过
- [ ] `git diff --check` 无空白或格式问题
- [ ] 若改动 Compose / 动态路由：已验证 `make up && make test`（bind / copy）
- [ ] 若改动指标或演练：已验证 `make metrics && make metrics-test && make drill`
- [ ] 若改动 Kubernetes / CRD：已验证对应集群验收命令
- [ ] 若改动路由规则、权重、优先级或限流：已同步更新对应测试、文档与 `playground/index.html`

## 安全与脱敏自查

- [ ] 未提交 `.lab/`、证书私钥、kubeconfig、真实域名或令牌
- [ ] 未把需要挂载 Docker 套接字的实验放入主实验启动流程
- [ ] 新增端口默认只绑定 `127.0.0.1`
