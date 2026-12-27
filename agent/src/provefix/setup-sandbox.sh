#!/usr/bin/env bash
# Prepares a throwaway GitHub runner: a locked-down user, a disk with a size limit, and a firewall for that user.
set -euo pipefail
PROXY_PORT=${1:?proxy port}
DISK_MB=${2:-5120}
ROOT=/srv/provefix

command -v bwrap >/dev/null || { apt-get update -qq && apt-get install -y -qq bubblewrap >/dev/null; }
id pfsandbox >/dev/null 2>&1 || useradd --system --no-create-home --home-dir /nonexistent --shell /usr/sbin/nologin pfsandbox

if ! mountpoint -q "$ROOT"; then
  mkdir -p "$ROOT"
  truncate -s "${DISK_MB}M" /var/tmp/provefix.img
  mkfs.ext4 -q -F /var/tmp/provefix.img
  mount -o loop,nosuid,nodev /var/tmp/provefix.img "$ROOT"
fi
rm -rf --one-file-system "$ROOT/env" "$ROOT/base" "$ROOT/runs"
install -d -m 700 -o pfsandbox -g pfsandbox "$ROOT/env" "$ROOT/base" "$ROOT/runs"
chmod 755 "$ROOT"
# Many tests start a small server on "localhost". Without this file, the sandbox does not know that name.
echo "127.0.0.1 localhost" >"$ROOT/hosts"

# This user reaches one local port, where Provefix's proxy lets package registries through. Nothing else.
for tool in iptables ip6tables; do
  $tool -C OUTPUT -m owner --uid-owner pfsandbox -j REJECT 2>/dev/null || $tool -I OUTPUT -m owner --uid-owner pfsandbox -j REJECT
done
iptables -C OUTPUT -m owner --uid-owner pfsandbox -d 127.0.0.1 -p tcp --dport "$PROXY_PORT" -j ACCEPT 2>/dev/null ||
  iptables -I OUTPUT -m owner --uid-owner pfsandbox -d 127.0.0.1 -p tcp --dport "$PROXY_PORT" -j ACCEPT
