module "foundation" {
  source = "../../modules/foundation"

  project_id              = var.project_id
  environment             = "staging"
  region                  = var.region
  node_locations          = var.node_locations
  node_machine_type       = var.node_machine_type
  node_min_count_per_zone = var.node_min_count_per_zone
  node_max_count_per_zone = var.node_max_count_per_zone
  k8s_namespace           = var.k8s_namespace
  deletion_protection     = true

  subnet_cidr            = "10.10.0.0/20"
  pods_cidr              = "10.20.0.0/14"
  services_cidr          = "10.24.0.0/20"
  proxy_only_subnet_cidr = "10.30.0.0/23"
  master_ipv4_cidr_block = "172.16.0.0/28"

  master_authorized_networks = var.master_authorized_networks
}

module "data_services" {
  source = "../../modules/data-services"

  project_id                = var.project_id
  environment               = "staging"
  region                    = var.region
  vpc_id                    = module.foundation.vpc_id
  private_vpc_connection_id = module.foundation.private_vpc_connection_id
  workload_sa_emails        = module.foundation.workload_sa_emails

  db_version           = "POSTGRES_17"
  db_tier              = "db-custom-2-7680"
  db_availability_type = "ZONAL"
  db_disk_size_gb      = 20
  db_max_connections   = 1200

  redis_tier           = "BASIC"
  redis_memory_size_gb = 1
  redis_version        = "REDIS_7_2"

  deletion_protection            = true
  backup_retention_days          = 14
  transaction_log_retention_days = 7
}

module "ingress" {
  source = "../../modules/ingress"

  project_id    = var.project_id
  environment   = "staging"
  region        = var.region
  api_hostname  = var.api_hostname
  dns_zone_name = var.dns_zone_name
}
