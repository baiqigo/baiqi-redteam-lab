#!/bin/sh
# Install the non-overlapping asset-intelligence additions in an existing Kali container.
# Run inside kali-tools as root; this is intentionally separate from the MCP command catalog.
set -eu

export DEBIAN_FRONTEND="${DEBIAN_FRONTEND:-noninteractive}"
BBOT_VERSION="${BBOT_VERSION:-3.0.1}"
ASNMAP_VERSION="${ASNMAP_VERSION:-v1.1.1}"
GOPROXY="${GOPROXY:-https://goproxy.cn,direct}"

apt-get update -qq
# Kali's base image can contain unpacked Python packaging metadata after an image refresh.
apt-get -f install -y
apt-get install -y --no-install-recommends gowitness arjun golang-go python3-venv ca-certificates

if [ ! -x /opt/bbot-venv/bin/bbot ] || ! /opt/bbot-venv/bin/bbot --version >/dev/null 2>&1; then
    python3 -m venv /opt/bbot-venv
    /opt/bbot-venv/bin/pip install --no-cache-dir --upgrade pip
    /opt/bbot-venv/bin/pip install --no-cache-dir "bbot==${BBOT_VERSION}"
fi
ln -sf /opt/bbot-venv/bin/bbot /usr/local/bin/bbot

if ! command -v asnmap >/dev/null 2>&1; then
    GOPROXY="$GOPROXY" GOSUMDB=off GOBIN=/usr/local/bin \
        go install "github.com/projectdiscovery/asnmap/cmd/asnmap@${ASNMAP_VERSION}"
fi

rm -rf /var/lib/apt/lists/*
printf '%s\n' 'Installed asset-intelligence additions:'
for binary in bbot gowitness arjun asnmap naabu whatweb uncover; do
    if command -v "$binary" >/dev/null 2>&1; then
        printf '  %-12s %s\n' "$binary" "$(command -v "$binary")"
    else
        printf '  %-12s MISSING\n' "$binary"
    fi
done
