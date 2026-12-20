"""The health file of the agent.

The agent does not listen on any port: its health is a file, and the
probe of the chart is an exec that reads it.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any


def write_health(path: Path, payload: dict[str, Any]) -> None:
    """Write the health file, atomically."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(json.dumps(payload, sort_keys=True), encoding="utf-8")
    os.replace(temporary, path)


__all__ = ["write_health"]
