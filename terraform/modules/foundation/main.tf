locals {
  name_prefix      = "kelolakelas-${var.environment}"
  cluster_location = coalesce(var.cluster_location, var.region)
  is_zonal_cluster = length(regexall("^[a-z]+-[a-z]+[0-9]+-[a-z]$", local.cluster_location)) > 0

  required_apis = [
    "artifactregistry.googleapis.com",
    "certificatemanager.googleapis.com",
    "compute.googleapis.com",
    "container.googleapis.com",
    "dns.googleapis.com",
    "iam.googleapis.com",
    "iamcredentials.googleapis.com",
    "redis.googleapis.com",
    "secretmanager.googleapis.com",
    "servicenetworking.googleapis.com",
    "sqladmin.googleapis.com",
    "sts.googleapis.com",
  ]
}

resource "google_project_service" "apis" {
  for_each = toset(local.required_apis)

  project            = var.project_id
  service            = each.value
  disable_on_destroy = false
}

# VPC & Subnets
resource "google_compute_network" "vpc" {
  name                    = "${local.name_prefix}-vpc"
  project                 = var.project_id
  auto_create_subnetworks = false
  routing_mode            = "REGIONAL"

  depends_on = [google_project_service.apis]
}

resource "google_compute_subnetwork" "gke" {
  name                     = "${local.name_prefix}-gke-subnet"
  project                  = var.project_id
  region                   = var.region
  network                  = google_compute_network.vpc.id
  ip_cidr_range            = var.subnet_cidr
  private_ip_google_access = true

  secondary_ip_range {
    range_name    = "gke-pods"
    ip_cidr_range = var.pods_cidr
  }

  secondary_ip_range {
    range_name    = "gke-services"
    ip_cidr_range = var.services_cidr
  }
}

# Required for Regional External Application Load Balancer / GKE Gateway API.
resource "google_compute_subnetwork" "proxy_only" {
  count = var.enable_proxy_only_subnet ? 1 : 0

  name          = "${local.name_prefix}-proxy-only"
  project       = var.project_id
  region        = var.region
  network       = google_compute_network.vpc.id
  ip_cidr_range = var.proxy_only_subnet_cidr
  purpose       = "REGIONAL_MANAGED_PROXY"
  role          = "ACTIVE"
}

# Private Service Access for Cloud SQL and Memorystore Redis.
resource "google_compute_global_address" "psa_range" {
  count = var.enable_private_service_access ? 1 : 0

  name          = "${local.name_prefix}-psa-range"
  project       = var.project_id
  purpose       = "VPC_PEERING"
  address_type  = "INTERNAL"
  prefix_length = var.psa_prefix_length
  network       = google_compute_network.vpc.id

  lifecycle {
    prevent_destroy = true
  }
}

resource "google_service_networking_connection" "private_vpc_connection" {
  count = var.enable_private_service_access ? 1 : 0

  network                 = google_compute_network.vpc.id
  service                 = "servicenetworking.googleapis.com"
  reserved_peering_ranges = [google_compute_global_address.psa_range[0].name]

  depends_on = [google_project_service.apis]
}

# Cloud Router + Cloud NAT for outbound HTTPS from private GKE nodes (Duitku, Resend, Maps, Image pulls).
resource "google_compute_router" "nat_router" {
  count = var.enable_private_nodes ? 1 : 0

  name    = "${local.name_prefix}-router"
  project = var.project_id
  region  = var.region
  network = google_compute_network.vpc.id
}

resource "google_compute_router_nat" "nat" {
  count = var.enable_private_nodes ? 1 : 0

  name                               = "${local.name_prefix}-nat"
  project                            = var.project_id
  router                             = google_compute_router.nat_router[0].name
  region                             = var.region
  nat_ip_allocate_option             = "AUTO_ONLY"
  source_subnetwork_ip_ranges_to_nat = "LIST_OF_SUBNETWORKS"

  subnetwork {
    name                    = google_compute_subnetwork.gke.id
    source_ip_ranges_to_nat = ["ALL_IP_RANGES"]
  }

  log_config {
    enable = true
    filter = "ERRORS_ONLY"
  }
}

