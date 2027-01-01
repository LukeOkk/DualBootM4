#!/bin/bash
set -euo pipefail
export PATH="/opt/homebrew/opt/rustup/bin:$HOME/.cargo/bin:/opt/homebrew/bin:$PATH"
cd "$(dirname "$0")/aura"
opts=(USE_CLANG=1 WINDOWS=1 WINDOWS_BOARD=j773g ESP_STAGE2=1 CHAINLOADING=1 RELEASE=1 TOOLCHAIN=/opt/homebrew/opt/llvm/bin/ LLDDIR=/opt/homebrew/opt/lld/bin/)
make "${opts[@]}" build-cfg
make "${opts[@]}" -j6 build/aura.bin
