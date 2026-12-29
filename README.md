# kelolakelas-infra

Private infrastructure-as-code repository for deploying the five KelolaKelas Rust backend servers (`kel-gateway`, `identity-server`, `academic-server`, `billing-server`, `chat-server`) and the `kel-db` PostgreSQL migration/seed CLI to Google Kubernetes Engine (**GKE Standard**, `asia-southeast2`).

## Scope & Guardrails

- **No Go binaries** are built, packaged, or deployed here.
- **No secret values, credentials, database dumps, or real GCP project IDs** are committed to this repository.
- Terraform state is separated for `dev-budget`, `staging`, and `production` in a versioned GCS bucket.
- Only `kel-gateway` (port `8000`) is exposed publicly: via **Cloudflare Tunnel (`cloudflared`)** in `dev-budget` and via **GKE Gateway API (HTTPS/WSS)** in `staging`/`production`. All other services remain `ClusterIP`.
- Changes merge to `main` via pull request only after the required `gate` CI check passes.

## Environments

- **`dev-budget`** (`~$26.7/month`, target <= `$40/month` GCP credit): GKE Zonal Free Tier (`asia-southeast2-a`), 1× `e2-standard-2` Spot node (30 GB disk), public node (no Cloud NAT), Cloudflare Tunnel (`cloudflared`) instead of Regional External ALB, external PostgreSQL (Neon) and Redis (Upstash), Managed Prometheus disabled.
- **`staging`** (`~$428/month` estimate): GKE Standard regional, 1× `e2-standard-4`, Cloud SQL PG 17 zonal, Memorystore Redis 7.2 Basic 1 GB, Cloud NAT + Regional External Gateway LB.
- **`production`** (`~$1,159/month` estimate): GKE Standard 3-zone HA, 3× `e2-standard-4`, Cloud SQL PG 17 regional HA, Memorystore Redis 7.2 Standard HA 2 GB, Cloud NAT + Regional External Gateway LB.

## Directory Layout

- `terraform/` — Bootstrap GCS state bucket, GKE Standard foundation, Cloud SQL, Memorystore Redis, Secret Manager shells, and ingress resources.
- `k8s/` — Kustomize base manifests (namespace, ServiceAccounts, ConfigMaps, SecretProviderClasses, Cloud SQL Auth Proxy native sidecar, NetworkPolicies, Deployments, Services, Jobs, Gateway API) and `dev-budget`/`staging`/`production` overlays.
- `releases/` — Immutable `@sha256:` digest release manifests (`dev-budget/`, `staging/`).
- `ops/` — E2E verification, WebSocket rollout, load testing, resilience checks, and capacity/cost modeling harnesses.
- `scripts/` — Validation, release orchestration, rollback, DB role bootstrap, and backup restore drill scripts.
- `tests/` — Offline unit/mock tests executed in CI.
