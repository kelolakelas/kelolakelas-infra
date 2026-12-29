resource "google_storage_bucket" "tfstate" {
  name                        = var.bucket_name
  project                     = var.project_id
  location                    = var.region
  storage_class               = "STANDARD"
  uniform_bucket_level_access = true
  public_access_prevention    = "enforced"
  force_destroy               = false

  versioning {
    enabled = true
  }

  lifecycle_rule {
    action {
      type = "Delete"
    }
    condition {
      days_since_noncurrent_time = var.noncurrent_retention_days
      num_newer_versions         = var.noncurrent_versions_to_keep
    }
  }

  lifecycle {
    prevent_destroy = true
  }
}

# Restrict dev-budget writers to the dev-budget/ state prefix using IAM Conditions.
resource "google_storage_bucket_iam_member" "dev_budget_writers" {
  for_each = toset(var.dev_budget_state_writers)

  bucket = google_storage_bucket.tfstate.name
  role   = "roles/storage.objectUser"
  member = each.value

  condition {
    title       = "dev-budget-state-prefix-only"
    description = "Allow Terraform state lock/read/write only under kelolakelas/dev-budget/."
    expression  = "resource.name.startsWith(\"projects/_/buckets/${google_storage_bucket.tfstate.name}/objects/kelolakelas/dev-budget/\")"
  }
}

# Restrict staging writers to the staging/ state prefix using IAM Conditions.
resource "google_storage_bucket_iam_member" "staging_writers" {
  for_each = toset(var.staging_state_writers)

  bucket = google_storage_bucket.tfstate.name
  role   = "roles/storage.objectUser"
  member = each.value

  condition {
    title       = "staging-state-prefix-only"
    description = "Allow Terraform state lock/read/write only under kelolakelas/staging/."
    expression  = "resource.name.startsWith(\"projects/_/buckets/${google_storage_bucket.tfstate.name}/objects/kelolakelas/staging/\")"
  }
}

# Restrict production writers to the production/ state prefix using IAM Conditions.
resource "google_storage_bucket_iam_member" "production_writers" {
  for_each = toset(var.production_state_writers)

  bucket = google_storage_bucket.tfstate.name
  role   = "roles/storage.objectUser"
  member = each.value

  condition {
    title       = "production-state-prefix-only"
    description = "Allow Terraform state lock/read/write only under kelolakelas/production/."
    expression  = "resource.name.startsWith(\"projects/_/buckets/${google_storage_bucket.tfstate.name}/objects/kelolakelas/production/\")"
  }
}

# Bucket metadata read access required by GCS backend operations.
resource "google_storage_bucket_iam_member" "bucket_viewers" {
  for_each = setunion(
    toset(var.dev_budget_state_writers),
    toset(var.staging_state_writers),
    toset(var.production_state_writers),
    toset(var.state_readers),
  )

  bucket = google_storage_bucket.tfstate.name
  role   = "roles/storage.legacyBucketReader"
  member = each.value
}

resource "google_storage_bucket_iam_member" "state_readers" {
  for_each = toset(var.state_readers)

  bucket = google_storage_bucket.tfstate.name
  role   = "roles/storage.objectViewer"
  member = each.value
}
