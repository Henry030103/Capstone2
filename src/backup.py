"""Stage 11: back up and restore the data/ folder (never on GitHub, so it needs its own backup).

    python -m src.backup create                       # zip to Documents\\Capstone2 backups
    python -m src.backup create --to "E:\\Backups"     # or any folder, e.g. a USB drive
    python -m src.backup verify  <backup.zip>
    python -m src.backup restore <backup.zip>         # only into an empty or missing data/ folder
    python -m src.backup restore <backup.zip> --replace

* Every backup contains backup_manifest.json: each file's size and SHA-256, the creation time
  and the Git commit. ``create`` re-reads the finished zip and checks every file against it.
* ``restore`` checks the zip first. With --replace, the current data/ folder is renamed to
  data.before-restore-<time> (never deleted) before the backup is unpacked, then every
  restored file is checked again.
* Secrets (.streamlit/secrets.toml) are never included.
"""

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import zipfile

from config.datasets import DATA_ROOT, PROJECT_ROOT

MANIFEST = "backup_manifest.json"
SKIP_SUFFIXES = (".lock",)


class BackupError(RuntimeError):
    pass


def default_folder() -> Path:
    return Path(os.path.expanduser("~")) / "Documents" / "Capstone2 backups"


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _commit() -> str:
    try:
        return subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=PROJECT_ROOT, capture_output=True,
                              text=True, check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return "unknown"


def _files(root: Path) -> list[Path]:
    return sorted(p for p in root.rglob("*") if p.is_file() and not p.name.endswith(SKIP_SUFFIXES))


def create(folder: Path | None = None, data_root: Path | None = None, now: datetime | None = None) -> Path:
    root = Path(data_root or DATA_ROOT)
    files = _files(root) if root.exists() else []
    if not files:
        raise BackupError(f"There is nothing to back up in {root}.")
    instant = now or datetime.now(timezone.utc)
    target_folder = Path(folder or default_folder())
    target_folder.mkdir(parents=True, exist_ok=True)
    target = target_folder / f"capstone2-data-{instant:%Y%m%d-%H%M%S}.zip"
    entries = {}
    with zipfile.ZipFile(target, "x", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
        for path in files:
            name = path.relative_to(root).as_posix()
            content = path.read_bytes()
            archive.writestr(f"data/{name}", content)
            entries[name] = {"bytes": len(content), "sha256": _sha256(content)}
        archive.writestr(MANIFEST, json.dumps({
            "created_at_utc": instant.isoformat(), "git_commit": _commit(), "file_count": len(entries),
            "total_bytes": sum(e["bytes"] for e in entries.values()), "files": entries}, indent=2))
    verify(target)
    return target


def verify(backup: Path) -> dict:
    try:
        with zipfile.ZipFile(backup) as archive:
            manifest = json.loads(archive.read(MANIFEST))
            names = {n.removeprefix("data/") for n in archive.namelist() if n.startswith("data/")}
            if names != set(manifest["files"]):
                raise BackupError("The backup's file list does not match its manifest.")
            for name, entry in manifest["files"].items():
                if _sha256(archive.read(f"data/{name}")) != entry["sha256"]:
                    raise BackupError(f"{name} is damaged in the backup.")
    except (zipfile.BadZipFile, KeyError, json.JSONDecodeError) as error:
        raise BackupError(f"{backup} is not a valid Capstone 2 backup: {error}") from error
    return manifest


def restore(backup: Path, *, replace: bool = False, data_root: Path | None = None,
            now: datetime | None = None) -> dict:
    manifest = verify(backup)
    root = Path(data_root or DATA_ROOT)
    moved_to = None
    if root.exists() and any(root.iterdir()):
        if not replace:
            raise BackupError(f"{root} already contains data. Use --replace to keep it aside and restore.")
        moved_to = root.with_name(f"{root.name}.before-restore-{(now or datetime.now(timezone.utc)):%Y%m%d-%H%M%S}")
        root.rename(moved_to)
    root.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(backup) as archive:
        for name in manifest["files"]:
            destination = (root / name).resolve()
            if not destination.is_relative_to(root.resolve()):
                raise BackupError(f"Unsafe path in backup: {name}")
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(archive.read(f"data/{name}"))
    for name, entry in manifest["files"].items():
        if _sha256((root / name).read_bytes()) != entry["sha256"]:
            raise BackupError(f"{name} did not restore correctly.")
    return {"restored_files": len(manifest["files"]), "backup_created": manifest["created_at_utc"],
            "previous_data_kept_at": str(moved_to) if moved_to else None}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Back up or restore the dashboard's data folder.")
    commands = parser.add_subparsers(dest="command", required=True)
    make = commands.add_parser("create")
    make.add_argument("--to", type=Path, help="Folder for the backup (default: Documents\\Capstone2 backups).")
    check = commands.add_parser("verify")
    check.add_argument("backup", type=Path)
    back = commands.add_parser("restore")
    back.add_argument("backup", type=Path)
    back.add_argument("--replace", action="store_true", help="Keep the current data aside, then restore.")
    arguments = parser.parse_args(argv)
    try:
        if arguments.command == "create":
            path = create(arguments.to)
            manifest = verify(path)
            print(f"Backup written and checked: {path}\n{manifest['file_count']:,} files, "
                  f"{path.stat().st_size / 2**20:.1f} MB. Copy it to a USB drive or cloud storage too.")
        elif arguments.command == "verify":
            manifest = verify(arguments.backup)
            print(f"OK: {manifest['file_count']:,} files, created {manifest['created_at_utc']}.")
        else:
            print(json.dumps(restore(arguments.backup, replace=arguments.replace), indent=2))
    except BackupError as error:
        print(f"Backup problem: {error}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
