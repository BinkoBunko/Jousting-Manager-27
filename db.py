import json
import os
import sys
import tempfile
import uuid
from pathlib import Path
from typing import Any, Iterable

from npc import Npc


# A frozen one-file build unpacks __file__ into a temp dir that is wiped on exit.
_DATA_DIR = Path(sys.executable).parent if getattr(sys, "frozen", False) else Path(__file__).parent
DATABASE_PATH = _DATA_DIR / "db.json"
TOURNAMENTS_PATH = _DATA_DIR / "tournaments.json"


def _read(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []

    with path.open("r", encoding="utf-8") as database_file:
        records = json.load(database_file)

    if not isinstance(records, list):
        raise ValueError(f"Expected a JSON array in {path}")
    return records


def _write(path: Path, records: list[dict[str, Any]]) -> None:
    # Temp file in the same directory, so a crash never leaves a half-written file.
    handle, temp_name = tempfile.mkstemp(dir=path.parent, prefix=path.name, suffix=".tmp")
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as temp_file:
            json.dump(records, temp_file, indent=2)
        os.replace(temp_name, path)
    except BaseException:
        os.unlink(temp_name)
        raise


def load_npcs(database_path: str | Path = DATABASE_PATH) -> list[dict[str, Any]]:
    path = Path(database_path)
    records = _read(path)

    # Records saved before ids existed get one now and keep it from then on.
    if any("id" not in record for record in records):
        for record in records:
            record.setdefault("id", uuid.uuid4().hex)
        _write(path, records)
    return records


def add_npcs(npcs: Iterable[Npc], database_path: str | Path = DATABASE_PATH) -> None:
    path = Path(database_path)
    records = load_npcs(path)
    records.extend(npc.to_dict() for npc in npcs)
    _write(path, records)


def update_npc(npc: Npc, database_path: str | Path = DATABASE_PATH) -> None:
    path = Path(database_path)
    records = load_npcs(path)
    for index, record in enumerate(records):
        if record["id"] == npc.id:
            records[index] = npc.to_dict()
            _write(path, records)
            return
    raise KeyError(f"No NPC with id {npc.id!r}")


def delete_npc(npc_id: str, database_path: str | Path = DATABASE_PATH) -> None:
    path = Path(database_path)
    records = load_npcs(path)
    remaining = [record for record in records if record["id"] != npc_id]
    if len(remaining) == len(records):
        raise KeyError(f"No NPC with id {npc_id!r}")
    _write(path, remaining)


def load_npc_objects(database_path: str | Path = DATABASE_PATH) -> list[Npc]:
    return [Npc.from_dict(record) for record in load_npcs(database_path)]


def load_tournaments(tournaments_path: str | Path = TOURNAMENTS_PATH) -> list[dict[str, Any]]:
    return _read(Path(tournaments_path))


def save_tournament(record: dict[str, Any], tournaments_path: str | Path = TOURNAMENTS_PATH) -> None:
    """Append a tournament, or replace the stored one when the record carries a matching `id`."""
    path = Path(tournaments_path)
    records = load_tournaments(path)
    record_id = record.get("id")
    for index, existing in enumerate(records):
        if record_id is not None and existing.get("id") == record_id:
            records[index] = record
            break
    else:
        records.append(record)
    _write(path, records)


def delete_tournament(tournament_id: str, tournaments_path: str | Path = TOURNAMENTS_PATH) -> None:
    path = Path(tournaments_path)
    records = load_tournaments(path)
    remaining = [record for record in records if record.get("id") != tournament_id]
    if len(remaining) == len(records):
        raise KeyError(f"No tournament with id {tournament_id!r}")
    _write(path, remaining)
