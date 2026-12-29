"""Offline tests for KEL-297 load, resilience, and capacity/cost modules."""
from __future__ import annotations

import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "ops" / "loadtest"))
sys.path.insert(0, str(ROOT / "scripts"))

import capacity_model  # noqa: E402
import load_profile  # noqa: E402
import resilience_checks  # noqa: E402


class CapacityResilienceTest(unittest.TestCase):
    def test_load_profile_summary(self) -> None:
        calls = iter([(True, 10.0), (True, 20.0), (False, 50.0)] * 20)

        def fake_hit(_url: str):
            return next(calls, (True, 15.0))

        result = load_profile.run_profile("https://staging.example.invalid", "normal", request_fn=fake_hit)
        self.assertEqual(result["total_requests"], 50)
        self.assertGreater(result["p95_ms"], 0.0)
        self.assertGreater(result["error_rate"], 0.0)

    def test_secret_redaction_scan(self) -> None:
        clean = "INFO request_id=abc method=GET path=/ready status=200 latency_ms=4"
        self.assertEqual(resilience_checks.scan_logs_for_secrets(clean), [])
        leaked = "ERROR connecting postgres://app:hunter2@127.0.0.1:5432/kelolakelas_identity"
        self.assertIn("DATABASE_URL password", resilience_checks.scan_logs_for_secrets(leaked))

    def test_capacity_model_totals(self) -> None:
        dev_budget = capacity_model.estimate_environment("dev-budget")
        stg = capacity_model.estimate_environment("staging")
        prod = capacity_model.estimate_environment("production")
        self.assertLess(dev_budget["monthly_usd_estimate"], 40.0)
        self.assertLess(dev_budget["monthly_usd_estimate"], stg["monthly_usd_estimate"])
        self.assertGreater(prod["monthly_usd_estimate"], stg["monthly_usd_estimate"])


if __name__ == "__main__":
    unittest.main()
