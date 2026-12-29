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
