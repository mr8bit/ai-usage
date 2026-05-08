#!/usr/bin/env bash
# Run AI Usage from source tree (no install needed).
set -euo pipefail
cd "$(dirname "$0")/.."
exec python3 -m ai_usage "$@"