# GKE Standard cluster (VPC-native, private nodes, Gateway API, Workload Identity).
resource "google_container_cluster" "primary" {
  name     = "${local.name_prefix}-gke"
  project  = var.project_id
  location = local.cluster_location

  network    = google_compute_network.vpc.id
  subnetwork = google_compute_subnetwork.gke.id

  remove_default_node_pool = true
  initial_node_count       = 1
  node_locations           = local.is_zonal_cluster ? null : var.node_locations
  deletion_protection      = var.deletion_protection
  networking_mode          = "VPC_NATIVE"

  release_channel {
    channel = "REGULAR"
  }

  ip_allocation_policy {
    cluster_secondary_range_name  = "gke-pods"
    services_secondary_range_name = "gke-services"
  }

  dynamic "private_cluster_config" {
    for_each = var.enable_private_nodes ? [1] : []
    content {
      enable_private_nodes    = true
      enable_private_endpoint = false
      master_ipv4_cidr_block  = var.master_ipv4_cidr_block
    }
  }

  dynamic "master_authorized_networks_config" {
    for_each = length(var.master_authorized_networks) > 0 ? [1] : []
    content {
      dynamic "cidr_blocks" {
        for_each = var.master_authorized_networks
        content {
          cidr_block   = cidr_blocks.value.cidr_block
          display_name = cidr_blocks.value.display_name
        }
      }
    }
  }

  workload_identity_config {
    workload_pool = "${var.project_id}.svc.id.goog"
  }

  dynamic "gateway_api_config" {
    for_each = var.enable_gateway_api ? [1] : []
    content {
      channel = "CHANNEL_STANDARD"
    }
  }

  secret_manager_config {
    enabled = true
  }

  network_policy {
    enabled  = true
    provider = "CALICO"
  }

  addons_config {
    network_policy_config {
      disabled = false
    }
    http_load_balancing {
      disabled = false
    }
    gcs_fuse_csi_driver_config {
      enabled = false
    }
  }

  logging_config {
    enable_components = ["SYSTEM_COMPONENTS", "WORKLOADS"]
  }

  monitoring_config {
    enable_components = ["SYSTEM_COMPONENTS"]
    managed_prometheus {
      enabled = var.enable_managed_prometheus
    }
  }

  lifecycle {
    prevent_destroy = true
    ignore_changes  = [node_pool, initial_node_count]
  }

  depends_on = [
    google_project_service.apis,
    google_compute_subnetwork.proxy_only,
  ]
}

resource "google_container_node_pool" "primary_nodes" {
  name           = "${local.name_prefix}-primary-pool"
  project        = var.project_id
  location       = local.cluster_location
  cluster        = google_container_cluster.primary.name
  node_locations = local.is_zonal_cluster ? null : var.node_locations

  initial_node_count = var.node_min_count_per_zone

  autoscaling {
    min_node_count = var.node_min_count_per_zone
    max_node_count = var.node_max_count_per_zone
  }

  management {
    auto_repair  = true
    auto_upgrade = true
  }

  upgrade_settings {
    max_surge       = 1
    max_unavailable = 0
  }

  node_config {
    machine_type    = var.node_machine_type
    spot            = var.node_spot
    disk_size_gb    = var.node_disk_size_gb
    disk_type       = "pd-balanced"
    service_account = google_service_account.gke_nodes.email
    oauth_scopes    = ["https://www.googleapis.com/auth/cloud-platform"]

    workload_metadata_config {
      mode = "GKE_METADATA"
    }

    shielded_instance_config {
      enable_secure_boot          = true
      enable_integrity_monitoring = true
    }

    metadata = {
      disable-legacy-endpoints = "true"
    }

    labels = {
      environment = var.environment
      managed-by  = "terraform"
    }
  }

  lifecycle {
    prevent_destroy = true
  }
}

# Artifact Registry for Rust server images and kel-db migration CLI.
resource "google_artifact_registry_repository" "backend" {
  location               = var.region
  project                = var.project_id
  repository_id          = var.artifact_registry_repo_id
  description            = "KelolaKelas Rust backend server and kel-db migration images"
  format                 = "DOCKER"
  cleanup_policy_dry_run = false

  cleanup_policies {
    id     = "keep-recent-versions"
    action = "KEEP"
    most_recent_versions {
      keep_count = 20
    }
  }

  cleanup_policies {
    id     = "delete-untagged-old"
    action = "DELETE"
    condition {
      tag_state  = "UNTAGGED"
      older_than = "2592000s"
    }
  }

  lifecycle {
    prevent_destroy = true
  }

  depends_on = [google_project_service.apis]
}
