PYTHON ?= python3.9
NPM ?= npm
VENV := .venv/bin/python
CONFIG ?= config.yml
TARGET_DB ?=
DB_ARG = $(if $(TARGET_DB),--target-db "$(TARGET_DB)")
SOURCE ?= storage/legacy-sample.sqlite
EXTRA_RULES ?= 0
SOURCE_ZONE ?=
REPORTS_DIR ?=
REPORT_DIR ?=
LEGACY_FILES = $(if $(REPORTS_DIR),--reports-dir "$(REPORTS_DIR)") $(if $(REPORT_DIR),--report-dir "$(REPORT_DIR)")

.PHONY: all check-python check-venv venv backend frontend executable package-backend \
        test test-backend test-frontend run clean lint init-db migrate check-db

all: executable

check-python:
	@"$(PYTHON)" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 9, 10) else "需要 Python 3.9.10 或以上版本")'

check-venv: check-python
	@if test -e .venv; then \
		test -f .venv/pyvenv.cfg && "$(VENV)" -c 'import sys; sys.exit(0 if sys.prefix != sys.base_prefix and sys.version_info >= (3, 9, 10) else 1)' && "$(VENV)" -m pip --version >/dev/null || \
		{ echo '.venv 不完整或版本不相容。請先將其移至備份位置，再執行 make venv PYTHON=/path/to/python3.9。' >&2; exit 1; }; \
	fi

venv: check-venv
	@if ! test -f .venv/pyvenv.cfg; then \
		"$(PYTHON)" -c 'import ensurepip' || { echo '建立 .venv 需要 ensurepip 和 venv 支援。' >&2; exit 1; }; \
		"$(PYTHON)" -m venv .venv; \
	fi

backend: .venv/.installed

.venv/.installed: backend/requirements.txt | venv
	"$(VENV)" -m pip install -r "$<"
	"$(VENV)" -m pip check
	touch "$@"

frontend/node_modules/.installed: frontend/package.json frontend/package-lock.json
	cd frontend && "$(NPM)" ci --include=dev --no-audit --no-fund
	touch "$@"

frontend: frontend/node_modules/.installed
	cd frontend && "$(NPM)" run build

executable: frontend
executable package-backend: backend
	@"$(VENV)" -c 'import platform, sys, PyInstaller; print("Python %s (%s), PyInstaller %s" % (platform.python_version(), sys.executable, PyInstaller.__version__))'
	bash scripts/package.sh --onefile

test: test-backend test-frontend

test-backend: backend
	"$(VENV)" -m pytest -q

test-frontend: backend frontend
	cd frontend && "$(NPM)" test

lint: backend frontend/node_modules/.installed
	"$(VENV)" -m ruff check backend scripts/import_revision.py
	"$(VENV)" -m ruff format --check backend scripts/import_revision.py
	cd frontend && "$(NPM)" run lint

run: backend frontend
	"$(VENV)" backend/run.py serve --config "$(CONFIG)" $(DB_ARG)

init-db migrate check-db: backend
	"$(VENV)" backend/run.py $@ --config "$(CONFIG)" $(DB_ARG)

.PHONY: legacy-sample legacy-check legacy-import legacy-verify
legacy-sample: backend
	"$(VENV)" backend/run.py $@ --source "$(SOURCE)" --extra-rules "$(EXTRA_RULES)"

legacy-check: backend
	"$(VENV)" backend/run.py $@ --source "$(SOURCE)" $(LEGACY_FILES)

legacy-import legacy-verify: backend
	@test -n "$(TARGET_DB)" || { echo "請以 TARGET_DB 指定獨立的 Legacy 試跑庫。"; exit 2; }
	"$(VENV)" backend/run.py $@ --config "$(CONFIG)" --target-db "$(TARGET_DB)" --source "$(SOURCE)" \
		$(if $(SOURCE_ZONE),--source-zone "$(SOURCE_ZONE)") $(LEGACY_FILES)

clean:
	rm -rf frontend/dist backend/build/pyinstaller
	rm -f backend/dist/DRM_Revision
