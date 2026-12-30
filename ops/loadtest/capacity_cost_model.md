# Capacity, Resilience & Cost Model

Region: **`asia-southeast2` (Jakarta)** · Mode: **GKE Standard**

> **Estimate only — no live load test has been executed yet.** Recalibrate replicas, database tier, and `DB_MAX_CONNECTIONS` when executing future hardening/scaling (`KEL-312`).

## Baseline Monthly On-Demand Estimate (USD)

Run `python3 -B scripts/capacity_model.py` for machine-readable output:

| Component | `production` (current budget profile) | `production-ha` (reference scaling target, `KEL-312`) |
| --- | ---: | ---: |
| GKE control plane fee | Zonal free tier (~\$0) | Regional (~\$73) |
| Compute nodes | 1× `e2-standard-2` Spot + 30 GB disk (~\$18) | 3× `e2-standard-4` (~\$351) |
| PostgreSQL 17 | External Neon free tier (\$0) | Cloud SQL `db-custom-4-15360` Regional HA (~\$490) |
| Redis 7.2 | External Upstash free tier (\$0) | Memorystore Standard HA 2 GB (~\$190) |
| Ingress / NAT / External IP | Cloudflare Tunnel (\$0) + 1 public IPv4 (~\$3.7) | Cloud NAT + Regional External Gateway LB (~\$45) |
| Artifact Registry + Secret Manager (+ logs) | ~\$5 | ~\$10 |
| **Total estimated baseline** | **~\$26.7/month** | **~\$1,159/month** |

## Worst-Case PostgreSQL Connection Budget

Validated automatically in CI by `scripts/validate_pool_budget.py`:

- **`production` (external Neon):** per-service `DB_MAX_CONNECTIONS <= 20`; worst-case total `87` connections (`identity` 2×10 + `academic_api` 2×10 + `academic_worker` 1×5 + `billing_api` 2×10 + `billing_worker` 1×10 + `chat` 1×4 + 4×2 migrators = 87) vs `100` ceiling.
- **`production-ha` (Cloud SQL HA when `enable_cloud_sql = true`):** `1,074` worst-case connections vs `max_connections = 2000` (926 headroom).

## Live Fault-Injection Checklist (Run During Hardening / Scaling `KEL-312`)

1. Temporarily block database connectivity on a single Chat/Academic pod → confirm `/health` stays `200`, `/ready` returns `503`, and recovers automatically without restart.
2. Temporarily interrupt Redis → confirm Gateway/Identity `/ready` reports `degraded` (`200`) and recovers.
3. Send bursts from two distinct client IPs through Gateway HTTPS → confirm rate limits isolate per client IP and spoofed client IP headers are ignored.
4. Export pod logs during checks and run `python3 -B ops/loadtest/resilience_checks.py <exported.log>`.
