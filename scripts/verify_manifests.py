#!/usr/bin/env python3
"""Validate rendered Kustomize manifests against KEL-292 security and runtime invariants."""
from __future__ import annotations

import pathlib
import re
import sys
import yaml

DIGEST_RE = re.compile(r"@sha256:[0-9a-f]{64}$")

EXPECTED_PORTS = {
    "kel-gateway": {8000},
    "kel-identity": {8080, 50051},
    "kel-academic": {8081},
    "kel-billing": {8082},
    "kel-chat": {8083},
}


def load_docs(path: pathlib.Path) -> list[dict]:
    return [doc for doc in yaml.safe_load_all(path.read_text(encoding="utf-8")) if doc]


def verify_file(path: pathlib.Path) -> list[str]:
    errors: list[str] = []
    docs = load_docs(path)
    seen_services: dict[str, set[int]] = {}
    deployments: dict[str, dict] = {}
    jobs: dict[str, dict] = {}

    for doc in docs:
        kind = doc.get("kind")
        name = doc.get("metadata", {}).get("name", "<unnamed>")
        if kind == "Service":
            ports = {int(p["port"]) for p in doc.get("spec", {}).get("ports", [])}
            seen_services[name] = ports
            if doc.get("spec", {}).get("type", "ClusterIP") != "ClusterIP":
                errors.append(f"{path.name}: Service {name} must be ClusterIP")
        elif kind == "Deployment":
            deployments[name] = doc
        elif kind == "Job":
            jobs[name] = doc

    for svc, expected in EXPECTED_PORTS.items():
        if svc not in seen_services:
            errors.append(f"{path.name}: missing Service {svc}")
        elif seen_services[svc] != expected:
            errors.append(f"{path.name}: Service {svc} ports {seen_services[svc]} != {expected}")

    is_dev_budget = "cloudflared" in deployments

    for name, doc in deployments.items():
        spec = doc["spec"]
        pod_spec = spec["template"]["spec"]
        sc = pod_spec.get("securityContext", {})
        if not sc.get("runAsNonRoot") or sc.get("runAsUser") != 65532 or sc.get("runAsGroup") != 65532:
            errors.append(f"{path.name}: Deployment {name} must run as non-root 65532:65532")
        if name == "kel-chat":
            if spec.get("replicas") != 1:
                errors.append(f"{path.name}: kel-chat replicas must be 1")
            if spec.get("strategy", {}).get("type") != "Recreate":
                errors.append(f"{path.name}: kel-chat strategy must be Recreate")
        for c in pod_spec.get("containers", []):
            image = c.get("image", "")
            if not DIGEST_RE.search(image):
                errors.append(f"{path.name}: Deployment {name}/{c['name']} image must pin @sha256: ({image})")
            csc = c.get("securityContext", {})
            if not csc.get("readOnlyRootFilesystem") or csc.get("allowPrivilegeEscalation") is not False:
                errors.append(f"{path.name}: Deployment {name}/{c['name']} missing readOnlyRootFilesystem/allowPrivilegeEscalation=false")
            expected_liveness = "/ready" if name == "cloudflared" else "/health"
            if c.get("livenessProbe", {}).get("httpGet", {}).get("path") != expected_liveness:
                errors.append(f"{path.name}: Deployment {name}/{c['name']} livenessProbe must target {expected_liveness}")
            if c.get("readinessProbe", {}).get("httpGet", {}).get("path") != "/ready":
                errors.append(f"{path.name}: Deployment {name}/{c['name']} readinessProbe must target /ready")
            if name == "kel-identity":
                if c.get("startupProbe", {}).get("grpc", {}).get("port") != 50051:
                    errors.append(f"{path.name}: kel-identity must define gRPC startupProbe on 50051")
            if not c.get("resources", {}).get("requests") or not c.get("resources", {}).get("limits"):
                errors.append(f"{path.name}: Deployment {name}/{c['name']} missing resource requests/limits")

        if name not in ("kel-gateway", "cloudflared"):
            inits = {c["name"]: c for c in pod_spec.get("initContainers", [])}
            proxy = inits.get("cloud-sql-proxy")
            if is_dev_budget:
                if proxy:
                    errors.append(f"{path.name}: Deployment {name} must not include cloud-sql-proxy in dev-budget")
            elif not proxy or proxy.get("restartPolicy") != "Always":
                errors.append(f"{path.name}: Deployment {name} missing native cloud-sql-proxy sidecar")

    expected_jobs = {
        "kel-db-migrate-identity",
        "kel-db-migrate-academic",
        "kel-db-migrate-billing",
        "kel-db-migrate-chat",
        "kel-db-seed-identity",
    }
    missing_jobs = expected_jobs - set(jobs)
    if missing_jobs:
        errors.append(f"{path.name}: missing Jobs {sorted(missing_jobs)}")

    for name, doc in jobs.items():
        spec = doc["spec"]
        if spec.get("backoffLimit") != 0:
            errors.append(f"{path.name}: Job {name} must set backoffLimit: 0")
        pod_spec = spec["template"]["spec"]
        inits = {c["name"]: c for c in pod_spec.get("initContainers", [])}
        proxy = inits.get("cloud-sql-proxy")
        if is_dev_budget:
            if proxy:
                errors.append(f"{path.name}: Job {name} must not include cloud-sql-proxy in dev-budget")
        elif not proxy or proxy.get("restartPolicy") != "Always":
            errors.append(f"{path.name}: Job {name} missing native cloud-sql-proxy sidecar")
        for c in pod_spec.get("containers", []):
            if not DIGEST_RE.search(c.get("image", "")):
                errors.append(f"{path.name}: Job {name}/{c['name']} image must pin @sha256:")

    return errors


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        print("usage: verify_manifests.py <rendered.yaml> [...]", file=sys.stderr)
        return 2
    all_errors: list[str] = []
    for raw in argv[1:]:
        all_errors.extend(verify_file(pathlib.Path(raw)))
    if all_errors:
        for err in all_errors:
            print(f"ERROR: {err}", file=sys.stderr)
        return 1
    print(f"Manifest verification passed for {len(argv) - 1} rendered file(s).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
