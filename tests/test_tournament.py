import pytest

import joust
import tournament
from joust import MatchResult
from npc import Npc
from tournament import Tournament, bracket_order, build_bracket, seed_entrants


def make_npc(name, strength=14, ac=14, animal_handling=0, proficiency=2, shield=False):
    stats = {"strength": strength, "animalHandling": animal_handling, "ac": ac, "proficiency": proficiency, "shield_proficient": shield}
    return Npc(name, "Human", "Damaran", stats, {"none": 100})


def make_field(count):
    return [make_npc(f"N{i}") for i in range(1, count + 1)]


def favor_lower_seed(monkeypatch, order):
    """Make run_match always pick the entrant that appears first in `order`."""
    def fake(npc_a, npc_b, lance_limit=3, jouster_a=None, jouster_b=None):
        winner, loser = (npc_a, npc_b) if order.index(npc_a) < order.index(npc_b) else (npc_b, npc_a)
        return MatchResult(winner, loser, "scripted", 1, [])
    monkeypatch.setattr(joust, "run_match", fake)


def test_bracket_order_pairs_top_seed_with_bottom_seed():
    assert bracket_order(2) == [1, 2]
    assert bracket_order(4) == [1, 4, 2, 3]
    assert bracket_order(8) == [1, 8, 4, 5, 2, 7, 3, 6]


@pytest.mark.parametrize("count,byes", [(2, 0), (3, 1), (4, 0), (5, 3), (6, 2), (7, 1), (8, 0)])
def test_build_bracket_pads_to_power_of_two_with_byes(count, byes):
    matches = build_bracket(make_field(count))

    assert len(matches) * 2 >= count
    assert sum(m.is_bye for m in matches) == byes
    assert not any(m.a is None and m.b is None for m in matches)


def test_byes_go_to_top_seeds():
    field = make_field(6)

    matches = build_bracket(field)

    bye_entrants = {(m.a or m.b).name for m in matches if m.is_bye}
    assert bye_entrants == {"N1", "N2"}


def test_fewer_than_two_entrants_raises():
    with pytest.raises(ValueError):
        Tournament(make_field(1))


def test_unknown_seeding_raises():
    with pytest.raises(ValueError):
        seed_entrants(make_field(4), "bogus")


def test_given_seeding_keeps_order():
    field = make_field(5)
    assert seed_entrants(field, "given") == field


def test_stats_seeding_orders_strongest_first_and_keeps_ties_stable():
    weak = make_npc("Weak", strength=8)
    strong = make_npc("Strong", strength=20)
    tie_a = make_npc("TieA", strength=14)
    tie_b = make_npc("TieB", strength=14)

    seeded = seed_entrants([weak, tie_a, tie_b, strong], "stats")

    assert [n.name for n in seeded] == ["Strong", "TieA", "TieB", "Weak"]


def test_random_seeding_uses_shuffle(monkeypatch):
    monkeypatch.setattr(tournament.random, "shuffle", lambda items: items.reverse())
    field = make_field(4)

    assert seed_entrants(field, "random") == field[::-1]
    assert [n.name for n in field] == ["N1", "N2", "N3", "N4"]  # input list is not mutated


def test_top_seed_wins_full_bracket(monkeypatch):
    field = make_field(8)
    favor_lower_seed(monkeypatch, field)
    t = Tournament(field, "given")

    champion = t.run()

    assert champion.name == "N1"
    assert t.runner_up.name == "N2"
    assert len(t.rounds) == 3
    assert [t.round_name(i) for i in range(3)] == ["Quarterfinals", "Semifinals", "Final"]


def test_third_place_match_is_between_semifinal_losers(monkeypatch):
    field = make_field(8)
    favor_lower_seed(monkeypatch, field)
    t = Tournament(field, "given")

    t.run()

    assert t.third_place.name == "N3"
    assert t.fourth_place.name == "N4"


def test_third_place_can_be_disabled_and_skipped_below_four(monkeypatch):
    for count, flag in [(8, False), (3, True), (2, True)]:
        field = make_field(count)
        favor_lower_seed(monkeypatch, field)
        t = Tournament(field, "given", third_place=flag)
        t.run()
        assert t.third_place_match is None
        assert t.third_place is None


def test_odd_field_gives_every_bye_entrant_a_path_to_final(monkeypatch):
    field = make_field(5)
    favor_lower_seed(monkeypatch, field)
    t = Tournament(field, "given")

    assert t.run().name == "N1"
    assert t.total_rounds == 3
    assert t.runner_up.name == "N2"


def test_play_round_after_completion_raises(monkeypatch):
    field = make_field(2)
    favor_lower_seed(monkeypatch, field)
    t = Tournament(field, "given")
    t.run()

    with pytest.raises(RuntimeError):
        t.play_round()


