from dataclasses import dataclass, field

import dice
from npc import Npc

LANCE_LIMIT = 3
SHIELD_AC_BONUS = 2

# Maneuver -> (attack bonus, AC bonus, Animal Handling bonus), in tendency order.
MANEUVERS = {
    "none": (0, 0, 0),
    "aggressive": (5, -5, 0),
    "defensive": (-5, 5, 0),
    "braced": (-5, 0, 5),
    "highInSaddle": (5, 0, -5),
    "eyesFixed": (5, 0, 0),
}


def roll_total(expression):
    return dice.roll(expression).total


def strength_modifier(npc):
    return (npc.stats["strength"] - 10) // 2


def maneuver_from_roll(tendencies, roll):
    upper = 0
    for maneuver in MANEUVERS:
        upper += tendencies.get(maneuver, 0)
        if roll <= upper:
            return maneuver
    return "none"


@dataclass
class RollRequest:
    """A die roll the match is waiting on; the caller supplies the raw die result."""

    actor: str
    kind: str  # maneuver, maneuver_choice, attack, damage, injury or brace
    sides: int
    prompt: str
    modifier: int = 0
    target: int | None = None  # AC for attacks, DC for braces
    npc: Npc | None = None
    manual: bool = False  # a player enters this die; never auto-rolled by the UI

    @property
    def expression(self):
        return f"1d{self.sides}"


def auto_roll(request):
    return roll_total(request.expression)


def drive(steps, roller=auto_roll):
    """Run a roll-request generator to completion, answering each request with `roller`."""
    try:
        request = next(steps)
        while True:
            request = steps.send(roller(request))
    except StopIteration as stop:
        return stop.value


def choose_maneuver_steps(npc):
    if npc.pc:
        # The roll is the 1-based index into MANEUVERS, so replays work like any other die.
        roll = yield RollRequest(
            npc.name, "maneuver_choice", len(MANEUVERS), f"{npc.name}: choose maneuver", npc=npc, manual=True
        )
        return list(MANEUVERS)[roll - 1]
    roll = yield RollRequest(npc.name, "maneuver", 100, f"{npc.name}: roll maneuver", npc=npc)
    return maneuver_from_roll(npc.tendencies, roll)


def choose_maneuver(npc):
    return drive(choose_maneuver_steps(npc))


def effective_ac(npc, maneuver):
    shield = SHIELD_AC_BONUS if npc.stats["shield_proficient"] else 0
    return npc.stats["ac"] + shield + MANEUVERS[maneuver][1]


@dataclass
class Jouster:
    npc: Npc
    hits: int = 0
    eyes: set = field(default_factory=lambda: {"left eye", "right eye"})
    scars: list = field(default_factory=list)

    @property
    def name(self):
        return self.npc.name


def apply_eyes_fixed_injury(jouster, roll):
    """Apply the Eyes Fixed injury table. DMG effects of the injuries are not modeled."""
    if roll == 1:
        if "left eye" in jouster.eyes:
            jouster.eyes.remove("left eye")
            return "loses left eye"
        return "no effect (no left eye)"
    if roll == 2:
        if "right eye" in jouster.eyes:
            jouster.eyes.remove("right eye")
            return "loses right eye"
        return "no effect (no right eye)"
    if roll <= 4:
        jouster.scars.append("Horrible Scar")
        return "Horrible Scar"
    if roll <= 10:
        jouster.scars.append("Minor Scar")
        return "Minor Scar"
    return "no injury"


def lance_strike_steps(attacker, attack_maneuver, defender, defend_maneuver, log):
    """Resolve one lance attack, yielding a RollRequest per die. Returns True if the defender is unhorsed."""
    attack_bonus = strength_modifier(attacker.npc) + attacker.npc.stats["proficiency"] + MANEUVERS[attack_maneuver][0]
    target = effective_ac(defender.npc, defend_maneuver)
    roll = yield RollRequest(
        attacker.name, "attack", 20,
        f"{attacker.name} ({attack_maneuver}) attacks {defender.name} ({defend_maneuver})",
        attack_bonus, target, manual=attacker.npc.pc,
    )
    attack = roll + attack_bonus
    if attack < target:
        log.append(f"  {attacker.name} attacks ({attack} vs AC {target}): miss")
        return False

    attacker.hits += 1
    damage_bonus = strength_modifier(attacker.npc)
    roll = yield RollRequest(attacker.name, "damage", 12, f"{attacker.name} hit: roll damage", damage_bonus, manual=attacker.npc.pc)
    damage = max(0, roll + damage_bonus)
    log.append(f"  {attacker.name} hits ({attack} vs AC {target}) for {damage}; lance broken")

    if defend_maneuver == "eyesFixed":
        roll = yield RollRequest(defender.name, "injury", 20, f"{defender.name} (Eyes Fixed): roll injury", manual=defender.npc.pc)
        outcome = apply_eyes_fixed_injury(defender, roll)
        log.append(f"  {defender.name} (Eyes Fixed) injury: {outcome}")

    brace_bonus = strength_modifier(defender.npc) + defender.npc.stats["animalHandling"] + MANEUVERS[defend_maneuver][2]
    roll = yield RollRequest(defender.name, "brace", 20, f"{defender.name}: roll brace", brace_bonus, damage, manual=defender.npc.pc)
    brace = roll + brace_bonus
    if brace >= damage:
        log.append(f"  {defender.name} braces ({brace} vs DC {damage}): stays mounted")
        return False
    log.append(f"  {defender.name} fails brace ({brace} vs DC {damage}): unhorsed")
    return True


