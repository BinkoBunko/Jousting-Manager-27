import pytest

import joust
from joust import Jouster
from npc import Npc


def make_npc(name="Arin", strength=14, ac=14, animal_handling=6, proficiency=2, shield=True):
    stats = {"strength": strength, "animalHandling": animal_handling, "ac": ac, "proficiency": proficiency, "shield_proficient": shield}
    tendencies = {"none": 100, "aggressive": 0, "defensive": 0, "braced": 0, "highInSaddle": 0, "eyesFixed": 0}
    return Npc(name, "Human", "Damaran", stats, tendencies)


def script_rolls(monkeypatch, *values):
    results = iter(values)
    monkeypatch.setattr(joust, "roll_total", lambda expression: next(results))


def test_lance_attack_adds_proficiency_and_maneuver_bonus(monkeypatch):
    # d20 10 + Str mod 2 + proficiency 2 + aggressive 5 = 19, vs AC 14 + shield 2 - aggressive 5 = 11.
    attacker = Jouster(make_npc("A", strength=14, proficiency=2))
    defender = Jouster(make_npc("B", strength=10, ac=14, shield=True))
    script_rolls(monkeypatch, 10, 7, 2)  # attack d20, damage d12, brace d20
    log = []

    unhorsed = joust.lance_strike(attacker, "aggressive", defender, "aggressive", log)

    assert attacker.hits == 1
    assert "19 vs AC 11" in log[0]
    assert "for 9" in log[0]  # 7 + Str mod 2
    assert unhorsed is True  # brace 2 + AH 6 = 8 < DC 9


def test_shield_only_adds_ac_when_proficient():
    assert joust.effective_ac(make_npc(ac=14, shield=True), "none") == 16
    assert joust.effective_ac(make_npc(ac=14, shield=False), "none") == 14


def test_defensive_maneuver_raises_effective_ac():
    assert joust.effective_ac(make_npc(ac=14, shield=True), "defensive") == 21


def test_brace_failure_unhorses_and_success_keeps_rider(monkeypatch):
    attacker = Jouster(make_npc("A"))
    defender = Jouster(make_npc("B", strength=10, animal_handling=6))

    script_rolls(monkeypatch, 20, 8, 3)  # hit, damage 8+2=10, brace 3+6=9 < 10
    assert joust.lance_strike(attacker, "none", defender, "none", []) is True

    script_rolls(monkeypatch, 20, 8, 4)  # brace 4+6=10 >= 10
    assert joust.lance_strike(attacker, "none", defender, "none", []) is False


def test_braced_maneuver_adds_to_brace_check(monkeypatch):
    attacker = Jouster(make_npc("A"))
    defender = Jouster(make_npc("B", animal_handling=6))
    script_rolls(monkeypatch, 20, 8, 0)  # damage 10; brace 0+6+5 = 11 >= 10
    assert joust.lance_strike(attacker, "none", defender, "braced", []) is False


@pytest.mark.parametrize(
    ("roll", "expected"),
    [
        (1, "loses left eye"),
        (2, "loses right eye"),
        (3, "Horrible Scar"),
        (4, "Horrible Scar"),
        (5, "Minor Scar"),
        (10, "Minor Scar"),
        (11, "no injury"),
    ],
)
def test_eyes_fixed_injury_table(roll, expected):
    jouster = Jouster(make_npc())
    assert joust.apply_eyes_fixed_injury(jouster, roll) == expected


def test_maneuver_selection_follows_tendency_ranges():
    tendencies = {"none": 10, "aggressive": 20, "defensive": 20, "braced": 20, "highInSaddle": 20, "eyesFixed": 10}
    assert joust.maneuver_from_roll(tendencies, 10) == "none"
    assert joust.maneuver_from_roll(tendencies, 11) == "aggressive"
    assert joust.maneuver_from_roll(tendencies, 100) == "eyesFixed"


def script_passes(monkeypatch, passes):
    """Each entry: (a_unhorsed, b_unhorsed, a_hits_gained, b_hits_gained)."""
    remaining = iter(passes)

    def fake_pass(a, b, log):
        a_unhorsed, b_unhorsed, a_gain, b_gain = next(remaining)
        a.hits += a_gain
        b.hits += b_gain
        return a_unhorsed, b_unhorsed

    monkeypatch.setattr(joust, "run_pass", fake_pass)


def test_double_unhorse_continues_the_match(monkeypatch):
    script_passes(monkeypatch, [(True, True, 0, 0), (False, True, 1, 0)])

    result = joust.run_match(make_npc("A"), make_npc("B"))

    assert result.passes == 2
    assert result.winner.name == "A"
    assert result.reason == "opponent unhorsed"


