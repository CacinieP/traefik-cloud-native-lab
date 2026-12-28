#!/usr/bin/env bash
# 在本仓库创建的 kind 内生成独立的故障路由。不会修改 shop 路由。
set -euo pipefail
cd "$(dirname "$0")/.."
export KUBECONFIG="$PWD/.lab/kubeconfig"
[[ -s .lab/cluster ]] || { echo '请先运行 make k8s-up。' >&2; exit 1; }
scripts/kind.sh create
k=(kubectl -n edge-lab)
route=httproute/lab-missing
inspect_ref() {
  "${k[@]}" wait "$route" --timeout=45s \
    --for="jsonpath={.status.parents[0].conditions[?(@.type==\"ResolvedRefs\")].status}=$1"
  "${k[@]}" get "$route" -o 'jsonpath={range .status.parents[0].conditions[*]}{.type}{"="}{.status}{"  "}{.reason}{"\n"}{end}'
}
"${k[@]}" create -f labs/kubernetes/drill/missing.yaml
trap '"${k[@]}" delete "$route" --ignore-not-found --timeout=30s' EXIT
trap 'exit 130' INT TERM
echo '1. 引用 shop-missing，观察 Accepted 和 ResolvedRefs'
inspect_ref False
echo '2. 将后端改为已存在的 shop-green'
"${k[@]}" patch "$route" --type=json \
  -p='[{"op":"replace","path":"/spec/rules/0/backendRefs/0/name","value":"shop-green"}]'
inspect_ref True
echo '3. 引用已恢复，删除这条临时路由'
