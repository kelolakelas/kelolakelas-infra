variable "project_id" {
  description = "GCP project ID for staging."
  type        = string
}

variable "region" {
  description = "GCP region."
  type        = string
  default     = "asia-southeast2"
}

variable "node_locations" {
  description = "Zones for the staging GKE Standard node pool."
  type        = list(string)
  default     = ["asia-southeast2-a"]
}

variable "node_machine_type" {
  description = "Machine type for staging nodes."
  type        = string
  default     = "e2-standard-4"
}

variable "node_min_count_per_zone" {
  description = "Minimum nodes per zone in staging."
  type        = number
  default     = 1
}

variable "node_max_count_per_zone" {
  description = "Maximum nodes per zone in staging."
  type        = number
  default     = 3
}

variable "master_authorized_networks" {
  description = "CIDRs permitted to reach the staging GKE API server."
  type = list(object({
    cidr_block   = string
    display_name = string
  }))
  default = []
}

variable "k8s_namespace" {
  description = "Kubernetes namespace for staging workloads."
  type        = string
  default     = "kelolakelas-staging"
}

variable "api_hostname" {
  description = "Public HTTPS/WSS API hostname for staging (leave empty until domain is assigned)."
  type        = string
  default     = ""
}

variable "dns_zone_name" {
  description = "Optional Cloud DNS managed zone name for automatic staging DNS records."
  type        = string
  default     = ""
}
