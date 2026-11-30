#!/bin/bash
set -euo pipefail

# Script: Download KhulnaSoft Parse Binary
# Description: Downloads the latest pre-compiled parse binary for your platform
# Usage: ./scripts/download_parse.sh [version]

SCRIPT_DIR="$(dirname "${BASH_SOURCE[0]}")"
cd "$SCRIPT_DIR/.."

if ! command -v curl &> /dev/null; then
    echo "ERROR: curl is required but not installed"
    exit 1
fi

# Detect platform asset suffix
OS="$(uname -s | tr '[:upper:]' '[:lower:]')"
ARCH="$(uname -m)"
case "$ARCH" in
    x86_64|amd64) ARCH="amd64" ;;
    arm64|aarch64) ARCH="arm64" ;;
    *) echo "ERROR: Unsupported architecture: $ARCH"; exit 1 ;;
esac
case "$OS" in
    linux|darwin) ;;
    *) echo "ERROR: Unsupported OS: $OS (only linux and darwin are supported)"; exit 1 ;;
esac

ASSET="parse-${OS}-${ARCH}.gz"
FALLBACK_ASSET="parse.gz"

VERSION="${1:-v0.0.17}"
BASE_URL="https://github.com/khulnasoft/khulnasoft-parse/releases/download/$VERSION"

echo "Downloading parse binary..."
echo "Version: $VERSION"
echo "Platform: $OS/$ARCH"

rm -f parse.gz parse parse.sha256

# Prefer the platform-specific asset; fall back to the legacy generic asset.
if curl -fsLo parse.gz "$BASE_URL/$ASSET" 2>/dev/null; then
    echo "Using platform asset: $ASSET"
elif curl -fsLo parse.gz "$BASE_URL/$FALLBACK_ASSET"; then
    echo "Platform asset not found; using legacy asset: $FALLBACK_ASSET"
    if [ "$OS" != "linux" ] || [ "$ARCH" != "amd64" ]; then
        echo "WARNING: legacy asset is a linux/amd64 build and will not run on $OS/$ARCH"
    fi
else
    echo "ERROR: Failed to download parse binary version $VERSION"
    exit 1
fi

# Verify checksum if the release publishes one.
if curl -fsLo parse.sha256 "$BASE_URL/parse.sha256" 2>/dev/null; then
    EXPECTED="$(awk '{print $1}' parse.sha256 | head -1)"
    if command -v shasum &> /dev/null; then
        ACTUAL="$(shasum -a 256 parse.gz | awk '{print $1}')"
    elif command -v sha256sum &> /dev/null; then
        ACTUAL="$(sha256sum parse.gz | awk '{print $1}')"
    else
        ACTUAL=""
    fi
    if [ -n "$ACTUAL" ] && [ "$ACTUAL" != "$EXPECTED" ]; then
        echo "ERROR: checksum mismatch for parse.gz (expected $EXPECTED, got $ACTUAL)"
        rm -f parse.gz parse.sha256
        exit 1
    fi
    echo "Checksum verified."
    rm -f parse.sha256
else
    echo "WARNING: no published checksum found; binary integrity is unverified"
fi

if ! gzip -d parse.gz; then
    echo "ERROR: Failed to extract parse binary"
    rm -f parse.gz parse
    exit 1
fi

if ! chmod +x parse; then
    echo "ERROR: Failed to make parse executable"
    exit 1
fi

echo "Successfully downloaded parse binary ($VERSION)"
echo "Run './parse -help' to see available options"
