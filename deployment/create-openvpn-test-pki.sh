#!/usr/bin/env bash
# Generate disposable OpenVPN test credentials in a new private directory.
set -euo pipefail
umask 077

if [[ $# -ne 1 || $1 == --help ]]; then
    printf '%s\n' 'Usage: bash deployment/create-openvpn-test-pki.sh NEW_DIRECTORY'
    [[ $# -eq 1 && $1 == --help ]]
    exit
fi

easy_rsa=/usr/share/easy-rsa/easyrsa
if [[ ! -x "$easy_rsa" ]] || ! command -v openvpn >/dev/null; then
    printf '%s\n' 'Install easy-rsa and openvpn on the test machine first.' >&2
    exit 1
fi

target=$1
mkdir -m 0700 -- "$target"
target="$(cd -- "$target" && pwd -P)"
if [[ "$target" == *$'\n'* ]]; then
    printf '%s\n' 'The output path must be on one line.' >&2
    exit 1
fi

# Keep the disposable CA on the machine generating the test materials.
cd -- "$target"
export EASYRSA_PKI="$target/pki"
export EASYRSA_BATCH=1
unset EASYRSA_REQ_CN
export EASYRSA_CA_EXPIRE=30
export EASYRSA_CERT_EXPIRE=7
export EASYRSA_CRL_DAYS=7
"$easy_rsa" init-pki
EASYRSA_REQ_CN=modern-test-ca "$easy_rsa" build-ca nopass
"$easy_rsa" build-server-full modern-test-server nopass
"$easy_rsa" build-client-full modern-test-client nopass
"$easy_rsa" gen-crl

version="$(openvpn --version | sed -n '1s/^OpenVPN \([0-9]*\.[0-9]*\).*/\1/p')"
case "$version" in
    2.4) openvpn --genkey --secret tls-crypt.key ;;
    [0-9]*.[0-9]*) openvpn --genkey secret tls-crypt.key ;;
    *) printf '%s\n' 'Could not determine the OpenVPN version.' >&2; exit 1 ;;
esac

install -d -m 0700 server client
install -m 0600 pki/ca.crt pki/crl.pem tls-crypt.key server/
install -m 0600 pki/issued/modern-test-server.crt server/server.crt
install -m 0600 pki/private/modern-test-server.key server/server.key
install -m 0600 pki/ca.crt tls-crypt.key client/
install -m 0600 pki/issued/modern-test-client.crt client/client.crt
install -m 0600 pki/private/modern-test-client.key client/client.key
printf 'Test credentials generated in %s\n' "$target"
