#!/usr/bin/env python3
"""Lightweight HTTP load profile runner for GKE staging (KEL-297).

Supports normal, peak, and rollout profiles targeting Gateway HTTPS endpoints.
Reports throughput (req/s), p50/p95/p99 latency (ms), and error rate.
"""
from __future__ import annotations

import argparse
import concurrent.futures
import json
import math
import os
import sys
import time
import urllib.error
import urllib.request

PROFILES = {
    "normal": {"concurrency": 5, "requests": 50, "path": "/health"},
    "peak": {"concurrency": 20, "requests": 200, "path": "/ready"},
    "rollout": {"concurrency": 10, "requests": 150, "path": "/ready"},
}


def percentile(samples: list[float], pct: float) -> float:
    if not samples:
        return 0.0
    ordered = sorted(samples)
    idx = min(len(ordered) - 1, max(0, math.ceil((pct / 100.0) * len(ordered)) - 1))
    return round(ordered[idx], 2)


def summarize(latencies_ms: list[float], errors: int, elapsed_s: float) -> dict:
    total = len(latencies_ms) + errors
    return {
        "total_requests": total,
        "errors": errors,
        "error_rate": round(errors / total, 4) if total else 0.0,
        "elapsed_s": round(elapsed_s, 3),
        "rps": round(total / elapsed_s, 2) if elapsed_s > 0 else 0.0,
        "p50_ms": percentile(latencies_ms, 50),
        "p95_ms": percentile(latencies_ms, 95),
        "p99_ms": percentile(latencies_ms, 99),
    }


def hit_url(url: str, timeout_s: float = 5.0) -> tuple[bool, float]:
    start = time.monotonic()
    try:
        with urllib.request.urlopen(url, timeout=timeout_s) as resp:
            ok = 200 <= resp.status < 300
    except (urllib.error.URLError, TimeoutError, OSError):
        ok = False
    return ok, (time.monotonic() - start) * 1000.0


def run_profile(base_url: str, profile_name: str, request_fn=hit_url) -> dict:
    cfg = PROFILES[profile_name]
    url = base_url.rstrip("/") + cfg["path"]
    latencies: list[float] = []
    errors = 0
    start = time.monotonic()
    with concurrent.futures.ThreadPoolExecutor(max_workers=cfg["concurrency"]) as pool:
        futures = [pool.submit(request_fn, url) for _ in range(cfg["requests"])]
        for f in concurrent.futures.as_completed(futures):
            ok, ms = f.result()
            if ok:
                latencies.append(ms)
            else:
                errors += 1
    result = summarize(latencies, errors, time.monotonic() - start)
    result["profile"] = profile_name
    result["target"] = url
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run KelolaKelas staging load profile.")
    parser.add_argument("--base-url", default=os.environ.get("STAGING_BASE_URL", ""))
    parser.add_argument("--profile", choices=sorted(PROFILES), default="normal")
    args = parser.parse_args(argv)
    if not args.base_url:
        print("ERROR: set --base-url or STAGING_BASE_URL", file=sys.stderr)
        return 2
    print(json.dumps(run_profile(args.base_url, args.profile), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
