#!/usr/bin/env python3
"""Static guardrail preventing accidental secret values or credentials in git."""
from __future__ import annotations

import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent

SKIP_DIRS = {".git", ".terraform", "__pycache__"}
FORBIDDEN_SUFFIXES = {".tfstate", ".pem", ".key", ".p12", ".pfx"}
FORBIDDEN_FILENAMES = {"backend.hcl", "terraform.tfvars", ".env"}

CONTENT_PATTERNS = [
    ("private key block", re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----")),
    ("GCP service account key", re.compile(r'"type"\s*:\s*"service_account"')),
    ("Resend API key", re.compile(r"\bre_[A-Za-z0-9]{20,}\b")),
    ("Google API key", re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b")),
    (
        "Terraform secret version value resource",
        re.compile(r'resource\s+"google_secret_manager_secret_version"'),
    ),
    (
        "hardcoded secret_data attribute",
        re.compile(r"^\s*secret_data\s*=", re.MULTILINE),
    ),
    (
        "hardcoded DB password attribute",
        re.compile(r'^\s*password\s*=\s*"[^"$<]', re.MULTILINE),
    ),
]


def main() -> int:
    errors: list[str] = []
    for path in ROOT.rglob("*"):
        if not path.is_file():
            continue
        if any(part in SKIP_DIRS for part in path.parts):
            continue
        rel = path.relative_to(ROOT)
        if path.suffix in FORBIDDEN_SUFFIXES:
            errors.append(f"forbidden file extension: {rel}")
            continue
        if path.name in FORBIDDEN_FILENAMES:
            errors.append(f"forbidden local config file committed: {rel}")
            continue
        if path.name.endswith(".py") and path == pathlib.Path(__file__).resolve():
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        for label, pattern in CONTENT_PATTERNS:
            if pattern.search(text):
                errors.append(f"{label} detected in {rel}")
    if errors:
        for err in errors:
            print(f"ERROR: {err}", file=sys.stderr)
        return 1
    print("Secret hygiene check passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
