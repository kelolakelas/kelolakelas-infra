"""Offline tests for KEL-296 E2E and single-owner pod verification harnesses."""
from __future__ import annotations

import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "ops" / "verification"))

import e2e_production  # noqa: E402
import ws_rollout_check  # noqa: E402


class VerificationHarnessTest(unittest.TestCase):
    @staticmethod
    def _fake_http(calls: list[tuple[str, str]]):
        def fake_http(method, url, payload=None, headers=None):
            calls.append((method, url))
            if url.endswith("/health") or url.endswith("/ready"):
                return e2e_production.HttpResponse(200, {"status": "healthy"})
            if url.endswith("/api/v1/billing/wallets"):
                auth = (headers or {}).get("Authorization", "")
                if "creator" in auth:
                    return e2e_production.HttpResponse(200, {"data": {}})
                if "teacher" in auth:
                    return e2e_production.HttpResponse(403, {"status": "error"})
                return e2e_production.HttpResponse(401, {"status": "error"})
            if url.endswith("/api/v1/catalog/classes"):
                return e2e_production.HttpResponse(200, {"data": {"items": []}})
            if url.endswith("/api/v1/chat/conversations"):
                auth = (headers or {}).get("Authorization", "")
                if "creator" in auth:
                    return e2e_production.HttpResponse(200, {"data": []})
                return e2e_production.HttpResponse(401, {"status": "error"})
            if url.endswith("/api/v1/billing/webhooks/duitku"):
                return e2e_production.HttpResponse(200, {"ok": True})
            return e2e_production.HttpResponse(404, {})

        return fake_http

    def test_e2e_suite_with_mock_http(self) -> None:
        calls: list[tuple[str, str]] = []
        results = e2e_production.run_suite(
            base_url="https://api.example.invalid",
            http_fn=self._fake_http(calls),
            creator_token="creator-jwt",
            teacher_token="teacher-jwt",
            duitku_merchant="D0001",
            duitku_api_key="sandbox-key",
            replay_order_id="ORD-1",
            replay_amount="50000",
        )
        self.assertTrue(all(r.passed for r in results), results)
        self.assertEqual(len(results), 8)
        names = {r.name for r in results}
        self.assertIn("academic_public_catalog", names)
        self.assertIn("chat_creator_conversations_read", names)
        self.assertIn("duitku_callback_idempotent_replay", names)

    def test_e2e_suite_passes_without_duitku_env(self) -> None:
        calls: list[tuple[str, str]] = []
        results = e2e_production.run_suite(
            base_url="https://api.example.invalid",
            http_fn=self._fake_http(calls),
            creator_token="creator-jwt",
            teacher_token="teacher-jwt",
        )
        self.assertTrue(all(r.passed for r in results), results)
        self.assertEqual(len(results), 7)
        names = {r.name for r in results}
        self.assertIn("academic_public_catalog", names)
        self.assertIn("chat_creator_conversations_read", names)
        self.assertNotIn("duitku_callback_idempotent_replay", names)
        self.assertFalse(any("duitku" in url for _, url in calls))

    def test_single_owner_pod_check_flags_duplicates(self) -> None:
        errs = ws_rollout_check.evaluate_pod_counts(
            {
                "app.kubernetes.io/name=kel-billing,kelolakelas.dev/role=worker": [
                    {"metadata": {"name": "w-1"}, "status": {"phase": "Running"}},
                    {"metadata": {"name": "w-2"}, "status": {"phase": "Pending"}},
                ],
                "app.kubernetes.io/name=kel-chat": [
                    {"metadata": {"name": "c-1"}, "status": {"phase": "Running"}},
                ],
            }
        )
        self.assertEqual(len(errs), 1)
        self.assertIn("kel-billing", errs[0])


if __name__ == "__main__":
    unittest.main()
