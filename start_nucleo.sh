#!/usr/bin/env bash
# Núcleo de D.A.R.K. en Linux, gemelo de start_nucleo.bat: conversación en API
# primero (Groq) y el modelo local de respaldo. Rutas relativas al script.
#
# El venv vive en la raíz del proyecto (.venv). Si el repositorio es compartido
# con Windows (WSL sobre /mnt/c), ese .venv es el de Windows: apunta DARK_VENV a
# un venv de Linux, por ejemplo  DARK_VENV=~/dark-venv ./start_nucleo.sh
set -euo pipefail
RAIZ="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VENV="${DARK_VENV:-$RAIZ/.venv}"
if [ ! -x "$VENV/bin/python" ]; then
  echo "No encontré un Python de Linux en $VENV/bin/python." >&2
  echo "Crea uno con:  uv venv \"$VENV\" --python 3.12 && VIRTUAL_ENV=\"$VENV\" uv pip install -r dark_python/requirements-core.txt" >&2
  exit 1
fi
cd "$RAIZ/dark_python"
export DARK_LLM_PROVIDER=conmutado
exec "$VENV/bin/python" -m nucleo.dark_nucleo
