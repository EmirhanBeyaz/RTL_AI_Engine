#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
source scripts/environment.sh
"$RTL_ENGINE_PYTHON" -m scripts.run_cv32e40p_state_boundary "$@"
