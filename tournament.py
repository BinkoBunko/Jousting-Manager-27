import random
import uuid
from dataclasses import dataclass
from datetime import datetime

import joust
import odds
from joust import Jouster, MatchResult
from npc import Npc

SEEDING_METHODS = ("random", "stats", "given")


@dataclass
class Match:
    a: Npc | None
    b: Npc | None
    result: MatchResult | None = None
    winner: Npc | None = None
    finish: str | None = None  # manual override of the finish derived from result.reason
    notes: str = ""
    odds_p_a: float | None = None  # noisy win chance for a, rolled once so the line stays fixed

    @property
    def is_bye(self) -> bool:
        return (self.a is None) != (self.b is None)

    @property
    def has_pc(self) -> bool:
        return any(n is not None and n.pc for n in (self.a, self.b))


def stats_score(npc: Npc) -> int:
    return (
        joust.strength_modifier(npc)
        + joust.effective_ac(npc, "none")
        + npc.stats["proficiency"]
        + npc.stats["animalHandling"]
    )


def seed_entrants(npcs, method: str = "random") -> list[Npc]:
    """Return entrants ordered best seed first."""
    if method not in SEEDING_METHODS:
        raise ValueError(f"Unknown seeding method {method!r}; expected one of {SEEDING_METHODS}")
    seeded = list(npcs)
    if method == "random":
        random.shuffle(seeded)
    elif method == "stats":
        seeded.sort(key=stats_score, reverse=True)  # stable: ties keep input order
    return seeded


def bracket_order(size: int) -> list[int]:
    """Seed numbers in bracket position order, so adjacent pairs meet in round 1."""
    order = [1, 2]
    while len(order) < size:
        total = len(order) * 2 + 1
        order = [seed for s in order for seed in (s, total - s)]
    return order


def build_bracket(seeded: list[Npc]) -> list[Match]:
    """Round-one matches padded to a power of two; byes go to the top seeds."""
    if len(seeded) < 2:
        raise ValueError("A tournament needs at least 2 entrants")
    size = 2
    while size < len(seeded):
        size *= 2
    slots = [seeded[s - 1] if s <= len(seeded) else None for s in bracket_order(size)]
    return [Match(slots[i], slots[i + 1]) for i in range(0, size, 2)]


