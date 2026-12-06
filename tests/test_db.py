import pytest

import db
from npc import Npc


def test_npc_round_trips_through_database(tmp_path):
    path = tmp_path / "db.json"
    original = Npc("Arin Ashford", "Elf", "Damaran",
                   {"proficiency": 2, "strength": 12, "animalHandling": 2, "ac": 16, "shield_proficient": True},
                   {"none": 100})

    db.add_npcs([original], path)
    loaded = db.load_npc_objects(path)

    assert len(loaded) == 1
    assert loaded[0].to_dict() == original.to_dict()


def test_old_records_get_default_proficiency_and_shield(tmp_path):
    path = tmp_path / "db.json"
    path.write_text('[{"name": "Old", "race": "Human", "nationality": "Amnian", '
                    '"stats": {"strength": 14, "animalHandling": 2, "ac": 16}, "tendencies": {"none": 100}}]')

    npc = db.load_npc_objects(path)[0]

    assert npc.stats["proficiency"] == 2
    assert npc.stats["shield_proficient"] is False


def test_tournaments_are_appended(tmp_path):
    path = tmp_path / "tournaments.json"

    db.save_tournament({"champion": "A"}, path)
    db.save_tournament({"champion": "B"}, path)

    assert [t["champion"] for t in db.load_tournaments(path)] == ["A", "B"]


def test_missing_files_load_as_empty(tmp_path):
    assert db.load_npc_objects(tmp_path / "nope.json") == []
    assert db.load_tournaments(tmp_path / "nope.json") == []


def make_npc(name="A"):
    stats = {"proficiency": 2, "strength": 12, "animalHandling": 2, "ac": 16, "shield_proficient": True}
    return Npc(name, "Elf", "Damaran", stats, {"none": 100})


def test_old_records_get_a_stable_id_written_back(tmp_path):
    path = tmp_path / "db.json"
    path.write_text('[{"name": "Old", "race": "Human", "nationality": "Amnian", '
                    '"stats": {"strength": 14, "animalHandling": 2, "ac": 16}, "tendencies": {"none": 100}}]')

    first = db.load_npc_objects(path)[0].id
    second = db.load_npc_objects(path)[0].id

    assert first == second


def test_update_npc_replaces_matching_record(tmp_path):
    path = tmp_path / "db.json"
    original = make_npc("Before")
    db.add_npcs([original, make_npc("Other")], path)

    original.name = "After"
    db.update_npc(original, path)

    assert [n.name for n in db.load_npc_objects(path)] == ["After", "Other"]


def test_update_unknown_npc_raises(tmp_path):
    path = tmp_path / "db.json"
    db.add_npcs([make_npc()], path)

    with pytest.raises(KeyError):
        db.update_npc(make_npc("Stranger"), path)


def test_delete_npc_removes_only_that_record(tmp_path):
    path = tmp_path / "db.json"
    keep, drop = make_npc("Keep"), make_npc("Drop")
    db.add_npcs([keep, drop], path)

    db.delete_npc(drop.id, path)

    assert [n.id for n in db.load_npc_objects(path)] == [keep.id]
    with pytest.raises(KeyError):
        db.delete_npc(drop.id, path)


def test_save_tournament_replaces_record_with_same_id(tmp_path):
    path = tmp_path / "tournaments.json"

    db.save_tournament({"id": "t1", "status": "in progress"}, path)
    db.save_tournament({"id": "t2", "status": "complete"}, path)
    db.save_tournament({"id": "t1", "status": "complete"}, path)

    assert db.load_tournaments(path) == [{"id": "t1", "status": "complete"}, {"id": "t2", "status": "complete"}]


def test_delete_tournament(tmp_path):
    path = tmp_path / "tournaments.json"
    db.save_tournament({"id": "t1"}, path)

    db.delete_tournament("t1", path)

    assert db.load_tournaments(path) == []


def test_writes_leave_no_temp_files(tmp_path):
    path = tmp_path / "db.json"
    db.add_npcs([make_npc()], path)

    assert [p.name for p in tmp_path.iterdir()] == ["db.json"]
