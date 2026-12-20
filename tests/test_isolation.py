"""The isolation of the repository of the agent.

The repository is public: nothing of the CloudPilot repository may live
here - no file, no script, no internal URL, no host, no account and no
secret. The only artifact that crosses is the copy of the contract, and it
is checked by its hash.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent

#: What must never appear in a tracked file of this repository.
# The needles are built from fragments on purpose: this file is scanned
# too, and a literal needle would find itself.
FORBIDDEN = (
    "cloudpilot" + "-deploy",
    "86.48." + "21.112",
    "85.208." + "156.93",
    "admin@" + "cloudpilot.io",
    "homologation@" + "cloudpilot.io",
    "import app" + ".",
    "from app" + ".",
)

#: The tracked files, the gitignored ones excluded.
SOURCE_SUFFIXES = {".py", ".toml", ".yml", ".yaml", ".md", ".tpl", ".txt", ""}


def _tracked_files() -> list[Path]:
    """The files of the repository that are not gitignored."""
    ignored = {
        ".git",
        ".venv",
        "__pycache__",
        ".pytest_cache",
        ".mypy_cache",
        ".ruff_cache",
    }
    return [
        path
        for path in ROOT.rglob("*")
        if path.is_file()
        and not any(part in ignored for part in path.parts)
        and path.suffix in SOURCE_SUFFIXES
    ]


@pytest.mark.parametrize("needle", FORBIDDEN)
def test_no_tracked_file_carries_a_trace_of_the_cloudpilot_repository(needle: str) -> None:
    offenders = [
        str(path.relative_to(ROOT))
        for path in _tracked_files()
        if needle in path.read_text(encoding="utf-8", errors="ignore")
    ]

    assert offenders == [], offenders


def test_the_workflows_pin_every_action_by_sha() -> None:
    workflows = list((ROOT / ".github" / "workflows").glob("*.yml"))

    assert workflows
    for workflow in workflows:
        for line in workflow.read_text(encoding="utf-8").splitlines():
            if "uses:" not in line:
                continue
            reference = line.split("uses:", 1)[1].split("#", 1)[0].strip()
            assert re.search(r"@[0-9a-f]{40}$", reference), reference


def test_no_workflow_uses_a_secret_other_than_the_github_token() -> None:
    workflows = list((ROOT / ".github" / "workflows").glob("*.yml"))

    for workflow in workflows:
        content = workflow.read_text(encoding="utf-8")
        for match in re.finditer(r"secrets\.([A-Za-z0-9_]+)", content):
            assert match.group(1) == "GITHUB_TOKEN", match.group(0)
