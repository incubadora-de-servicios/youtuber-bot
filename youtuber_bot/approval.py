"""The gate between a render and live publishing."""

from __future__ import annotations

from pathlib import Path

from .runs import check_render
from .schemas import Manifest
from .store import Store


class ApprovalRequired(RuntimeError):
    """No person approved this exact render."""


def require_approval(store: Store, runs_dir: Path, manifest_hash: str) -> Manifest:
    """Return the manifest only if a person approved it and its files did not change.

    Each live publisher must call this function immediately before an upload, and must
    use only the manifest that it returns. This version has no live publisher.
    """
    manifest = store.get_render(manifest_hash)
    if not store.approvals(manifest_hash):
        raise ApprovalRequired(f"render {manifest_hash} has no approval")
    check_render(runs_dir, manifest)
    return manifest
