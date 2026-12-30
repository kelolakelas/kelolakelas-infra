#!/usr/bin/env python3
"""Controlled GKE ConfigMap rollout, validation, status reporting, and rollback (KEL-100, KEL-101)."""
from __future__ import annotations

import argparse
import datetime as dt
import ipaddress
import json
import pathlib
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request

# Dependency-ordered Deployment targets per application; workers stay isolated (Recreate, KEL-293).
APP_TARGETS: dict[str, dict] = {
    "api-gateway": {
        "configmap": "kel-gateway-config",
        "deployments": [
            {"name": "kel-gateway", "strategy": "RollingUpdate", "role": "api"},
        ],
    },
    "identity": {
        "configmap": "kel-identity-config",
        "deployments": [
            {"name": "kel-identity", "strategy": "RollingUpdate", "role": "api"},
        ],
    },
    "academic": {
        "configmap": "kel-academic-config",
        "deployments": [
            {"name": "kel-academic-api", "strategy": "RollingUpdate", "role": "api"},
            {"name": "kel-academic-worker", "strategy": "Recreate", "role": "worker"},
        ],
    },
    "billing": {
        "configmap": "kel-billing-config",
        "deployments": [
            {"name": "kel-billing-api", "strategy": "RollingUpdate", "role": "api"},
            {"name": "kel-billing-worker", "strategy": "Recreate", "role": "worker"},
        ],
    },
    "chat": {
        "configmap": "kel-chat-config",
        "deployments": [
            {"name": "kel-chat", "strategy": "Recreate", "role": "api"},
        ],
    },
}

WORKER_ENABLE_FLAGS = {
    "SESSION_GENERATION_WORKER_ENABLED",
    "SESSION_REMINDER_WORKER_ENABLED",
    "PARENT_NOTIFICATION_WORKER_ENABLED",
    "PRIVATE_REQUEST_CHAT_WORKER_ENABLED",
    "BILLING_WORKERS_ENABLED",
    "TRANSACTION_EXPIRY_WORKER_ENABLED",
    "PAYMENT_RECONCILIATION_WORKER_ENABLED",
    "SUBSCRIPTION_WORKER_ENABLED",
}

ENV_POOL_LIMITS = {
    "dev-budget": 20,
    "staging": 100,
    "production": 100,
}


def _parse_int(data: dict[str, str], key: str, default: int) -> int:
    raw = str(data.get(key, "")).strip()
    if raw == "":
        return default
    return int(raw)


def _validate_origin(raw: str, key: str) -> list[str]:
    if not raw:
        return []
    parsed = urllib.parse.urlsplit(raw)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        return [f"{key} must be an absolute http(s) origin"]
    if parsed.username or parsed.password or "@" in parsed.netloc:
        return [f"{key} must not contain user info"]
    if parsed.path not in ("", "/") or parsed.query or parsed.fragment:
        return [f"{key} must be an origin without path, query, or fragment"]
    return []


def _validate_proxy_cidrs(raw: str) -> list[str]:
    errors: list[str] = []
    for entry in (part.strip() for part in raw.split(",")):
        if not entry:
            errors.append("TRUSTED_PROXY_CIDRS contains an empty entry")
            continue
        if "%" in entry:
            errors.append(f"TRUSTED_PROXY_CIDRS entry {entry!r} must not contain a zone")
            continue
        try:
            net = ipaddress.ip_network(entry, strict=False)
        except ValueError:
            errors.append(f"TRUSTED_PROXY_CIDRS entry {entry!r} is not a valid IP or CIDR")
            continue
        if net.prefixlen == 0:
            errors.append(f"TRUSTED_PROXY_CIDRS entry {entry!r} must not trust every address")
    return errors