def lance_strike(attacker, attack_maneuver, defender, defend_maneuver, log):
    """Resolve one lance attack. Returns True if the defender is unhorsed."""
    return drive(lance_strike_steps(attacker, attack_maneuver, defender, defend_maneuver, log))


def pass_steps(a, b, log):
    maneuver_a = yield from choose_maneuver_steps(a.npc)
    maneuver_b = yield from choose_maneuver_steps(b.npc)
    log.append(f"  {a.name}: {maneuver_a} | {b.name}: {maneuver_b}")
    b_unhorsed = yield from lance_strike_steps(a, maneuver_a, b, maneuver_b, log)
    a_unhorsed = yield from lance_strike_steps(b, maneuver_b, a, maneuver_a, log)
    return a_unhorsed, b_unhorsed


def run_pass(a, b, log):
    """Play one pass with simultaneous attacks. Returns (a_unhorsed, b_unhorsed)."""
    return drive(pass_steps(a, b, log))


@dataclass
class MatchResult:
    winner: Npc
    loser: Npc
    reason: str
    passes: int
    log: list[str]


def _decide(a, b, a_unhorsed, b_unhorsed, lance_limit, passes, log):
    """Return the MatchResult if the pass ended the match, else None."""
    if a_unhorsed != b_unhorsed:
        winner, loser = (b, a) if a_unhorsed else (a, b)
        return MatchResult(winner.npc, loser.npc, "opponent unhorsed", passes, log)
    if a_unhorsed and b_unhorsed:
        # Both unhorsed on the same pass: the joust continues.
        return None
    if a.hits != b.hits and max(a.hits, b.hits) >= lance_limit:
        winner, loser = (a, b) if a.hits > b.hits else (b, a)
        return MatchResult(winner.npc, loser.npc, f"reached {lance_limit} lances", passes, log)
    return None


def run_match(npc_a, npc_b, lance_limit=LANCE_LIMIT, jouster_a=None, jouster_b=None):
    # Passed-in jousters keep their eyes and scars but start the match with 0 hits.
    a = jouster_a or Jouster(npc_a)
    b = jouster_b or Jouster(npc_b)
    a.hits = b.hits = 0
    log = []
    passes = 0
    while True:
        passes += 1
        log.append(f"Pass {passes}")
        a_unhorsed, b_unhorsed = run_pass(a, b, log)
        log.append(f"  Score: {a.name} {a.hits} - {b.name} {b.hits}")
        result = _decide(a, b, a_unhorsed, b_unhorsed, lance_limit, passes, log)
        if result:
            return result


class MatchSession:
    """A match played one roll at a time: answer `request` with submit() or auto() until `result` is set."""

    def __init__(self, npc_a, npc_b, lance_limit=LANCE_LIMIT, jouster_a=None, jouster_b=None):
        self.a = jouster_a or Jouster(npc_a)
        self.b = jouster_b or Jouster(npc_b)
        self.a.hits = self.b.hits = 0
        self.lance_limit = lance_limit
        self.log = []
        self.rolls = []  # raw die results in order, enough to replay the match
        self.passes = 0
        self.result = None
        self._steps = self._play()
        self.request = next(self._steps)

    @property
    def has_pc(self):
        return self.a.npc.pc or self.b.npc.pc

    def _play(self):
        while True:
            self.passes += 1
            self.log.append(f"Pass {self.passes}")
            a_unhorsed, b_unhorsed = yield from pass_steps(self.a, self.b, self.log)
            self.log.append(f"  Score: {self.a.name} {self.a.hits} - {self.b.name} {self.b.hits}")
            result = _decide(self.a, self.b, a_unhorsed, b_unhorsed, self.lance_limit, self.passes, self.log)
            if result:
                return result

    def submit(self, value):
        if self.result is not None:
            raise RuntimeError("Match is already complete")
        if not 1 <= value <= self.request.sides:
            raise ValueError(f"Roll must be between 1 and {self.request.sides}")
        self.rolls.append(value)
        try:
            self.request = self._steps.send(value)
        except StopIteration as stop:
            self.request = None
            self.result = stop.value

    def auto(self):
        self.submit(auto_roll(self.request))

    def auto_until_manual(self, cap=5000):
        """Auto-roll every non-PC die, stopping at the first die a player must enter or at the result."""
        for _ in range(cap):
            if self.result is not None or self.request.manual:
                return
            self.auto()


if __name__ == "__main__":
    result = run_match(Npc(None, None, None), Npc(None, None, None))
    print("\n".join(result.log))
    print(f"\n{result.winner.name} wins by {result.reason} after {result.passes} passes.")
