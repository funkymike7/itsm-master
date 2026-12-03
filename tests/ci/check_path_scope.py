#!/usr/bin/env python3
"""Reject diffs that leave the current task's allowed_paths or hit protected_paths."""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TASK_ID_RE = re.compile(r"ITSM-[A-Z][A-Z0-9]*-\d+")


def parse_list(text: str, key: str) -> list[str]:
    items: list[str] = []
    in_key = False
    for line in text.splitlines():
        if line.startswith(f"{key}:"):
            in_key = True
            continue
        if not in_key:
            continue
        if line.startswith("  - "):
            items.append(line[4:].strip().strip('"').strip("'"))
            continue
        if line.strip() == "" or line.startswith("  #"):
            continue
        if not line.startswith(" "):
            break
    return items


def match_path(path: str, pattern: str) -> bool:
    path = path.replace("\\", "/")
    if path.startswith("./"):
        path = path[2:]
    pattern = pattern.replace("\\", "/")
    if pattern.endswith("/**"):
        root = pattern[:-3].rstrip("/")
        return path == root or path.startswith(root + "/")
    return path == pattern


def changed_files(base: str) -> list[str]:
    diff = subprocess.check_output(
        ["git", "diff", "--name-only", f"{base}...HEAD"],
        cwd=ROOT,
        text=True,
    )
    return [line.strip() for line in diff.splitlines() if line.strip()]


def resolve_task_id(explicit: str | None) -> str:
    if explicit:
        match = TASK_ID_RE.search(explicit)
        if match:
            return match.group(0)
    for source in (
        os_env("ITSM_TASK"),
        os_env("GITHUB_PR_TITLE"),
        os_env("GITHUB_HEAD_COMMIT_MESSAGE"),
    ):
        if source:
            match = TASK_ID_RE.search(source)
            if match:
                return match.group(0)
    raise SystemExit("Unable to resolve ITSM task id (set ITSM_TASK or pass --task)")


def os_env(name: str) -> str | None:
    import os

    value = os.environ.get(name)
    return value if value else None


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--task", default=None)
    parser.add_argument("--base", default="origin/main")
    parser.add_argument(
        "--files",
        nargs="+",
        default=None,
        help="Check these paths instead of git diff (CI fixture PRs).",
    )
    args = parser.parse_args()

    task_id = resolve_task_id(args.task)
    task_path = ROOT / "tasks" / f"{task_id}.yaml"
    if not task_path.is_file():
        print(f"missing task manifest: {task_path}", file=sys.stderr)
        return 1

    text = task_path.read_text(encoding="utf-8")
    allowed = parse_list(text, "allowed_paths")
    protected = parse_list(text, "protected_paths")
    files = list(args.files) if args.files is not None else changed_files(args.base)
    if not files:
        print("path-scope: no changed files")
        return 0

    failures: list[str] = []
    for path in files:
        if any(match_path(path, pattern) for pattern in protected):
            failures.append(f"{path} is protected")
            continue
        if not any(match_path(path, pattern) for pattern in allowed):
            failures.append(f"{path} is outside allowed_paths for {task_id}")

    if failures:
        print("path-scope check failed:", file=sys.stderr)
        for item in failures:
            print(f"  - {item}", file=sys.stderr)
        return 1

    print(f"path-scope ok for {task_id} ({len(files)} files)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
