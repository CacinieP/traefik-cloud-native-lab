#!/usr/bin/env bash
# 所有操作限定到当前副本创建的单节点 kind 集群。
set -euo pipefail
cd "$(dirname "$0")/.."
umask 077
export KIND_EXPERIMENTAL_PROVIDER=docker
export KUBECONFIG="$PWD/.lab/kubeconfig"
cluster_file=.lab/cluster
node_image=kindest/node:v1.35.8@sha256:07b2536e30b803ed61d1677a79df6115f798ce64c80f9e22f6ed45afd09323c0

die() { echo "$*" >&2; exit 1; }

if [[ ${1:-} == create && ! -f $cluster_file ]]; then
  mkdir -p .lab
  [[ ! -e $KUBECONFIG ]] || die "发现未关联的 .lab/kubeconfig，已停止。"
  name="tcn-$(openssl rand -hex 4)"
  kind create cluster --name "$name" --image "$node_image" \
    --kubeconfig "$KUBECONFIG" --wait 180s
  id=$(docker inspect --format '{{.Id}}' "$name-control-plane")
  echo "$name $id" > "$cluster_file"
fi

if [[ ! -s $cluster_file ]]; then
  if [[ ${1:-} == delete ]]; then echo '当前目录未创建实验集群。'; exit 0; fi
  die '请先运行 make k8s-up。'
fi
read -r name id < "$cluster_file"
[[ $name =~ ^tcn-[a-f0-9]{8}$ ]] || die '实验集群标识不正确。'
current=$(docker inspect --format '{{.Id}}' "$name-control-plane") || die '请检查 Docker 上下文与实验集群状态。'
[[ $current == "$id" ]] || die '节点身份已改变，已停止。'

case ${1:-} in
  delete)
    kind delete cluster --name "$name" --kubeconfig "$KUBECONFIG"
    rm -f "$cluster_file" "$KUBECONFIG"
    ;;
  create|load)
    kind get kubeconfig --name "$name" > "$KUBECONFIG.new"
    mv "$KUBECONFIG.new" "$KUBECONFIG"
    if [[ $1 == load ]]; then
      images=(traefik:v3.8.3 traefik/whoami:v1.12.0)
      for image in "${images[@]}"; do
        docker image inspect "$image" >/dev/null 2>&1 || docker pull "$image"
      done
      # 只导出本机平台，避免 Docker 的多架构索引引用未下载的层。
      if docker image save --help | grep -q -- --platform; then
        archive=$(mktemp .lab/images.XXXXXXXX)
        trap 'rm "$archive"' EXIT
        platform=$(docker version --format '{{.Server.Os}}/{{.Server.Arch}}')
        docker image save --platform "$platform" "${images[@]}" > "$archive"
        kind load image-archive --name "$name" "$archive"
      else
        kind load docker-image --name "$name" "${images[@]}"
      fi
    fi
    ;;
  *) die "用法：$0 create|load|delete" ;;
esac