def test_injuries_persist_across_rounds(monkeypatch):
    field = make_field(4)
    t = Tournament(field, "given")
    seen = []

    def fake(npc_a, npc_b, lance_limit=3, jouster_a=None, jouster_b=None):
        seen.append((jouster_a, jouster_b))
        if len(seen) == 1:
            jouster_a.eyes.discard("left eye")
            jouster_a.scars.append("Minor Scar")
            jouster_a.hits = 3
        return MatchResult(npc_a, npc_b, "scripted", 1, [])

    monkeypatch.setattr(joust, "run_match", fake)
    monkeypatch.setattr(tournament.odds, "win_probability", lambda *args, **kwargs: 0.5)  # odds simulate via run_match
    t.play_round()  # N1 (injured) wins and reaches the final
    t.play_round()

    final_jouster = seen[3][0]  # seen[2] is the third-place match
    assert final_jouster is t.jouster(field[0])
    assert final_jouster.eyes == {"right eye"}
    assert final_jouster.scars == ["Minor Scar"]


def test_run_match_resets_hits_and_keeps_injuries(monkeypatch):
    a, b = make_npc("A", strength=30), make_npc("B", strength=1)
    ja, jb = joust.Jouster(a, hits=2), joust.Jouster(b)
    ja.scars.append("Horrible Scar")
    monkeypatch.setattr(joust, "run_pass", lambda x, y, log: (False, True))

    result = joust.run_match(a, b, jouster_a=ja, jouster_b=jb)

    assert result.winner is a
    assert ja.hits == 0
    assert ja.scars == ["Horrible Scar"]


def test_duplicate_names_do_not_collide(monkeypatch):
    twins = [make_npc("Same"), make_npc("Same"), make_npc("Same"), make_npc("Same")]
    favor_lower_seed(monkeypatch, twins)
    t = Tournament(twins, "given")

    assert t.run() is twins[0]
    assert t.runner_up is twins[1]


def test_real_matches_complete_without_scripting():
    t = Tournament([Npc(None, None, None) for _ in range(6)], "stats")

    assert t.run() in t.seeded


def test_to_dict_summarises_results(monkeypatch):
    field = make_field(4)
    favor_lower_seed(monkeypatch, field)
    t = Tournament(field, "given")
    t.run()

    data = t.to_dict()

    assert data["champion"] == "N1"
    assert data["runner_up"] == "N2"
    assert data["third_place"] == "N3"
    first = data["rounds"][0][0]
    assert (first["a"], first["b"], first["winner"], first["bye"]) == ("N1", "N4", "N1", False)
    assert (first["reason"], first["passes"]) == ("scripted", 1)
    assert first["winner_id"] == field[0].id
    assert data["status"] == "complete"
    assert set(data["injuries"]) == {"N1", "N2", "N3", "N4"}


def scripted_wins(monkeypatch):
    """Auto-sim where the lower-numbered entrant always wins."""
    def fake(npc_a, npc_b, lance_limit=3, jouster_a=None, jouster_b=None):
        winner, loser = sorted((npc_a, npc_b), key=lambda n: n.name)
        return MatchResult(winner, loser, "scripted", 1, ["log"])
    monkeypatch.setattr(joust, "run_match", fake)


def test_play_match_plays_one_match_and_advances_when_round_is_done(monkeypatch):
    scripted_wins(monkeypatch)
    t = Tournament(make_field(4), "given")
    first, second = t.rounds[0]

    t.play_match(first)
    assert len(t.rounds) == 1
    assert t.pending_matches() == [second]

    t.play_match(second)
    assert len(t.rounds) == 2
    assert t.third_place_match is not None
    assert len(t.pending_matches()) == 2  # final and third place


def test_play_match_rejects_unavailable_match(monkeypatch):
    scripted_wins(monkeypatch)
    t = Tournament(make_field(4), "given")
    t.play_match(t.rounds[0][0])

    with pytest.raises(ValueError):
        t.play_match(t.rounds[0][0])


def test_byes_resolve_immediately():
    t = Tournament(make_field(3), "given")

    assert [m.winner for m in t.rounds[0] if m.is_bye] == [t.seeded[0]]
    assert len(t.pending_matches()) == 1


def test_not_complete_until_third_place_is_played(monkeypatch):
    scripted_wins(monkeypatch)
    t = Tournament(make_field(4), "given")
    for match in list(t.rounds[0]):
        t.play_match(match)
    t.play_match(t.rounds[1][0])

    assert t.champion is not None
    assert not t.is_complete

    t.play_match(t.third_place_match)
    assert t.is_complete


def test_stepped_session_records_result_and_blocks_other_matches():
    t = Tournament(make_field(4), "given")
    session = t.start_session(t.rounds[0][0])

    with pytest.raises(RuntimeError):
        t.play_match(t.rounds[0][1])

    session.result = joust.MatchResult(t.seeded[0], t.seeded[3], "forced", 1, [])
    t.finish_session()

    assert t.rounds[0][0].winner is t.seeded[0]
    assert t.session is None


def test_cancel_session_restores_injuries():
    t = Tournament(make_field(4), "given")
    match = t.rounds[0][0]
    t.start_session(match)
    jouster = t.jouster(match.a)
    jouster.eyes.discard("left eye")
    jouster.scars.append("Minor Scar")

    t.cancel_session()

    assert jouster.eyes == {"left eye", "right eye"}
    assert jouster.scars == []
    assert t.session is None


