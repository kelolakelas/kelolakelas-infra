#!/usr/bin/env python3
"""Validate worst-case Rust PostgreSQL connection budgets against Cloud SQL max_connections."""
from __future__ import annotations

import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent

# Observed compiled-in max_connections constants in the five Rust repositories:
# - identity-service-rust/src/runtime.rs:156 -> max_connections(100)
# - academic-service-rust/src/main.rs:167/175 -> max_connections(100) API + max_connections(25) workers
# - billing-service-rust/src/bin/billing-server.rs:43 -> max_connections(100)
# - chat-service-rust/src/main.rs:12 -> DB_CONNECTIONS = 16
POOL_SIZES = {
    "identity": 100,
    "academic_api": 100,
    "academic_worker": 25,
    "billing_api": 100,
    "billing_worker": 100,
    "chat": 16,
    "migrator_job": 2,
    "postgres_reserved": 25,
}

# Expected steady-state + rollout surge replica counts per environment.
ENV_REPLICAS = {
    "staging": {
        "identity": (1, 1),        # (steady, max_surge)
        "academic_api": (1, 1),
        "academic_worker": (1, 0), # Recreate
        "billing_api": (1, 1),
        "billing_worker": (1, 0),  # Recreate
        "chat": (1, 0),            # Recreate
        "migrator_job": (4, 0),    # Worst-case 4 concurrent jobs
        "postgres_reserved": (1, 0),
    },
    "production": {
        "identity": (2, 1),
        "academic_api": (2, 1),
        "academic_worker": (1, 0),
        "billing_api": (2, 1),
        "billing_worker": (1, 0),
        "chat": (1, 0),
        "migrator_job": (4, 0),
        "postgres_reserved": (1, 0),
    },
}


def parse_max_connections(env_name: str) -> int:
    tf_path = ROOT / "terraform" / "environments" / env_name / "main.tf"
    text = tf_path.read_text(encoding="utf-8")
    match = re.search(r"db_max_connections\s*=\s*(\d+)", text)
    if not match:
        raise ValueError(f"db_max_connections not found in {tf_path}")
    return int(match.group(1))


def main() -> int:
    failed = False
    for env_name, replicas in ENV_REPLICAS.items():
        budget = sum(
            POOL_SIZES[svc] * (steady + surge)
            for svc, (steady, surge) in replicas.items()
        )
        configured = parse_max_connections(env_name)
        status = "OK" if configured >= budget else "FAIL"
        print(
            f"[{status}] {env_name}: worst-case={budget} connections, "
            f"cloudsql db_max_connections={configured}"
        )
        if configured < budget:
            failed = True
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
