"""Resource paths shared by source, onedir and onefile builds."""

import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[2]
if hasattr(sys, "_MEIPASS"):
    root = Path(sys._MEIPASS)
    MIGRATIONS = root / "migrations"
    FRONTEND = root / "frontend" / "dist"
else:
    MIGRATIONS = BACKEND / "migrations"
    FRONTEND = BACKEND.parent / "frontend" / "dist"
