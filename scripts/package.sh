#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
if [[ ! -f frontend/dist/index.html ]]; then
  echo "請先執行 make frontend 產生前端靜態檔。" >&2
  exit 1
fi
case "${1:-}" in
  --onefile) work=backend/build/pyinstaller; output=backend/dist ;;
  --onedir) work=build; output="${DRM_DIST_DIR:-dist}" ;;
  *) echo "Usage: $0 --onefile|--onedir" >&2; exit 2 ;;
esac
mkdir -p "$work" "$output"
.venv/bin/python -m PyInstaller --noconfirm --clean "$1" --name DRM_Revision \
  --specpath "$work" --workpath "$work/work" --distpath "$output" \
  --add-data "$PWD/frontend/dist:frontend/dist" \
  --add-data "$PWD/backend/app/legacy/baseline.sql:app/legacy" \
  --add-data "$PWD/backend/migrations:migrations" \
  --hidden-import sqlalchemy.dialects.mysql.pymysql --hidden-import pymysql --hidden-import ijson.backends.yajl2_c \
  --hidden-import uvicorn.logging --hidden-import uvicorn.loops.asyncio \
  --hidden-import uvicorn.protocols.http.h11_impl --hidden-import uvicorn.lifespan.on \
  --hidden-import uvicorn.protocols.websockets.auto \
  --exclude-module pytest --exclude-module tkinter backend/run.py
