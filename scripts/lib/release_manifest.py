"""Shared validation and rendering helpers for immutable release manifests."""
from __future__ import annotations

import pathlib
import re
import yaml

REQUIRED_IMAGES = (
    "kel-db",
    "kel-gateway",
    "identity-server",
    "academic-server",
    "billing-server",
    "chat-server",
)

REQUIRED_SCHEMAS = ("identity", "academic", "billing", "chat")
DIGEST_RE = re.compile(r"^sha256:[0-9a-f]{64}$")
COMMIT_RE = re.compile(r"^[0-9a-f]{40}$")


class ManifestError(ValueError):
    """Raised when a release manifest violates immutability or completeness rules."""


def load_manifest(path: pathlib.Path) -> dict:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ManifestError("release manifest must be a YAML mapping")
    for field in ("release_id", "environment", "namespace", "images", "schema_heads"):
        if field not in data:
            raise ManifestError(f"missing required field: {field}")

    images = data["images"]
    if not isinstance(images, dict):
        raise ManifestError("images must be a mapping")
    for name in REQUIRED_IMAGES:
        entry = images.get(name)
        if not isinstance(entry, dict):
            raise ManifestError(f"missing image entry: {name}")
        repo = str(entry.get("repository", "")).strip()
        digest = str(entry.get("digest", "")).strip()
        commit = str(entry.get("commit", "")).strip()
        if not repo or "@" in repo or ":" in repo.split("/")[-1]:
            raise ManifestError(f"image {name} repository must not include a tag or digest: {repo!r}")
        if not DIGEST_RE.match(digest):
            raise ManifestError(f"image {name} digest must be immutable sha256:<64 hex>: {digest!r}")
        if not COMMIT_RE.match(commit):
            raise ManifestError(f"image {name} commit must be 40-char lowercase hex SHA: {commit!r}")

    schemas = data["schema_heads"]
    if not isinstance(schemas, dict):
        raise ManifestError("schema_heads must be a mapping")
    for svc in REQUIRED_SCHEMAS:
        if svc not in schemas or not isinstance(schemas[svc], int):
            raise ManifestError(f"schema_heads.{svc} must be an integer version")

    return data


def image_ref(manifest: dict, name: str) -> str:
    entry = manifest["images"][name]
    return f"{entry['repository']}@{entry['digest']}"


def pin_docs(docs: list[dict], manifest: dict) -> list[dict]:
    """Rewrite container images on Deployments and Jobs to match manifest digests."""
    for doc in docs:
        kind = doc.get("kind")
        if kind not in ("Deployment", "Job"):
            continue
        containers = doc["spec"]["template"]["spec"].get("containers", [])
        for c in containers:
            if c["name"] in manifest["images"]:
                c["image"] = image_ref(manifest, c["name"])
    return docs
