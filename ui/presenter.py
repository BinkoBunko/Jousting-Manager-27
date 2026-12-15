"""UI-independent logic behind the Tk views, kept free of tkinter so it can be unit tested."""
import csv
from collections import Counter
from dataclasses import dataclass

import db
import joust
import odds
from npc import TENDENCY_ORDER, Npc, tendency_ranges

MANEUVER_LABELS = {
    "none": "None",
    "aggressive": "Aggressive",
    "defensive": "Defensive",
    "braced": "Braced",
    "highInSaddle": "High in Saddle",
    "eyesFixed": "Eyes Fixed",
}

INJURY_TABLE = "d20: 1 lose left eye | 2 lose right eye | 3-4 Horrible Scar | 5-10 Minor Scar | 11+ no injury"


class Store:
    """The roster and tournament files, with paths injectable for tests."""

    def __init__(self, npc_path=db.DATABASE_PATH, tournaments_path=db.TOURNAMENTS_PATH):
        self.npc_path = npc_path
        self.tournaments_path = tournaments_path

    def npcs(self) -> list[Npc]:
        return db.load_npc_objects(self.npc_path)

    def add_npcs(self, npcs):
        db.add_npcs(npcs, self.npc_path)

    def update_npc(self, npc):
        db.update_npc(npc, self.npc_path)

    def delete_npc(self, npc_id):
        db.delete_npc(npc_id, self.npc_path)

    def tournament_records(self) -> list[dict]:
        return db.load_tournaments(self.tournaments_path)

    def save_tournament(self, tournament):
        db.save_tournament(tournament.to_dict(), self.tournaments_path)

    def delete_tournament(self, tournament_id):
        db.delete_tournament(tournament_id, self.tournaments_path)


def display_name(npc: Npc) -> str:
    return f"{npc.name} (PC)" if npc.pc else npc.name


def npc_labels(npcs) -> dict[str, Npc]:
    """Unique display label per NPC; duplicate names get a short id suffix, PCs a (PC) tag."""
    counts = Counter(npc.name for npc in npcs)
    return {
        display_name(npc) if counts[npc.name] == 1 else f"{display_name(npc)} #{npc.id[:4]}": npc
        for npc in npcs
    }


def _signed(value: int) -> str:
    return f"{value:+d}"


def maneuver_effects(maneuver: str) -> str:
    attack, ac, brace = joust.MANEUVERS[maneuver]
    parts = [f"{_signed(v)} {label}" for v, label in ((attack, "attack"), (ac, "AC"), (brace, "brace")) if v]
    return ", ".join(parts) or "no modifiers"


def format_range(low, high) -> str:
    if low is None:
        return "-"
    return str(low) if low == high else f"{low}-{high}"


def tendency_rows(npc: Npc) -> list[tuple[str, str, str, str]]:
    """(maneuver, d100 range, share, effects) rows in the order a d100 is read."""
    return [
        (MANEUVER_LABELS[name], format_range(low, high), f"{npc.tendencies.get(name, 0)}%", maneuver_effects(name))
        for name, low, high in tendency_ranges(npc.tendencies)
    ]


def lookup_maneuver(npc: Npc, roll: int) -> str:
    return MANEUVER_LABELS[joust.maneuver_from_roll(npc.tendencies, roll)]


def npc_summary(npc: Npc) -> str:
    s = npc.stats
    shield = "shield" if s.get("shield_proficient") else "no shield"
    return (
        f"{npc.race}, {npc.nationality}  |  STR {s['strength']} ({joust.strength_modifier(npc):+d})  "
        f"Animal Handling {s['animalHandling']}  AC {s['ac']} ({shield})  Prof +{s['proficiency']}"
    )


def parse_roll(text: str, sides: int) -> int:
    try:
        value = int(text.strip())
    except ValueError:
        raise ValueError(f"Enter a whole number from 1 to {sides}") from None
    if not 1 <= value <= sides:
        raise ValueError(f"Roll must be between 1 and {sides}")
    return value


def request_formula(request: joust.RollRequest) -> str:
    text = f"d{request.sides}"
    if request.modifier:
        text += f" {_signed(request.modifier)}"
    if request.kind == "maneuver_choice":
        return "Player picks the maneuver"
    if request.kind == "attack":
        text += f" vs AC {request.target}"
    elif request.kind == "brace":
        text += f" vs DC {request.target}"
    return text


def injury_label(value: int) -> str:
    if value == 1:
        return "loses left eye (no effect if already lost)"
    if value == 2:
        return "loses right eye (no effect if already lost)"
    if value <= 4:
        return "Horrible Scar"
    if value <= 10:
        return "Minor Scar"
    return "no injury"


