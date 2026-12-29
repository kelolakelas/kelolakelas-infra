# Capacity, Resilience & Cost Model (`KEL-297`)

Region: **`asia-southeast2` (Jakarta)** · Mode: **GKE Standard**

> **Estimate only — no live load test has been executed yet.** Recalibrate replicas, Cloud SQL tier, and `max_connections` after running `ops/loadtest/load_profile.py` against live staging.

## Baseline Monthly On-Demand Estimate (USD)

Run `python3 -B scripts/capacity_model.py` for machine-readable output:

| Component | `dev-budget` (credit <= \$40/mo) | Staging | Production (3-zone HA) |
| --- | ---: | ---: | ---: |
| GKE control plane fee | Zonal free tier (~\$0) | Regional (~\$73) | Regional (~\$73) |
| Compute nodes | 1× `e2-standard-2` Spot + 30 GB disk (~\$18) | 1× `e2-standard-4` (~\$117) | 3× `e2-standard-4` (~\$351) |
| PostgreSQL 17 | External Neon free tier (\$0) | Cloud SQL `db-custom-2-7680` Zonal (~\$135) | Cloud SQL `db-custom-4-15360` Regional HA (~\$490) |
| Redis 7.2 | External Upstash free tier (\$0) | Memorystore Basic 1 GB (~\$48) | Memorystore Standard HA 2 GB (~\$190) |
| Ingress / NAT / External IP | Cloudflare Tunnel (\$0) + 1 public IPv4 (~\$3.7) | Cloud NAT + Regional External Gateway LB (~\$45) | Cloud NAT + Regional External Gateway LB (~\$45) |
| Artifact Registry + Secret Manager (+ logs) | ~\$5 | ~\$10 | ~\$10 |
| **Total estimated baseline** | **~\$26.7/month** | **~\$428/month** | **~\$1,159/month** |

## Worst-Case PostgreSQL Connection Budget

Validated automatically in CI by `scripts/validate_pool_budget.py`:

- **Staging**: 774 worst-case connections vs `max_connections = 1200` (426 headroom).
- **Production**: 1,074 worst-case connections vs `max_connections = 2000` (926 headroom).

> Recommended future application improvement: make `max_connections` configurable via env var across Identity, Academic, and Billing Rust services (currently compiled at `100` each; Chat is fixed at `16`).

## Live Fault-Injection Checklist (Run in Wave 7 Slot #2)

1. Temporarily block Cloud SQL connectivity on a single Chat/Academic pod → confirm `/health` stays `200`, `/ready` returns `503`, and recovers automatically without restart.
2. Temporarily interrupt Memorystore Redis → confirm Gateway/Identity `/ready` reports `degraded` (`200`) and recovers.
3. Send bursts from two distinct client IPs through Gateway HTTPS → confirm rate limits isolate per client IP and spoofed `X-Forwarded-For` prefixes are ignored.
4. Export pod logs during checks and run `python3 -B ops/loadtest/resilience_checks.py <exported.log>`.
