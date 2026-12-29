#!/usr/bin/env python3
"""Verify Gateway-only external exposure and strict trusted-proxy config (KEL-294)."""
from __future__ import annotations

import ipaddress
import pathlib
import sys
import yaml


def validate_trusted_proxy(env: dict[str, str], label: str) -> list[str]:
    errors: list[str] = []
    cidrs_raw = env.get("TRUSTED_PROXY_CIDRS", "").strip()
    header = env.get("TRUSTED_CLIENT_IP_HEADER", "").strip()
    if bool(cidrs_raw) != bool(header):
        errors.append(f"{label}: TRUSTED_PROXY_CIDRS and TRUSTED_CLIENT_IP_HEADER must be set together")
        return errors
    if not cidrs_raw:
        errors.append(f"{label}: GKE Gateway deployment must configure TRUSTED_PROXY_CIDRS and TRUSTED_CLIENT_IP_HEADER")
        return errors
    for entry in (p.strip() for p in cidrs_raw.split(",") if p.strip()):
        try:
            net = ipaddress.ip_network(entry, strict=False)
        except ValueError:
            errors.append(f"{label}: invalid TRUSTED_PROXY_CIDRS entry {entry!r}")
            continue
        if net.prefixlen == 0:
            errors.append(f"{label}: TRUSTED_PROXY_CIDRS must never trust {entry!r}")
    return errors


def verify_file(path: pathlib.Path) -> list[str]:
    errors: list[str] = []
    docs = [d for d in yaml.safe_load_all(path.read_text(encoding="utf-8")) if d]
    http_routes = [d for d in docs if d.get("kind") == "HTTPRoute"]
    gateways = [d for d in docs if d.get("kind") == "Gateway"]
    backend_policies = [d for d in docs if d.get("kind") == "GCPBackendPolicy"]
    health_policies = [d for d in docs if d.get("kind") == "HealthCheckPolicy"]
    services = [d for d in docs if d.get("kind") == "Service"]
    configmaps = {d["metadata"]["name"]: d.get("data", {}) for d in docs if d.get("kind") == "ConfigMap"}

    if not gateways:
        errors.append(f"{path.name}: missing Gateway resource")
    if not http_routes:
        errors.append(f"{path.name}: missing HTTPRoute resources")

    for svc in services:
        if svc.get("spec", {}).get("type", "ClusterIP") != "ClusterIP":
            errors.append(f"{path.name}: Service {svc['metadata']['name']} must remain ClusterIP")

    exposed_backends: set[tuple[str, int]] = set()
    for route in http_routes:
        for rule in route.get("spec", {}).get("rules", []):
            for backend in rule.get("backendRefs", []):
                exposed_backends.add((backend["name"], int(backend["port"])))
    if exposed_backends != {("kel-gateway", 8000)}:
        errors.append(
            f"{path.name}: HTTPRoute must expose ONLY ('kel-gateway', 8000), got {sorted(exposed_backends)}"
        )

    if not any(
        p["spec"]["targetRef"]["name"] == "kel-gateway"
        and p["spec"]["default"].get("timeoutSec", 0) >= 3600
        for p in backend_policies
    ):
        errors.append(f"{path.name}: kel-gateway GCPBackendPolicy must set WebSocket-safe timeoutSec >= 3600")

    if not any(
        p["spec"]["targetRef"]["name"] == "kel-gateway"
        and p["spec"]["default"]["config"]["httpHealthCheck"]["requestPath"] == "/ready"
        for p in health_policies
    ):
        errors.append(f"{path.name}: kel-gateway HealthCheckPolicy must probe /ready")

    gw_cfg = configmaps.get("kel-gateway-config", {})
    errors.extend(validate_trusted_proxy(gw_cfg, f"{path.name}/kel-gateway-config"))
    return errors


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        print("usage: verify_ingress_exposure.py <rendered.yaml> [...]", file=sys.stderr)
        return 2
    errors: list[str] = []
    for raw in argv[1:]:
        errors.extend(verify_file(pathlib.Path(raw)))
    if errors:
        for err in errors:
            print(f"ERROR: {err}", file=sys.stderr)
        return 1
    print(f"Ingress exposure verification passed for {len(argv) - 1} rendered file(s).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
