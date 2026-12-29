#!/usr/bin/env python3
"""Safe rollback orchestrator for GKE staging Rust backend (KEL-298)."""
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

# Roll back consumers before producers so older servers never call incompatible peers.
ROLLBACK_STAGES = (
    ("kel-gateway",),
    ("kel-academic-worker", "kel-billing-worker"),
    ("kel-academic-api", "kel-billing-api", "kel-chat"),
    ("kel-identity",),
)


def check_schema_compatibility(
    target_heads: dict[str, int],
    observed_ledgers: dict[str, dict],
) -> list[str]:
    """Fail closed if any database is dirty or differs from the target manifest head."""
    errors: list[str] = []
    for svc, target_ver in target_heads.items():
        ledger = observed_ledgers.get(svc)
        if not ledger:
            errors.append(f"{svc}: missing observed schema_migrations status")
            continue
        if ledger.get("dirty"):
            errors.append(f"{svc}: schema_migrations is dirty at version {ledger.get('version')}")
        elif int(ledger.get("version", -1)) < target_ver:
            errors.append(
                f"{svc}: database version {ledger.get('version')} is behind target manifest {target_ver}"
            )
    return errors


def execute_rollback(
    target_manifest: dict,
    rendered_docs: list[dict],
    observed_ledgers: dict[str, dict],
    dry_run: bool,
    run_cmd=None,
) -> dict:
    errors = check_schema_compatibility(target_manifest["schema_heads"], observed_ledgers)
    if errors:
        raise RuntimeError("rollback blocked by schema check: " + "; ".join(errors))

    namespace = target_manifest["namespace"]
    pinned = release_manifest.pin_docs(copy.deepcopy(rendered_docs), target_manifest)
    deployments = {d["metadata"]["name"]: d for d in pinned if d.get("kind") == "Deployment"}

    executed: list[list[str]] = []

    def _run(args: list[str], stdin_text: str | None = None) -> None:
        cmd = ["kubectl", *args]
        executed.append(cmd)
        if dry_run:
            return
        if run_cmd is not None:
            run_cmd(args, stdin_text)
            return
        proc = subprocess.run(cmd, input=stdin_text, text=True, capture_output=True, check=False)
        if proc.returncode != 0:
            raise RuntimeError(f"command failed ({proc.returncode}): {' '.join(cmd)}\n{proc.stderr.strip()}")

    stages: list[dict] = []
    for idx, names in enumerate(ROLLBACK_STAGES, start=1):
        docs = [deployments[n] for n in names]
        _run(["apply", "-n", namespace, "-f", "-"], yaml.safe_dump_all(docs))
        for n in names:
            _run(["rollout", "status", "-n", namespace, "--timeout=300s", f"deployment/{n}"])
        stages.append({"stage": f"rollback-stage-{idx}", "deployments": list(names), "status": "ok"})

    return {
        "target_release_id": target_manifest["release_id"],
        "environment": target_manifest["environment"],
        "namespace": namespace,
        "dry_run": dry_run,
        "timestamp_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
        "observed_ledgers": observed_ledgers,
        "target_images": {
            k: release_manifest.image_ref(target_manifest, k) for k in release_manifest.REQUIRED_IMAGES
        },
        "stages": stages,
        "commands_count": len(executed),
        "status": "dry_run_ok" if dry_run else "rolled_back",
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Roll back GKE staging to a previous immutable digest manifest.")
    parser.add_argument("--manifest", required=True, type=pathlib.Path)
    parser.add_argument("--overlay", default=pathlib.Path("k8s/overlays/staging"), type=pathlib.Path)
    parser.add_argument("--ledger-json", required=True, type=pathlib.Path)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--audit-out", type=pathlib.Path, default=None)
    args = parser.parse_args(argv)

    target = release_manifest.load_manifest(args.manifest)
    ledgers = json.loads(args.ledger_json.read_text(encoding="utf-8"))
    rendered = subprocess.check_output(["kubectl", "kustomize", str(args.overlay)], text=True)
    docs = [d for d in yaml.safe_load_all(rendered) if d]
    audit = execute_rollback(target, docs, ledgers, dry_run=args.dry_run)

    payload = json.dumps(audit, indent=2)
    if args.audit_out:
        args.audit_out.write_text(payload + "\n", encoding="utf-8")
    print(payload)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
