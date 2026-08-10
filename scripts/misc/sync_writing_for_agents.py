"""Keep the repository and installed Codex copies of writing-for-agents aligned.

The repository's Claude skill is the source of truth. This script mirrors it to
``.agents/skills`` and to the user-level ``~/.agents/skills`` directory.
It is intentionally standard-library-only so it can run during setup.
"""

from __future__ import annotations

import argparse
import os
import shutil
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / ".claude" / "skills" / "writing-for-agents"
REPO_DEST = ROOT / ".agents" / "skills" / "writing-for-agents"
AGENTS_HOME = Path(os.environ.get("AGENTS_HOME", str(Path.home() / ".agents"))).expanduser()
GLOBAL_DEST = AGENTS_HOME / "skills" / "writing-for-agents"


def file_map(directory: Path) -> dict[Path, bytes]:
    return {
        path.relative_to(directory): path.read_bytes()
        for path in directory.rglob("*")
        if path.is_file()
    }


def same_tree(left: Path, right: Path) -> bool:
    if not left.is_dir() or not right.is_dir():
        return False
    return file_map(left) == file_map(right)


def mirror(destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(SOURCE, destination, dirs_exist_ok=True)
    source_files = {path.relative_to(SOURCE) for path in SOURCE.rglob("*") if path.is_file()}
    for path in sorted(destination.rglob("*"), reverse=True):
        if path.is_file() and path.relative_to(destination) not in source_files:
            path.unlink()
        elif path.is_dir() and not any(path.iterdir()):
            path.rmdir()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="only check both destinations")
    args = parser.parse_args()

    if not SOURCE.is_dir():
        parser.error(f"source skill not found: {SOURCE}")

    destinations = (REPO_DEST, GLOBAL_DEST)
    if args.check:
        mismatches = [str(path) for path in destinations if not same_tree(SOURCE, path)]
        if mismatches:
            print("out-of-sync:")
            print("\n".join(mismatches))
            return 1
        print("writing-for-agents: in sync")
        return 0

    for destination in destinations:
        mirror(destination)
        print(f"synced: {destination}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

