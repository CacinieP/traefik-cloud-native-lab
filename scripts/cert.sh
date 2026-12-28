#!/usr/bin/env bash
# 自签证书只交给本次 curl，不改宿主机信任库。
set -euo pipefail
cd "$(dirname "$0")/.."
umask 077
mkdir -p .lab/tls
cd .lab/tls
if [[ -s shop.key && -s shop.crt ]] && openssl x509 -in shop.crt -checkend 86400 -noout >/dev/null 2>&1; then
  exit 0
fi
tmp=$(mktemp -d tmp.XXXXXXXX)
trap 'rm -rf "$tmp"' EXIT
cat > "$tmp/config" <<'CONF'
[req]
prompt = no
distinguished_name = subject
x509_extensions = server
[subject]
CN = shop.localhost
[server]
subjectAltName = DNS:shop.localhost
basicConstraints = critical,CA:FALSE
keyUsage = critical,digitalSignature,keyEncipherment
extendedKeyUsage = serverAuth
CONF
openssl req -x509 -newkey rsa:2048 -nodes -days 14 -sha256 \
  -config "$tmp/config" -keyout "$tmp/shop.key" -out "$tmp/shop.crt" 2>"$tmp/log" || {
  cat "$tmp/log" >&2
  exit 1
}
mv "$tmp/shop.key" shop.key
mv "$tmp/shop.crt" shop.crt
echo '已生成本地证书 .lab/tls/shop.crt（14 天）。若网关已运行，请执行 docker compose restart traefik。'
