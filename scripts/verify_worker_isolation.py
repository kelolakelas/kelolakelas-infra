#!/usr/bin/env python3
"""Enforce single-owner Academic & Billing worker isolation invariants (KEL-293)."""
from __future__ import annotations

import pathlib
import sys
import yaml

ACADEMIC_FLAGS = [
    "SESSION_GENERATION_WORKER_ENABLED",
    "SESSION_REMINDER_WORKER_ENABLED",
    "PARENT_NOTIFICATION_WORKER_ENABLED",
    "PRIVATE_REQUEST_CHAT_WORKER_ENABLED",
]

BILLING_FLAGS = [
    "BILLING_WORKERS_ENABLED",
    "TRANSACTION_EXPIRY_WORKER_ENABLED",
    "PAYMENT_RECONCILIATION_WORKER_ENABLED",
    "SUBSCRIPTION_WORKER_ENABLED",
]


def env_map(deployment: dict) -> dict[str, str]:
    container = deployment["spec"]["template"]["spec"]["containers"][0]
    return {item["name"]: str(item.get("value", "")) for item in container.get("env", [])}


def verify_file(path: pathlib.Path) -> list[str]:
    errors: list[str] = []
    docs = [d for d in yaml.safe_load_all(path.read_text(encoding="utf-8")) if d]
    deployments = {d["metadata"]["name"]: d for d in docs if d.get("kind") == "Deployment"}
    services = {d["metadata"]["name"]: d for d in docs if d.get("kind") == "Service"}
    pdbs = {d["metadata"]["name"]: d for d in docs if d.get("kind") == "PodDisruptionBudget"}

    for required in (
        "kel-academic-api",
        "kel-academic-worker",
        "kel-billing-api",
        "kel-billing-worker",
    ):
        if required not in deployments:
            errors.append(f"{path.name}: missing Deployment {required}")
    if errors:
        return errors

    # API Deployments must disable all workers.
    acad_api_env = env_map(deployments["kel-academic-api"])
    for flag in ACADEMIC_FLAGS:
        if acad_api_env.get(flag) != "false":
            errors.append(f"{path.name}: kel-academic-api must set {flag}=false")

    bill_api_env = env_map(deployments["kel-billing-api"])
    if bill_api_env.get("BILLING_INVOICE_ENABLED") != "true":
        errors.append(f"{path.name}: kel-billing-api must set BILLING_INVOICE_ENABLED=true")
    for flag in BILLING_FLAGS:
        if bill_api_env.get(flag) != "false":
            errors.append(f"{path.name}: kel-billing-api must set {flag}=false")

    # Worker Deployments must be single-replica Recreate and enable workers.
    for worker_name, flags in (
        ("kel-academic-worker", ACADEMIC_FLAGS),
        ("kel-billing-worker", BILLING_FLAGS),
    ):
        dep = deployments[worker_name]
        spec = dep["spec"]
        if spec.get("replicas") != 1:
            errors.append(f"{path.name}: {worker_name} replicas must be 1")
        if spec.get("strategy", {}).get("type") != "Recreate":
            errors.append(f"{path.name}: {worker_name} strategy must be Recreate")
        w_env = env_map(dep)
        if worker_name == "kel-billing-worker" and w_env.get("BILLING_INVOICE_ENABLED") != "true":
            errors.append(f"{path.name}: kel-billing-worker must set BILLING_INVOICE_ENABLED=true")
        for flag in flags:
            if w_env.get(flag) != "true":
                errors.append(f"{path.name}: {worker_name} must set {flag}=true")

    # Services must select role: api only.
    for svc_name in ("kel-academic", "kel-billing"):
        selector = services[svc_name]["spec"].get("selector", {})
        if selector.get("kelolakelas.dev/role") != "api":
            errors.append(f"{path.name}: Service {svc_name} must select kelolakelas.dev/role=api")

    # No PDB may block Recreate worker pods.
    for pdb_name, pdb in pdbs.items():
        labels = pdb["spec"].get("selector", {}).get("matchLabels", {})
        if labels.get("kelolakelas.dev/role") == "worker" or "worker" in pdb_name:
            errors.append(f"{path.name}: PDB {pdb_name} must not target Recreate worker pods")

    return errors


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        print("usage: verify_worker_isolation.py <rendered.yaml> [...]", file=sys.stderr)
        return 2
    errors: list[str] = []
    for raw in argv[1:]:
        errors.extend(verify_file(pathlib.Path(raw)))
    if errors:
        for err in errors:
            print(f"ERROR: {err}", file=sys.stderr)
        return 1
    print(f"Worker isolation verification passed for {len(argv) - 1} rendered file(s).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
