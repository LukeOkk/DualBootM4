#!/bin/zsh
set -euo pipefail

ROOT="$(cd "$(dirname "$0")" && pwd)"
APP="$ROOT/construida/DualBootM4.app"
MACOS="$APP/Contents/MacOS"
RESOURCES="$APP/Contents/Resources"

cd "$ROOT"
mkdir -p "$ROOT/.build/ModuleCache"
BUILD_OPTIONS=(
  -c release
  --arch arm64
  --disable-sandbox
  --cache-path "$ROOT/.build/cache"
  --config-path "$ROOT/.build/config"
  --security-path "$ROOT/.build/security"
  --manifest-cache local
  --disable-index-store
  -debug-info-format none
)
SWIFT_MODULE_CACHE_PATH="$ROOT/.build/ModuleCache" \
CLANG_MODULE_CACHE_PATH="$ROOT/.build/ModuleCache" \
swift build "${BUILD_OPTIONS[@]}" \
  -Xswiftc -file-prefix-map -Xswiftc "$ROOT=." \
  -Xswiftc -debug-prefix-map -Xswiftc "$ROOT=."

BIN_DIR="$(SWIFT_MODULE_CACHE_PATH="$ROOT/.build/ModuleCache" CLANG_MODULE_CACHE_PATH="$ROOT/.build/ModuleCache" swift build --show-bin-path "${BUILD_OPTIONS[@]}")"
BIN="$BIN_DIR/DualBootM4"
if [[ ! -x "$BIN" ]]; then
  echo "No se encontró el ejecutable compilado: $BIN" >&2
  exit 1
fi

mkdir -p "$ROOT/construida"
if [[ -e "$APP" ]]; then
  rm -rf "$APP"
fi
mkdir -p "$MACOS" "$RESOURCES"
ditto "$BIN" "$MACOS/DualBootM4"
cp "$ROOT/Recursos/Info.plist" "$APP/Contents/Info.plist"
SWIFT_MODULE_CACHE_PATH="$ROOT/.build/ModuleCache" \
CLANG_MODULE_CACHE_PATH="$ROOT/.build/ModuleCache" \
swift "$ROOT/Recursos/hacer-icono.swift" "$RESOURCES/DualBootM4.icns"
if [[ -d "$ROOT/motor" ]]; then
  ditto "$ROOT/motor" "$RESOURCES/motor"
fi
if [[ -n "${DBM_GPU_ZIP:-}" ]]; then
  mkdir -p "$RESOURCES/motor/descargas"
  cp "$DBM_GPU_ZIP" "$RESOURCES/motor/descargas/AppleAgxWddm-g16r-0.2.2.41-win-arm64.zip"
fi

strip -S -x "$MACOS/DualBootM4"
codesign --force --deep -s - --options runtime --entitlements "$ROOT/Recursos/DualBootM4.entitlements" "$APP"
codesign --verify --deep --strict --verbose=2 "$APP"
echo "Aplicación creada y firma verificada: $APP"
