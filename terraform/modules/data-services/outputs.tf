output "cloudsql_instance_name" {
  description = "Cloud SQL instance name."
  value       = google_sql_database_instance.postgres.name
}

output "cloudsql_connection_name" {
  description = "Cloud SQL Auth Proxy connection name (project:region:instance)."
  value       = google_sql_database_instance.postgres.connection_name
}

output "cloudsql_private_ip" {
  description = "Private IP address of the Cloud SQL instance."
  value       = google_sql_database_instance.postgres.private_ip_address
}

output "cloudsql_databases" {
  description = "Names of the four isolated service databases."
  value       = [for db in google_sql_database.services : db.name]
}

output "redis_host" {
  description = "Memorystore Redis private host IP."
  value       = google_redis_instance.cache.host
}

output "redis_port" {
  description = "Memorystore Redis port."
  value       = google_redis_instance.cache.port
}

output "redis_server_ca_certs" {
  description = "Memorystore Redis server CA certificates for TLS verification."
  value       = google_redis_instance.cache.server_ca_certs
  sensitive   = true
}

output "secret_ids" {
  description = "Map of logical secret name to Secret Manager secret_id."
  value       = { for k, s in google_secret_manager_secret.shells : k => s.secret_id }
}
