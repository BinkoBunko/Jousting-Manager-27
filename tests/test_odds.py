import random

import pytest

import odds
from npc import Npc
from tournament import Tournament
from ui import presenter


def make_npc(name, strength=14, ac=16):
    stats = {"strength": strength, "animalHandling": 4, "ac": ac, "proficiency": 2, "shield_proficient": True}
    return Npc(name, "Human", "Damaran", stats, {"none": 40, "aggressive": 60})


def test_prices_carry_the_overround():
    price_a, price_b = odds.decimal_prices(0.6)

    assert 1 / price_a + 1 / price_b == pytest.approx(odds.OVERROUND)


def test_prices_never_drop_below_the_floor():
    assert min(odds.decimal_prices(odds.MAX_P, overround=1.0)) >= odds.MIN_DECIMAL


@pytest.mark.parametrize("decimal, expected", [(2.0, "+100"), (2.75, "+175"), (1.5, "-200"), (1.25, "-400")])
def test_american_conversion(decimal, expected):
    assert odds.american(decimal) == expected


def test_probability_is_clamped_and_seed_stable():
    strong, weak = make_npc("Strong", 20, 22), make_npc("Weak", 8, 12)

    p = odds.win_probability(strong, weak, runs=100, rng=random.Random(1))

    assert odds.MIN_P <= p <= odds.MAX_P
    assert p == odds.win_probability(strong, weak, runs=100, rng=random.Random(1))
    assert p > 0.6


def test_even_matchup_is_near_a_coin_flip():
    p = odds.win_probability(make_npc("A"), make_npc("B"), runs=400, rng=random.Random(2))

    assert 0.25 < p < 0.75


def test_ensure_odds_rolls_once_and_skips_byes():
    tournament = Tournament([make_npc(n) for n in "ABC"], "given")
    bye, real = tournament.rounds[0]

    assert tournament.ensure_odds(bye) is False
    assert tournament.ensure_odds(real) is True
    first = real.odds_p_a
    assert tournament.ensure_odds(real) is False
    assert real.odds_p_a == first


def test_ensure_pending_odds_prices_every_pending_match_once():
    tournament = Tournament([make_npc(n) for n in "ABCDE"], "given")

    assert tournament.ensure_pending_odds() is True
    real = [m for m in tournament.pending_matches() if not m.is_bye]
    assert real and all(m.odds_p_a is not None for m in real)
    assert tournament.ensure_pending_odds() is False


def test_odds_survive_save_and_reload():
    tournament = Tournament([make_npc(n) for n in "ABCD"], "given")
    match = tournament.rounds[0][0]
    tournament.ensure_odds(match)

    restored = Tournament.from_dict(tournament.to_dict())

    assert restored.rounds[0][0].odds_p_a == match.odds_p_a


def test_force_win_clears_the_next_matchs_odds():
    tournament = Tournament([make_npc(n) for n in "ABCD"], "given")
    first, second = tournament.rounds[0]
    tournament.force_win(first, first.a)
    tournament.force_win(second, second.a)
    final = tournament.rounds[1][0]
    tournament.ensure_odds(final)

    tournament.force_win(first, first.b)

    assert final.odds_p_a is None


def test_match_line_keeps_prices_after_the_match_is_played():
    tournament = Tournament([make_npc("A"), make_npc("B")], "given")
    match = tournament.rounds[0][0]
    assert "[" not in presenter.match_line(match)

    tournament.ensure_odds(match)
    assert "[" in presenter.match_line(match)

    tournament.play_match(match)
    row = presenter.match_row(match)
    assert "[" in presenter.match_line(match)
    assert row.odds_a and row.odds_b
    assert row.winner == ("a" if match.winner is match.a else "b")


def test_bracket_cells_carry_prices():
    tournament = Tournament([make_npc("A"), make_npc("B")], "given")
    tournament.ensure_odds(tournament.rounds[0][0])

    rounds, _third = presenter.bracket_layout(tournament)
    assert rounds[0][0].odds_a and rounds[0][0].odds_b

    tournament.play_match(tournament.rounds[0][0])
    rounds, _third = presenter.bracket_layout(tournament)
    assert rounds[0][0].odds_a and rounds[0][0].winner in ("a", "b")
