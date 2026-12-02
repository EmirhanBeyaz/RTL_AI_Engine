#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
source scripts/environment.sh
"$RTL_ENGINE_PYTHON" -m scripts.run_ppa_checks "$@"
