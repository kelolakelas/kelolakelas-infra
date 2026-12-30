#!/usr/bin/env python3
"""Orchestrate GKE staging release with strict migration-before-rollout (KEL-295)."""
from __future__ import annotations

import argparse
import copy
import datetime as dt
import json
import pathlib
import subprocess
import sys
import yaml

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent / "lib"))
import release_manifest  # noqa: E402

MIGRATION_JOBS = (
    "kel-db-migrate-identity",
    "kel-db-migrate-academic",
    "kel-db-migrate-billing",
    "kel-db-migrate-chat",
)

SEED_JOB = "kel-db-seed-identity"

ROLLOUT_STAGES = (
    ("kel-identity",),
    ("kel-academic-api", "kel-billing-api", "kel-chat"),
    ("kel-academic-worker", "kel-billing-worker"),
    ("kel-gateway",),
)

CONFIG_KINDS = {
    "Namespace",
    "ClusterRole",
    "ClusterRoleBinding",
    "ServiceAccount",
    "ConfigMap",
    "SecretProviderClass",
    "NetworkPolicy",
    "Service",
    "PodDisruptionBudget",
    "Gateway",
    "HTTPRoute",
    "GCPBackendPolicy",
    "HealthCheckPolicy",
}


class Runner:
    def __init__(self, dry_run: bool, kubectl_bin: str = "kubectl") -> None:
        self.dry_run = dry_run
        self.kubectl_bin = kubectl_bin
        self.commands: list[list[str]] = []

    def run(self, args: list[str], stdin_text: str | None = None) -> str:
        cmd = [self.kubectl_bin, *args]
        self.commands.append(cmd)
        if self.dry_run:
            return ""
        proc = subprocess.run(
            cmd,
            input=stdin_text,
            text=True,
            capture_output=True,
            check=False,
        )
        if proc.returncode != 0:
            raise RuntimeError(
                f"command failed ({proc.returncode}): {' '.join(cmd)}\n{proc.stderr.strip()}"
            )
        return proc.stdout.strip()


def execute_release(
    manifest: dict,
    rendered_docs: list[dict],
    runner: Runner,
    bootstrap_seed: bool,
    run_suffix: str,
) -> dict:
    namespace = manifest["namespace"]
    docs = release_manifest.pin_docs(copy.deepcopy(rendered_docs), manifest)
    audit: dict = {
        "release_id": manifest["release_id"],
        "run_suffix": run_suffix,
        "environment": manifest["environment"],
        "namespace": namespace,
        "dry_run": runner.dry_run,
        "bootstrap_seed": bootstrap_seed,
        "timestamp_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
        "images": {k: release_manifest.image_ref(manifest, k) for k in release_manifest.REQUIRED_IMAGES},
        "commits": {k: manifest["images"][k]["commit"] for k in release_manifest.REQUIRED_IMAGES},
        "schema_heads": manifest["schema_heads"],
        "stages": [],
        "status": "pending",
    }

    config_docs = [d for d in docs if d.get("kind") in CONFIG_KINDS]
    jobs = {d["metadata"]["name"]: d for d in docs if d.get("kind") == "Job"}
    deployments = {d["metadata"]["name"]: d for d in docs if d.get("kind") == "Deployment"}

    # Stage 1: apply non-workload config/policy/service/ingress resources.
    runner.run(["apply", "-n", namespace, "-f", "-"], yaml.safe_dump_all(config_docs))
    audit["stages"].append({"stage": "apply-config", "status": "ok", "objects": len(config_docs)})

    # Stage 2: run sequential migration Jobs — stop immediately on any failure.
    for base_name in MIGRATION_JOBS:
        job_doc = copy.deepcopy(jobs[base_name])
        job_name = f"{base_name}-{run_suffix}"
        job_doc["metadata"]["name"] = job_name
        runner.run(["apply", "-n", namespace, "-f", "-"], yaml.safe_dump(job_doc))
        try:
            runner.run(
                ["wait", "-n", namespace, "--for=condition=complete", "--timeout=600s", f"job/{job_name}"]
            )
        except RuntimeError as exc:
            audit["stages"].append({"stage": f"migrate:{base_name}", "job": job_name, "status": "failed"})
            audit["status"] = "aborted_migration_failure"
            audit["error"] = str(exc)
            raise
        audit["stages"].append({"stage": f"migrate:{base_name}", "job": job_name, "status": "ok"})

    # Stage 3: optional Identity bootstrap seed (first-time DB setup only).
    if bootstrap_seed:
        seed_doc = copy.deepcopy(jobs[SEED_JOB])
        seed_name = f"{SEED_JOB}-{run_suffix}"
        seed_doc["metadata"]["name"] = seed_name
        runner.run(["apply", "-n", namespace, "-f", "-"], yaml.safe_dump(seed_doc))
        try:
            runner.run(
                ["wait", "-n", namespace, "--for=condition=complete", "--timeout=300s", f"job/{seed_name}"]
            )
        except RuntimeError as exc:
            audit["stages"].append({"stage": "seed:identity", "job": seed_name, "status": "failed"})
            audit["status"] = "aborted_seed_failure"
            audit["error"] = str(exc)
            raise
        audit["stages"].append({"stage": "seed:identity", "job": seed_name, "status": "ok"})

    # Stage 4: roll out Deployments strictly in dependency order after migrations succeed.
    stages = list(ROLLOUT_STAGES)
    if "cloudflared" in deployments:
        stages.append(("cloudflared",))
    for stage_idx, names in enumerate(stages, start=1):
        stage_docs = [deployments[n] for n in names]
        runner.run(["apply", "-n", namespace, "-f", "-"], yaml.safe_dump_all(stage_docs))
        for n in names:
            runner.run(["rollout", "status", "-n", namespace, "--timeout=300s", f"deployment/{n}"])
        audit["stages"].append({"stage": f"rollout-stage-{stage_idx}", "deployments": list(names), "status": "ok"})

    audit["status"] = "dry_run_ok" if runner.dry_run else "succeeded"
    return audit


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Release KelolaKelas Rust backend to GKE staging.")
    parser.add_argument("--manifest", required=True, type=pathlib.Path)
    parser.add_argument("--overlay", default=pathlib.Path("k8s/overlays/staging"), type=pathlib.Path)
    parser.add_argument("--bootstrap-seed", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--run-suffix", default=dt.datetime.now(dt.timezone.utc).strftime("%Y%m%d%H%M%S"))
    parser.add_argument("--audit-out", type=pathlib.Path, default=None)
    args = parser.parse_args(argv)

    manifest = release_manifest.load_manifest(args.manifest)
    rendered = subprocess.check_output(
        ["kubectl", "kustomize", str(args.overlay)],
        text=True,
    )
    docs = [d for d in yaml.safe_load_all(rendered) if d]
    runner = Runner(dry_run=args.dry_run)
    audit = execute_release(manifest, docs, runner, args.bootstrap_seed, args.run_suffix)

    payload = json.dumps(audit, indent=2)
    if args.audit_out:
        args.audit_out.write_text(payload + "\n", encoding="utf-8")
    print(payload)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