def roll_preview(request: joust.RollRequest, value: int) -> str:
    """What a die result would mean for the pending request, without applying it."""
    total = value + request.modifier
    target = request.target
    if request.kind == "maneuver_choice":
        name = list(joust.MANEUVERS)[value - 1]
        return f"{MANEUVER_LABELS[name]} ({maneuver_effects(name)})"
    if request.kind == "maneuver" and request.npc is not None:
        return lookup_maneuver(request.npc, value)
    if request.kind == "attack" and target is not None:
        return f"{total} vs AC {target}: {'hit' if total >= target else 'miss'}"
    if request.kind == "damage":
        return f"damage {max(0, total)}"
    if request.kind == "injury":
        return injury_label(value)
    if request.kind == "brace" and target is not None:
        return f"{total} vs DC {target}: {'stays mounted' if total >= target else 'unhorsed'}"
    return str(total)


FORM_FIELDS = ("name", "race", "nationality", "strength", "animalHandling", "ac", "proficiency")


def form_values(npc: Npc) -> dict:
    values = {
        "name": npc.name,
        "race": npc.race,
        "nationality": npc.nationality,
        "strength": str(npc.stats["strength"]),
        "animalHandling": str(npc.stats["animalHandling"]),
        "ac": str(npc.stats["ac"]),
        "proficiency": str(npc.stats["proficiency"]),
        "shield": bool(npc.stats.get("shield_proficient")),
        "pc": npc.pc,
    }
    values.update({name: str(npc.tendencies.get(name, 0)) for name in TENDENCY_ORDER})
    return values


def npc_from_form(values: dict, existing: Npc | None = None) -> Npc:
    """Validate form input into an Npc, keeping `existing`'s id when editing."""

    def text(key, label):
        value = str(values[key]).strip()
        if not value:
            raise ValueError(f"{label} is required")
        return value

    def number(key, label, minimum):
        try:
            value = int(str(values[key]).strip())
        except ValueError:
            raise ValueError(f"{label} must be a whole number") from None
        if value < minimum:
            raise ValueError(f"{label} must be at least {minimum}")
        return value

    stats = {
        "proficiency": number("proficiency", "Proficiency", 0),
        "strength": number("strength", "Strength", 1),
        "animalHandling": number("animalHandling", "Animal Handling", 0),
        "ac": number("ac", "AC", 0),
        "shield_proficient": bool(values.get("shield")),
    }
    pc = bool(values.get("pc"))
    tendencies = {}
    if not pc:
        tendencies = {name: number(name, MANEUVER_LABELS[name], 0) for name in TENDENCY_ORDER}
        total = sum(tendencies.values())
        if total != 100:
            raise ValueError(f"Tendencies must total 100 (currently {total})")
    return Npc(
        text("name", "Name"), text("race", "Race"), text("nationality", "Nationality"),
        stats, tendencies, existing.id if existing else None, pc,
    )


def match_odds(match) -> tuple[str, str] | None:
    """Price text for each side of a match that has odds, else None."""
    if match is None or match.odds_p_a is None or match.is_bye:
        return None
    return tuple(odds.format_price(price) for price in odds.decimal_prices(match.odds_p_a))


@dataclass
class MatchRow:
    """A list-tab row split into parts so the winner's name and price can be bolded."""

    a: str
    b: str
    odds_a: str
    odds_b: str
    winner: str | None  # "a", "b" or None while undecided
    detail: str  # text after the winner, e.g. "(opponent unhorsed, 2 passes)"


def match_row(match) -> MatchRow:
    prices = match_odds(match) or ("", "")
    winner = None if match.winner is None else ("a" if match.winner is match.a else "b")
    detail = ""
    if match.result:
        detail = f"({match.finish or match.result.reason}, {match.result.passes} passes)"
    elif match.finish:
        detail = f"({match.finish})"
    return MatchRow(match.a.name, match.b.name, *prices, winner, detail)


def match_line(match) -> str:
    if match.is_bye:
        return f"{(match.a or match.b).name}: bye"
    row = match_row(match)
    line = f"{row.a}{f' [{row.odds_a}]' if row.odds_a else ''} vs {row.b}{f' [{row.odds_b}]' if row.odds_b else ''}"
    if row.winner is None:
        return line
    line += f"  ->  {match.winner.name}"
    return f"{line} {row.detail}" if row.detail else line


def bracket_sections(tournament) -> list[tuple[str, list]]:
    sections = [(tournament.round_name(i), matches) for i, matches in enumerate(tournament.rounds)]
    if tournament.third_place_match is not None:
        sections.append(("Third place", [tournament.third_place_match]))
    return sections


@dataclass
class BracketCell:
    """One match box in the drawn bracket; slot text is a name, "TBD" or "BYE"."""

    round: int
    index: int
    a: str
    b: str
    winner: str | None  # "a", "b" or None while undecided
    playable: bool
    match: object | None  # the real Match once it exists
    odds_a: str = ""
    odds_b: str = ""


