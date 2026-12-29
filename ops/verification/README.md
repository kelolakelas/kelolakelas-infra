# Staging E2E & WebSocket Rollout Verification (`KEL-296`)

Run **first** in the Wave 7 staging slot (while the cluster is healthy and before `KEL-297` load/fault injection or `KEL-298` rollback drills).

## Commands

```bash
export STAGING_BASE_URL="https://<staging-api-hostname>"
export STAGING_CREATOR_TOKEN="<ephemeral-creator-jwt>"
export STAGING_TEACHER_TOKEN="<ephemeral-teacher-jwt>"
python3 -B ops/verification/e2e_staging.py

# During pod replacement/rollout of chat or workers:
python3 -B ops/verification/ws_rollout_check.py --namespace kelolakelas-staging
```

## Optional Duitku Sandbox Replay Check

Provide `DUITKU_MERCHANT_CODE`, `DUITKU_API_KEY`, `STAGING_REPLAY_ORDER_ID`, and `STAGING_REPLAY_AMOUNT` only via ephemeral shell env vars or secret injection. Never commit sandbox credentials or test JWTs.
