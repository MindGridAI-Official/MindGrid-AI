
from emission import (
    UNIT,
    ALLOCATIONS,
    validate_issuance
)

REWARD_CATEGORY = "mining_and_ai"

REWARD_POOL = ALLOCATIONS[REWARD_CATEGORY]

REWARD_TYPES = (
    "pow",
    "pos",
    "ai_compute"
)


def calculate_rewards(
    total_reward,
    pow_weight,
    pos_weight,
    ai_weight
):
    if type(total_reward) is not int:
        raise ValueError("Invalid reward")

    if not 0 < total_reward <= REWARD_POOL:
        raise ValueError("Reward out of range")

    weights = (pow_weight, pos_weight, ai_weight)

    for weight in weights:
        if type(weight) is not int or weight < 0:
            raise ValueError("Invalid reward weight")

    total_weight = sum(weights)

    if total_weight <= 0:
        raise ValueError("Invalid total weight")

    pow_reward = total_reward * pow_weight // total_weight
    pos_reward = total_reward * pos_weight // total_weight
    ai_reward = total_reward * ai_weight // total_weight

    rewards = {
        "pow": pow_reward,
        "pos": pos_reward,
        "ai_compute": ai_reward
    }

    return rewards


def validate_rewards(rewards, issued):

    if not isinstance(rewards, dict):
        raise ValueError("Invalid rewards")

    if set(rewards) != set(REWARD_TYPES):
        raise ValueError("Invalid reward types")

    for amount in rewards.values():
        if type(amount) is not int or amount < 0:
            raise ValueError("Invalid reward amount")

    total = sum(rewards.values())

    if total <= 0:
        raise ValueError("Empty reward")

    validate_issuance(
        REWARD_CATEGORY,
        total,
        issued
    )

    return True


def remaining_reward_pool(issued):

    if type(issued) is not int:
        raise ValueError("Invalid emission state")

    if not 0 <= issued <= REWARD_POOL:
        raise ValueError("Emission limit exceeded")

    return REWARD_POOL - issued