def bracket_layout(tournament) -> tuple[list[list[BracketCell]], BracketCell | None]:
    """Every round's cells, including rounds not yet created, plus the third-place cell if enabled."""
    t = tournament
    pending = t.pending_matches()
    size = len(t.rounds[0])
    pairs: list[list[tuple]] = []  # (npc_a, npc_b, winner) per round and match
    rounds: list[list[BracketCell]] = []

    def side(winner, a, b):
        if winner is None:
            return None
        return "a" if winner is a else "b"

    for r in range(t.total_rounds):
        pairs.append([])
        rounds.append([])
        for i in range(size >> r):
            match = t.rounds[r][i] if r < len(t.rounds) else None
            if r == 0:
                a, b = match.a, match.b
            else:
                a, b = pairs[r - 1][2 * i][2], pairs[r - 1][2 * i + 1][2]
            winner = match.winner if match else None
            pairs[r].append((a, b, winner))
            missing = "BYE" if r == 0 else "TBD"
            prices = match_odds(match)
            rounds[r].append(BracketCell(
                r, i, a.name if a else missing, b.name if b else missing, side(winner, a, b),
                bool(match) and any(match is m for m in pending) and not match.is_bye, match,
                *(prices or ("", "")),
            ))

    third = None
    if t.has_third_place and t.total_rounds >= 2:
        match = t.third_place_match
        if match:
            a, b, winner = match.a, match.b, match.winner
        else:
            # Semifinal losers, shown as soon as each semifinal is decided.
            a, b = (
                next((n for n in (x, y) if n is not w), None) if w else None
                for x, y, w in pairs[-2]
            )
            winner = None
        prices = match_odds(match)
        third = BracketCell(
            t.total_rounds, 0, a.name if a else "TBD", b.name if b else "TBD", side(winner, a, b),
            bool(match) and any(match is m for m in pending), match,
            *(prices or ("", "")),
        )
    return rounds, third


def results_text(tournament) -> str:
    if tournament.champion is None:
        return ""
    lines = [f"Champion: {tournament.champion.name}", f"Runner-up: {tournament.runner_up.name}"]
    if tournament.third_place:
        lines += [f"Third: {tournament.third_place.name}", f"Fourth: {tournament.fourth_place.name}"]
    injured = []
    for npc in tournament.seeded:
        jouster = tournament.jouster(npc)
        notes = [f"lost {eye}" for eye in ("left eye", "right eye") if eye not in jouster.eyes] + jouster.scars
        if notes:
            injured.append(f"  {npc.name}: {', '.join(notes)}")
    if injured:
        lines += ["", "Injuries:"] + injured
    return "\n".join(lines)


def record_label(index: int, record: dict) -> str:
    count = len(record.get("entrants", []))
    if "entrant_npcs" in record:
        return f"{index}. {record['created']} - {record['status']} - {count} entrants"
    return f"{index}. (history) {count} entrants - champion {record.get('champion')}"


def record_summary(record: dict) -> str:
    """Read-only text for saved tournaments that predate resumable records."""
    lines = [f"Seeding: {record.get('seeding')}  |  Entrants: {len(record.get('entrants', []))}", ""]
    for index, matches in enumerate(record.get("rounds", []), start=1):
        lines.append(f"Round {index}")
        for m in matches:
            if m["bye"]:
                lines.append(f"  {m['a'] or m['b']}: bye")
            else:
                lines.append(f"  {m['a']} vs {m['b']}  ->  {m['winner']}")
    for key, label in (("champion", "Champion"), ("runner_up", "Runner-up"), ("third_place", "Third"), ("fourth_place", "Fourth")):
        if record.get(key):
            lines.append(f"{label}: {record[key]}")
    return "\n".join(lines)


FINISH_OPTIONS = ("Unhorsed", "Lance-break limit", "Forfeit", "Disqualification", "Other")
EXPORT_HEADER = ("Event / Host", "Winner", "Loser", "Finish", "Notes")


def finish_from_reason(reason: str | None) -> str:
    if reason == "opponent unhorsed":
        return "Unhorsed"
    if reason and reason.startswith("reached ") and reason.endswith(" lances"):
        return "Lance-break limit"
    return "Other"


def event_label(record: dict) -> str:
    return " / ".join(part for part in (record.get("event"), record.get("host")) if part)


def export_rows(record: dict) -> list[dict]:
    """One row per played, non-bye match of a saved record (legacy records included)."""
    matches = [m for round_data in record.get("rounds", []) for m in round_data]
    if record.get("third_place_match"):
        matches.append(record["third_place_match"])
    rows = []
    for m in matches:
        if m["bye"] or not m.get("winner"):
            continue
        loser = m["b"] if m["winner"] == m["a"] else m["a"]
        finish = m.get("finish") or finish_from_reason(m.get("reason"))
        rows.append({"winner": m["winner"], "loser": loser, "finish": finish, "notes": m.get("notes", "")})
    return rows


def write_results_csv(path, event: str, rows: list[dict]):
    # utf-8-sig so Excel reads accented names correctly.
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.writer(f)
        writer.writerow(EXPORT_HEADER)
        for row in rows:
            writer.writerow([event, row["winner"], row["loser"], row["finish"], row["notes"]])
