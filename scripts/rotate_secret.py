#!/usr/bin/env python3
"""Coordinate GCP Secret Manager version rotation and GKE CSI rollout with rollback (KEL-102)."""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import subprocess
import sys
import urllib.error
import urllib.request

# Consumers ordered producers-before-consumers; workers stay Recreate isolated (KEL-293).
SECRET_CONSUMERS: dict[str, list[str]] = {
    "jwt-secret": [
        "kel-identity",
        "kel-academic-api",
        "kel-academic-worker",
        "kel-billing-api",
        "kel-billing-worker",
        "kel-chat",
        "kel-gateway",
    ],
    "internal-service-credential": [
        "kel-identity",
        "kel-academic-api",
        "kel-academic-worker",
        "kel-billing-api",
        "kel-billing-worker",
        "kel-chat",
    ],
    "platform-factor-key": ["kel-identity"],
    "redis-auth": ["kel-identity", "kel-gateway"],
    "resend-api-key": [
        "kel-identity",
        "kel-academic-api",
        "kel-academic-worker",
        "kel-billing-api",
        "kel-billing-worker",
    ],
    "google-maps-api-key": ["kel-identity"],
    "duitku-api-key": ["kel-billing-api", "kel-billing-worker"],
    "duitku-merchant-code": ["kel-billing-api", "kel-billing-worker"],
    "identity-db-runtime": ["kel-identity"],
    "academic-db-runtime": ["kel-academic-api", "kel-academic-worker"],
    "billing-db-runtime": ["kel-billing-api", "kel-billing-worker"],
    "chat-db-runtime": ["kel-chat"],
    "identity-db-migrator": [],
    "academic-db-migrator": [],
    "billing-db-migrator": [],
    "chat-db-migrator": [],
    "fcm-service-account": ["kel-chat"],
}


def validate_secret_payload(secret_value: str) -> None:
    """Enforce zero trailing newline hygiene (KEL-299) and non-empty payload."""
    if not secret_value:
        raise ValueError("secret value must not be empty")
    if len(secret_value.encode("utf-8")) > 16384:
        raise ValueError("secret value exceeds 16384 bytes")
    if secret_value.endswith("\n") or secret_value.endswith("\r"):
        raise ValueError("secret value must not contain trailing newline")


def redact_secret(text: str, secret_value: str) -> str:
    """Ensure plaintext secret never appears in logs, exceptions, or audit JSON."""
    if secret_value and secret_value in text:
        return text.replace(secret_value, "[REDACTED]")
    return text


class CommandRunner:
    def __init__(self, dry_run: bool = False) -> None:
        self.dry_run = dry_run
        self.commands: list[list[str]] = []

    def run(self, cmd: list[str], stdin_text: str | None = None) -> str:
        self.commands.append(cmd)
        if self.dry_run:
            if "versions" in cmd and "add" in cmd:
                return "projects/dry-run/secrets/placeholder/versions/999"
            return ""
        proc = subprocess.run(cmd, input=stdin_text, text=True, capture_output=True, check=False)
        if proc.returncode != 0:
            err = redact_secret(proc.stderr.strip(), stdin_text or "")
            raise RuntimeError(f"command failed ({proc.returncode}): {' '.join(cmd)}: {err}")
        return proc.stdout.strip()


def execute_secret_rotation(
    project_id: str,
    environment: str,
    namespace: str,
    secret_key: str,
    secret_value: str,
    runner: CommandRunner,
    timeout_seconds: int = 300,
) -> dict:
    if secret_key not in SECRET_CONSUMERS:
        raise ValueError(f"unknown secret key: {secret_key}")
    validate_secret_payload(secret_value)

    gcp_secret_name = f"{environment}-{secret_key}"
    consumers = SECRET_CONSUMERS[secret_key]

    # Always pass secret payload on stdin — NEVER as a CLI argument.
    added_raw = runner.run(
        [
            "gcloud",
            "secrets",
            "versions",
            "add",
            gcp_secret_name,
            f"--project={project_id}",
            "--data-file=-",
            "--format=value(name)",
        ],
        stdin_text=secret_value,
    )
    target_version = added_raw.rsplit("/", 1)[-1].strip() or "unknown"

    deployment_states: list[dict] = []
    rolled_back = False
    failure_reason = ""
    restarted: list[str] = []

    for dep_name in consumers:
        try:
            runner.run(["kubectl", "rollout", "restart", f"deployment/{dep_name}", "-n", namespace])
            runner.run(
                [
                    "kubectl",
                    "rollout",
                    "status",
                    f"deployment/{dep_name}",
                    "-n",
                    namespace,
                    f"--timeout={timeout_seconds}s",
                ]
            )
            deployment_states.append({"name": dep_name, "status": "applied"})
            restarted.append(dep_name)
        except RuntimeError as exc:
            failure_reason = redact_secret(str(exc), secret_value)
            deployment_states.append({"name": dep_name, "status": "failed"})
            # Disable failed secret version and restart consumers to pick up previous enabled version.
            try:
                runner.run(
                    [
                        "gcloud",
                        "secrets",
                        "versions",
                        "disable",
                        target_version,
                        f"--secret={gcp_secret_name}",
                        f"--project={project_id}",
                    ]
                )
            except RuntimeError:
                pass
            for rollback_dep in reversed([*restarted, dep_name]):
                try:
                    runner.run(
                        [
                            "kubectl",
                            "rollout",
                            "restart",
                            f"deployment/{rollback_dep}",
                            "-n",
                            namespace,
                        ]
                    )
                except RuntimeError:
                    pass
            rolled_back = True
            break

    status = "rolled_back" if rolled_back else "applied"
    audit = {
        "environment": environment,
        "namespace": namespace,
        "secret_key": secret_key,
        "gcp_secret_name": gcp_secret_name,
        "target_secret_version": target_version,
        "status": status,
        "rolled_back": rolled_back,
        "reason": failure_reason,
        "deployments": deployment_states,
        "timestamp_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
    }
    return json.loads(redact_secret(json.dumps(audit), secret_value))


def post_rotation_report(report_url: str, token: str, audit: dict) -> None:
    payload = json.dumps(
        {
            "status": audit["status"],
            "reason": audit.get("reason") or f"GKE CSI rotation status: {audit['status']}",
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
        raise RuntimeError(f"failed to report rotation status: HTTP {exc.code}") from exc


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Rotate a GCP Secret Manager secret and restart GKE CSI consumers.")
    parser.add_argument("--project-id", required=True)
    parser.add_argument("--environment", required=True)
    parser.add_argument("--namespace", required=True)
    parser.add_argument("--secret-key", required=True, choices=sorted(SECRET_CONSUMERS))
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--report-url", default=None)
    args = parser.parse_args(argv)

    secret_value = sys.stdin.read()
    runner = CommandRunner(dry_run=args.dry_run)
    audit = execute_secret_rotation(
        project_id=args.project_id,
        environment=args.environment,
        namespace=args.namespace,
        secret_key=args.secret_key,
        secret_value=secret_value,
        runner=runner,
    )
    print(json.dumps(audit, indent=2))
    if args.report_url and not args.dry_run:
        token = os.environ.get("PLATFORM_ADMIN_TOKEN", "")
        if token:
            post_rotation_report(args.report_url, token, audit)
    return 0 if audit["status"] == "applied" else 1


if __name__ == "__main__":
    raise SystemExit(main())
