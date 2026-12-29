.DEFAULT_GOAL := help
SHELL := /bin/bash
.SHELLFLAGS := -eu -o pipefail -c

.PHONY: help up test split sync metrics metrics-test logs drill down check \
        k8s-up k8s-status k8s-test k8s-forward k8s-drill k8s-down \
        k8s-crd-up k8s-crd-status k8s-crd-test k8s-crd-down

help:
	@printf '%s\n' \
	  'Traefik 云原生实验室   ·   所有命令均在仓库根目录运行' \
	  '' \
	  '  make up            启动 Compose，生成本机证书' \
	  '  make test          验证路由、分流、TLS、限流和管理入口' \
	  '  make split         统计 20 个分流请求' \
	  '  make sync          同步 copy 模式下的动态路由' \
	  '  make metrics       启动 Prometheus（含基础实验）' \
	  '  make metrics-test  确认指标已采入 Prometheus' \
	  '  make logs          查看最近 25 条网关日志的关键字段' \
	  '  make drill         暂停绿版，检验故障并自动恢复' \
	  '  make down          移除本实验的 Compose 容器和数据卷' \
	  '' \
	  '  make k8s-up        创建独立 kind 集群并部署 Gateway API' \
	  '  make k8s-status    查看网关、路由、后端与引用状态' \
	  '  make k8s-test      临时转发端口并运行 HTTP 测试' \
	  '  make k8s-forward   将网关转发到 127.0.0.1:18090，Ctrl+C 结束' \
	  '  make k8s-drill     观察并修复临时路由的错误后端引用' \
	  '  make k8s-down      删除本副本创建的 kind 实验集群' \
	  '  make k8s-crd-up    在现有集群启用 Traefik CRD（IngressRoute / Middleware）' \
	  '  make k8s-crd-status 查看 IngressRoute 与 Middleware 状态' \
	  '  make k8s-crd-test  验证 Traefik CRD 路由、前缀头、权重与限流' \
	  '  make k8s-crd-down  清理 CRD 示例并恢复为仅启用 Gateway API' \
	  '  make check         验证脚本、Compose、Kustomize、练习页与文档链接'

up metrics sync down:
	@scripts/compose.sh $@

test:
	@python3 tests/smoke.py compose

split:
	@python3 tests/smoke.py split

metrics-test:
	@python3 tests/smoke.py metrics

logs:
	@set -o pipefail; scripts/compose.sh logs --tail 25 --no-log-prefix traefik | python3 scripts/access-log.py

drill:
	@scripts/drill.sh

k8s-up k8s-test k8s-status k8s-forward k8s-down k8s-crd-up k8s-crd-status k8s-crd-test k8s-crd-down:
	@scripts/kubernetes.sh $(patsubst k8s-%,%,$@)

k8s-drill:
	@scripts/k8s-drill.sh

check:
	@for script in scripts/*.sh; do bash -n "$$script" || exit 1; done
	@shellcheck scripts/*.sh
	@MODE=bind scripts/compose.sh --profile metrics config --quiet
	@MODE=copy scripts/compose.sh --profile metrics --profile tools config --quiet
	@docker compose -f labs/discovery/compose.yaml config --quiet
	@docker compose -f labs/middlewares/compose.yaml config --quiet
	@kubectl kustomize labs/kubernetes >/dev/null
	@kubectl kustomize labs/kubernetes-crd >/dev/null
	@node tests/playground.mjs
	@python3 tests/check.py
