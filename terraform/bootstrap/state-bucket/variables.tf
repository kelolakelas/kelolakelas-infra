variable "project_id" {
  description = "GCP project ID that hosts the Terraform state bucket."
  type        = string
}

variable "region" {
  description = "GCP region for the state bucket."
  type        = string
  default     = "asia-southeast2"
}

variable "bucket_name" {
  description = "Globally unique GCS bucket name for Terraform remote state."
  type        = string
}

variable "dev_budget_state_writers" {
  description = "IAM members allowed to write Terraform state for dev-budget (e.g. serviceAccount:...)."
  type        = list(string)
  default     = []
}

variable "staging_state_writers" {
  description = "IAM members allowed to write Terraform state for staging (e.g. serviceAccount:...)."
  type        = list(string)
  default     = []
}

variable "production_state_writers" {
  description = "IAM members allowed to write Terraform state for production."
  type        = list(string)
  default     = []
}

variable "state_readers" {
  description = "IAM members granted read-only access to the state bucket for auditing."
  type        = list(string)
  default     = []
}

variable "noncurrent_retention_days" {
  description = "Days to retain noncurrent Terraform state object versions before deletion."
  type        = number
  default     = 90
}

variable "noncurrent_versions_to_keep" {
  description = "Minimum number of newer state object versions retained alongside the live object."
  type        = number
  default     = 10
}
