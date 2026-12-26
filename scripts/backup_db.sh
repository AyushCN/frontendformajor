#!/usr/bin/env bash
# Select DATABASE_URL or BACKUP_ENV + BACKUP_PROJECT. See docs/RUNBOOK.md.
set -euo pipefail
exec python3 "$(dirname "$0")/postgres_backup.py" backup "$@"
