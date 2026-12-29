variable "project_id" {
  description = "GCP project ID for this environment."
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

variable "cluster_location" {
  description = "GKE cluster location: region for regional HA cluster, or single zone (e.g. asia-southeast2-a) for zonal Free Tier cluster. Defaults to var.region."
  type        = string
  default     = null
}

variable "region" {
  description = "Primary GCP region."
  type        = string
  default     = "asia-southeast2"
}

variable "node_locations" {
  description = "Zones in the region for GKE Standard node pools (single zone reduces staging cost; 3 zones for production HA)."
  type        = list(string)
  default     = ["asia-southeast2-a"]
}

variable "subnet_cidr" {
  description = "Primary CIDR range for GKE nodes."
  type        = string
  default     = "10.10.0.0/20"
}

variable "pods_cidr" {
  description = "Secondary CIDR range for GKE pods."
  type        = string
  default     = "10.20.0.0/14"
}

variable "services_cidr" {
  description = "Secondary CIDR range for GKE services."
  type        = string
  default     = "10.24.0.0/20"
}

variable "proxy_only_subnet_cidr" {
  description = "CIDR range for the Regional External Application Load Balancer / Gateway API proxy-only subnet."
  type        = string
  default     = "10.30.0.0/23"
}

variable "master_ipv4_cidr_block" {
  description = "RFC 1918 /28 CIDR block for the private GKE control plane."
  type        = string
  default     = "172.16.0.0/28"
}

variable "master_authorized_networks" {
  description = "CIDR blocks permitted to reach the GKE control plane endpoint."
  type = list(object({
    cidr_block   = string
    display_name = string
  }))
  default = []
}

variable "node_machine_type" {
  description = "GCE machine type for the GKE Standard primary node pool."
  type        = string
  default     = "e2-standard-4"
}

variable "node_disk_size_gb" {
  description = "Boot disk size (GB) per node."
  type        = number
  default     = 50
}

variable "node_min_count_per_zone" {
  description = "Minimum nodes per zone in the primary node pool."
  type        = number
  default     = 1
}

variable "node_max_count_per_zone" {
  description = "Maximum nodes per zone in the primary node pool."
  type        = number
  default     = 3
}

variable "deletion_protection" {
  description = "Whether GKE cluster deletion protection is enabled."
  type        = bool
  default     = true
}

variable "k8s_namespace" {
  description = "Kubernetes namespace used for Workload Identity binding."
  type        = string
}

variable "github_owner" {
  description = "GitHub organization/owner allowed to federate via OIDC."
  type        = string
  default     = "kelolakelas"
}

variable "image_publisher_repositories" {
  description = "Repositories (owner/name) permitted to push Rust server and migration images to Artifact Registry."
  type        = list(string)
  default = [
    "kelolakelas/kelolakelas-api-gateway-rust",
    "kelolakelas/kelolakelas-identity-service-rust",
    "kelolakelas/kelolakelas-academic-service-rust",
    "kelolakelas/kelolakelas-billing-service-rust",
    "kelolakelas/kelolakelas-chat-service-rust",
  ]
}

variable "deployer_repository" {
  description = "Repository (owner/name) permitted to run Terraform staging plans and staging GKE releases via OIDC."
  type        = string
  default     = "kelolakelas/kelolakelas-infra"
}

variable "create_wif_pool" {
  description = "Whether to create the Workload Identity Federation pool in this project (set false if shared from another project)."
  type        = bool
  default     = true
}

variable "artifact_registry_repo_id" {
  description = "Artifact Registry Docker repository ID."
  type        = string
  default     = "kelolakelas-backend"
}

variable "psa_prefix_length" {
  description = "Prefix length reserved for Private Service Access (Cloud SQL & Memorystore Redis)."
  type        = number
  default     = 16
}

variable "node_spot" {
  description = "Provision primary node pool VMs as Spot instances (recommended only for dev-budget)."
  type        = bool
  default     = false
}

variable "enable_private_nodes" {
  description = "Enable private GKE nodes with Cloud Router + Cloud NAT. Set false on dev-budget to avoid Cloud NAT charges."
  type        = bool
  default     = true
}

variable "enable_managed_prometheus" {
  description = "Enable GKE Managed Prometheus metric collection."
  type        = bool
  default     = true
}

variable "enable_gateway_api" {
  description = "Enable GKE Gateway API controller (set false when exposing via Cloudflare Tunnel without GCP ALB)."
  type        = bool
  default     = true
}

variable "enable_proxy_only_subnet" {
  description = "Create the proxy-only subnet required by Regional External ALB / Gateway API."
  type        = bool
  default     = true
}

variable "enable_private_service_access" {
  description = "Reserve Private Service Access VPC peering range for Cloud SQL and Memorystore Redis."
  type        = bool
  default     = true
}

variable "enable_cloudsql_client_iam" {
  description = "Grant roles/cloudsql.client to database workload service accounts."
  type        = bool
  default     = true
}
