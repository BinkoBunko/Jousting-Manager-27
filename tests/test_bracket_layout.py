import joust
from joust import MatchResult
from npc import Npc
from tournament import Tournament
from ui.presenter import bracket_layout


def make_field(count):
    stats = {"strength": 14, "animalHandling": 0, "ac": 14, "proficiency": 2, "shield_proficient": False}
    return [Npc(f"N{i}", "Human", "Damaran", dict(stats), {"none": 100}) for i in range(1, count + 1)]


def lower_name_wins(monkeypatch):
    def fake(npc_a, npc_b, lance_limit=3, jouster_a=None, jouster_b=None):
        winner, loser = sorted((npc_a, npc_b), key=lambda n: n.name)
        return MatchResult(winner, loser, "scripted", 1, [])

    monkeypatch.setattr(joust, "run_match", fake)


def test_unplayed_tournament_shows_every_round_with_tbd_slots():
    t = Tournament(make_field(8), "given")

    rounds, third = bracket_layout(t)

    assert [len(r) for r in rounds] == [4, 2, 1]
    assert (rounds[0][0].a, rounds[0][0].b) == ("N1", "N8")
    assert (rounds[1][0].a, rounds[1][0].b) == ("TBD", "TBD")
    assert third is not None and (third.a, third.b) == ("TBD", "TBD")
    assert all(c.playable for c in rounds[0]) and not any(c.playable for c in rounds[1])


def test_byes_are_labelled_and_not_playable():
    t = Tournament(make_field(6), "given")

    rounds, _ = bracket_layout(t)

    bye_cells = [c for c in rounds[0] if "BYE" in (c.a, c.b)]
    assert len(bye_cells) == 2
    assert not any(c.playable for c in bye_cells)
    # The bye's entrant is already placed in round two.
    assert {rounds[1][0].a, rounds[1][1].a} >= {"N1", "N2"}


def test_winners_advance_into_later_rounds(monkeypatch):
    lower_name_wins(monkeypatch)
    t = Tournament(make_field(4), "given")
    t.play_match(t.rounds[0][0])  # N1 beats N4

    rounds, third = bracket_layout(t)

    assert rounds[0][0].winner == "a"
    assert rounds[1][0].a == "N1" and rounds[1][0].b == "TBD"
    assert third.a == "N4" and third.b == "TBD"  # semifinal loser appears at once


def test_complete_tournament_marks_winners_and_third_place(monkeypatch):
    lower_name_wins(monkeypatch)
    t = Tournament(make_field(4), "given")
    t.run()

    rounds, third = bracket_layout(t)

    final = rounds[-1][0]
    assert (final.a, final.b, final.winner) == ("N1", "N2", "a")
    assert (third.a, third.b, third.winner) == ("N4", "N3", "b")  # losers in semifinal order
    assert not any(c.playable for r in rounds for c in r) and not third.playable


def test_no_third_place_cell_when_disabled_or_too_small():
    assert bracket_layout(Tournament(make_field(4), "given", third_place=False))[1] is None
    assert bracket_layout(Tournament(make_field(2), "given"))[1] is None


def test_layout_survives_a_resumed_tournament(monkeypatch):
    lower_name_wins(monkeypatch)
    t = Tournament(make_field(4), "given")
    t.play_match(t.rounds[0][0])

    rounds, third = bracket_layout(Tournament.from_dict(t.to_dict()))

    assert rounds[0][0].winner == "a"
    assert third.a == "N4"
