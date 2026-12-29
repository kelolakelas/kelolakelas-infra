output "bucket_name" {
  description = "GCS bucket name for Terraform remote state."
  value       = google_storage_bucket.tfstate.name
}

output "bucket_url" {
  description = "GCS URL for Terraform remote state."
  value       = google_storage_bucket.tfstate.url
}

output "staging_prefix" {
  description = "Recommended GCS backend prefix for staging."
  value       = "kelolakelas/staging"
}

output "production_prefix" {
  description = "Recommended GCS backend prefix for production."
  value       = "kelolakelas/production"
}
