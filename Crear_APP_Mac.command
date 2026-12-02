#!/bin/bash
set -e
cd "$(dirname "$0")"

if ! command -v python3 >/dev/null 2>&1; then
  echo "[!] No se detecto Python 3. Instalalo desde https://www.python.org/downloads/macos/"
  read -p "Presiona Enter para cerrar..."
  exit 1
fi

python3 -c "import tkinter" >/dev/null 2>&1 || {
  echo "[!] Falta Tkinter. Si usas Homebrew ejecuta: brew install python-tk"
  read -p "Presiona Enter para cerrar..."
  exit 1
}

echo "1. Preparando entorno virtual local (.venv)..."
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip pyinstaller

echo "2. Generando icono .icns nativo para macOS..."
rm -rf icon.iconset
mkdir -p icon.iconset
sips -z 16 16     icon.png --out icon.iconset/icon_16x16.png >/dev/null
sips -z 32 32     icon.png --out icon.iconset/icon_16x16@2x.png >/dev/null
sips -z 32 32     icon.png --out icon.iconset/icon_32x32.png >/dev/null
sips -z 64 64     icon.png --out icon.iconset/icon_32x32@2x.png >/dev/null
sips -z 128 128   icon.png --out icon.iconset/icon_128x128.png >/dev/null
sips -z 256 256   icon.png --out icon.iconset/icon_128x128@2x.png >/dev/null
sips -z 256 256   icon.png --out icon.iconset/icon_256x256.png >/dev/null
sips -z 512 512   icon.png --out icon.iconset/icon_256x256@2x.png >/dev/null
iconutil -c icns icon.iconset -o icon.icns
rm -rf icon.iconset

echo "3. Compilando VideoRemixPool_Mailer.app para Mac Intel (x86_64)..."
pyinstaller --noconfirm --windowed \
  --target-arch x86_64 \
  --icon=icon.icns \
  --add-data "icon.png:." \
  --name VideoRemixPool_Mailer \
  app.py

echo ""
echo "================================================================"
echo "LISTO! Tu app quedo en: dist/VideoRemixPool_Mailer.app"
echo "Puedes arrastrarla a tu carpeta Aplicaciones."
echo "================================================================"
read -p "Presiona Enter para cerrar..."
