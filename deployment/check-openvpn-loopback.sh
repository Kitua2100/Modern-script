#!/usr/bin/env bash
# CI only: run two local peers in an isolated network namespace.
set -euo pipefail
if [[ ${CI:-} != true || $# -ne 1 || ! -d "$1/server" || ! -d "$1/client" ]]; then
    printf '%s\n' 'Run on an ephemeral CI host with the generated test PKI directory.' >&2
    exit 2
fi

pki="$(cd -- "$1" && pwd -P)"
workspace="$(mktemp -d)"
namespace=modern-ovpn-client
cleanup() {
    local pid_file
    for pid_file in "$workspace/client.pid" "$workspace/server.pid"; do
        if [[ -s "$pid_file" ]]; then
            sudo kill "$(cat "$pid_file")" 2>/dev/null || true
        fi
    done
    sudo ip netns del "$namespace" 2>/dev/null || true
    sudo ip link del modern-ovpn-s 2>/dev/null || true
    rm -rf -- "$workspace"
}
sudo ip netns add "$namespace"
trap cleanup EXIT
sudo ip link add modern-ovpn-s type veth peer name modern-ovpn-c netns "$namespace"
sudo ip address add 198.18.0.1/30 dev modern-ovpn-s
sudo ip link set modern-ovpn-s up
sudo ip -n "$namespace" address add 198.18.0.2/30 dev modern-ovpn-c
sudo ip -n "$namespace" link set modern-ovpn-c up
sudo ip -n "$namespace" link set lo up

version="$(openvpn --version | sed -n '1s/^OpenVPN \([0-9]*\.[0-9]*\.[0-9]*\).*/\1/p')"
for transport in tcp udp; do
    # Use different ports so the second run does not depend on TCP socket reuse.
    port=18194
    [[ "$transport" == tcp ]] || port=18195
    python3 deployment/render-openvpn.py --network 10.81.0.0/24 --port "$port" \
        --transport "$transport" --openvpn-version "$version" --pki-directory "$pki/server" \
        > "$workspace/server.conf"
    python3 deployment/render-openvpn-client.py --host 198.18.0.1 --port "$port" \
        --transport "$transport" --server-name modern-test-server --ca "$pki/client/ca.crt" \
        --cert "$pki/client/client.crt" --key "$pki/client/client.key" \
        --tls-crypt "$pki/client/tls-crypt.key" --output "$workspace/$transport.ovpn"

    sudo openvpn --config "$workspace/server.conf" --local 198.18.0.1 \
        --disable-dco --dev modernovpn --dev-type tun --daemon --writepid "$workspace/server.pid" \
        --log "$workspace/server.log"
    sudo ip netns exec "$namespace" openvpn --config "$workspace/$transport.ovpn" \
        --disable-dco --daemon --writepid "$workspace/client.pid" --log "$workspace/client.log"

    connected=false
    for attempt in {1..20}; do
        if sudo ip netns exec "$namespace" ping -c 1 -W 1 10.81.0.1 >/dev/null 2>&1; then
            connected=true
            break
        fi
        sleep 1
    done
    if [[ "$connected" != true ]]; then
        sudo tail -60 "$workspace/server.log" "$workspace/client.log" >&2
        exit 1
    fi
    printf '%s tunnel passed traffic\n' "$transport"
    sudo kill "$(cat "$workspace/client.pid")" "$(cat "$workspace/server.pid")"
    for attempt in {1..15}; do
        if ! ip link show modernovpn >/dev/null 2>&1 && ! sudo ip -n "$namespace" link show tun0 >/dev/null 2>&1; then
            break
        fi
        sleep 1
    done
    sudo rm -f -- "$workspace/client.pid" "$workspace/server.pid"
done