def validate_config(
    application: str,
    environment: str,
    merged: dict[str, str],
    web_origin: str | None = None,
) -> list[str]:
    """Validate non-secret config invariants before touching Kubernetes."""
    if application not in APP_TARGETS:
        return [f"Unknown application: {application}"]

    errors: list[str] = []

    # Never allow worker enable toggles inside shared API/worker ConfigMaps (KEL-293).
    for flag in sorted(WORKER_ENABLE_FLAGS & set(merged.keys())):
        errors.append(
            f"{flag} must remain pinned per Deployment manifest (KEL-293), not in shared ConfigMap"
        )

    if application == "api-gateway":
        try:
            write_t = _parse_int(merged, "SERVER_WRITE_TIMEOUT_SECONDS", 60)
            upstream_t = _parse_int(merged, "PROXY_UPSTREAM_TIMEOUT_SECONDS", 30)
            if write_t <= upstream_t:
                errors.append(
                    "SERVER_WRITE_TIMEOUT_SECONDS must be greater than PROXY_UPSTREAM_TIMEOUT_SECONDS"
                )
        except ValueError:
            errors.append("Gateway timeout values must be integers")

        cidrs = str(merged.get("TRUSTED_PROXY_CIDRS", "")).strip()
        header = str(merged.get("TRUSTED_CLIENT_IP_HEADER", "")).strip()
        if bool(cidrs) != bool(header):
            errors.append(
                "TRUSTED_PROXY_CIDRS and TRUSTED_CLIENT_IP_HEADER must be configured together"
            )
        elif cidrs:
            errors.extend(_validate_proxy_cidrs(cidrs))

        app_url = str(merged.get("APP_URL", "")).strip()
        errors.extend(_validate_origin(app_url, "APP_URL"))
        if web_origin and app_url and app_url.rstrip("/") != web_origin.rstrip("/"):
            errors.append(
                f"APP_URL ({app_url}) does not match expected web origin ({web_origin})"
            )

    if "DB_MAX_CONNECTIONS" in merged:
        limit = ENV_POOL_LIMITS.get(environment, 100)
        try:
            pool = _parse_int(merged, "DB_MAX_CONNECTIONS", 1)
            if pool < 1 or pool > limit:
                errors.append(
                    f"DB_MAX_CONNECTIONS ({pool}) must be between 1 and {limit} for {environment}"
                )
        except ValueError:
            errors.append("DB_MAX_CONNECTIONS must be an integer")

    if application == "billing":
        try:
            reminder = _parse_int(merged, "SUBSCRIPTION_PAYMENT_REMINDER_INTERVAL_DAYS", 3)
            expiry = _parse_int(merged, "SUBSCRIPTION_PAYMENT_EXPIRY_PERIOD_DAYS", 14)
            if reminder < 1 or expiry < 1 or reminder >= expiry:
                errors.append(
                    "SUBSCRIPTION_PAYMENT_REMINDER_INTERVAL_DAYS must be positive and less than SUBSCRIPTION_PAYMENT_EXPIRY_PERIOD_DAYS"
                )
        except ValueError:
            errors.append("Billing reminder/expiry values must be integers")

        if "WITHDRAWAL_MINIMUM_AMOUNT" in merged:
            try:
                if _parse_int(merged, "WITHDRAWAL_MINIMUM_AMOUNT", 50000) < 10000:
                    errors.append("WITHDRAWAL_MINIMUM_AMOUNT must be at least 10000")
            except ValueError:
                errors.append("WITHDRAWAL_MINIMUM_AMOUNT must be an integer")

    if application == "academic" and "SESSION_GENERATION_HORIZON_MONTHS" in merged:
        try:
            horizon = _parse_int(merged, "SESSION_GENERATION_HORIZON_MONTHS", 1)
            if horizon < 1 or horizon > 12:
                errors.append("SESSION_GENERATION_HORIZON_MONTHS must be between 1 and 12")
        except ValueError:
            errors.append("SESSION_GENERATION_HORIZON_MONTHS must be an integer")

    for key, val in merged.items():
        if key.endswith("_INTERVAL_SECONDS") or key.endswith("_INTERVAL_MINUTES"):
            try:
                if int(val) < 1:
                    errors.append(f"{key} must be a positive integer")
            except ValueError:
                errors.append(f"{key} must be an integer")

    return errors


class KubectlRunner:
    def __init__(self, dry_run: bool = False) -> None:
        self.dry_run = dry_run
        self.commands: list[list[str]] = []

    def run(self, args: list[str], stdin_text: str | None = None) -> str:
        cmd = ["kubectl", *args]
        self.commands.append(cmd)
        if self.dry_run:
            return ""
        proc = subprocess.run(cmd, input=stdin_text, text=True, capture_output=True, check=False)
        if proc.returncode != 0:
            raise RuntimeError(f"command failed ({proc.returncode}): {' '.join(cmd)}")
        return proc.stdout.strip()


def _parse_replicas(raw_json: str) -> dict[str, int]:
    if not raw_json:
        return {"desired": 1, "updated": 1, "ready": 1}
    obj = json.loads(raw_json)
    spec = obj.get("spec", {})
    status = obj.get("status", {})
    return {
        "desired": int(spec.get("replicas", 0)),
        "updated": int(status.get("updatedReplicas", 0)),
        "ready": int(status.get("readyReplicas", 0)),
    }


def _patch_configmap(runner: KubectlRunner, namespace: str, name: str, updates: dict[str, str]) -> None:
    patch = json.dumps({"data": updates})
    runner.run(["patch", "configmap", name, "-n", namespace, "--type=merge", "-p", patch])


