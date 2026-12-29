#!/usr/bin/env python3
"""Verify single-owner worker/chat pod invariants during GKE staging rollouts (KEL-296)."""
from __future__ import annotations

import argparse
import json
import subprocess
import sys


SINGLE_OWNER_LABELS = (
    "app.kubernetes.io/name=kel-academic,kelolakelas.dev/role=worker",
    "app.kubernetes.io/name=kel-billing,kelolakelas.dev/role=worker",
    "app.kubernetes.io/name=kel-chat",
)


def evaluate_pod_counts(pod_lists: dict[str, list[dict]]) -> list[str]:
    """Ensure at most 1 non-terminated pod exists per single-owner label selector."""
    errors: list[str] = []
    for selector, pods in pod_lists.items():
        active = [
            p["metadata"]["name"]
            for p in pods
            if p.get("status", {}).get("phase") not in ("Succeeded", "Failed")
        ]
        if len(active) > 1:
            errors.append(f"selector {selector!r} has {len(active)} active pods: {active}")
    return errors


def check_cluster(namespace: str, kubectl_bin: str = "kubectl") -> list[str]:
    pod_lists: dict[str, list[dict]] = {}
    for selector in SINGLE_OWNER_LABELS:
        raw = subprocess.check_output(
            [kubectl_bin, "get", "pods", "-n", namespace, "-l", selector, "-o", "json"],
            text=True,
        )
        pod_lists[selector] = json.loads(raw).get("items", [])
    return evaluate_pod_counts(pod_lists)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Assert <= 1 active pod for Recreate workers and chat.")
    parser.add_argument("--namespace", default="kelolakelas-staging")
    args = parser.parse_args(argv)
    errors = check_cluster(args.namespace)
    if errors:
        for err in errors:
            print(f"ERROR: {err}", file=sys.stderr)
        return 1
    print("Single-owner pod check passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
