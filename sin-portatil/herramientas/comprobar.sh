#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
export PATH="$PWD/../.venv/bin:/opt/homebrew/opt/rustup/bin:$HOME/.cargo/bin:/opt/homebrew/bin:$PATH"
export AURA_DISPEXT_ADOPT_CORE="$PWD/../extendido/Glass/drivers/AppleDisplayExt/AppleDisplayExtAdoptCore.h"
export MU_DIR="$PWD/../../mu"
export AURA_SOURCE="$PWD/aura"
export PYTHONDONTWRITEBYTECODE=1
export USB4_SCRIPTS="$(mktemp -d)"
export USB4_ADT="$USB4_SCRIPTS/datos-usb4-adt.json"
trap 'python -c "from pathlib import Path; import os; p=Path(os.environ[\"USB4_SCRIPTS\"]); [f.unlink() for f in p.iterdir() if f.is_file()]; p.rmdir()"' EXIT
umask 077
cp ../../publicado/scripts/usb4/usb4_p*.py "$USB4_SCRIPTS/"
python ../datos.py
cd aura
python -m pytest -p no:cacheprovider -rs -q --tb=short tests/python/{test_dcp_adopt_record,test_j773g_usb4,test_j773g_gpu,test_tps6598x_command,test_windows_audio_j773g_profile,test_windows_j773g_standalone_winboot,test_windows_t8132_quirks,test_wdt_arm,test_wdt_boot_window,test_windows_j773g_prev_attempt,test_windows_t8132_hv_init,test_windows_j773g_winboot,test_windows_j773g_typec_launch,test_windows_t8132_typec,test_j773g_stage1,test_trial_esp}.py
