import json
import os
from pathlib import Path

from .models import Snapshot


def atomic_write(path: Path, text: str):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".tmp")
    try:
        temp.write_text(text, encoding="utf-8")
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)


def load_snapshot(path: Path) -> Snapshot | None:
    try:
        result = Snapshot.model_validate_json(path.read_text(encoding="utf-8"))
        return result if result.mode == "live" else None
    except (OSError, ValueError):
        return None


def save_snapshot(path: Path, snapshot: Snapshot):
    if snapshot.mode == "live":
        atomic_write(path, snapshot.model_dump_json(indent=2))


def load_queue(path: Path) -> str:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        from .models import DaySchedule
        return DaySchedule.normalize_queue(data["queue"])
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return "1.1"


def save_queue(path: Path, queue: str):
    atomic_write(path, json.dumps({"queue": queue}))
