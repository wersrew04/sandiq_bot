import random
from config import PROBABILITIES, PRIZE_RANGES


def get_random_prize() -> int:
    """Ehtimollarga asoslangan random yutuq"""
    r = random.uniform(0, 100)
    cumulative = 0
    for key, prob in PROBABILITIES.items():
        cumulative += prob
        if r <= cumulative:
            low, high = PRIZE_RANGES[key]
            return random.randint(low, high)
    # Fallback
    low, high = PRIZE_RANGES["low"]
    return random.randint(low, high)