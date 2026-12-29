output "gateway_static_ip_name" {
  description = "Name of the reserved regional external static IP for the GKE Gateway."
  value       = google_compute_address.gateway_ip.name
}

output "gateway_static_ip_address" {
  description = "Reserved regional external IPv4 address for the GKE Gateway."
  value       = google_compute_address.gateway_ip.address
}

output "certificate_id" {
  description = "Certificate Manager certificate ID (null when api_hostname is unset)."
  value       = length(google_certificate_manager_certificate.api) > 0 ? google_certificate_manager_certificate.api[0].id : null
}

output "dns_authorization_record" {
  description = "DNS validation record to publish when not using Cloud DNS."
  value       = length(google_certificate_manager_dns_authorization.api) > 0 ? google_certificate_manager_dns_authorization.api[0].dns_resource_record[0] : null
}
