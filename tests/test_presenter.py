import pytest

import joust
from npc import Npc
from tournament import Tournament
from ui import presenter


def make_npc(name="Arin", tendencies=None):
    stats = {"strength": 14, "animalHandling": 4, "ac": 16, "proficiency": 2, "shield_proficient": True}
    return Npc(name, "Human", "Damaran", stats, tendencies or {"none": 40, "aggressive": 60})


def test_tendency_rows_show_ranges_in_roll_order():
    rows = presenter.tendency_rows(make_npc())

    assert rows[0][:3] == ("None", "1-40", "40%")
    assert rows[1][:3] == ("Aggressive", "41-100", "60%")
    assert rows[2][1] == "-"
    assert "+5 attack" in rows[1][3] and "-5 AC" in rows[1][3]


def test_single_face_range_is_not_a_span():
    assert presenter.format_range(7, 7) == "7"


def test_lookup_maneuver_uses_the_tendency_ranges():
    npc = make_npc()

    assert presenter.lookup_maneuver(npc, 40) == "None"
    assert presenter.lookup_maneuver(npc, 41) == "Aggressive"


@pytest.mark.parametrize("text", ["", "abc", "0", "21", "1.5"])
def test_parse_roll_rejects_bad_input(text):
    with pytest.raises(ValueError):
        presenter.parse_roll(text, 20)


def test_parse_roll_accepts_in_range_value():
    assert presenter.parse_roll(" 20 ", 20) == 20


def test_roll_preview_for_each_request_kind():
    session = joust.MatchSession(make_npc("A"), make_npc("B"))
    assert presenter.roll_preview(session.request, 50) == "Aggressive"
    session.submit(50)
    session.submit(50)

    attack = session.request
    assert attack.kind == "attack"
    # d20 5 + Str 2 + prof 2 + aggressive 5 = 14 vs AC 16 + 2 shield - 5 aggressive = 13
    assert presenter.roll_preview(attack, 5) == "14 vs AC 13: hit"
    assert presenter.roll_preview(attack, 3) == "12 vs AC 13: miss"
    assert presenter.request_formula(attack) == "d20 +9 vs AC 13"


def test_labels_disambiguate_duplicate_names():
    twins = [make_npc("Same"), make_npc("Same"), make_npc("Solo")]

    labels = presenter.npc_labels(twins)

    assert len(labels) == 3
    assert "Solo" in labels
    assert "Same" not in labels
    assert set(labels.values()) == set(twins)


def test_form_round_trip_keeps_id():
    original = make_npc()

    edited = presenter.npc_from_form({**presenter.form_values(original), "name": "Renamed"}, original)

    assert edited.id == original.id
    assert edited.name == "Renamed"
    assert edited.tendencies["aggressive"] == 60


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("name", "  ", "Name is required"),
        ("strength", "x", "Strength must be a whole number"),
        ("strength", "0", "at least 1"),
        ("aggressive", "50", "total 100"),
    ],
)
def test_form_validation(field, value, message):
    values = {**presenter.form_values(make_npc()), field: value}

    with pytest.raises(ValueError, match=message):
        presenter.npc_from_form(values)


def test_store_round_trip(tmp_path):
    store = presenter.Store(tmp_path / "db.json", tmp_path / "t.json")
    npc = make_npc()
    store.add_npcs([npc])

    npc.name = "Edited"
    store.update_npc(npc)
    assert [n.name for n in store.npcs()] == ["Edited"]

    store.delete_npc(npc.id)
    assert store.npcs() == []


def test_results_and_bracket_text_for_finished_tournament():
    field = [make_npc(f"N{i}") for i in range(1, 5)]
    t = Tournament(field, "given")
    t.run()

    sections = [title for title, _ in presenter.bracket_sections(t)]
    text = presenter.results_text(t)

    assert sections == ["Semifinals", "Final", "Third place"]
    assert text.startswith(f"Champion: {t.champion.name}")
    assert "Third:" in text


