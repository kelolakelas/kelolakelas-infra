variable "project_id" {
  description = "GCP project ID for production."
  type        = string
}

variable "region" {
  description = "GCP region."
  type        = string
  default     = "asia-southeast2"
}

variable "cluster_zone" {
  description = "Single GCP zone for GKE Zonal Free Tier control plane ($0/month for 1 zonal cluster per billing account)."
  type        = string
  default     = "asia-southeast2-a"
}

variable "node_machine_type" {
  description = "Machine type for the production node pool (budget profile)."
  type        = string
  default     = "e2-standard-2"
}

variable "node_disk_size_gb" {
  description = "Boot disk size (GB) per node."
  type        = number
  default     = 30
}

variable "node_spot" {
  description = "Use Spot VMs in the initial budget profile (switch to false when hardening per KEL-312)."
  type        = bool
  default     = true
}

variable "node_min_count_per_zone" {
  description = "Minimum nodes per zone in production."
  type        = number
  default     = 1
}

variable "node_max_count_per_zone" {
  description = "Maximum nodes per zone in production."
  type        = number
  default     = 1
}

variable "enable_private_nodes" {
  description = "Keep false in the initial budget profile to avoid Cloud NAT charges; set true when scaling."
  type        = bool
  default     = false
}

variable "deletion_protection" {
  description = "Enable GKE cluster deletion protection (set true when hardening per KEL-312)."
  type        = bool
  default     = false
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
