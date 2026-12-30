"""Offline tests for KEL-298 rollback compatibility checks and DR drill script."""
from __future__ import annotations

import pathlib
import subprocess
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "scripts" / "lib"))

import release_manifest  # noqa: E402
import rollback_production  # noqa: E402


def sample_deployments() -> list[dict]:
    docs: list[dict] = []
    for dep, container in (
        ("kel-identity", "identity-server"),
        ("kel-academic-api", "academic-server"),
        ("kel-academic-worker", "academic-server"),
        ("kel-billing-api", "billing-server"),
        ("kel-billing-worker", "billing-server"),
        ("kel-chat", "chat-server"),
        ("kel-gateway", "kel-gateway"),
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


def clean_ledgers() -> dict[str, dict]:
    return {
        "identity": {"version": 20, "dirty": False},
        "academic": {"version": 1790900007, "dirty": False},
        "billing": {"version": 20261006000000, "dirty": False},
        "chat": {"version": 5, "dirty": False},
    }


class RollbackAndDrTest(unittest.TestCase):
    def setUp(self) -> None:
        self.manifest = release_manifest.load_manifest(ROOT / "releases" / "production" / "digests.yaml")

    def test_dirty_schema_blocks_rollback(self) -> None:
        ledgers = clean_ledgers()
        ledgers["billing"]["dirty"] = True
        with self.assertRaises(RuntimeError):
            rollback_production.execute_rollback(self.manifest, sample_deployments(), ledgers, dry_run=True)

    def test_reverse_rollback_order(self) -> None:
        audit = rollback_production.execute_rollback(
            self.manifest, sample_deployments(), clean_ledgers(), dry_run=True
        )
        self.assertEqual(audit["status"], "dry_run_ok")
        self.assertEqual(audit["stages"][0]["deployments"], ["kel-gateway"])
        self.assertEqual(audit["stages"][1]["deployments"], ["kel-academic-worker", "kel-billing-worker"])
        self.assertEqual(audit["stages"][-1]["deployments"], ["kel-identity"])

    def test_restore_drill_dry_run_safe(self) -> None:
        out = subprocess.check_output(
            ["bash", str(ROOT / "scripts" / "restore_backup_drill.sh"), "--dry-run"],
            text=True,
        )
        self.assertIn("Dry-run mode", out)
        self.assertIn("kelolakelas_billing", out)


if __name__ == "__main__":
    unittest.main()
