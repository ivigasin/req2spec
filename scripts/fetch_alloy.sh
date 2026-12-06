#!/usr/bin/env bash
# Download the Alloy 6 distribution jar into vendor/alloy.jar and print its SHA-256.
set -euo pipefail
VERSION="${ALLOY_VERSION:-v6.2.0}"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
DEST="${1:-$ROOT/vendor/alloy.jar}"
mkdir -p "$(dirname "$DEST")"
curl -fsSL --retry 3 -o "$DEST" \
  "https://github.com/AlloyTools/org.alloytools.alloy/releases/download/${VERSION}/org.alloytools.alloy.dist.jar"
shasum -a 256 "$DEST"
