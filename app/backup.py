import re
import sqlite3
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory


class BackupError(Exception):
    pass


def pre_migration_backup(database_path: str, *, keep: int) -> str | None:
    src = Path(database_path)
    if not src.exists():
        return None
    timestamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S%f")
    dst = src.with_name(f"{src.name}.backup-{timestamp}")
    try:
        # A file copy can omit committed rows still in the WAL. Publish only
        # complete snapshots and leave the last known-good backups on failure.
        with TemporaryDirectory(dir=src.parent) as work:
            pending = Path(work) / "snapshot.db"
            pending.touch(mode=0o600)
            with (
                closing(sqlite3.connect(src.resolve().as_uri() + "?mode=ro", uri=True)) as source,
                closing(sqlite3.connect(pending)) as snapshot,
            ):
                source.backup(snapshot)
            pending.replace(dst)
    except (OSError, sqlite3.Error) as exc:
        raise BackupError(str(exc)) from exc

    pattern = re.compile(re.escape(src.name) + r"\.backup-\d{8}T\d{12}")
    backups = sorted(p for p in src.parent.iterdir() if pattern.fullmatch(p.name))
    for old_backup in backups[:-keep]:
        try:
            old_backup.unlink()
        except OSError:
            pass
    return str(dst)
