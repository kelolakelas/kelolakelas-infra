#!/usr/bin/env python3
"""Estimate monthly baseline GCP costs and connection headroom in asia-southeast2 (KEL-285 / KEL-297).

Figures are planning estimates based on public on-demand Jakarta (asia-southeast2) pricing tiers
(USD/month, approximate). Verify exact quotes in the GCP Pricing Calculator before provisioning.
"""
from __future__ import annotations

import json

# Approximate monthly on-demand USD estimates in asia-southeast2 (730 hrs/month).
UNIT_COSTS_USD = {
    "gke_zonal_free_tier_mgmt_fee": 0.0,  # 1st zonal cluster per billing account is free
    "gke_standard_mgmt_fee": 73.0,        # Zonal/Regional cluster fee (1st zonal free; regional ~$73/mo)
    "e2_standard_2_spot_with_disk": 18.0, # 2 vCPU, 8 GB RAM Spot + 30 GB pd-balanced (Jakarta approx.)
    "e2_standard_4_node": 117.0,          # 4 vCPU, 16 GB RAM (Jakarta approximate)
    "external_ipv4_node": 3.7,            # Ephemeral external IPv4 for public node (no Cloud NAT)
    "cloudsql_2vcpu_7_5gb_zonal": 135.0,
    "cloudsql_4vcpu_15gb_regional": 490.0,
    "memorystore_basic_1gb": 48.0,
    "memorystore_ha_2gb": 190.0,
    "cloud_nat_and_lb_base": 45.0,
    "artifact_registry_and_secrets": 10.0,
    "dev_artifact_registry_secrets_logs": 5.0,
}


def estimate_environment(env: str) -> dict:
    if env == "dev-budget":
        breakdown = {
            "gke_zonal_management_free_tier": UNIT_COSTS_USD["gke_zonal_free_tier_mgmt_fee"],
            "gke_nodes_1x_e2_standard_2_spot_30gb": UNIT_COSTS_USD["e2_standard_2_spot_with_disk"],
            "external_ipv4_public_node": UNIT_COSTS_USD["external_ipv4_node"],
            "postgres_neon_external_free_tier": 0.0,
            "redis_upstash_external_free_tier": 0.0,
            "cloudflare_tunnel_ingress": 0.0,
            "artifact_registry_secrets_minimal_logs": UNIT_COSTS_USD["dev_artifact_registry_secrets_logs"],
        }
    elif env == "staging":
        breakdown = {
            "gke_management": UNIT_COSTS_USD["gke_standard_mgmt_fee"],
            "gke_nodes_1x_e2_standard_4": UNIT_COSTS_USD["e2_standard_4_node"] * 1,
            "cloudsql_zonal_pg17": UNIT_COSTS_USD["cloudsql_2vcpu_7_5gb_zonal"],
            "memorystore_redis_basic_1gb": UNIT_COSTS_USD["memorystore_basic_1gb"],
            "nat_and_regional_gateway_lb": UNIT_COSTS_USD["cloud_nat_and_lb_base"],
            "artifact_registry_and_secrets": UNIT_COSTS_USD["artifact_registry_and_secrets"],
        }
    elif env == "production":
        breakdown = {
            "gke_management": UNIT_COSTS_USD["gke_standard_mgmt_fee"],
            "gke_nodes_3x_e2_standard_4": UNIT_COSTS_USD["e2_standard_4_node"] * 3,
            "cloudsql_regional_ha_pg17": UNIT_COSTS_USD["cloudsql_4vcpu_15gb_regional"],
            "memorystore_redis_ha_2gb": UNIT_COSTS_USD["memorystore_ha_2gb"],
            "nat_and_regional_gateway_lb": UNIT_COSTS_USD["cloud_nat_and_lb_base"],
            "artifact_registry_and_secrets": UNIT_COSTS_USD["artifact_registry_and_secrets"],
        }
    else:
        raise ValueError(f"unknown environment: {env}")
    return {
        "environment": env,
        "region": "asia-southeast2",
        "monthly_usd_estimate": round(sum(breakdown.values()), 2),
        "breakdown_usd": breakdown,
    }


def main() -> int:
    report = {
        "disclaimer": "Approximate on-demand USD estimates; verify against GCP Pricing Calculator before apply.",
        "environments": [
            estimate_environment("dev-budget"),
            estimate_environment("staging"),
            estimate_environment("production"),
        ],
    }
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