def execute_config_rollout(
    application: str,
    environment: str,
    namespace: str,
    current_data: dict[str, str],
    updates: dict[str, str],
    runner: KubectlRunner,
    web_origin: str | None = None,
    timeout_seconds: int = 300,
) -> dict:
    """Validate, patch ConfigMap, roll out Deployments in order, and rollback on failure."""
    merged = {**current_data, **updates}
    errors = validate_config(application, environment, merged, web_origin=web_origin)
    if errors:
        raise ValueError("config validation failed: " + "; ".join(errors))

    target = APP_TARGETS[application]
    cm_name = target["configmap"]
    previous_subset = {k: current_data.get(k) for k in updates}
    deployment_states: list[dict] = []

    _patch_configmap(runner, namespace, cm_name, updates)

    applied_deployments: list[str] = []
    rolled_back = False
    failure_reason = ""

    for dep in target["deployments"]:
        dep_name = dep["name"]
        try:
            runner.run(["rollout", "restart", f"deployment/{dep_name}", "-n", namespace])
            runner.run(
                [
                    "rollout",
                    "status",
                    f"deployment/{dep_name}",
                    "-n",
                    namespace,
                    f"--timeout={timeout_seconds}s",
                ]
            )
            raw = runner.run(["get", "deployment", dep_name, "-n", namespace, "-o", "json"])
            replicas = _parse_replicas(raw)
            if not runner.dry_run and replicas["ready"] < replicas["desired"]:
                raise RuntimeError(f"{dep_name} ready replicas below desired")
            deployment_states.append(
                {
                    "name": dep_name,
                    "strategy": dep["strategy"],
                    "status": "applied",
                    "replicas": replicas,
                }
            )
            applied_deployments.append(dep_name)
        except RuntimeError as exc:
            failure_reason = str(exc)
            deployment_states.append(
                {
                    "name": dep_name,
                    "strategy": dep["strategy"],
                    "status": "failed",
                }
            )
            # Roll back ConfigMap and restart affected deployments cleanly.
            _patch_configmap(runner, namespace, cm_name, previous_subset)
            for rollback_name in reversed([*applied_deployments, dep_name]):
                try:
                    runner.run(["rollout", "restart", f"deployment/{rollback_name}", "-n", namespace])
                except RuntimeError:
                    pass
            rolled_back = True
            break

    if rolled_back:
        status = "partial" if applied_deployments else "failed"
    elif all(d["status"] == "applied" for d in deployment_states):
        status = "applied"
    else:
        status = "pending"

    return {
        "application": application,
        "environment": environment,
        "namespace": namespace,
        "configmap": cm_name,
        "updated_keys": sorted(updates.keys()),
        "status": status,
        "rolled_back": rolled_back,
        "reason": failure_reason,
        "deployments": deployment_states,
        "timestamp_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
    }


def post_report(report_url: str, token: str, version_id: int, audit: dict) -> None:
    payload = json.dumps(
        {
            "version_id": version_id,
            "status": "rollback" if audit["rolled_back"] else audit["status"],
            "reason": audit.get("reason") or f"GKE rollout status: {audit['status']}",
            "deployments": audit["deployments"],
        }
    ).encode("utf-8")
    req = urllib.request.Request(
        report_url,
        data=payload,
        method="POST",
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            resp.read()
    except urllib.error.HTTPError as exc:
        raise RuntimeError(f"failed to report rollout status: HTTP {exc.code}") from exc


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Apply validated ConfigMap rollout with rollback.")
    parser.add_argument("--application", required=True, choices=sorted(APP_TARGETS))
    parser.add_argument("--environment", required=True)
    parser.add_argument("--namespace", required=True)
    parser.add_argument("--updates-json", required=True, type=pathlib.Path)
    parser.add_argument("--web-origin", default=None)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--report-url", default=None)
    parser.add_argument("--version-id", type=int, default=None)
    args = parser.parse_args(argv)

    updates = json.loads(args.updates_json.read_text(encoding="utf-8"))
    runner = KubectlRunner(dry_run=args.dry_run)
    cm_name = APP_TARGETS[args.application]["configmap"]
    current_data: dict[str, str] = {}
    if not args.dry_run:
        raw = runner.run(["get", "configmap", cm_name, "-n", args.namespace, "-o", "json"])
        current_data = json.loads(raw).get("data", {})

    audit = execute_config_rollout(
        application=args.application,
        environment=args.environment,
        namespace=args.namespace,
        current_data=current_data,
        updates={k: str(v) for k, v in updates.items()},
        runner=runner,
        web_origin=args.web_origin,
    )
    print(json.dumps(audit, indent=2))
    if args.report_url and args.version_id and not args.dry_run:
        import os

        token = os.environ.get("PLATFORM_ADMIN_TOKEN", "")
        if token:
            post_report(args.report_url, token, args.version_id, audit)
    return 0 if audit["status"] == "applied" else 1


if __name__ == "__main__":
    raise SystemExit(main())
