# Terraform State Bucket Bootstrap

Provisions the versioned GCS bucket used as the remote Terraform backend for
`dev-budget`, `staging`, and `production` in `asia-southeast2`.

## Safeguards

- Uniform bucket-level access enabled; public access prevention set to `enforced`.
- Object versioning enabled; noncurrent versions retained for at least 90 days (and last 10 versions).
- `force_destroy = false` and `lifecycle.prevent_destroy = true`.
- IAM conditions isolate `dev-budget` writers to `kelolakelas/dev-budget/`, staging writers to `kelolakelas/staging/`, and production writers to `kelolakelas/production/`.

## Initial Bootstrap

```bash
cd terraform/bootstrap/state-bucket
cp terraform.tfvars.example terraform.tfvars
# Edit terraform.tfvars with real values (never commit terraform.tfvars).
terraform init
terraform plan
terraform apply
```

## State Locking & Recovery

GCS provides built-in object-generation locking (`*.tflock`). If a crashed run
leaves a stale lock after confirming no other operator/CI job is running:

```bash
terraform force-unlock <LOCK_ID>
```

To recover a previous state version:

```bash
gcloud storage ls --all-versions "gs://<BUCKET>/kelolakelas/staging/default.tfstate"
gcloud storage cp "gs://<BUCKET>/kelolakelas/staging/default.tfstate#<GENERATION>" recovered.tfstate
gcloud storage cp recovered.tfstate "gs://<BUCKET>/kelolakelas/staging/default.tfstate"
```
