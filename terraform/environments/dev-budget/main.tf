module "foundation" {
  source = "../../modules/foundation"

  project_id              = var.project_id
  environment             = "dev"
  region                  = var.region
  cluster_location        = var.cluster_zone
  node_machine_type       = var.node_machine_type
  node_disk_size_gb       = var.node_disk_size_gb
  node_spot               = var.node_spot
  node_min_count_per_zone = 1
  node_max_count_per_zone = 1
  k8s_namespace           = var.k8s_namespace
  deletion_protection     = false

  enable_private_nodes          = var.enable_private_nodes
  enable_managed_prometheus     = false
  enable_gateway_api            = false
  enable_proxy_only_subnet      = false
  enable_private_service_access = false
  enable_cloudsql_client_iam    = false

  subnet_cidr            = "10.70.0.0/20"
  pods_cidr              = "10.80.0.0/14"
  services_cidr          = "10.84.0.0/20"
  proxy_only_subnet_cidr = "10.90.0.0/23"
  master_ipv4_cidr_block = "172.16.2.0/28"

  master_authorized_networks = var.master_authorized_networks
}

module "data_services" {
  source = "../../modules/data-services"

  project_id                = var.project_id
  environment               = "dev"
  region                    = var.region
  vpc_id                    = module.foundation.vpc_id
  private_vpc_connection_id = module.foundation.private_vpc_connection_id
  workload_sa_emails        = module.foundation.workload_sa_emails

  # Disabled to stay under $40/month; use external dev PostgreSQL/Redis or in-cluster dev instances.
  enable_cloud_sql         = false
  enable_memorystore_redis = false
  deletion_protection      = false
}

# Module "ingress" is intentionally omitted to avoid Regional External ALB charges (~$18.25+/month).
# Expose kel-gateway:8000 via Cloudflare Tunnel (cloudflared) in k8s/overlays/dev-budget.
