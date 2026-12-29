variable "project_id" {
  description = "GCP project ID for dev-budget."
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
  description = "Machine type for dev-budget Spot node."
  type        = string
  default     = "e2-standard-2"
}

variable "node_disk_size_gb" {
  description = "Boot disk size (GB) per node."
  type        = number
  default     = 30
}

variable "node_spot" {
  description = "Use Spot VMs to keep monthly compute under $20."
  type        = bool
  default     = true
}

variable "enable_private_nodes" {
  description = "Keep false to avoid Cloud NAT charges (~$4.67/month); set true if private nodes are required."
  type        = bool
  default     = false
}

variable "master_authorized_networks" {
  description = "CIDRs permitted to reach the dev-budget GKE API server."
  type = list(object({
    cidr_block   = string
    display_name = string
  }))
  default = []
}

variable "k8s_namespace" {
  description = "Kubernetes namespace for dev-budget workloads."
  type        = string
  default     = "kelolakelas-dev"
}
