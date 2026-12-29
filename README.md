# kelolakelas-infra

Private infrastructure-as-code repository for deploying the five KelolaKelas Rust backend servers (`kel-gateway`, `identity-server`, `academic-server`, `billing-server`, `chat-server`) and the `kel-db` PostgreSQL migration/seed CLI to Google Kubernetes Engine (**GKE Standard**, `asia-southeast2`).

## Scope & Guardrails

- **No Go binaries** are built, packaged, or deployed here.
- **No secret values, credentials, database dumps, or real GCP project IDs** are committed to this repository.
- Terraform state is separated for `staging` and `production` in a versioned GCS bucket.
- Only `kel-gateway` (port `8000`) is exposed publicly via GKE Gateway API (HTTPS/WSS). All other services remain `ClusterIP`.
- Changes merge to `main` via pull request only after the required `gate` CI check passes.

## Directory Layout (planned across Waves 1–7)

- `terraform/` — Bootstrap GCS state bucket, GKE Standard foundation, Cloud SQL, Memorystore Redis, Secret Manager shells, and ingress resources.
- `k8s/` — Kustomize base manifests (namespace, ServiceAccounts, ConfigMaps, SecretProviderClasses, Cloud SQL Auth Proxy native sidecar, NetworkPolicies, Deployments, Services, Jobs, Gateway API) and `staging`/`production` overlays.
- `releases/` — Immutable `@sha256:` digest release manifests.
- `ops/` — E2E verification, WebSocket rollout, load testing, resilience checks, and capacity/cost modeling harnesses.
- `scripts/` — Validation, release orchestration, rollback, DB role bootstrap, and backup restore drill scripts.
- `tests/` — Offline unit/mock tests executed in CI.
