import random
import uuid
from variables import *

# Tendency keys in d100 lookup order; must match joust.MANEUVERS.
TENDENCY_ORDER = ("none", "aggressive", "defensive", "braced", "highInSaddle", "eyesFixed")


def tendency_ranges(tendencies: dict) -> list[tuple[str, int, int] | tuple[str, None, None]]:
    """(maneuver, low, high) d100 bounds in lookup order; (maneuver, None, None) when it can't be rolled."""
    ranges = []
    upper = 0
    for name in TENDENCY_ORDER:
        count = tendencies.get(name, 0)
        if count <= 0:
            ranges.append((name, None, None))
            continue
        ranges.append((name, upper + 1, upper + count))
        upper += count
    return ranges


class Npc:
    def generate_npc_name(self):
        # Generate a random name for the NPC
        #TODO: Hookup to name generator API
        first_names = ["Arin", "Bryn", "Cai", "Dara", "Eryn", "Finn", "Gwen", "Hale", "Iris", "Jace"]
        last_names = ["Ashford", "Blackwood", "Caldwell", "Davenport", "Everhart", "Fairchild", "Grayson", "Hawthorne"]
        return f"{random.choice(first_names)} {random.choice(last_names)}"

    def generate_npc_race(self):
        # Randomly select a race for the NPC
        #TODO: Apply in game races via API or database
        return random.choice(["Human", "Elf", "Dwarf"])

    def generate_npc_nationality(self):
        # Randomly select a nationality for the NPC
        #TODO: Apply in game nationalities via database
        return random.choice(["Andorran", "Alturiak", "Amnian", "Chondathan", "Damaran", "Hill Giant"])

    def generate_npc_stats(self):
        # Randomly generate NPC stats and tendencies
        stats = {}
        stats["proficiency"] = DEFAULT_PROFICIENCY
        stats["strength"] = round(random.gauss(AVG_STR, STD_DEV_STR))
        stats["animalHandling"] = stats["proficiency"] * random.choice([0, 1, 1, 1, 1, 1, 1, 1, 2, 2])  # Random animal handling skill based on proficiency
        stats["ac"] = 16
        stats["shield_proficient"] = random.choice([True, True, True, True, True, True, True, True, False, False])  # Randomly assign shield proficiency with a bias towards True

        
        return stats

    def generate_npc_tendencies(self):
        # Integer counts of d100 values (1-100) per tendency; each gets at least one, sum is 100
        #TODO: Potentially base tendencies on stats (e.g. high animal handling = less likely to ride braced)
        names = ["none", "aggressive", "defensive", "braced", "highInSaddle", "eyesFixed"]
        cuts = sorted(random.sample(range(1, 100), k=len(names) - 1))
        bounds = [0] + cuts + [100]
        return {name: bounds[i + 1] - bounds[i] for i, name in enumerate(names)}

    def __init__(self, name: str|None, race: str|None, nationality: str|None, stats: dict|None = None, tendencies: dict|None = None, id: str|None = None):
        if name is None:
            name = self.generate_npc_name()
        if race is None:
            race = self.generate_npc_race()
        if nationality is None:
            nationality = self.generate_npc_nationality()
        if stats is None:
            stats = self.generate_npc_stats()
        if tendencies is None:
            tendencies = self.generate_npc_tendencies()


        self.id = id or uuid.uuid4().hex
        self.name = name
        self.race = race
        self.nationality = nationality
        self.stats = stats
        self.tendencies = tendencies

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "race": self.race,
            "nationality": self.nationality,
            "stats": self.stats,
            "tendencies": self.tendencies,
        }

    @classmethod
    def from_dict(cls, record: dict) -> "Npc":
        # Older records lack proficiency and shield_proficient.
        stats = {"proficiency": DEFAULT_PROFICIENCY, "shield_proficient": False, **record["stats"]}
        return cls(record["name"], record["race"], record["nationality"], stats, dict(record["tendencies"]), record.get("id"))

    def __str__(self) -> str:
        return (
            f"{self.name} ({self.race}, {self.nationality}) | "
            f"Strength: {self.stats['strength']}, "
            f"Animal Handling: {self.stats['animalHandling']}, "
            f"AC: {self.stats['ac']}"
        )

    def __repr__(self) -> str:
        return (
            f"Npc(name={self.name!r}, race={self.race!r}, "
            f"nationality={self.nationality!r})"
        )

    