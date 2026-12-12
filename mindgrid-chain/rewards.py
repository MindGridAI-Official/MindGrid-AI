
from emission import (
    UNIT,
    ALLOCATIONS,
    validate_issuance
)

REWARD_CATEGORY = "mining_and_ai"
REWARD_POOL = ALLOCATIONS[REWARD_CATEGORY]

REWARD_LIMITS = {
    "pow": 180_000_000 * UNIT,
    "pos": 60_000_000 * UNIT,
    "ai_compute": 360_000_000 * UNIT
}

REWARD_WEIGHTS = {
    "pow": 30,
    "pos": 10,
    "ai_compute": 60
}

REWARD_TYPES = tuple(REWARD_LIMITS)

if sum(REWARD_LIMITS.values()) != REWARD_POOL:
    raise RuntimeError("Invalid reward allocation")

if sum(REWARD_WEIGHTS.values()) != 100:
    raise RuntimeError("Invalid reward weights")


def validate_reward_state(issued_rewards):

    if not isinstance(issued_rewards, dict):
        raise ValueError("Invalid reward state")

    if set(issued_rewards) != set(REWARD_TYPES):
        raise ValueError("Invalid reward categories")

    for category, amount in issued_rewards.items():
        if type(amount) is not int:
            raise ValueError("Invalid issued amount")

        if not 0 <= amount <= REWARD_LIMITS[category]:
            raise ValueError("Reward limit exceeded")

    return True


def cumulative_rewards(total):

    if type(total) is not int:
        raise ValueError("Invalid total")

    if not 0 <= total <= REWARD_POOL:
        raise ValueError("Invalid supply")

    cycles, remainder = divmod(total, 10)

    return {
        "pow": cycles * 3 + min(remainder, 3),
        "pos": cycles + min(max(remainder - 3, 0), 1),
        "ai_compute": cycles * 6 + max(remainder - 4, 0)
    }


def calculate_rewards(total_reward, issued_rewards):

    validate_reward_state(issued_rewards)

    if type(total_reward) is not int:
        raise ValueError("Invalid reward")

    if total_reward < 0:
        raise ValueError("Negative reward")

    previous = sum(issued_rewards.values())
    current = previous + total_reward

    if current > REWARD_POOL:
        raise ValueError("Reward pool exceeded")

    before = cumulative_rewards(previous)
    after = cumulative_rewards(current)

    if issued_rewards != before:
        raise ValueError("Invalid cumulative state")

    return {
        category: after[category] - before[category]
        for category in REWARD_TYPES
    }


def validate_rewards(
    rewards,
    issued,
    issued_rewards,
    expected_total_reward
):

    validate_reward_state(issued_rewards)

    if not isinstance(rewards, dict):
        raise ValueError("Invalid rewards")

    if set(rewards) != set(REWARD_TYPES):
        raise ValueError("Invalid reward categories")

    if sum(issued_rewards.values()) != issued[REWARD_CATEGORY]:
        raise ValueError("Emission state mismatch")

    expected = calculate_rewards(
        expected_total_reward,
        issued_rewards
    )

    for category, amount in rewards.items():

        if type(amount) is not int or amount < 0:
            raise ValueError("Invalid reward amount")

        if amount != expected[category]:
            raise ValueError("Incorrect reward")

        if (
            issued_rewards[category] + amount
            > REWARD_LIMITS[category]
        ):
            raise ValueError("Reward limit exceeded")

    total = sum(rewards.values())

    if total != expected_total_reward:
        raise ValueError("Reward accounting mismatch")

    if total > 0:
        validate_issuance(
            REWARD_CATEGORY,
            total,
            issued
        )

    return True


def remaining_reward_pool(issued_rewards):

    validate_reward_state(issued_rewards)

    return {
        category: REWARD_LIMITS[category]
        - issued_rewards[category]
        for category in REWARD_TYPES
    }
