module "foundation" {
  source = "../../modules/foundation"

  project_id              = var.project_id
  environment             = "production"
  region                  = var.region
  node_locations          = var.node_locations
  node_machine_type       = var.node_machine_type
  node_min_count_per_zone = var.node_min_count_per_zone
  node_max_count_per_zone = var.node_max_count_per_zone
  k8s_namespace           = var.k8s_namespace
  deletion_protection     = true

  subnet_cidr            = "10.40.0.0/20"
  pods_cidr              = "10.50.0.0/14"
  services_cidr          = "10.54.0.0/20"
  proxy_only_subnet_cidr = "10.60.0.0/23"
  master_ipv4_cidr_block = "172.16.1.0/28"

  master_authorized_networks = var.master_authorized_networks
}

module "data_services" {
  source = "../../modules/data-services"

  project_id                = var.project_id
  environment               = "production"
  region                    = var.region
  vpc_id                    = module.foundation.vpc_id
  private_vpc_connection_id = module.foundation.private_vpc_connection_id
  workload_sa_emails        = module.foundation.workload_sa_emails

  db_version           = "POSTGRES_17"
  db_tier              = "db-custom-4-15360"
  db_availability_type = "REGIONAL"
  db_disk_size_gb      = 50
  db_max_connections   = 2000

  redis_tier           = "STANDARD_HA"
  redis_memory_size_gb = 2
  redis_version        = "REDIS_7_2"

  deletion_protection            = true
  backup_retention_days          = 30
  transaction_log_retention_days = 7
}

module "ingress" {
  source = "../../modules/ingress"

  project_id    = var.project_id
  environment   = "production"
  region        = var.region
  api_hostname  = var.api_hostname
  dns_zone_name = var.dns_zone_name
}
