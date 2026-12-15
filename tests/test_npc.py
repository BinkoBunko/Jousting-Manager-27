import npc
from npc import Npc


def test_constructor_preserves_supplied_values():
    stats = {"strength": 12, "animalHandling": 7, "ac": 15}
    tendencies = {
        "aggressive": 20,
        "defensive": 20,
        "braced": 20,
        "highInSaddle": 20,
        "eyesFixed": 20,
    }

    jouster = Npc("Arin Ashford", "Elf", "Damaran", stats, tendencies)

    assert jouster.name == "Arin Ashford"
    assert jouster.race == "Elf"
    assert jouster.nationality == "Damaran"
    assert jouster.stats is stats
    assert jouster.tendencies is tendencies


def test_constructor_generates_values_for_missing_fields(monkeypatch):
    choices = iter(("Dwarf", "Damaran", 1, True))
    gauss_values = iter((12.6,))
    monkeypatch.setattr(npc.DnD.Dwarf, "generate", staticmethod(lambda: "Arin Ashford"))
    monkeypatch.setattr(npc.random, "choice", lambda options: next(choices))
    monkeypatch.setattr(npc.random, "gauss", lambda mean, deviation: next(gauss_values))
    monkeypatch.setattr(npc.random, "sample", lambda population, k: [10, 30, 50, 70, 90])

    jouster = Npc(None, None, None)

    assert jouster.name == "Arin Ashford"
    assert jouster.race == "Dwarf"
    assert jouster.nationality == "Damaran"
    assert jouster.stats == {"proficiency": 2, "strength": 13, "animalHandling": 2, "ac": 18, "shield_proficient": True}
    assert jouster.tendencies == {
        "none": 10,
        "aggressive": 20,
        "defensive": 20,
        "braced": 20,
        "highInSaddle": 20,
        "eyesFixed": 10,
    }


def test_generated_name_is_nonempty_for_each_race_and_unknown_race():
    for race in ("Human", "Elf", "Dwarf", "Unknown"):
        name = Npc(None, race, "Damaran", {}, {}).name
        assert isinstance(name, str) and name.strip()


def test_generated_tendencies_are_positive_and_sum_to_100(monkeypatch):
    monkeypatch.setattr(npc.random, "sample", lambda population, k: [80, 20, 60, 40, 90])

    jouster = Npc("Arin Ashford", "Elf", "Damaran", {}, {})
    tendencies = jouster.generate_npc_tendencies()

    assert set(tendencies) == {
        "none",
        "aggressive",
        "defensive",
        "braced",
        "highInSaddle",
        "eyesFixed",
    }
    assert all(value > 0 for value in tendencies.values())
    assert sum(tendencies.values()) == 100


def test_string_representations():
    jouster = Npc(
        "Arin Ashford",
        "Elf",
        "Damaran",
        {"strength": 12, "animalHandling": 7, "ac": 15},
        {},
    )

    assert str(jouster) == (
        "Arin Ashford (Elf, Damaran) | Strength: 12, "
        "Animal Handling: 7, AC: 15"
    )
    assert repr(jouster) == (
        "Npc(name='Arin Ashford', race='Elf', nationality='Damaran')"
    )


def test_tendency_ranges_are_cumulative_in_lookup_order():
    tendencies = {"none": 10, "aggressive": 20, "defensive": 0, "braced": 30, "highInSaddle": 30, "eyesFixed": 10}

    assert npc.tendency_ranges(tendencies) == [
        ("none", 1, 10),
        ("aggressive", 11, 30),
        ("defensive", None, None),
        ("braced", 31, 60),
        ("highInSaddle", 61, 90),
        ("eyesFixed", 91, 100),
    ]


def test_tendency_ranges_treat_missing_keys_as_unrollable():
    ranges = dict((name, (low, high)) for name, low, high in npc.tendency_ranges({"none": 100}))

    assert ranges["none"] == (1, 100)
    assert ranges["aggressive"] == (None, None)


def test_tendency_ranges_agree_with_maneuver_from_roll():
    import joust

    generated = Npc(None, None, None)
    for name, low, high in npc.tendency_ranges(generated.tendencies):
        if low is not None:
            assert joust.maneuver_from_roll(generated.tendencies, low) == name
            assert joust.maneuver_from_roll(generated.tendencies, high) == name


def test_npc_id_is_unique_and_round_trips():
    a, b = Npc(None, None, None), Npc(None, None, None)

    assert a.id != b.id
    assert Npc.from_dict(a.to_dict()).id == a.id


def test_pc_flag_round_trips_and_defaults_false_for_legacy_records():
    pc = Npc("Ser Pip", "Human", "Damaran", {"strength": 12, "animalHandling": 2, "ac": 16}, pc=True)

    assert pc.tendencies == {}
    assert pc.to_dict()["pc"] is True
    assert Npc.from_dict(pc.to_dict()).pc is True

    legacy = pc.to_dict()
    del legacy["pc"]
    assert Npc.from_dict(legacy).pc is False
