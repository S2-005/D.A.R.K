#!/usr/bin/env bash
# Arma el candidato de D.A.R.K. para Linux x86_64 de forma repetible.
#
# Uso, en un Linux x86_64 con .NET 10 SDK (Node lo pone el propio script):
#   tools/installer/armar_linux.sh [carpeta_de_trabajo]
#
# Todo lo que se descarga o se compila va a la carpeta de trabajo (por defecto ~/dark-build-linux),
# fuera del repo: el árbol del repo no cambia.
# El resultado queda en <carpeta_de_trabajo>/candidato: dark-app-payload-candidate.zip + inventario.
set -euo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
WORK="${1:-$HOME/dark-build-linux}"
SALIDA="$WORK/candidato"

# Versiones y huellas oficiales fijadas. Cambiarlas exige revisar los avisos de licencias.
NODE_VERSION=24.22.3   # la misma que en Windows (tools/installer/node-24.22.3-input.json)
NODE_URL="https://nodejs.org/dist/v${NODE_VERSION}/node-v${NODE_VERSION}-linux-x64.tar.xz"
NODE_SHA256=4f2b175a6d53a5c617a80dba2676238a0688cef28c6da4eba35c7d844e66fcfb
PBS_TAG=20261215      # python-build-standalone: CPython 3.12.16 autónomo para Linux x86_64
PY_URL="https://github.com/astral-sh/python-build-standalone/releases/download/${PBS_TAG}/cpython-3.12.16+${PBS_TAG}-x86_64-unknown-linux-gnu-install_only.tar.gz"
PY_SHA256=bcf13b51a5db1de95ae4e72498c0d46f14dd79a7fee55b58cb7f4166687b9093

[ "$(uname -s)" = Linux ] && [ "$(uname -m)" = x86_64 ] || { echo "Este script solo corre en Linux x86_64." >&2; exit 1; }
command -v dotnet >/dev/null || { echo "Falta el .NET 10 SDK (dotnet)." >&2; exit 1; }
command -v gcc >/dev/null || { echo "Falta gcc para compilar pyaudio." >&2; exit 1; }
[ -f /usr/include/portaudio.h ] || [ -f /usr/local/include/portaudio.h ] || { echo "Falta libportaudio (cabeceras) para pyaudio: instala portaudio." >&2; exit 1; }

comprobar_sha() { echo "$2  $1" | sha256sum -c --status || { echo "La huella no coincide: $1" >&2; exit 1; }; }
descargar() { [ -f "$2" ] || { curl -fL --retry 3 -o "$2.parcial" "$1"; mv "$2.parcial" "$2"; }; }

mkdir -p "$WORK/descargas"
echo "== Fuente: $(git -C "$REPO" rev-parse --short HEAD)$(git -C "$REPO" diff --quiet HEAD -- dark_python dark_frontend dark_electron DarkManager tools/installer || echo ' (con cambios sin confirmar)')"

echo "== Node $NODE_VERSION (oficial)"
NODE_TGZ="$WORK/descargas/node-v${NODE_VERSION}-linux-x64.tar.xz"
descargar "$NODE_URL" "$NODE_TGZ"; comprobar_sha "$NODE_TGZ" "$NODE_SHA256"
rm -rf "$WORK/node"; mkdir -p "$WORK/node"
tar -xJf "$NODE_TGZ" -C "$WORK/node" --strip-components=1
export PATH="$WORK/node/bin:$PATH"

echo "== CPython 3.12.16 autónomo"
PY_TGZ="$WORK/descargas/cpython-3.12.16-linux-x64.tar.gz"
descargar "$PY_URL" "$PY_TGZ"; comprobar_sha "$PY_TGZ" "$PY_SHA256"
rm -rf "$WORK/cpython"; mkdir -p "$WORK/cpython"
tar -xzf "$PY_TGZ" -C "$WORK/cpython"
PY="$WORK/cpython/python/bin/python3"

