# Production E2E & WebSocket Rollout Verification (`KEL-296`)

Run against the single `production` environment (`kelolakelas-prod` / `https://api.kelolakelas.com`).

## Commands

```bash
export STAGING_BASE_URL="https://api.kelolakelas.com"
export STAGING_CREATOR_TOKEN="<ephemeral-creator-jwt>"
export STAGING_TEACHER_TOKEN="<ephemeral-teacher-jwt>"
python3 -B ops/verification/e2e_production.py

# During pod replacement/rollout of chat or workers:
python3 -B ops/verification/ws_rollout_check.py --namespace kelolakelas-prod
```

## Optional Duitku Sandbox Replay Check (Deprecated / Deferred)

Deferred pending payment gateway replacement. The verification suite passes cleanly without Duitku env vars. When still needed temporarily, provide `DUITKU_MERCHANT_CODE`, `DUITKU_API_KEY`, `STAGING_REPLAY_ORDER_ID`, and `STAGING_REPLAY_AMOUNT` only via ephemeral shell env vars or secret injection. Never commit sandbox credentials or test JWTs.
