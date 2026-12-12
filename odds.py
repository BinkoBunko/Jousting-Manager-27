import math
import random

import joust
from joust import Jouster

SIM_RUNS = 200
NOISE_SIGMA = 0.3  # std dev of the log-odds nudge
MIN_P, MAX_P = 0.05, 0.95
OVERROUND = 1.03  # implied probabilities sum to 103%
MIN_DECIMAL = 1.05


def win_probability(npc_a, npc_b, lance_limit=joust.LANCE_LIMIT, runs=SIM_RUNS, rng=None):
    """Noisy chance that npc_a beats npc_b; a small sample plus a log-odds nudge keeps the line imperfect."""
    rng = rng or random.Random()
    wins = sum(
        joust.run_match(npc_a, npc_b, lance_limit, Jouster(npc_a), Jouster(npc_b)).winner is npc_a
        for _ in range(runs)
    )
    p = (wins + 1) / (runs + 2)
    logit = math.log(p / (1 - p)) + rng.gauss(0, NOISE_SIGMA)
    return min(MAX_P, max(MIN_P, 1 / (1 + math.exp(-logit))))


def decimal_prices(p_a, overround=OVERROUND):
    """Decimal odds (a, b) for a win probability of p_a."""
    return tuple(max(MIN_DECIMAL, 1 / (p * overround)) for p in (p_a, 1 - p_a))


def american(decimal):
    if decimal >= 2:
        return f"+{round((decimal - 1) * 100)}"
    return f"-{round(100 / (decimal - 1))}"


def format_price(decimal):
    return f"{american(decimal)} / {decimal:.2f}"