echo "== Dependencias de Python (lock con hashes)"
rm -rf "$WORK/venv"
"$PY" -m venv "$WORK/venv"
# pyaudio no trae rueda para Linux y se compila: el CPython autónomo declara clang, así que se fuerza gcc.
CC=gcc "$WORK/venv/bin/pip" install --quiet --require-hashes -r "$REPO/dark_python/requirements-linux-x86_64.lock.txt"
SITE="$WORK/venv/lib/python3.12/site-packages"

echo "== .NET: Supervisor, Manager y TaskManager autocontenidos para linux-x64"
DOTNET_OUT="$WORK/dotnet"
rm -rf "$DOTNET_OUT"
for par in DarkManager/DarkSupervisor/DarkSupervisor.csproj:DarkSupervisor \
           DarkManager/DarkManager/DarkManager.csproj:DarkManager \
           DarkManager/DarkTaskManager/DarkTaskManager.csproj:DarkTaskManager; do
  proyecto="$REPO/${par%%:*}"; nombre="${par##*:}"
  # PathMap: sin él, la ruta de compilación (con el nombre del usuario) queda dentro de los binarios.
  dotnet publish "$proyecto" -c Release -r linux-x64 --self-contained true -o "$DOTNET_OUT/$nombre" \
    -p:DebugType=None -p:DebugSymbols=false -p:Deterministic=true -p:PathMap="$REPO=/_/" \
    -p:AllowMissingPrunePackageData=true -nologo -v q  # el SDK de Arch no trae los datos de poda de ASP.NET (NETSDK1226)
done
RUNTIME_VER=$("$PY" -c "import json,sys; print(json.load(open(sys.argv[1]))['runtimeOptions']['includedFrameworks'][0]['version'])" \
  "$DOTNET_OUT/DarkSupervisor/DarkSupervisor.runtimeconfig.json")
NUGET_RT="${NUGET_PACKAGES:-$HOME/.nuget/packages}/microsoft.netcore.app.runtime.linux-x64/$RUNTIME_VER"
[ -f "$NUGET_RT/LICENSE.TXT" ] || { echo "Falta el aviso del runtime .NET en $NUGET_RT" >&2; exit 1; }

echo "== Electron (en una copia: el árbol del repo tiene node_modules de Windows)"
rm -rf "$WORK/electron"; mkdir -p "$WORK/electron"
cp "$REPO/dark_electron/package.json" "$REPO/dark_electron/package-lock.json" "$WORK/electron/"
(cd "$WORK/electron" && npm ci --no-audit --no-fund)
# El postinstall de Electron descarga el binario; se ejecuta de forma explícita por si npm lo omitió.
[ -d "$WORK/electron/node_modules/electron/dist" ] || (cd "$WORK/electron/node_modules/electron" && node install.js)

echo "== Interfaz (en una copia, sin node_modules ni .output del repo)"
rm -rf "$WORK/frontend"; mkdir -p "$WORK/frontend"
(cd "$REPO/dark_frontend" && tar --exclude=./node_modules --exclude=./.output -cf - .) | (cd "$WORK/frontend" && tar -xf -)
# vite.config.ts lee ../config/runtime.json: la copia conserva esa posición relativa.
mkdir -p "$WORK/config" && cp "$REPO/config/runtime.json" "$WORK/config/runtime.json"
(cd "$WORK/frontend" && npm ci --no-audit --no-fund && npm run build)

echo "== Ensamblado del candidato"
rm -rf "$SALIDA"
"$PY" "$REPO/tools/installer/assemble_dark_app.py" --linux \
  --python "$WORK/cpython/python" \
  --site-packages "$SITE" \
  --dotnet "$DOTNET_OUT" \
  --dotnet-licencias "$NUGET_RT" \
  --node "$WORK/node/bin/node" \
  --node-licencia "$WORK/node/LICENSE" \
  --electron "$WORK/electron/node_modules/electron/dist" \
  --ui "$WORK/frontend/.output" \
  --salida "$SALIDA"
echo "== Listo: $SALIDA"
