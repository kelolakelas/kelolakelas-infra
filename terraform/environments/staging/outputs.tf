output "vpc_id" {
  value = module.foundation.vpc_id
}

output "gke_cluster_name" {
  value = module.foundation.gke_cluster_name
}

output "gke_cluster_location" {
  value = module.foundation.gke_cluster_location
}

output "proxy_only_subnet_cidr" {
  value = module.foundation.proxy_only_subnet_cidr
}

output "artifact_registry_url" {
  value = module.foundation.artifact_registry_url
}

output "wif_provider_name" {
  value = module.foundation.wif_provider_name
}

output "ci_image_publisher_sa_email" {
  value = module.foundation.ci_image_publisher_sa_email
}

output "ci_staging_deployer_sa_email" {
  value = module.foundation.ci_staging_deployer_sa_email
}

output "workload_sa_emails" {
  value = module.foundation.workload_sa_emails
}

output "cloudsql_instance_name" {
  value = module.data_services.cloudsql_instance_name
}

output "cloudsql_connection_name" {
  value = module.data_services.cloudsql_connection_name
}

output "cloudsql_private_ip" {
  value = module.data_services.cloudsql_private_ip
}

output "cloudsql_databases" {
  value = module.data_services.cloudsql_databases
}

output "redis_host" {
  value = module.data_services.redis_host
}

output "redis_port" {
  value = module.data_services.redis_port
}

output "secret_ids" {
  value = module.data_services.secret_ids
}

output "gateway_static_ip_name" {
  value = module.ingress.gateway_static_ip_name
}

output "gateway_static_ip_address" {
  value = module.ingress.gateway_static_ip_address
}

output "certificate_id" {
  value = module.ingress.certificate_id
}
