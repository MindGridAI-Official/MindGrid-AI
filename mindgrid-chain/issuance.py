
from emission import ALLOCATIONS, MAX_SUPPLY

from rewards import (
    REWARD_CATEGORY,
    REWARD_TYPES,
    validate_reward_state,
    validate_available_rewards,
    available_rewards,
    scheduled_rewards
)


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


def validate_emission_state(issued, issued_rewards):

    validate_issuance_state(issued)

    validate_reward_state(issued_rewards)

    if sum(issued_rewards.values()) != issued[REWARD_CATEGORY]:
        raise ValueError("Reward accounting mismatch")

    return True


def validate_scheduled_issuance(
    height,
    rewards,
    issued,
    issued_rewards
):

    if type(height) is not int or height <= 0:
        raise ValueError("Invalid block height")

    validate_emission_state(
        issued,
        issued_rewards
    )

    available_rewards(
        height - 1,
        issued_rewards
    )

    validate_available_rewards(
        height,
        rewards,
        issued,
        issued_rewards
    )

    return True


def circulating_supply(issued):

    validate_issuance_state(issued)

    return sum(issued.values())


def remaining_supply(issued):

    return MAX_SUPPLY - circulating_supply(issued)


def emission_status(height, issued, issued_rewards):

    validate_emission_state(
        issued,
        issued_rewards
    )

    return {
        "height": height,
        "maximum_supply": MAX_SUPPLY,
        "circulating_supply": circulating_supply(issued),
        "remaining_supply": remaining_supply(issued),
        "issued": dict(issued),
        "issued_rewards": dict(issued_rewards),
        "scheduled_rewards": scheduled_rewards(height),
        "available_reserves": available_rewards(
            height,
            issued_rewards
        )
    }
