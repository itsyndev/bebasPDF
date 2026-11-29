#!/usr/bin/env bash
# Buat installer BebasPDF (.dmg) di macOS. Jalankan di Terminal: bash build_macos.sh
# Butuh Python 3.10+ (https://www.python.org/downloads/macos/ atau: brew install python)
set -euo pipefail
cd "$(dirname "$0")"
python3 -m venv .venv-build
source .venv-build/bin/activate
pip install --upgrade pip
pip install -r requirements-dev.txt
python packaging/make_icons.py
pyinstaller packaging/bebaspdf.spec --noconfirm
bash packaging/macos/build_dmg.sh
open release
