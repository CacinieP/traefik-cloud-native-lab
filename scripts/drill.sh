#!/usr/bin/env bash
# 只在本实验的 Compose 项目内暂停绿版，并在退出时恢复。
set -euo pipefail
cd "$(dirname "$0")/.."
dc=scripts/compose.sh
url=http://127.0.0.1:18080/api/orders
probe() {
  curl -q --noproxy '*' -sS --max-time 10 -H 'Host: shop.localhost' "$@" "$url"
}
green() {
  probe -H 'X-Preview: green' | grep '^Name: green'
}
restore() {
  echo '启动 green 并等待请求恢复……'
  "$dc" start green
  for _ in {1..20}; do
    if green; then return 0; fi
    sleep 0.5
  done
  echo '未确认恢复，请执行 make up 并检查日志。' >&2
  return 1
}

[[ -n $("$dc" ps -q --status running green) ]] || { echo '请先运行 make up。' >&2; exit 1; }
echo '1. 检查绿版初始状态'
green
trap restore EXIT
trap 'exit 130' INT TERM
"$dc" stop -t 2 green
echo '2. 同一路径，默认请求仍成功'
probe | grep '^Name: blue'
code=$(probe -H 'X-Preview: green' -o /dev/null -w '%{http_code}')
echo "3. 预览请求命中路由，但上游不可达，HTTP $code"
case "$code" in
  502|504) ;;
  *) echo "意外状态码 $code，请检查 make logs。" >&2; exit 1 ;;
esac
trap - EXIT
restore
echo '4. 绿版已恢复。用 make logs 对比这几次请求。'
