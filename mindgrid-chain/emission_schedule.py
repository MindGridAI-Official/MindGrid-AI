
from emission import ALLOCATIONS
from consensus import TARGET_BLOCK_TIME


REWARD_POOL = ALLOCATIONS["mining_and_ai"]

YEARS_PER_EPOCH = 4
TOTAL_YEARS = 20
SECONDS_PER_YEAR = 365 * 86400

BLOCKS_PER_EPOCH = (
    YEARS_PER_EPOCH * SECONDS_PER_YEAR
    // TARGET_BLOCK_TIME
)

EPOCH_WEIGHTS = (16, 8, 4, 2, 1)
TOTAL_WEIGHT = sum(EPOCH_WEIGHTS)

TOTAL_BLOCKS = BLOCKS_PER_EPOCH * len(EPOCH_WEIGHTS)


def epoch_allocation(epoch):

    if type(epoch) is not int or epoch < 0:
        raise ValueError("Invalid epoch")

    if epoch >= len(EPOCH_WEIGHTS):
        return 0

    before = sum(EPOCH_WEIGHTS[:epoch])
    after = before + EPOCH_WEIGHTS[epoch]

    return (
        REWARD_POOL * after // TOTAL_WEIGHT
        - REWARD_POOL * before // TOTAL_WEIGHT
    )


def block_reward(height):

    if type(height) is not int or height < 1:
        raise ValueError("Invalid block height")

    if height > TOTAL_BLOCKS:
        return 0

    epoch, position = divmod(
        height - 1,
        BLOCKS_PER_EPOCH
    )

    allocation = epoch_allocation(epoch)

    return (
        allocation * (position + 1) // BLOCKS_PER_EPOCH
        - allocation * position // BLOCKS_PER_EPOCH
    )


def scheduled_supply(height):

    if type(height) is not int or height < 0:
        raise ValueError("Invalid block height")

    if height >= TOTAL_BLOCKS:
        return REWARD_POOL

    epoch, position = divmod(
        height,
        BLOCKS_PER_EPOCH
    )

    completed = sum(
        epoch_allocation(i)
        for i in range(epoch)
    )

    current = (
        epoch_allocation(epoch)
        * position // BLOCKS_PER_EPOCH
    )

    return completed + current


def validate_block_reward(height, reward):

    if type(reward) is not int:
        raise ValueError("Invalid reward")

    if reward != block_reward(height):
        raise ValueError("Incorrect block reward")

    return True