def test_legacy_record_summary_and_label():
    record = {
        "entrants": ["A", "B"], "seeding": "given", "champion": "A",
        "rounds": [[{"a": "A", "b": "B", "winner": "A", "bye": False}]],
    }

    assert "(history)" in presenter.record_label(1, record)
    assert "A vs B  ->  A" in presenter.record_summary(record)


@pytest.mark.parametrize("reason,finish", [
    ("opponent unhorsed", "Unhorsed"),
    ("reached 3 lances", "Lance-break limit"),
    ("scripted", "Other"),
    (None, "Other"),
])
def test_finish_from_reason(reason, finish):
    assert presenter.finish_from_reason(reason) == finish


def test_export_rows_skip_byes_and_include_third_place():
    t = Tournament([make_npc(f"N{i}") for i in range(1, 6)], "given")
    t.run()
    record = t.to_dict()

    rows = presenter.export_rows(record)

    assert len(rows) == 4 + 1  # 4 real matches in 5-entrant bracket + third place
    assert all(row["winner"] != row["loser"] and row["loser"] for row in rows)
    assert rows[-1]["winner"] == t.third_place.name


def test_export_rows_for_legacy_record_derive_loser():
    record = {"rounds": [[
        {"a": "A", "b": "B", "winner": "B", "bye": False},
        {"a": "C", "b": None, "winner": "C", "bye": True},
        {"a": "D", "b": "E", "winner": None, "bye": False},
    ]]}

    assert presenter.export_rows(record) == [{"winner": "B", "loser": "A", "finish": "Other", "notes": ""}]


def test_event_label_joins_event_and_host():
    assert presenter.event_label({"event": "San Aurelio Ducal Joust", "host": "Duke"}) == "San Aurelio Ducal Joust / Duke"
    assert presenter.event_label({"event": "Joust"}) == "Joust"
    assert presenter.event_label({}) == ""


def test_write_results_csv_round_trip(tmp_path):
    import csv

    path = tmp_path / "out.csv"
    rows = [{"winner": "Sigismund Votsk", "loser": "Karesh Redscale", "finish": "Unhorsed", "notes": "a, b"}]

    presenter.write_results_csv(path, "San Aurelio Ducal Joust", rows)

    with open(path, newline="", encoding="utf-8-sig") as f:
        assert list(csv.reader(f)) == [
            ["Event / Host", "Winner", "Loser", "Finish", "Notes"],
            ["San Aurelio Ducal Joust", "Sigismund Votsk", "Karesh Redscale", "Unhorsed", "a, b"],
        ]


def test_export_rows_use_stored_finish_and_notes():
    record = {"rounds": [[
        {"a": "A", "b": "B", "winner": "A", "bye": False, "reason": "opponent unhorsed", "finish": "Forfeit", "notes": "Yielded"},
        {"a": "C", "b": "D", "winner": "C", "bye": False, "reason": "opponent unhorsed"},
    ]]}

    rows = presenter.export_rows(record)

    assert (rows[0]["finish"], rows[0]["notes"]) == ("Forfeit", "Yielded")
    assert (rows[1]["finish"], rows[1]["notes"]) == ("Unhorsed", "")


def test_pc_form_skips_tendency_total_and_round_trips():
    values = presenter.form_values(Npc(None, None, None))
    values.update({"pc": True, "none": "0"})

    pc = presenter.npc_from_form(values)

    assert pc.pc and pc.tendencies == {}
    assert presenter.form_values(pc)["pc"] is True


def test_pc_maneuver_choice_preview_and_label():
    pc = Npc("Pip", "Human", "Damaran", pc=True)
    request = joust.MatchSession(pc, Npc(None, None, None)).request

    assert presenter.roll_preview(request, 2).startswith("Aggressive")
    assert presenter.display_name(pc) == "Pip (PC)"
    assert "Pip (PC)" in presenter.npc_labels([pc])
