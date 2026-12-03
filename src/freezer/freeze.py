"""Freezer — pin dataset+policy+model+seed digests. `make freeze` / `make verify`."""
from __future__ import annotations
import hashlib
import json


def digest_manifest(manifest: dict) -> str:
    return hashlib.sha256(json.dumps(manifest, sort_keys=True).encode()).hexdigest()
