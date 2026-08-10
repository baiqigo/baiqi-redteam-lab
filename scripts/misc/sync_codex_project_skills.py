"""Mirror project-owned Claude skills into Codex's project skill directory.

The repository keeps authored skills in ``.claude/skills`` so Claude Code can
consume them. Codex discovers project skills from ``.agents/skills``.  The
mirror only owns files that have a counterpart under the source tree: it never
removes destination-only skills supplied by another tool or integration.
"""

from __future__ import annotations

import argparse
import shutil
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / ".claude" / "skills"
DESTINATION = ROOT / ".agents" / "skills"


def files_under(directory: Path) -> dict[Path, bytes]:
    if not directory.is_dir():
        return {}
    return {
        path.relative_to(directory): path.read_bytes()
        for path in directory.rglob("*")
        if path.is_file()
    }


def managed_files(directory: Path) -> dict[Path, bytes]:
    return {
        path.relative_to(SOURCE): content
        for path, content in files_under(directory).items()
    }


def check_sync() -> tuple[list[Path], list[Path], list[Path]]:
    source_files = files_under(SOURCE)
    destination_files = files_under(DESTINATION)
    missing = sorted(set(source_files) - set(destination_files))
    changed = sorted(
        path
        for path in set(source_files) & set(destination_files)
        if source_files[path] != destination_files[path]
    )
    unmanaged = sorted(set(destination_files) - set(source_files))
    return missing, changed, unmanaged


def mirror() -> None:
    DESTINATION.mkdir(parents=True, exist_ok=True)
    shutil.copytree(SOURCE, DESTINATION, dirs_exist_ok=True)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="check without changing files")
    args = parser.parse_args()

    if not SOURCE.is_dir():
        parser.error(f"source skill directory not found: {SOURCE}")

    if args.check:
        missing, changed, unmanaged = check_sync()
        if not missing and not changed:
            print(f"codex project skills: owned files in sync ({len(list(SOURCE.iterdir()))} directories)")
            if unmanaged:
                print(f"unmanaged destination files preserved: {len(unmanaged)}")
            return 0
        print(f"codex project skills: owned files out of sync\nsource: {SOURCE}\ndestination: {DESTINATION}")
        if missing:
            print(f"missing: {len(missing)}")
        if changed:
            print(f"changed: {len(changed)}")
        if unmanaged:
            print(f"unmanaged destination files preserved: {len(unmanaged)}")
        return 1

    mirror()
    count = sum(1 for path in SOURCE.iterdir() if path.is_dir())
    print(f"synced {count} project skills: {DESTINATION}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
