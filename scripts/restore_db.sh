#!/usr/bin/env bash
# RESTORE_DATABASE_URL must name a fresh database. See docs/RUNBOOK.md.
set -euo pipefail
exec python3 "$(dirname "$0")/postgres_backup.py" restore "$@"
