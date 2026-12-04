#!/bin/sh
set -eu
python -m recromancer.db.migrate
bundle="$(python -c 'from recromancer.ingest_cli import ledgerline_dir; print(ledgerline_dir())')"
python -m recromancer.ingest_cli "$bundle"
exec uvicorn recromancer.bootstrap:app_factory --factory --host 0.0.0.0 --port 8000
