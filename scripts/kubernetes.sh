#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
export KUBECONFIG="$PWD/.lab/kubeconfig"
ns=edge-lab
chart=.lab/downloads/traefik-43.4.0.tgz
crds=.lab/downloads/gateway-v1.7.0.yaml

download() {
  local url=$1 file=$2 digest=$3
  mkdir -p .lab/downloads
  if [[ ! -s $file ]]; then
    curl -fsSL --retry 3 --connect-timeout 15 --max-time 120 "$url" -o "$file.part"
    mv "$file.part" "$file"
  fi
  if ! echo "$digest  $file" | shasum -a 256 -c -; then
    echo "下载校验失败，请检查来源并移走 $file 后重试。" >&2
    exit 1
  fi
}

fetch() {
  download https://github.com/kubernetes-sigs/gateway-api/releases/download/v1.7.0/standard-install.yaml \
    "$crds" 4e2602c4cbe1afbc394d86f4ac6522e1a5263b01133bba1e40a6d1a549e753a1
  download https://traefik.github.io/charts/traefik/traefik-43.4.0.tgz \
    "$chart" 5a76c662e184b27149eb920fdefe45a1cc32f8bd564fbaa5b861f5112daa9233
}

case ${1:-} in
  down) exec scripts/kind.sh delete ;;
  up)
    for tool in docker openssl kind helm kubectl curl shasum; do
      command -v "$tool" >/dev/null || { echo "请先安装 $tool。" >&2; exit 1; }
    done
    fetch
    scripts/kind.sh create
    scripts/kind.sh load
    kubectl apply --server-side -f "$crds"
    kubectl wait --for=condition=Established --timeout=90s \
      crd/gateways.gateway.networking.k8s.io crd/httproutes.gateway.networking.k8s.io
    helm upgrade --install traefik "$chart" -n "$ns" --create-namespace \
      --skip-crds -f labs/kubernetes/values.yaml --wait --timeout 4m
    kubectl apply -k labs/kubernetes
    for app in shop-blue shop-green; do
      kubectl -n "$ns" rollout status "deployment/$app" --timeout=120s
    done
    kubectl -n "$ns" wait --for=condition=Programmed gateway/shop --timeout=90s
    for condition in Accepted ResolvedRefs; do
      kubectl -n "$ns" wait --timeout=90s \
        --for="jsonpath={.status.parents[0].conditions[?(@.type==\"$condition\")].status}=True" \
        httproute/shop
    done
    echo 'Gateway 已就绪。运行 make k8s-test 自动验证，或 make k8s-forward 手动访问。'
    ;;
  forward|test|status)
    [[ -s .lab/cluster && -s $KUBECONFIG ]] || { echo '请先运行 make k8s-up。' >&2; exit 1; }
    [[ $(kubectl config current-context) == "kind-$(cut -d ' ' -f1 .lab/cluster)" ]] || exit 1
    if [[ $1 == status ]]; then
      kubectl -n "$ns" get gatewayclass,gateway,httproute,svc,pod,endpointslice
      kubectl -n "$ns" describe httproute shop
      exit
    fi
    forward=(kubectl -n "$ns" port-forward --address=127.0.0.1 svc/traefik)
    if [[ $1 == forward ]]; then exec "${forward[@]}" 18090:80; fi
    # 自动验证使用空闲随机端口，避免把另一个程序的响应当作网关结果。
    log=$(mktemp .lab/forward.XXXXXXXX)
    "${forward[@]}" :80 >"$log" 2>&1 &
    pid=$!
    trap 'kill "$pid" 2>/dev/null || true; wait "$pid" 2>/dev/null || true; rm "$log"' EXIT
    for _ in {1..60}; do
      port=$(sed -n 's/^Forwarding from 127\.0\.0\.1:\([0-9]*\) .*/\1/p' "$log")
      [[ -n $port ]] && break
      kill -0 "$pid" 2>/dev/null || break
      sleep 0.25
    done
    [[ -n $port ]] || { cat "$log" >&2; exit 1; }
    python3 tests/smoke.py k8s "$port"
    ;;
  *) echo "用法：$0 up|down|status|test|forward" >&2; exit 1 ;;
esac
