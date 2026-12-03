"""API-side adapter factory. Adds connectors/_sdk to sys.path."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any


def _ensure_sdk_path() -> None:
    here = Path(__file__).resolve()
    for parent in (here, *here.parents):
        candidate = parent / "connectors"
        if (candidate / "_sdk" / "factory.py").is_file():
            path = str(candidate)
            if path not in sys.path:
                sys.path.insert(0, path)
            return
    raise RuntimeError("connectors/_sdk is not on disk")


def get_adapter(*, platform: str, mode: str, **kwargs: Any) -> Any:
    _ensure_sdk_path()
    from _sdk.factory import get_adapter as sdk_get_adapter

    return sdk_get_adapter(platform=platform, mode=mode, **kwargs)


def mock_capability_document() -> dict[str, bool]:
    _ensure_sdk_path()
    from _sdk.factory import MOCK_CAPABILITY_DOCUMENT

    return dict(MOCK_CAPABILITY_DOCUMENT)
