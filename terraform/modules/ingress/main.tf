locals {
  name_prefix = "kelolakelas-${var.environment}"
  enable_tls  = var.api_hostname != ""
  enable_dns  = var.api_hostname != "" && var.dns_zone_name != ""
}

# Regional external static IP bound to the GKE Gateway API Regional External ALB.
resource "google_compute_address" "gateway_ip" {
  name         = "${local.name_prefix}-gateway-ip"
  project      = var.project_id
  region       = var.region
  address_type = "EXTERNAL"
  network_tier = "PREMIUM"
}

resource "google_certificate_manager_dns_authorization" "api" {
  count = local.enable_tls ? 1 : 0

  name     = "${local.name_prefix}-api-dns-auth"
  project  = var.project_id
  location = var.region
  domain   = var.api_hostname
}

resource "google_certificate_manager_certificate" "api" {
  count = local.enable_tls ? 1 : 0

  name     = "${local.name_prefix}-api-cert"
  project  = var.project_id
  location = var.region

  managed {
    domains            = [var.api_hostname]
    dns_authorizations = [google_certificate_manager_dns_authorization.api[0].id]
  }
}

resource "google_dns_record_set" "api_a" {
  count = local.enable_dns ? 1 : 0

  project      = var.project_id
  managed_zone = var.dns_zone_name
  name         = "${var.api_hostname}."
  type         = "A"
  ttl          = 300
  rrdatas      = [google_compute_address.gateway_ip.address]
}

resource "google_dns_record_set" "api_auth" {
  count = local.enable_dns ? 1 : 0

  project      = var.project_id
  managed_zone = var.dns_zone_name
  name         = google_certificate_manager_dns_authorization.api[0].dns_resource_record[0].name
  type         = google_certificate_manager_dns_authorization.api[0].dns_resource_record[0].type
  ttl          = 300
  rrdatas      = [google_certificate_manager_dns_authorization.api[0].dns_resource_record[0].data]
}
