#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
source scripts/environment.sh
exec "$RTL_ENGINE_PYTHON" -m scripts.release_cli "$@"
