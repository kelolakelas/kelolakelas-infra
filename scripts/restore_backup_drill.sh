#!/usr/bin/env bash
# Isolated Cloud SQL PITR/backup restore drill helper (KEL-298).
# Defaults to --dry-run; pass --execute only with an approved GCP project & backup timestamp.
set -euo pipefail

PROJECT_ID="${GCP_PROJECT_ID:-<production-project-id>}"
SOURCE_INSTANCE="${CLOUDSQL_SOURCE_INSTANCE:-kelolakelas-production-pg}"
TARGET_INSTANCE="${CLOUDSQL_DRILL_INSTANCE:-kelolakelas-production-pg-drill-$(date -u +%Y%m%d%H%M)}"
POINT_IN_TIME="${RESTORE_POINT_IN_TIME:-}"
EXECUTE=false

for arg in "$@"; do
  case "$arg" in
    --execute) EXECUTE=true ;;
    --dry-run) EXECUTE=false ;;
    *) echo "Unknown flag: $arg" >&2; exit 2 ;;
  esac
done

CLONE_CMD=(
  gcloud sql instances clone "$SOURCE_INSTANCE" "$TARGET_INSTANCE"
  --project="$PROJECT_ID"
)
if [ -n "$POINT_IN_TIME" ]; then
  CLONE_CMD+=(--point-in-time="$POINT_IN_TIME")
fi

echo "=== Isolated Cloud SQL Restore Drill Plan ==="
echo "Source instance : $SOURCE_INSTANCE"
echo "Target instance : $TARGET_INSTANCE"
echo "Point in time   : ${POINT_IN_TIME:-latest}"
echo "Clone command   : ${CLONE_CMD[*]}"
echo
echo "Verification SQL to run against each restored DB (via Cloud SQL Auth Proxy):"
for db in kelolakelas_identity kelolakelas_academic kelolakelas_billing kelolakelas_chat; do
  echo "  [$db] SELECT version, dirty FROM public.schema_migrations;"
done
echo
echo "Record measured metrics:"
echo "  - RTO (minutes from clone start to 4-DB verification complete)"
echo "  - RPO (seconds between target timestamp and latest committed row)"
echo
echo "Cleanup command after verification:"
echo "  gcloud sql instances delete $TARGET_INSTANCE --project=$PROJECT_ID"

if [ "$EXECUTE" = "true" ]; then
  if [ "$PROJECT_ID" = "<production-project-id>" ]; then
    echo "ERROR: set GCP_PROJECT_ID before passing --execute" >&2
    exit 1
  fi
  START_TS="$(date +%s)"
  "${CLONE_CMD[@]}"
  END_TS="$(date +%s)"
  echo "Clone completed in $((END_TS - START_TS))s. Proceed with 4-DB consistency checks and delete $TARGET_INSTANCE when finished."
else
  echo "(Dry-run mode: no GCP API calls executed.)"
fi
