
from wallet import DECIMALS, MAX_AMOUNT

UNIT = 10 ** DECIMALS

MAX_SUPPLY = 1_000_000_000 * UNIT

ALLOCATIONS = {
    "mining_and_ai": 600_000_000 * UNIT,
    "presale": 100_000_000 * UNIT,
    "founder": 50_000_000 * UNIT,
    "treasury": 250_000_000 * UNIT
}

FOUNDER_LOCK_YEARS = 3

if MAX_SUPPLY != MAX_AMOUNT:
    raise RuntimeError("Supply configuration mismatch")

if sum(ALLOCATIONS.values()) != MAX_SUPPLY:
    raise RuntimeError("Invalid emission allocation")


def validate_issuance(category, amount, issued):
    if category not in ALLOCATIONS:
        raise ValueError("Unknown emission category")

    if type(amount) is not int or amount <= 0:
        raise ValueError("Invalid issuance amount")

    if set(issued) != set(ALLOCATIONS):
        raise ValueError("Invalid emission state")

    for name, value in issued.items():
        if type(value) is not int:
            raise ValueError("Invalid issued amount")

        if not 0 <= value <= ALLOCATIONS[name]:
            raise ValueError("Allocation exceeded")

    if issued[category] + amount > ALLOCATIONS[category]:
        raise ValueError("Category limit exceeded")

    if sum(issued.values()) + amount > MAX_SUPPLY:
        raise ValueError("Maximum supply exceeded")

    return True
