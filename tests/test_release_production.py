"""Offline tests for production release orchestration."""
from __future__ import annotations

import copy
import pathlib
import sys
import unittest
import yaml

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "scripts" / "lib"))

import release_manifest  # noqa: E402
import release_production  # noqa: E402


def sample_docs() -> list[dict]:
    docs = [
        {"apiVersion": "v1", "kind": "Namespace", "metadata": {"name": "kelolakelas-prod"}},
        {"apiVersion": "v1", "kind": "Service", "metadata": {"name": "kel-gateway"}},
        {
            "apiVersion": "rbac.authorization.k8s.io/v1",
            "kind": "ClusterRole",
            "metadata": {"name": "secrets-store-csi-driver-gke-secret-sync"},
        },
        {
            "apiVersion": "rbac.authorization.k8s.io/v1",
            "kind": "ClusterRoleBinding",
            "metadata": {"name": "secrets-store-csi-driver-gke-secret-sync"},
        },
    ]
    for name in (
        "kel-db-migrate-identity",
        "kel-db-migrate-academic",
        "kel-db-migrate-billing",
        "kel-db-migrate-chat",
        "kel-db-seed-identity",
    ):
        docs.append(
            {
                "apiVersion": "batch/v1",
                "kind": "Job",
                "metadata": {"name": name},
                "spec": {"template": {"spec": {"containers": [{"name": "kel-db", "image": "kel-db"}]}}},
            }
        )
    for dep, container in (
        ("kel-identity", "identity-server"),
        ("kel-academic-api", "academic-server"),
        ("kel-academic-worker", "academic-server"),
        ("kel-billing-api", "billing-server"),
        ("kel-billing-worker", "billing-server"),
        ("kel-chat", "chat-server"),
        ("kel-gateway", "kel-gateway"),
        ("cloudflared", "cloudflared"),
    ):
        docs.append(
            {
                "apiVersion": "apps/v1",
                "kind": "Deployment",
                "metadata": {"name": dep},
                "spec": {"template": {"spec": {"containers": [{"name": container, "image": container}]}}},
            }
        )
    return docs


class FailingMigrationRunner(release_production.Runner):
    def __init__(self, fail_job: str) -> None:
        super().__init__(dry_run=False)
        self.fail_job = fail_job

    def run(self, args: list[str], stdin_text: str | None = None) -> str:
        self.commands.append(["kubectl", *args])
        if args[0] == "wait" and any(self.fail_job in a for a in args):
            raise RuntimeError("migration failed")
        return ""


class ReleaseProductionTest(unittest.TestCase):
    def setUp(self) -> None:
        self.manifest = release_manifest.load_manifest(ROOT / "releases" / "production" / "digests.yaml")

    def test_rejects_mutable_tag_or_bad_digest(self) -> None:
        bad = copy.deepcopy(self.manifest)
        bad["images"]["kel-gateway"]["digest"] = "latest"
        path = ROOT / "tests" / "_tmp_bad.yaml"
        path.write_text(yaml.safe_dump(bad), encoding="utf-8")
        try:
            with self.assertRaises(release_manifest.ManifestError):
                release_manifest.load_manifest(path)
        finally:
            path.unlink(missing_ok=True)

    def test_dry_run_orders_migrations_before_rollouts(self) -> None:
        runner = release_production.Runner(dry_run=True)
        audit = release_production.execute_release(
            self.manifest, sample_docs(), runner, bootstrap_seed=True, run_suffix="r1"
        )
        self.assertEqual(audit["status"], "dry_run_ok")
        self.assertEqual(audit["stages"][0]["objects"], 4)
        stage_names = [s["stage"] for s in audit["stages"]]
        self.assertEqual(
            stage_names,
            [
                "apply-config",
                "migrate:kel-db-migrate-identity",
                "migrate:kel-db-migrate-academic",
                "migrate:kel-db-migrate-billing",
                "migrate:kel-db-migrate-chat",
                "seed:identity",
                "rollout-stage-1",
                "rollout-stage-2",
                "rollout-stage-3",
                "rollout-stage-4",
                "rollout-stage-5",
            ],
        )

    def test_migration_failure_aborts_before_any_rollout(self) -> None:
        runner = FailingMigrationRunner(fail_job="kel-db-migrate-academic-r2")
        with self.assertRaises(RuntimeError):
            release_production.execute_release(
                self.manifest, sample_docs(), runner, bootstrap_seed=False, run_suffix="r2"
            )
        self.assertFalse(
            any(cmd[1] == "rollout" for cmd in runner.commands),
            "rollout must never execute after migration failure",
        )


if __name__ == "__main__":
    unittest.main()
