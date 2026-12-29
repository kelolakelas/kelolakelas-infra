variable "project_id" {
  description = "GCP project ID for production (kept separate from staging)."
  type        = string
}

variable "region" {
  description = "GCP region."
  type        = string
  default     = "asia-southeast2"
}

variable "node_locations" {
  description = "Multi-zone node locations for production HA."
  type        = list(string)
  default     = ["asia-southeast2-a", "asia-southeast2-b", "asia-southeast2-c"]
}

variable "node_machine_type" {
  description = "Machine type for production nodes."
  type        = string
  default     = "e2-standard-4"
}

variable "node_min_count_per_zone" {
  description = "Minimum nodes per zone in production."
  type        = number
  default     = 1
}

variable "node_max_count_per_zone" {
  description = "Maximum nodes per zone in production."
  type        = number
  default     = 4
}

variable "master_authorized_networks" {
  description = "CIDRs permitted to reach the production GKE API server."
  type = list(object({
    cidr_block   = string
    display_name = string
  }))
  default = []
}

variable "k8s_namespace" {
  description = "Kubernetes namespace for production workloads."
  type        = string
  default     = "kelolakelas-prod"
}

variable "api_hostname" {
  description = "Public HTTPS/WSS API hostname for production (leave empty until domain is assigned)."
  type        = string
  default     = ""
}

variable "dns_zone_name" {
  description = "Optional Cloud DNS managed zone name for automatic production DNS records."
  type        = string
  default     = ""
}
