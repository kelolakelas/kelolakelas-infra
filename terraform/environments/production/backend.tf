terraform {
  backend "gcs" {
    # Supply bucket via -backend-config=backend.hcl (never commit real bucket names).
    prefix = "kelolakelas/production"
  }
}
