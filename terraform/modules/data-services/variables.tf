variable "project_id" {
  description = "GCP project ID."
  type        = string
}

variable "environment" {
  description = "Environment name (dev, staging, or production)."
  type        = string

  validation {
    condition     = contains(["dev", "staging", "production"], var.environment)
    error_message = "environment must be 'dev', 'staging', or 'production'."
  }
}

variable "region" {
  description = "GCP region."
  type        = string
  default     = "asia-southeast2"
}

variable "vpc_id" {
  description = "VPC network self-link/ID from foundation module."
  type        = string
}

variable "private_vpc_connection_id" {
  description = "Private Service Access connection dependency from foundation module (nullable when Cloud SQL and Memorystore are disabled)."
  type        = string
  default     = null
}

variable "workload_sa_emails" {
  description = "Map of service key (gateway, identity, academic, billing, chat, db_migrator) to GSA email."
  type        = map(string)
}

variable "db_version" {
  description = "Cloud SQL PostgreSQL major version (verified locally against PG 18.7; pin supported Cloud SQL major version)."
  type        = string
  default     = "POSTGRES_17"
}

variable "db_tier" {
  description = "Cloud SQL machine tier (e.g. db-custom-2-7680 for staging, db-custom-4-15360 for production)."
  type        = string
  default     = "db-custom-2-7680"
}

variable "db_availability_type" {
  description = "ZONAL for staging cost control, REGIONAL for production HA."
  type        = string
  default     = "ZONAL"
}

variable "db_disk_size_gb" {
  description = "Initial Cloud SQL SSD storage size (GB)."
  type        = number
  default     = 20
}

variable "db_max_connections" {
  description = "PostgreSQL max_connections sized for all Rust pools + worker + rollout surge + migrator."
  type        = number
  default     = 1200

  validation {
    condition     = var.db_max_connections >= 800
    error_message = "db_max_connections must be at least 800 to cover default Rust service pools (Identity 100, Academic 100+25, Billing 100, Chat 16) plus rollout surge and migrator."
  }
}

variable "redis_tier" {
  description = "BASIC for staging, STANDARD_HA for production."
  type        = string
  default     = "BASIC"
}

variable "redis_memory_size_gb" {
  description = "Memorystore Redis memory size (GB)."
  type        = number
  default     = 1
}

variable "redis_version" {
  description = "Memorystore Redis version."
  type        = string
  default     = "REDIS_7_2"
}

variable "deletion_protection" {
  description = "Protect Cloud SQL instance from accidental deletion."
  type        = bool
  default     = true
}

variable "backup_retention_days" {
  description = "Automated daily backup retention count."
  type        = number
  default     = 14
}

variable "transaction_log_retention_days" {
  description = "PITR transaction log retention days."
  type        = number
  default     = 7
}

variable "enable_cloud_sql" {
  description = "Provision managed Cloud SQL PostgreSQL instance (set false on dev-budget to use external/in-cluster DB)."
  type        = bool
  default     = true
}

variable "enable_memorystore_redis" {
  description = "Provision managed Memorystore Redis instance (set false on dev-budget to use external/in-cluster Redis)."
  type        = bool
  default     = true
}

variable "enable_secret_rotation_iam" {
  description = "Grant identity Workload Identity least-privilege Secret Manager version adder/manager roles scoped to app secrets."
  type        = bool
  default     = false
}