def test_reaching_lance_limit_wins(monkeypatch):
    script_passes(monkeypatch, [(False, False, 1, 0), (False, False, 1, 1), (False, False, 1, 0)])

    result = joust.run_match(make_npc("A"), make_npc("B"), lance_limit=3)

    assert result.winner.name == "A"
    assert result.passes == 3


def test_tie_at_lance_limit_continues_until_one_is_ahead(monkeypatch):
    script_passes(
        monkeypatch,
        [(False, False, 3, 3), (False, False, 0, 0), (False, False, 1, 0)],
    )

    result = joust.run_match(make_npc("A"), make_npc("B"), lance_limit=3)

    assert result.winner.name == "A"
    assert result.passes == 3


def test_match_session_matches_run_match_for_same_rolls(monkeypatch):
    # Maneuver rolls 1 pick "none" for both; A: attack 20 hits, damage 12, B: brace 1 fails; B: attack 1 misses.
    rolls = [1, 1, 20, 12, 1, 1]
    a, b = make_npc("A", strength=14), make_npc("B", strength=10, animal_handling=0)

    session = joust.MatchSession(a, b)
    for value in rolls:
        session.submit(value)

    script_rolls(monkeypatch, *rolls)
    expected = joust.run_match(make_npc("A", strength=14), make_npc("B", strength=10, animal_handling=0))

    assert session.result.winner.name == expected.winner.name == "A"
    assert session.result.log == expected.log
    assert session.rolls == rolls


def test_match_session_requests_describe_each_roll():
    session = joust.MatchSession(make_npc("A", strength=14), make_npc("B", strength=10))
    kinds = []
    for value in (1, 1, 20, 12):
        kinds.append((session.request.actor, session.request.kind, session.request.sides))
        session.submit(value)

    assert kinds == [("A", "maneuver", 100), ("B", "maneuver", 100), ("A", "attack", 20), ("A", "damage", 12)]
    assert (session.request.actor, session.request.kind) == ("B", "brace")
    assert session.request.modifier == 6  # B: Str 10 (+0) + animal handling 6
    assert session.request.target == 14  # A's damage: d12 roll 12 + Str mod 2


def test_match_session_rejects_out_of_range_rolls():
    session = joust.MatchSession(make_npc("A"), make_npc("B"))

    with pytest.raises(ValueError):
        session.submit(101)
    with pytest.raises(ValueError):
        session.submit(0)
    assert session.rolls == []


def test_match_session_auto_roll_completes_a_match():
    session = joust.MatchSession(make_npc("A", strength=20), make_npc("B", strength=1))
    while session.result is None:
        session.auto()

    assert session.result.winner.name in ("A", "B")
    with pytest.raises(RuntimeError):
        session.submit(1)


def make_pc(name="Pip"):
    stats = {"strength": 14, "animalHandling": 6, "ac": 14, "proficiency": 2, "shield_proficient": True}
    return Npc(name, "Human", "Damaran", stats, pc=True)


def test_pc_dice_are_manual_and_npc_dice_are_not():
    session = joust.MatchSession(make_pc(), make_npc("Bot"))

    assert session.has_pc
    assert session.request.kind == "maneuver_choice"
    assert session.request.manual
    session.submit(1)  # Pip: none
    assert session.request.kind == "maneuver"
    assert not session.request.manual


def test_pc_maneuver_choice_maps_roll_to_maneuver_in_order():
    assert joust.drive(joust.choose_maneuver_steps(make_pc()), lambda _request: 2) == "aggressive"
    assert joust.drive(joust.choose_maneuver_steps(make_pc()), lambda _request: 6) == "eyesFixed"


def test_pc_maneuver_choice_rejects_out_of_range():
    session = joust.MatchSession(make_pc(), make_npc("Bot"))

    with pytest.raises(ValueError):
        session.submit(7)


def test_auto_until_manual_stops_at_each_pc_die(monkeypatch):
    session = joust.MatchSession(make_npc("Bot"), make_pc())
    script_rolls(monkeypatch, 100, 100, 100)

    session.auto_until_manual()

    # Bot's maneuver rolls first, then Pip's choice pauses.
    assert session.request.kind == "maneuver_choice"
    assert len(session.rolls) == 1


def test_auto_until_manual_finishes_npc_only_match():
    session = joust.MatchSession(make_npc("A"), make_npc("B"))

    session.auto_until_manual()

    assert session.result is not None