def test_round_trip_through_dict_preserves_progress(monkeypatch):
    scripted_wins(monkeypatch)
    t = Tournament(make_field(4), "given")
    t.play_match(t.rounds[0][0])
    t.jouster(t.seeded[1]).scars.append("Minor Scar")

    restored = Tournament.from_dict(t.to_dict())

    assert restored.id == t.id
    assert [n.id for n in restored.seeded] == [n.id for n in t.seeded]
    assert restored.rounds[0][0].winner is restored.seeded[0]
    assert restored.rounds[0][1].winner is None
    assert restored.jouster(restored.seeded[1]).scars == ["Minor Scar"]

    restored.run()
    assert restored.is_complete
    assert restored.champion.name == "N1"


def test_round_trip_replays_in_progress_stepped_match():
    t = Tournament(make_field(4), "given")
    session = t.start_session(t.rounds[0][0])
    for value in (50, 50, 5):  # a's maneuver, b's maneuver, a's attack
        session.submit(value)

    restored = Tournament.from_dict(t.to_dict())

    assert restored.session is not None
    assert restored.session.rolls == [50, 50, 5]
    assert restored.session.request.actor == session.request.actor
    assert restored.session.request.kind == session.request.kind


def test_in_progress_save_stores_injuries_from_before_the_match():
    t = Tournament(make_field(4), "given")
    t.start_session(t.rounds[0][0])
    t.jouster(t.seeded[0]).eyes.discard("left eye")

    record = t.to_dict()

    assert record["jousters"][t.seeded[0].id]["eyes"] == ["left eye", "right eye"]


def test_legacy_record_is_not_resumable():
    assert not Tournament.is_resumable({"entrants": ["A", "B"], "rounds": []})
    with pytest.raises(ValueError):
        Tournament.from_dict({"entrants": ["A", "B"], "rounds": []})


def test_event_and_host_survive_save_and_resume():
    t = Tournament(make_field(4), "given", event="Ducal Joust", host="Duke")

    restored = Tournament.from_dict(t.to_dict())

    assert (restored.event, restored.host) == ("Ducal Joust", "Duke")


def test_records_without_event_and_host_still_load():
    record = Tournament(make_field(4), "given").to_dict()
    del record["event"], record["host"]

    restored = Tournament.from_dict(record)

    assert (restored.event, restored.host) == ("", "")


def test_match_finish_and_notes_survive_save_and_resume(monkeypatch):
    scripted_wins(monkeypatch)
    t = Tournament(make_field(4), "given")
    t.run()
    first = t.rounds[0][0]
    first.finish, first.notes = "Forfeit", "Withdrew injured"

    restored = Tournament.from_dict(t.to_dict())

    assert (restored.rounds[0][0].finish, restored.rounds[0][0].notes) == ("Forfeit", "Withdrew injured")
    assert (restored.rounds[0][1].finish, restored.rounds[0][1].notes) == (None, "")


def test_records_without_finish_and_notes_still_load(monkeypatch):
    scripted_wins(monkeypatch)
    t = Tournament(make_field(4), "given")
    t.run()
    record = t.to_dict()
    for m in record["rounds"][0]:
        del m["finish"], m["notes"]

    restored = Tournament.from_dict(record)

    assert restored.rounds[0][0].finish is None


def make_pc(name):
    stats = {"strength": 14, "animalHandling": 0, "ac": 14, "proficiency": 2, "shield_proficient": False}
    return Npc(name, "Human", "Damaran", stats, pc=True)


def test_pc_matches_are_skipped_by_auto_play_and_rejected_by_play_match(monkeypatch):
    npcs = [make_pc("P1"), make_npc("N2"), make_npc("N3"), make_npc("N4")]
    t = Tournament(npcs, "given", third_place=False)
    favor_lower_seed(monkeypatch, t.seeded)
    pc_match = t.rounds[0][0]

    with pytest.raises(ValueError):
        t.play_match(pc_match)
    assert t.run() is None
    assert pc_match.winner is None
    assert t.rounds[0][1].winner is not None
    assert t.next_manual_match() is pc_match


def test_pc_match_played_by_session_unblocks_auto_play(monkeypatch):
    npcs = [make_pc("P1"), make_npc("N2"), make_npc("N3"), make_npc("N4")]
    t = Tournament(npcs, "given", third_place=False)
    favor_lower_seed(monkeypatch, t.seeded)
    while not t.is_complete:
        t.run()
        match = t.next_manual_match()
        if match is None:
            break
        session = t.start_session(match)
        session.auto_until_manual()
        while session.result is None:
            session.submit(1 if session.request.kind == "maneuver_choice" else 10)
            session.auto_until_manual()
        t.finish_session()
        assert match.winner is not None

    assert t.is_complete
    assert t.next_manual_match() is None


def test_pc_session_survives_save_and_resume():
    t = Tournament([make_pc("P1"), make_npc("N2")], "given", third_place=False)
    session = t.start_session(t.rounds[0][0])
    session.submit(2)

    restored = Tournament.from_dict(t.to_dict())

    assert restored.session.rolls == [2]
    assert restored.session.request.kind == "maneuver"
    assert restored.rounds[0][0].a.pc
