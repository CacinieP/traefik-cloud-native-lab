#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
mode=${MODE:-bind}
if [[ -z ${MODE:-} && $(uname -s) == Darwin ]]; then mode=copy; fi
LAB_UID=$(id -u)
LAB_GID=$(id -g)
export LAB_UID LAB_GID
dc=(docker compose -f compose.yaml)
case "$mode" in
  copy) dc+=(-f labs/compose/copy.yaml) ;;
  bind) ;;
  *) echo 'MODE 只能取 bind 或 copy。' >&2; exit 1 ;;
esac

sync_config() {
  scripts/cert.sh
  if [[ $mode == copy ]]; then
    # 只传入这几个明确列出的文件，避免把 kubeconfig 或其他本机状态带进容器。
    COPYFILE_DISABLE=1 tar -cf - labs/compose/traefik.yaml \
      labs/compose/dynamic/*.yaml labs/metrics/prometheus.yaml \
      .lab/tls/shop.crt .lab/tls/shop.key |
      "${dc[@]}" run --rm -T --no-deps populate
  fi
}

case ${1:-} in
  up|metrics)
    echo "Compose 文件模式：$mode"
    sync_config
    # 证书续期或启动配置改变时，让 Compose 重建网关并重新加载。
    LAB_STARTUP_ID=$(cat .lab/tls/shop.crt labs/compose/traefik.yaml | openssl dgst -sha256 | awk '{print $NF}')
    export LAB_STARTUP_ID
    if [[ $1 == metrics ]]; then dc+=(--profile metrics); fi
    "${dc[@]}" up -d --wait --wait-timeout 90
    ;;
  sync) sync_config ;;
  down) "${dc[@]}" --profile metrics down --volumes --timeout 5 ;;
  *) exec "${dc[@]}" "$@" ;;
esac
