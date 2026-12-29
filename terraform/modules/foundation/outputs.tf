output "vpc_id" {
  description = "VPC network self-link/ID."
  value       = google_compute_network.vpc.id
}

output "vpc_name" {
  description = "VPC network name."
  value       = google_compute_network.vpc.name
}

output "gke_subnet_id" {
  description = "Primary GKE subnet ID."
  value       = google_compute_subnetwork.gke.id
}

output "proxy_only_subnet_cidr" {
  description = "CIDR of the proxy-only subnet for Regional External LB / Gateway API."
  value       = var.enable_proxy_only_subnet ? google_compute_subnetwork.proxy_only[0].ip_cidr_range : null
}

output "private_vpc_connection_id" {
  description = "Service networking connection ID for Private Service Access."
  value       = var.enable_private_service_access ? google_service_networking_connection.private_vpc_connection[0].id : null
}

output "gke_cluster_name" {
  description = "GKE Standard cluster name."
  value       = google_container_cluster.primary.name
}

output "gke_cluster_location" {
  description = "GKE Standard cluster region or zone."
  value       = google_container_cluster.primary.location
}

output "gke_cluster_endpoint" {
  description = "GKE control plane endpoint (sensitive to reduce exposure)."
  value       = google_container_cluster.primary.endpoint
  sensitive   = true
}

output "artifact_registry_url" {
  description = "Docker repository base URL in Artifact Registry."
  value       = "${var.region}-docker.pkg.dev/${var.project_id}/${google_artifact_registry_repository.backend.repository_id}"
}

output "wif_provider_name" {
  description = "Full resource name of the GitHub OIDC Workload Identity Provider."
  value       = var.create_wif_pool ? google_iam_workload_identity_pool_provider.github[0].name : null
}

output "ci_image_publisher_sa_email" {
  description = "Email of the CI Artifact Registry image publisher GSA."
  value       = google_service_account.ci_image_publisher.email
}

output "ci_staging_deployer_sa_email" {
  description = "Email of the CI staging deployer GSA (staging only)."
  value       = var.environment == "staging" ? google_service_account.ci_deployer[0].email : null
}

output "workload_sa_emails" {
  description = "Map of service key to workload GSA email."
  value       = { for k, sa in google_service_account.workloads : k => sa.email }
}
