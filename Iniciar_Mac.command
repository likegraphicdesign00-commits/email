#!/bin/bash
cd "$(dirname "$0")"

if ! command -v python3 >/dev/null 2>&1; then
  echo ""
  echo "[!] No se detecto Python 3 en tu Mac."
  echo "Instalalo desde https://www.python.org/downloads/macos/ (o con: brew install python python-tk)"
  echo ""
  read -p "Presiona Enter para cerrar..."
  exit 1
fi

python3 -c "import tkinter" >/dev/null 2>&1
if [ $? -ne 0 ]; then
  echo ""
  echo "[!] Tu Python actual no incluye Tkinter."
  echo "Si usas Homebrew ejecuta: brew install python-tk"
  echo "O descarga el instalador oficial desde https://www.python.org/downloads/macos/"
  echo ""
  read -p "Presiona Enter para cerrar..."
  exit 1
fi

python3 app.py
