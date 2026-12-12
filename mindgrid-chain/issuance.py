
from emission import ALLOCATIONS, MAX_SUPPLY
from rewards import (
    REWARD_CATEGORY,
    REWARD_TYPES,
    validate_rewards
)
from emission_schedule import block_reward


def initial_issuance_state():
    return {
        category: 0
        for category in ALLOCATIONS
    }


def initial_reward_state():
    return {
        category: 0
        for category in REWARD_TYPES
    }


def validate_issuance_state(issued):

    if not isinstance(issued, dict):
        raise ValueError("Invalid issuance state")

    if set(issued) != set(ALLOCATIONS):
        raise ValueError("Invalid categories")

    for category, amount in issued.items():

        if type(amount) is not int:
            raise ValueError("Invalid amount")

        if not 0 <= amount <= ALLOCATIONS[category]:
            raise ValueError("Allocation exceeded")

    if sum(issued.values()) > MAX_SUPPLY:
        raise ValueError("Maximum supply exceeded")

    return True


def validate_scheduled_issuance(
    height,
    rewards,
    issued,
    issued_rewards
):

    validate_issuance_state(issued)

    expected = block_reward(height)

    validate_rewards(
        rewards,
        issued,
        issued_rewards,
        expected
    )

    return True


def circulating_supply(issued):

    validate_issuance_state(issued)

    return sum(issued.values())


def remaining_supply(issued):

    return MAX_SUPPLY - circulating_supply(issued)
