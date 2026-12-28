#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
if [[ "${1:-}" != "--offline" ]]; then
  (cd frontend && npm ci --no-audit --no-fund)
fi
(cd frontend && npm run lint && npm run build)
output="${DRM_DIST_DIR:-dist}"
bash scripts/package.sh --onedir
cp config.example.yml "$output/DRM_Revision/"
cp scripts/start.tcsh "$output/DRM_Revision/"
cp samples/DRM.Diff.CPreport samples/DRM.Next.CPreport "$output/DRM_Revision/"
cp samples/DRM.Reports.json samples/Demo.ChangeSet.json scripts/import_revision.py "$output/DRM_Revision/"
tar -C "$output" -czf "$output/DRM_Revision-linux-x86_64.tar.gz" DRM_Revision
