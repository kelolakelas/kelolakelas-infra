locals {
  name_prefix = "kelolakelas-${var.environment}"

  databases = [
    "kelolakelas_identity",
    "kelolakelas_academic",
    "kelolakelas_billing",
    "kelolakelas_chat",
  ]

  runtime_db_users = [
    "identity_app",
    "academic_app",
    "billing_app",
    "chat_app",
  ]

  migrator_db_users = [
    "identity_migrator",
    "academic_migrator",
    "billing_migrator",
    "chat_migrator",
  ]

  # Secret Manager shells ONLY — values are populated and rotated outside Terraform.
  secret_access = {
    "jwt-secret"                  = ["gateway", "identity", "academic", "billing", "chat"]
    "internal-service-credential" = ["academic", "billing", "chat"]
    "redis-auth"                  = ["gateway", "identity"]
    "platform-factor-key"         = ["identity"]
    "resend-api-key"              = ["identity", "academic", "billing"]
    "google-maps-api-key"         = ["identity"]
    "duitku-api-key"              = ["billing"]
    "duitku-merchant-code"        = ["billing"]
    "identity-db-runtime"         = ["identity"]
    "academic-db-runtime"         = ["academic"]
    "billing-db-runtime"          = ["billing"]
    "chat-db-runtime"             = ["chat"]
    "identity-db-migrator"        = ["db_migrator"]
    "academic-db-migrator"        = ["db_migrator"]
    "billing-db-migrator"         = ["db_migrator"]
    "chat-db-migrator"            = ["db_migrator"]
  }

  secret_iam_bindings = flatten([
    for secret_name, services in local.secret_access : [
      for service in services : {
        key         = "${secret_name}:${service}"
        secret_name = secret_name
        service     = service
      }
    ]
  ])
}

# Cloud SQL PostgreSQL (private IP only, encrypted-only, PITR, deletion protection).
resource "google_sql_database_instance" "postgres" {
  count = var.enable_cloud_sql ? 1 : 0

  name                = "${local.name_prefix}-pg"
  project             = var.project_id
  region              = var.region
  database_version    = var.db_version
  deletion_protection = var.deletion_protection

  settings {
    tier                        = var.db_tier
    availability_type           = var.db_availability_type
    disk_type                   = "PD_SSD"
    disk_size                   = var.db_disk_size_gb
    disk_autoresize             = true
    disk_autoresize_limit       = 100
    deletion_protection_enabled = var.deletion_protection

    ip_configuration {
      ipv4_enabled                                  = false
      private_network                               = var.vpc_id
      ssl_mode                                      = "ENCRYPTED_ONLY"
      enable_private_path_for_google_cloud_services = true
    }

    backup_configuration {
      enabled                        = true
      start_time                     = "19:00" # 02:00 WIB
      point_in_time_recovery_enabled = true
      transaction_log_retention_days = var.transaction_log_retention_days

      backup_retention_settings {
        retained_backups = var.backup_retention_days
        retention_unit   = "COUNT"
      }
    }

    maintenance_window {
      day          = 7  # Sunday
      hour         = 20 # 03:00 WIB
      update_track = "stable"
    }

    database_flags {
      name  = "max_connections"
      value = tostring(var.db_max_connections)
    }

    database_flags {
      name  = "cloudsql.iam_authentication"
      value = "on"
    }

    database_flags {
      name  = "log_connections"
      value = "on"
    }

    insights_config {
      query_insights_enabled  = true
      record_application_tags = true
      record_client_address   = false
    }
  }

  lifecycle {
    prevent_destroy = true
  }
}

resource "google_sql_database" "services" {
  for_each = var.enable_cloud_sql ? toset(local.databases) : toset([])

  name     = each.value
  project  = var.project_id
  instance = google_sql_database_instance.postgres[0].name

  lifecycle {
    prevent_destroy = true
  }
}

# Memorystore Redis (private VPC via Private Service Access, AUTH + in-transit TLS).
resource "google_redis_instance" "cache" {
  count = var.enable_memorystore_redis ? 1 : 0

  name                    = "${local.name_prefix}-redis"
  project                 = var.project_id
  region                  = var.region
  tier                    = var.redis_tier
  memory_size_gb          = var.redis_memory_size_gb
  redis_version           = var.redis_version
  authorized_network      = var.vpc_id
  connect_mode            = "PRIVATE_SERVICE_ACCESS"
  auth_enabled            = true
  transit_encryption_mode = "SERVER_AUTHENTICATION"
  display_name            = "KelolaKelas ${var.environment} Redis"

  lifecycle {
    prevent_destroy = true
  }
}

# Secret Manager secret shells ONLY (zero secret values managed in Terraform).
resource "google_secret_manager_secret" "shells" {
  for_each = local.secret_access

  project   = var.project_id
  secret_id = "${var.environment}-${each.key}"

  replication {
    user_managed {
      replicas {
        location = var.region
      }
    }
  }

  labels = {
    environment = var.environment
    managed-by  = "terraform"
  }
}

resource "google_secret_manager_secret_iam_member" "accessors" {
  for_each = { for b in local.secret_iam_bindings : b.key => b }

  project   = var.project_id
  secret_id = google_secret_manager_secret.shells[each.value.secret_name].secret_id
  role      = "roles/secretmanager.secretAccessor"
  member    = "serviceAccount:${var.workload_sa_emails[each.value.service]}"
}

# Optional least-privilege rotation IAM for the identity control plane (never project-wide owner).
resource "google_secret_manager_secret_iam_member" "rotation_version_adder" {
  for_each = var.enable_secret_rotation_iam ? local.secret_access : {}

  project   = var.project_id
  secret_id = google_secret_manager_secret.shells[each.key].secret_id
  role      = "roles/secretmanager.secretVersionAdder"
  member    = "serviceAccount:${var.workload_sa_emails["identity"]}"
}

resource "google_secret_manager_secret_iam_member" "rotation_version_manager" {
  for_each = var.enable_secret_rotation_iam ? local.secret_access : {}

  project   = var.project_id
  secret_id = google_secret_manager_secret.shells[each.key].secret_id
  role      = "roles/secretmanager.secretVersionManager"
  member    = "serviceAccount:${var.workload_sa_emails["identity"]}"
}
