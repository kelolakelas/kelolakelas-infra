"""Offline unit tests for Track D ConfigMap rollout and GCP Secret Manager rotation scripts."""
from __future__ import annotations

import json
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import apply_config_rollout  # noqa: E402
import rotate_secret  # noqa: E402


class FakeKubectl(apply_config_rollout.KubectlRunner):
    def __init__(self, fail_on: str | None = None, ready_below_desired: bool = False) -> None:
        super().__init__(dry_run=False)
        self.fail_on = fail_on
        self.ready_below_desired = ready_below_desired

    def run(self, args: list[str], stdin_text: str | None = None) -> str:
        cmd = ["kubectl", *args]
        self.commands.append(cmd)
        if self.fail_on and args[:2] == ["rollout", "status"] and self.fail_on in args[2]:
            raise RuntimeError(f"rollout failed for {args[2]}")
        if args[:2] == ["get", "deployment"]:
            return json.dumps(
                {
                    "spec": {"replicas": 2},
                    "status": {
                        "updatedReplicas": 2,
                        "readyReplicas": 1 if self.ready_below_desired else 2,
                    },
                }
            )
        return ""


class FakeRotationRunner(rotate_secret.CommandRunner):
    def __init__(self, fail_on: str | None = None, secret_to_echo: str = "") -> None:
        super().__init__(dry_run=False)
        self.fail_on = fail_on
        self.secret_to_echo = secret_to_echo
        self.stdin_values: list[str | None] = []

    def run(self, cmd: list[str], stdin_text: str | None = None) -> str:
        self.commands.append(cmd)
        self.stdin_values.append(stdin_text)
        if cmd[:4] == ["gcloud", "secrets", "versions", "add"]:
            return "projects/kelolakelas-519217/secrets/production-jwt-secret/versions/12"
        if self.fail_on and cmd[:3] == ["kubectl", "rollout", "status"] and self.fail_on in cmd[3]:
            raise RuntimeError(f"boom {self.secret_to_echo}")
        return ""


class ConfigRolloutTest(unittest.TestCase):
    def test_rejects_unsafe_gateway_and_service_configs(self) -> None:
        self.assertTrue(
            apply_config_rollout.validate_config(
                "api-gateway",
                "production",
                {"SERVER_WRITE_TIMEOUT_SECONDS": "30", "PROXY_UPSTREAM_TIMEOUT_SECONDS": "30"},
            )
        )
        self.assertTrue(
            apply_config_rollout.validate_config(
                "api-gateway",
                "production",
                {"TRUSTED_PROXY_CIDRS": "10.0.0.0/8", "TRUSTED_CLIENT_IP_HEADER": ""},
            )
        )
        self.assertTrue(
            apply_config_rollout.validate_config(
                "api-gateway",
                "production",
                {"TRUSTED_PROXY_CIDRS": "0.0.0.0/0", "TRUSTED_CLIENT_IP_HEADER": "X-Forwarded-For"},
            )
        )
        self.assertTrue(
            apply_config_rollout.validate_config(
                "api-gateway",
                "production",
                {"APP_URL": "https://www.kelolakelas.com/bad-path"},
            )
        )
        self.assertTrue(
            apply_config_rollout.validate_config(
                "identity",
                "production",
                {"DB_MAX_CONNECTIONS": "50"},
            )
        )
        self.assertTrue(
            apply_config_rollout.validate_config(
                "billing",
                "production",
                {
                    "SUBSCRIPTION_PAYMENT_REMINDER_INTERVAL_DAYS": "14",
                    "SUBSCRIPTION_PAYMENT_EXPIRY_PERIOD_DAYS": "14",
                },
            )
        )
        self.assertTrue(
            apply_config_rollout.validate_config(
                "academic",
                "production",
                {"SESSION_GENERATION_WORKER_ENABLED": "true"},
            )
        )

    def test_academic_rollout_keeps_api_before_worker_order(self) -> None:
        runner = FakeKubectl()
        audit = apply_config_rollout.execute_config_rollout(
            application="academic",
            environment="production",
            namespace="kelolakelas-prod",
            current_data={"CATALOG_POLICY_CACHE_TTL_SECONDS": "15"},
            updates={"CATALOG_POLICY_CACHE_TTL_SECONDS": "30"},
            runner=runner,
        )
        self.assertEqual(audit["status"], "applied")
        self.assertEqual(
            [d["name"] for d in audit["deployments"]],
            ["kel-academic-api", "kel-academic-worker"],
        )
        self.assertEqual(audit["deployments"][1]["strategy"], "Recreate")

    def test_partial_failure_triggers_configmap_restore_and_rollback(self) -> None:
        runner = FakeKubectl(fail_on="kel-academic-worker")
        audit = apply_config_rollout.execute_config_rollout(
            application="academic",
            environment="production",
            namespace="kelolakelas-prod",
            current_data={"CATALOG_POLICY_CACHE_TTL_SECONDS": "15"},
            updates={"CATALOG_POLICY_CACHE_TTL_SECONDS": "30"},
            runner=runner,
        )
        self.assertEqual(audit["status"], "partial")
        self.assertTrue(audit["rolled_back"])
        patch_cmds = [c for c in runner.commands if c[1] == "patch"]
        self.assertEqual(len(patch_cmds), 2)
        self.assertIn('"15"', patch_cmds[1][-1])


class SecretRotationTest(unittest.TestCase):
    def test_rejects_trailing_newline_and_empty(self) -> None:
        for bad in ("", "secret\n", "secret\r", "secret\r\n"):
            with self.assertRaises(ValueError):
                rotate_secret.validate_secret_payload(bad)

    def test_rotation_passes_secret_via_stdin_only_and_redacts_errors(self) -> None:
        secret = "ultra-sensitive-token-value-123"
        runner = FakeRotationRunner(fail_on="kel-gateway", secret_to_echo=secret)
        audit = rotate_secret.execute_secret_rotation(
            project_id="kelolakelas-519217",
            environment="production",
            namespace="kelolakelas-prod",
            secret_key="jwt-secret",
            secret_value=secret,
            runner=runner,
        )
        self.assertEqual(audit["status"], "rolled_back")
        self.assertTrue(audit["rolled_back"])
        self.assertEqual(audit["target_secret_version"], "12")
        serialized = json.dumps(audit)
        self.assertNotIn(secret, serialized)
        for cmd in runner.commands:
            self.assertNotIn(secret, " ".join(cmd))
        self.assertEqual(runner.stdin_values[0], secret)
        disable_cmds = [c for c in runner.commands if c[:4] == ["gcloud", "secrets", "versions", "disable"]]
        self.assertEqual(len(disable_cmds), 1)
        self.assertEqual(disable_cmds[0][4], "12")


if __name__ == "__main__":
    unittest.main()
