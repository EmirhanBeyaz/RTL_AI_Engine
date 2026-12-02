#!/usr/bin/env bash
# Local process environment only; no shell profile or system package changes.
RTL_ENGINE_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
if [ -d "$RTL_ENGINE_ROOT/.tools/oss-cad-suite/bin" ]; then
  export PATH="$RTL_ENGINE_ROOT/.tools/oss-cad-suite/bin:$PATH"
fi
if [ -d "$RTL_ENGINE_ROOT/.tools/opensta/bin" ]; then
  export PATH="$RTL_ENGINE_ROOT/.tools/opensta/bin:$PATH"
fi
if [ -x "$RTL_ENGINE_ROOT/.venv/bin/python" ]; then
  RTL_ENGINE_PYTHON="$RTL_ENGINE_ROOT/.venv/bin/python"
else
  RTL_ENGINE_PYTHON="$(command -v python3)"
fi
export RTL_ENGINE_ROOT RTL_ENGINE_PYTHON
export PYTHONDONTWRITEBYTECODE=1
