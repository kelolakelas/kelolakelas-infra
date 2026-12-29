variable "project_id" {
  description = "GCP project ID."
  type        = string
}

variable "environment" {
  description = "Environment name (staging or production)."
  type        = string
}

variable "region" {
  description = "GCP region."
  type        = string
  default     = "asia-southeast2"
}

variable "api_hostname" {
  description = "Public HTTPS/WSS hostname routed to kel-gateway (e.g. api-staging.example.com). Empty skips cert/DNS creation."
  type        = string
  default     = ""
}

variable "dns_zone_name" {
  description = "Optional existing Cloud DNS managed zone name for automatic A/CNAME records."
  type        = string
  default     = ""
}
