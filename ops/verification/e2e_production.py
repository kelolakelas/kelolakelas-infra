#!/usr/bin/env python3
"""Staging E2E business-flow and idempotency verification harness (KEL-296).

Designed to run against the live GKE production Gateway HTTPS endpoint using
environment-supplied credentials only (never hardcode tokens or sandbox keys).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field


@dataclass
class CheckResult:
    name: str
    passed: bool
    detail: str


@dataclass
class HttpResponse:
    status: int
    body: dict | list | str
    headers: dict[str, str] = field(default_factory=dict)


def default_http(method: str, url: str, payload: dict | None = None, headers: dict[str, str] | None = None) -> HttpResponse:
    req_headers = {"Accept": "application/json", **(headers or {})}
    data = None
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        req_headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=req_headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            raw = resp.read().decode("utf-8")
            parsed = json.loads(raw) if raw.startswith(("{", "[")) else raw
            return HttpResponse(status=resp.status, body=parsed, headers=dict(resp.headers))
    except urllib.error.HTTPError as err:
        raw = err.read().decode("utf-8", errors="replace")
        parsed = json.loads(raw) if raw.startswith(("{", "[")) else raw
        return HttpResponse(status=err.code, body=parsed, headers=dict(err.headers))


def duitku_signature(merchant_code: str, amount: str, order_id: str, api_key: str) -> str:
    return hashlib.md5(f"{merchant_code}{amount}{order_id}{api_key}".encode("utf-8")).hexdigest()


def run_suite(
    base_url: str,
    http_fn=default_http,
    creator_token: str = "",
    teacher_token: str = "",
    duitku_merchant: str = "",
    duitku_api_key: str = "",
    replay_order_id: str = "",
    replay_amount: str = "0",
) -> list[CheckResult]:
    base = base_url.rstrip("/")
    results: list[CheckResult] = []

    # 1. Public liveness & readiness via HTTPS Gateway
    health = http_fn("GET", f"{base}/health")
    results.append(CheckResult("gateway_health", health.status == 200, f"HTTP {health.status}"))

    ready = http_fn("GET", f"{base}/ready")
    results.append(CheckResult("gateway_ready", ready.status == 200, f"HTTP {ready.status}"))

    # 2. Unauthenticated rejection on protected endpoint
    unauth = http_fn("GET", f"{base}/api/v1/billing/wallets")
    results.append(CheckResult("unauth_wallet_denied", unauth.status == 401, f"HTTP {unauth.status}"))

    # 3. RBAC / tenant isolation baseline (matches KEL-235/KEL-288 Creator 200 / Teacher 403)
    if creator_token:
        r = http_fn("GET", f"{base}/api/v1/billing/wallets", headers={"Authorization": f"Bearer {creator_token}"})
        results.append(CheckResult("creator_wallet_allowed", r.status == 200, f"HTTP {r.status}"))
    if teacher_token:
        r = http_fn("GET", f"{base}/api/v1/billing/wallets", headers={"Authorization": f"Bearer {teacher_token}"})
        results.append(CheckResult("teacher_wallet_forbidden", r.status == 403, f"HTTP {r.status}"))

    # 4. Non-destructive read-only smoke checks for Academic and Chat (KEL-319, non-Duitku)
    catalog = http_fn("GET", f"{base}/api/v1/catalog/classes")
    results.append(CheckResult("academic_public_catalog", catalog.status == 200, f"HTTP {catalog.status}"))

    if creator_token:
        conversations = http_fn(
            "GET",
            f"{base}/api/v1/chat/conversations",
            headers={"Authorization": f"Bearer {creator_token}"},
        )
        results.append(
            CheckResult("chat_creator_conversations_read", conversations.status == 200, f"HTTP {conversations.status}")
        )

    # 5. [DEPRECATED / DEFERRED] Idempotent Duitku sandbox callback replay.
    # Kept optional pending payment gateway replacement; suite passes cleanly without Duitku env vars.
    if duitku_merchant and duitku_api_key and replay_order_id:
        sig = duitku_signature(duitku_merchant, replay_amount, replay_order_id, duitku_api_key)
        payload = {
            "merchantCode": duitku_merchant,
            "amount": replay_amount,
            "merchantOrderId": replay_order_id,
            "resultCode": "00",
            "signature": sig,
        }
        first = http_fn("POST", f"{base}/api/v1/billing/webhooks/duitku", payload=payload)
        second = http_fn("POST", f"{base}/api/v1/billing/webhooks/duitku", payload=payload)
        ok = first.status in (200, 204) and second.status in (200, 204)
        results.append(
            CheckResult(
                "duitku_callback_idempotent_replay",
                ok,
                f"first={first.status}, second={second.status}",
            )
        )

    return results


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run KelolaKelas GKE production E2E checks.")
    parser.add_argument("--base-url", default=os.environ.get("STAGING_BASE_URL", ""))
    args = parser.parse_args(argv)
    if not args.base_url:
        print("ERROR: set --base-url or STAGING_BASE_URL", file=sys.stderr)
        return 2

    results = run_suite(
        base_url=args.base_url,
        creator_token=os.environ.get("STAGING_CREATOR_TOKEN", ""),
        teacher_token=os.environ.get("STAGING_TEACHER_TOKEN", ""),
        duitku_merchant=os.environ.get("DUITKU_MERCHANT_CODE", ""),
        duitku_api_key=os.environ.get("DUITKU_API_KEY", ""),
        replay_order_id=os.environ.get("STAGING_REPLAY_ORDER_ID", ""),
        replay_amount=os.environ.get("STAGING_REPLAY_AMOUNT", "0"),
    )
    failed = False
    for r in results:
        mark = "PASS" if r.passed else "FAIL"
        print(f"[{mark}] {r.name}: {r.detail}")
        if not r.passed:
            failed = True
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