class Tournament:
    def __init__(
        self, entrants, seeding: str = "random", third_place: bool = True, lance_limit: int = joust.LANCE_LIMIT,
        event: str = "", host: str = "",
    ):
        self.seeded = seed_entrants(entrants, seeding)
        self.event = event
        self.host = host
        self.id = uuid.uuid4().hex
        self.created = datetime.now().isoformat(timespec="seconds")
        self.seeding = seeding
        self.lance_limit = lance_limit
        self.rounds: list[list[Match]] = [build_bracket(self.seeded)]
        self.total_rounds = (len(self.rounds[0]) * 2).bit_length() - 1
        self.third_place_match: Match | None = None
        self._play_third_place = third_place and len(self.seeded) >= 4
        # Keyed by npc id: generated names can collide.
        self._jousters = {npc.id: Jouster(npc) for npc in self.seeded}
        self.session: joust.MatchSession | None = None
        self.session_match: Match | None = None
        self._pre_match: dict[str, tuple[set, list]] = {}  # eyes/scars before the active session started
        for match in self.rounds[0]:
            if match.is_bye:
                match.winner = match.a or match.b

    @property
    def champion(self) -> Npc | None:
        final = self.rounds[-1]
        return final[0].winner if len(final) == 1 else None

    @property
    def is_complete(self) -> bool:
        if self.champion is None:
            return False
        return self.third_place_match is None or self.third_place_match.winner is not None

    @property
    def has_third_place(self) -> bool:
        return self._play_third_place

    @property
    def runner_up(self) -> Npc | None:
        if self.champion is None:
            return None
        final = self.rounds[-1][0]
        return final.b if final.winner is final.a else final.a

    @property
    def third_place(self) -> Npc | None:
        return self.third_place_match.winner if self.third_place_match else None

    @property
    def fourth_place(self) -> Npc | None:
        match = self.third_place_match
        if match is None or match.winner is None:
            return None
        return match.b if match.winner is match.a else match.a

    def jouster(self, npc: Npc) -> Jouster:
        return self._jousters[npc.id]

    def pending_matches(self) -> list[Match]:
        """Unplayed matches that can be played now, including a waiting third-place match."""
        matches = [m for m in self.rounds[-1] if m.winner is None]
        third = self.third_place_match
        if third is not None and third.winner is None:
            matches.append(third)
        return matches

    def next_manual_match(self) -> Match | None:
        """First pending match involving a PC, which only a roll-by-roll session can play."""
        return next((m for m in self.pending_matches() if m.has_pc and not m.is_bye), None)

    def _require_idle(self) -> None:
        if self.session is not None:
            raise RuntimeError("A stepped match is in progress")

    def _require_pending(self, match: Match) -> None:
        if not any(match is m for m in self.pending_matches()):
            raise ValueError("Match is not waiting to be played")

    def _advance(self) -> None:
        """Queue the third-place match and next round once the current round is fully played."""
        current = self.rounds[-1]
        if len(current) == 1 or any(m.winner is None for m in current):
            return
        if len(current) == 2 and self._play_third_place and self.third_place_match is None:
            losers = [m.b if m.winner is m.a else m.a for m in current]
            self.third_place_match = Match(*losers)
        winners = [m.winner for m in current]
        self.rounds.append([Match(winners[i], winners[i + 1]) for i in range(0, len(winners), 2)])

    def play_match(self, match: Match) -> None:
        """Auto-simulate one match."""
        self._require_idle()
        self._require_pending(match)
        if match.has_pc:
            raise ValueError("Matches with a player character must be played roll by roll")
        self.ensure_odds(match)
        match.result = joust.run_match(
            match.a, match.b, self.lance_limit, self.jouster(match.a), self.jouster(match.b)
        )
        match.winner = match.result.winner
        self._advance()

    def ensure_odds(self, match: Match) -> bool:
        """Roll the match's odds if it has two entrants and none yet. Returns True if newly rolled."""
        if match.is_bye or match.a is None or match.odds_p_a is not None:
            return False
        match.odds_p_a = odds.win_probability(match.a, match.b, self.lance_limit)
        return True

    def ensure_pending_odds(self) -> bool:
        """Roll odds for every pending match that lacks them. Returns True if any were newly rolled."""
        return [self.ensure_odds(m) for m in self.pending_matches()].count(True) > 0

    def force_win(self, match: Match, winner: Npc) -> None:
        """Decide a match by fiat, or flip a played winner while later matches that depend on it are unplayed."""
        self._require_idle()
        if match.is_bye or not any(winner is n for n in (match.a, match.b)):
            raise ValueError("The winner must be one of the match's two entrants")
        if match.winner is winner:
            return
        if match.winner is None:
            self._require_pending(match)
            match.winner, match.result = winner, None
            self._advance()
            return

        loser = match.b if winner is match.a else match.a
        updates = []  # (match, slot, npc) applied only once every check passes
        for r, matches in enumerate(self.rounds):
            for i, m in enumerate(matches):
                if m is not match:
                    continue
                if r + 1 < len(self.rounds):
                    nxt = self.rounds[r + 1][i // 2]
                    if nxt.winner is not None:
                        raise ValueError("The next round's match has already been played")
                    updates.append((nxt, "a" if i % 2 == 0 else "b", winner))
                third = self.third_place_match
                if third is not None and r == len(self.rounds) - 2:
                    if third.winner is not None:
                        raise ValueError("The third-place match has already been played")
                    updates.append((third, "a" if i == 0 else "b", loser))
        for target, slot, npc in updates:
            setattr(target, slot, npc)
            target.odds_p_a = None
        match.winner, match.result = winner, None

    def start_session(self, match: Match) -> joust.MatchSession:
        """Begin playing one match roll by roll; call finish_session() once it has a result."""
        self._require_idle()
        self._require_pending(match)
        self.ensure_odds(match)
        jousters = (self.jouster(match.a), self.jouster(match.b))
        self._pre_match = {j.npc.id: (set(j.eyes), list(j.scars)) for j in jousters}
        self.session = joust.MatchSession(match.a, match.b, self.lance_limit, *jousters)
        self.session_match = match
        return self.session

    def finish_session(self) -> None:
        session = self.session
        if session is None or session.result is None:
            raise RuntimeError("No completed stepped match to record")
        match = self.session_match
        match.result = session.result
        match.winner = session.result.winner
        self.session = self.session_match = None
        self._pre_match = {}
        self._advance()

    def cancel_session(self) -> None:
        """Abandon the stepped match and undo any injuries it caused."""
        for npc_id, (eyes, scars) in self._pre_match.items():
            jouster = self._jousters[npc_id]
            jouster.eyes, jouster.scars = set(eyes), list(scars)
        self.session = self.session_match = None
        self._pre_match = {}

    def play_round(self) -> list[Match]:
        """Auto-play everything pending in the current round, leaving PC matches for a session."""
        if self.is_complete:
            raise RuntimeError("Tournament is already complete")
        current = self.rounds[-1]
        for match in current:
            if match.winner is None and not match.has_pc:
                self.play_match(match)
        third = self.third_place_match
        if third is not None and third.winner is None and not third.has_pc:
            self.play_match(third)
        return current

    def run(self) -> Npc | None:
        """Auto-play until done or only PC matches remain; returns the champion if decided."""
        while not self.is_complete:
            before = len(self.pending_matches()), len(self.rounds)
            self.play_round()
            if (len(self.pending_matches()), len(self.rounds)) == before:
                break
        return self.champion

    def round_name(self, index: int) -> str:
        remaining = self.total_rounds - index
        names = {1: "Final", 2: "Semifinals", 3: "Quarterfinals"}
        return names.get(remaining, f"Round {index + 1}")

    def injuries(self) -> dict[str, dict]:
        # Keyed by name, so duplicate names would overwrite each other.
        return {
            j.name: {"eyes": sorted(j.eyes), "scars": list(j.scars)}
            for j in (self._jousters[npc.id] for npc in self.seeded)
        }

    def to_dict(self) -> dict:
        def name(npc):
            return npc.name if npc else None

        def npc_id(npc):
            return npc.id if npc else None

        def match_dict(m):
            return {
                "a": name(m.a),
                "b": name(m.b),
                "a_id": npc_id(m.a),
                "b_id": npc_id(m.b),
                "winner": name(m.winner),
                "winner_id": npc_id(m.winner),
                "bye": m.is_bye,
                "reason": m.result.reason if m.result else None,
                "passes": m.result.passes if m.result else None,
                "log": m.result.log if m.result else None,
                "finish": m.finish,
                "notes": m.notes,
                "odds_p_a": m.odds_p_a,
            }

        def jouster_state(npc):
            # An unfinished stepped match is saved as its rolls, so store injuries from before it began.
            if npc.id in self._pre_match:
                eyes, scars = self._pre_match[npc.id]
            else:
                jouster = self._jousters[npc.id]
                eyes, scars = jouster.eyes, jouster.scars
            return {"eyes": sorted(eyes), "scars": list(scars)}

        session = None
        if self.session is not None:
            round_index = None
            index = 0
            for r, matches in enumerate(self.rounds):
                for i, match in enumerate(matches):
                    if match is self.session_match:
                        round_index, index = r, i
            session = {"round": round_index, "index": index, "rolls": list(self.session.rolls)}

        return {
            "id": self.id,
            "created": self.created,
            "event": self.event,
            "host": self.host,
            "status": "complete" if self.is_complete else "in progress",
            "seeding": self.seeding,
            "lance_limit": self.lance_limit,
            "third_place_enabled": self._play_third_place,
            "entrants": [name(n) for n in self.seeded],
            "entrant_ids": [n.id for n in self.seeded],
            "entrant_npcs": [n.to_dict() for n in self.seeded],
            "rounds": [[match_dict(m) for m in r] for r in self.rounds],
            "third_place_match": match_dict(self.third_place_match) if self.third_place_match else None,
            "champion": name(self.champion),
            "runner_up": name(self.runner_up),
            "third_place": name(self.third_place),
            "fourth_place": name(self.fourth_place),
            "injuries": self.injuries(),
            "jousters": {n.id: jouster_state(n) for n in self.seeded},
            "session": session,
        }

    @staticmethod
    def is_resumable(record: dict) -> bool:
        return "entrant_npcs" in record

    @classmethod
    def from_dict(cls, record: dict) -> "Tournament":
        """Rebuild a saved tournament, replaying any unfinished stepped match from its recorded rolls."""
        if not cls.is_resumable(record):
            raise ValueError("This record predates saved NPC data and cannot be resumed")

        npcs = {d["id"]: Npc.from_dict(d) for d in record["entrant_npcs"]}
        seeded = [npcs[i] for i in record["entrant_ids"]]
        tournament = cls(seeded, "given", record["third_place_enabled"], record["lance_limit"])
        tournament.id = record["id"]
        tournament.created = record["created"]
        tournament.event = record.get("event", "")
        tournament.host = record.get("host", "")
        tournament.seeding = record["seeding"]

        def restore(match, data):
            match.finish = data.get("finish")
            match.notes = data.get("notes", "")
            match.odds_p_a = data.get("odds_p_a")
            if data["winner_id"] is None:
                return
            match.winner = npcs[data["winner_id"]]
            if data["reason"] is not None:
                loser = match.b if match.winner is match.a else match.a
                match.result = MatchResult(match.winner, loser, data["reason"], data["passes"], data["log"] or [])

        for round_index, round_data in enumerate(record["rounds"]):
            for match, data in zip(tournament.rounds[round_index], round_data):
                restore(match, data)
            tournament._advance()
        if record["third_place_match"]:
            restore(tournament.third_place_match, record["third_place_match"])

        for npc_id, state in record["jousters"].items():
            jouster = tournament._jousters[npc_id]
            jouster.eyes, jouster.scars = set(state["eyes"]), list(state["scars"])

        saved = record.get("session")
        if saved:
            match = (
                tournament.third_place_match if saved["round"] is None
                else tournament.rounds[saved["round"]][saved["index"]]
            )
            session = tournament.start_session(match)
            for value in saved["rolls"]:
                session.submit(value)
        return tournament
