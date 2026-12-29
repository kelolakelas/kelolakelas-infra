output "cloudsql_instance_name" {
  description = "Cloud SQL instance name."
  value       = var.enable_cloud_sql ? google_sql_database_instance.postgres[0].name : null
}

output "cloudsql_connection_name" {
  description = "Cloud SQL Auth Proxy connection name (project:region:instance)."
  value       = var.enable_cloud_sql ? google_sql_database_instance.postgres[0].connection_name : null
}

output "cloudsql_private_ip" {
  description = "Private IP address of the Cloud SQL instance."
  value       = var.enable_cloud_sql ? google_sql_database_instance.postgres[0].private_ip_address : null
}

output "cloudsql_databases" {
  description = "Names of the four isolated service databases."
  value       = [for db in google_sql_database.services : db.name]
}

output "redis_host" {
  description = "Memorystore Redis private host IP."
  value       = var.enable_memorystore_redis ? google_redis_instance.cache[0].host : null
}

output "redis_port" {
  description = "Memorystore Redis port."
  value       = var.enable_memorystore_redis ? google_redis_instance.cache[0].port : null
}

output "redis_server_ca_certs" {
  description = "Memorystore Redis server CA certificates for TLS verification."
  value       = var.enable_memorystore_redis ? google_redis_instance.cache[0].server_ca_certs : null
  sensitive   = true
}

output "secret_ids" {
  description = "Map of logical secret name to Secret Manager secret_id."
  value       = { for k, s in google_secret_manager_secret.shells : k => s.secret_id }
}
