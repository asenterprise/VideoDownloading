"""Default paths (no user-specific values)."""

from __future__ import annotations

import os
from pathlib import Path


def default_download_dir() -> Path:
    """Standard Downloads folder for the current user."""
    profile = os.environ.get("USERPROFILE") or os.environ.get("HOME")
    if profile:
        return Path(profile) / "Downloads"
    return Path.home() / "Downloads"
