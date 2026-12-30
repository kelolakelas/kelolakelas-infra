#!/usr/bin/env python3
"""Validate rendered Kustomize manifests against KEL-292 security and runtime invariants."""
from __future__ import annotations

import ipaddress
import pathlib
import re
import sys
import yaml

CSI_SECRET_SYNC_NAME = "secrets-store-csi-driver-gke-secret-sync"
CSI_SECRET_SYNC_VERBS = {"get", "list", "watch", "create", "patch", "update", "delete"}
NODE_LOCAL_DNS_CIDR = "169.254.20.10/32"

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
    cluster_roles: dict[str, dict] = {}
    cluster_role_bindings: dict[str, dict] = {}
    network_policies: dict[str, dict] = {}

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
        elif kind == "ClusterRole":
            cluster_roles[name] = doc
        elif kind == "ClusterRoleBinding":
            cluster_role_bindings[name] = doc
        elif kind == "NetworkPolicy":
            network_policies[name] = doc

    csi_role = cluster_roles.get(CSI_SECRET_SYNC_NAME)
    if not csi_role:
        errors.append(f"{path.name}: missing ClusterRole {CSI_SECRET_SYNC_NAME}")
    else:
        has_secret_verbs = any(
            "" in r.get("apiGroups", [])
            and "secrets" in r.get("resources", [])
            and CSI_SECRET_SYNC_VERBS.issubset(set(r.get("verbs", [])))
            for r in csi_role.get("rules", [])
        )
        if not has_secret_verbs:
            errors.append(f"{path.name}: ClusterRole {CSI_SECRET_SYNC_NAME} missing required secrets verbs")

    csi_binding = cluster_role_bindings.get(CSI_SECRET_SYNC_NAME)
    if not csi_binding:
        errors.append(f"{path.name}: missing ClusterRoleBinding {CSI_SECRET_SYNC_NAME}")
    else:
        role_ref = csi_binding.get("roleRef", {})
        if role_ref.get("kind") != "ClusterRole" or role_ref.get("name") != CSI_SECRET_SYNC_NAME:
            errors.append(f"{path.name}: ClusterRoleBinding {CSI_SECRET_SYNC_NAME} must reference ClusterRole {CSI_SECRET_SYNC_NAME}")
        has_subject = any(
            s.get("kind") == "ServiceAccount"
            and s.get("name") == "secrets-store-csi-driver-gke"
            and s.get("namespace") == "kube-system"
            for s in csi_binding.get("subjects", [])
        )
        if not has_subject:
            errors.append(f"{path.name}: ClusterRoleBinding {CSI_SECRET_SYNC_NAME} must bind kube-system/secrets-store-csi-driver-gke")

    dns_policy = network_policies.get("allow-dns-egress")
    if not dns_policy:
        errors.append(f"{path.name}: missing NetworkPolicy allow-dns-egress")
    else:
        egress_rules = dns_policy.get("spec", {}).get("egress", [])
        to_entries = egress_rules[0].get("to", []) if egress_rules else []
        has_kube_system = any(
            entry.get("namespaceSelector", {}).get("matchLabels", {}).get("kubernetes.io/metadata.name") == "kube-system"
            for entry in to_entries
        )
        ip_cidrs = [
            entry.get("ipBlock", {}).get("cidr", "")
            for entry in to_entries
            if "ipBlock" in entry
        ]
        kube_dns_slash32 = []
        for cidr in ip_cidrs:
            if cidr == NODE_LOCAL_DNS_CIDR:
                continue
            try:
                net = ipaddress.ip_network(cidr, strict=False)
                if net.version == 4 and net.prefixlen == 32:
                    kube_dns_slash32.append(cidr)
            except ValueError:
                errors.append(f"{path.name}: allow-dns-egress has invalid ipBlock cidr {cidr!r}")
        if not has_kube_system:
            errors.append(f"{path.name}: allow-dns-egress must keep kube-system namespaceSelector")
        if NODE_LOCAL_DNS_CIDR not in ip_cidrs:
            errors.append(f"{path.name}: allow-dns-egress must include NodeLocal DNSCache ipBlock {NODE_LOCAL_DNS_CIDR}")
        if not kube_dns_slash32:
            errors.append(f"{path.name}: allow-dns-egress must include environment kube-dns /32 ipBlock")

    for svc, expected in EXPECTED_PORTS.items():
        if svc not in seen_services:
            errors.append(f"{path.name}: missing Service {svc}")
        elif seen_services[svc] != expected:
            errors.append(f"{path.name}: Service {svc} ports {seen_services[svc]} != {expected}")

    is_tunnel_budget = "cloudflared" in deployments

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
            if is_tunnel_budget:
                if proxy:
                    errors.append(f"{path.name}: Deployment {name} must not include cloud-sql-proxy in tunnel/external-DB profile")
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
        if is_tunnel_budget:
            if proxy:
                errors.append(f"{path.name}: Job {name} must not include cloud-sql-proxy in tunnel/external-DB profile")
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
