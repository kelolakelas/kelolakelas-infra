locals {
  workload_services = {
    gateway     = { ksa = "kel-gateway", gsa = "kel-gateway" }
    identity    = { ksa = "kel-identity", gsa = "kel-identity" }
    academic    = { ksa = "kel-academic", gsa = "kel-academic" }
    billing     = { ksa = "kel-billing", gsa = "kel-billing" }
    chat        = { ksa = "kel-chat", gsa = "kel-chat" }
    db_migrator = { ksa = "kel-db-migrator", gsa = "kel-db-migrator" }
  }

  db_client_services = toset(["identity", "academic", "billing", "chat", "db_migrator"])
  env_short          = var.environment == "production" ? "prod" : (var.environment == "staging" ? "stg" : "dev")
}

# Dedicated least-privilege node service account (never default Compute SA).
resource "google_service_account" "gke_nodes" {
  account_id   = "kel-${var.environment}-gke-nodes"
  display_name = "GKE node pool SA (${var.environment})"
  project      = var.project_id
}

resource "google_project_iam_member" "gke_nodes_roles" {
  for_each = toset([
    "roles/logging.logWriter",
    "roles/monitoring.metricWriter",
    "roles/monitoring.viewer",
    "roles/stackdriver.resourceMetadata.writer",
  ])

  project = var.project_id
  role    = each.value
  member  = "serviceAccount:${google_service_account.gke_nodes.email}"
}

resource "google_artifact_registry_repository_iam_member" "gke_nodes_pull" {
  project    = var.project_id
  location   = google_artifact_registry_repository.backend.location
  repository = google_artifact_registry_repository.backend.repository_id
  role       = "roles/artifactregistry.reader"
  member     = "serviceAccount:${google_service_account.gke_nodes.email}"
}

# Workload GSAs + Workload Identity binding to Kubernetes ServiceAccounts.
resource "google_service_account" "workloads" {
  for_each = local.workload_services

  account_id   = "${each.value.gsa}-${local.env_short}"
  display_name = "KelolaKelas ${each.key} workload (${var.environment})"
  project      = var.project_id
}

resource "google_service_account_iam_member" "workload_identity" {
  for_each = local.workload_services

  service_account_id = google_service_account.workloads[each.key].name
  role               = "roles/iam.workloadIdentityUser"
  member             = "serviceAccount:${var.project_id}.svc.id.goog[${var.k8s_namespace}/${each.value.ksa}]"

  depends_on = [google_container_cluster.primary]
}

# Only DB-backed services and the migrator Job may connect via Cloud SQL Auth Proxy.
resource "google_project_iam_member" "cloudsql_client" {
  for_each = var.enable_cloudsql_client_iam ? local.db_client_services : toset([])

  project = var.project_id
  role    = "roles/cloudsql.client"
  member  = "serviceAccount:${google_service_account.workloads[each.key].email}"
}

# Workload Identity Federation (GitHub OIDC -> GCP).
resource "google_iam_workload_identity_pool" "github" {
  count = var.create_wif_pool ? 1 : 0

  project                   = var.project_id
  workload_identity_pool_id = "github-actions-${var.environment}"
  display_name              = "GitHub Actions (${var.environment})"
  description               = "OIDC pool for KelolaKelas CI image publishing and deployments"

  depends_on = [google_project_service.apis]
}

resource "google_iam_workload_identity_pool_provider" "github" {
  count = var.create_wif_pool ? 1 : 0

  project                            = var.project_id
  workload_identity_pool_id          = google_iam_workload_identity_pool.github[0].workload_identity_pool_id
  workload_identity_pool_provider_id = "github-oidc"
  display_name                       = "GitHub OIDC"

  attribute_mapping = {
    "google.subject"             = "assertion.sub"
    "attribute.actor"            = "assertion.actor"
    "attribute.repository"       = "assertion.repository"
    "attribute.repository_owner" = "assertion.repository_owner"
    "attribute.ref"              = "assertion.ref"
  }

  attribute_condition = "assertion.repository_owner == '${var.github_owner}'"

  oidc {
    issuer_uri = "https://token.actions.githubusercontent.com"
  }
}

# CI Image Publisher GSA — strictly Artifact Registry writer on the backend repo.
resource "google_service_account" "ci_image_publisher" {
  account_id   = "ci-img-pub-${local.env_short}"
  display_name = "CI Artifact Registry image publisher (${var.environment})"
  project      = var.project_id
}

resource "google_artifact_registry_repository_iam_member" "ci_image_publisher_writer" {
  project    = var.project_id
  location   = google_artifact_registry_repository.backend.location
  repository = google_artifact_registry_repository.backend.repository_id
  role       = "roles/artifactregistry.writer"
  member     = "serviceAccount:${google_service_account.ci_image_publisher.email}"
}

resource "google_service_account_iam_member" "ci_image_publisher_wif" {
  for_each = var.create_wif_pool ? toset(var.image_publisher_repositories) : toset([])

  service_account_id = google_service_account.ci_image_publisher.name
  role               = "roles/iam.workloadIdentityUser"
  member             = "principalSet://iam.googleapis.com/${google_iam_workload_identity_pool.github[0].name}/attribute.repository/${each.value}"
}

# CI Deployer GSA — restricted to staging deployments (never auto-bound for production).
resource "google_service_account" "ci_deployer" {
  count = var.environment == "staging" ? 1 : 0

  account_id   = "ci-staging-deployer"
  display_name = "CI staging GKE deployer"
  project      = var.project_id
}

resource "google_project_iam_member" "ci_deployer_gke" {
  count = var.environment == "staging" ? 1 : 0

  project = var.project_id
  role    = "roles/container.developer"
  member  = "serviceAccount:${google_service_account.ci_deployer[0].email}"
}

resource "google_service_account_iam_member" "ci_deployer_wif" {
  count = var.environment == "staging" && var.create_wif_pool ? 1 : 0

  service_account_id = google_service_account.ci_deployer[0].name
  role               = "roles/iam.workloadIdentityUser"
  member             = "principalSet://iam.googleapis.com/${google_iam_workload_identity_pool.github[0].name}/attribute.repository/${var.deployer_repository}"
}
