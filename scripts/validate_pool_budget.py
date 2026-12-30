#!/usr/bin/env python3
"""Validate worst-case Rust PostgreSQL connection budgets for production."""
from __future__ import annotations

import pathlib
import re
import yaml

ROOT = pathlib.Path(__file__).resolve().parent.parent

# Observed compiled-in default max_connections constants in the five Rust repositories:
# - identity-service-rust/src/runtime.rs -> max_connections(100)
# - academic-service-rust/src/main.rs -> max_connections(100) API + max_connections(25) workers
# - billing-service-rust/src/bin/billing-server.rs -> max_connections(100)
# - chat-service-rust/src/main.rs -> DB_CONNECTIONS = 16
CLOUD_SQL_POOL_SIZES = {
    "identity": 100,
    "academic_api": 100,
    "academic_worker": 25,
    "billing_api": 100,
    "billing_worker": 100,
    "chat": 16,
    "migrator_job": 2,
    "postgres_reserved": 25,
}

# Expected steady-state + rollout surge replica counts for Cloud SQL HA mode.
CLOUD_SQL_REPLICAS = {
    "identity": (2, 1),
    "academic_api": (2, 1),
    "academic_worker": (1, 0),
    "billing_api": (2, 1),
    "billing_worker": (1, 0),
    "chat": (1, 0),
    "migrator_job": (4, 0),
    "postgres_reserved": (1, 0),
}

EXTERNAL_DB_PER_SERVICE_MAX = 20
EXTERNAL_DB_TOTAL_MAX = 100  # Neon starter ceiling


def is_cloud_sql_enabled(tf_path: pathlib.Path) -> bool:
    text = tf_path.read_text(encoding="utf-8")
    match = re.search(r"enable_cloud_sql\s*=\s*(true|false)", text)
    if match:
        return match.group(1) == "true"
    return True


def parse_max_connections(tf_path: pathlib.Path) -> int:
    text = tf_path.read_text(encoding="utf-8")
    match = re.search(r"db_max_connections\s*=\s*(\d+)", text)
    if not match:
        raise ValueError(f"db_max_connections not found in {tf_path}")
    return int(match.group(1))


def validate_external_db_budget(configmap_path: pathlib.Path) -> bool:
    docs = [d for d in yaml.safe_load_all(configmap_path.read_text(encoding="utf-8")) if d]
    cm = {d["metadata"]["name"]: d.get("data", {}) for d in docs if d.get("kind") == "ConfigMap"}

    identity_pool = int(cm["kel-identity-config"]["DB_MAX_CONNECTIONS"])
    academic_api_pool = int(cm["kel-academic-config"]["DB_MAX_CONNECTIONS"])
    academic_worker_writer = int(cm["kel-academic-config"]["DB_WRITER_MAX_CONNECTIONS"])
    billing_pool = int(cm["kel-billing-config"]["DB_MAX_CONNECTIONS"])
    chat_pool = int(cm["kel-chat-config"]["DB_MAX_CONNECTIONS"])
    migrator_pool = CLOUD_SQL_POOL_SIZES["migrator_job"]

    failed = False
    for label, value in (
        ("identity DB_MAX_CONNECTIONS", identity_pool),
        ("academic DB_MAX_CONNECTIONS", academic_api_pool),
        ("academic DB_WRITER_MAX_CONNECTIONS", academic_worker_writer),
        ("billing DB_MAX_CONNECTIONS", billing_pool),
        ("chat DB_MAX_CONNECTIONS", chat_pool),
    ):
        ok = 1 <= value <= EXTERNAL_DB_PER_SERVICE_MAX
        status = "OK" if ok else "FAIL"
        print(f"[{status}] production ({label})={value} (limit <= {EXTERNAL_DB_PER_SERVICE_MAX})")
        if not ok:
            failed = True

    worst_case = (
        identity_pool * 2          # steady (1) + max_surge (1)
        + academic_api_pool * 2    # steady (1) + max_surge (1)
        + academic_worker_writer   # Recreate (1)
        + billing_pool * 2         # steady (1) + max_surge (1)
        + billing_pool             # Recreate (1)
        + chat_pool                # Recreate (1)
        + migrator_pool * 4        # worst-case 4 concurrent migrator jobs
    )
    ok_total = worst_case <= EXTERNAL_DB_TOTAL_MAX
    status = "OK" if ok_total else "FAIL"
    print(
        f"[{status}] production (external DB/Neon): worst-case={worst_case} connections, "
        f"ceiling={EXTERNAL_DB_TOTAL_MAX}"
    )
    if not ok_total:
        failed = True
    return not failed


def main() -> int:
    tf_path = ROOT / "terraform" / "environments" / "production" / "main.tf"
    if not is_cloud_sql_enabled(tf_path):
        cm_path = ROOT / "k8s" / "overlays" / "production" / "configmap-patches.yaml"
        return 0 if validate_external_db_budget(cm_path) else 1

    budget = sum(
        CLOUD_SQL_POOL_SIZES[svc] * (steady + surge)
        for svc, (steady, surge) in CLOUD_SQL_REPLICAS.items()
    )
    configured = parse_max_connections(tf_path)
    status = "OK" if configured >= budget else "FAIL"
    print(
        f"[{status}] production (Cloud SQL HA): worst-case={budget} connections, "
        f"cloudsql db_max_connections={configured}"
    )
    return 0 if configured >= budget else 1


if __name__ == "__main__":
    raise SystemExit(main())
