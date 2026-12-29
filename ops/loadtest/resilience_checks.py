#!/usr/bin/env python3
"""Resilience and log secret-redaction checks for GKE staging (KEL-297)."""
from __future__ import annotations

import argparse
import pathlib
import re
import sys

LEAK_PATTERNS = [
    ("JWT token", re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\b")),
    ("DATABASE_URL password", re.compile(r"postgres(?:ql)?://[^:/\s]+:[^@\s]+@")),
    ("Resend API key", re.compile(r"\bre_[A-Za-z0-9]{20,}\b")),
    ("Authorization Bearer", re.compile(r"Authorization:\s*Bearer\s+[A-Za-z0-9._-]{16,}", re.IGNORECASE)),
    ("Private key block", re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----")),
]


def scan_logs_for_secrets(text: str) -> list[str]:
    findings: list[str] = []
    for label, pattern in LEAK_PATTERNS:
        if pattern.search(text):
            findings.append(label)
    return findings


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Verify exported staging logs contain no secret leaks.")
    parser.add_argument("log_file", nargs="?", type=pathlib.Path)
    args = parser.parse_args(argv)
    text = args.log_file.read_text(encoding="utf-8") if args.log_file else sys.stdin.read()
    findings = scan_logs_for_secrets(text)
    if findings:
        for f in findings:
            print(f"ERROR: potential secret leak in logs: {f}", file=sys.stderr)
        return 1
    print("Log secret-redaction scan passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
