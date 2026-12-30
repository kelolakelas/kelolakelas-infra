# kelolakelas-infra

Private infrastructure-as-code repository for deploying the five KelolaKelas Rust backend servers (`kel-gateway`, `identity-server`, `academic-server`, `billing-server`, `chat-server`) and the `kel-db` PostgreSQL migration/seed CLI to Google Kubernetes Engine (**GKE Standard**, `asia-southeast2`).

## Scope & Guardrails

- **No Go binaries** are built, packaged, or deployed here.
- **No secret values, credentials, database dumps, or real GCP project IDs** are committed to this repository.
- This repository manages a **single `production` environment** using remote state under `kelolakelas/production/` in a versioned GCS bucket.
- Only `kel-gateway` (port `8000`) is exposed publicly via **Cloudflare Tunnel (`cloudflared`)**. All other services remain `ClusterIP`.
- Preserved Terraform scaling modules (`terraform/modules/data-services` and `terraform/modules/ingress`) stay validated in CI so they can be activated later when traffic and revenue justify HA scaling (see Linear **`KEL-312`**).
- Changes merge to `main` via pull request only after the required `gate` CI check passes.

## Environments

- **`production` (current budget profile, `~$26.7/month` estimate):** GKE Zonal Free Tier (`asia-southeast2-a`), 1× `e2-standard-2` Spot node (30 GB disk), public node (no Cloud NAT), Cloudflare Tunnel (`cloudflared`) instead of Regional External ALB, external PostgreSQL (Neon) and Redis (Upstash), Managed Prometheus disabled.
- **`production-ha` (reference scaling target, `~$1,159/month` estimate, deferred to `KEL-312`):** GKE Standard 3-zone HA, 3× `e2-standard-4`, Cloud SQL PG 17 regional HA (`terraform/modules/data-services`), Memorystore Redis 7.2 Standard HA 2 GB, Cloud NAT + Regional External Gateway LB (`terraform/modules/ingress`).

## Directory Layout

- `terraform/` — Bootstrap GCS state bucket, `environments/production`, and reusable `modules/{foundation,data-services,ingress}`.
- `k8s/` — Kustomize base manifests (namespace, ServiceAccounts, ConfigMaps, SecretProviderClasses, Cloud SQL Auth Proxy native sidecar, NetworkPolicies, Deployments, Services, Jobs, Gateway API) and `overlays/production`.
- `releases/` — Immutable `@sha256:` digest release manifest (`production/`).
- `ops/` — E2E verification, WebSocket rollout, load testing, resilience checks, and capacity/cost modeling harnesses.
- `scripts/` — Validation, production release/rollback orchestration, secret rotation, ConfigMap rollout, DB role bootstrap, and backup restore drill scripts.
- `tests/` — Offline unit/mock tests executed in CI.
