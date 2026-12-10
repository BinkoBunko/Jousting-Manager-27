import pytest

import joust
from joust import MatchResult
from npc import Npc
from tournament import Tournament


def make_field(count):
    stats = {"strength": 14, "animalHandling": 0, "ac": 14, "proficiency": 2, "shield_proficient": False}
    return [Npc(f"N{i}", "Human", "Damaran", dict(stats), {"none": 100}) for i in range(1, count + 1)]


@pytest.fixture(autouse=True)
def lower_name_wins(monkeypatch):
    def fake(npc_a, npc_b, lance_limit=3, jouster_a=None, jouster_b=None):
        winner, loser = sorted((npc_a, npc_b), key=lambda n: n.name)
        return MatchResult(winner, loser, "opponent unhorsed", 1, ["log"])
    monkeypatch.setattr(joust, "run_match", fake)


def test_force_win_decides_a_pending_match_and_advances():
    t = Tournament(make_field(4), "given")
    first, second = t.rounds[0]

    t.force_win(first, first.b)
    t.play_match(second)

    assert first.winner is first.b and first.result is None
    assert len(t.rounds) == 2
    assert t.rounds[1][0].a is first.b


def test_force_win_flips_a_played_winner_and_updates_later_matches():
    t = Tournament(make_field(4), "given")
    for match in list(t.rounds[0]):
        t.play_match(match)
    semi = t.rounds[0][0]
    old_winner, new_winner = semi.winner, (semi.b if semi.winner is semi.a else semi.a)

    t.force_win(semi, new_winner)

    assert semi.winner is new_winner
    assert t.rounds[1][0].a is new_winner
    assert t.third_place_match.a is old_winner


def test_force_win_rejected_once_the_next_match_is_played():
    t = Tournament(make_field(4), "given")
    t.run()
    semi = t.rounds[0][0]

    with pytest.raises(ValueError, match="already been played"):
        t.force_win(semi, semi.b if semi.winner is semi.a else semi.a)


def test_force_win_rejects_outsiders_and_byes():
    t = Tournament(make_field(3), "given")
    bye = next(m for m in t.rounds[0] if m.is_bye)
    played = next(m for m in t.rounds[0] if not m.is_bye)

    with pytest.raises(ValueError):
        t.force_win(bye, bye.a or bye.b)
    with pytest.raises(ValueError):
        t.force_win(played, bye.a)


def test_forced_win_survives_save_and_resume():
    t = Tournament(make_field(4), "given")
    for match in list(t.rounds[0]):
        t.play_match(match)
    semi = t.rounds[0][0]
    loser = semi.b if semi.winner is semi.a else semi.a
    t.force_win(semi, loser)
    semi.finish, semi.notes = "Disqualification", "Illegal lance"

    restored = Tournament.from_dict(t.to_dict())

    again = restored.rounds[0][0]
    assert again.winner.id == loser.id and again.result is None
    assert (again.finish, again.notes) == ("Disqualification", "Illegal lance")
    assert restored.rounds[1][0].a.id == loser.id
