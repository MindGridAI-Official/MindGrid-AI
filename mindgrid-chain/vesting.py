
from emission import ALLOCATIONS, FOUNDER_LOCK_YEARS


SECONDS_PER_DAY = 86400
SECONDS_PER_YEAR = 365 * SECONDS_PER_DAY

FOUNDER_ALLOCATION = ALLOCATIONS["founder"]
FOUNDER_VESTING_DURATION = (
    FOUNDER_LOCK_YEARS * SECONDS_PER_YEAR
)


def unlocked_amount(
    allocation,
    start_time,
    current_time,
    duration
):
    for value in (
        allocation,
        start_time,
        current_time,
        duration
    ):
        if type(value) is not int:
            raise ValueError("Invalid vesting parameter")

    if allocation < 0:
        raise ValueError("Invalid allocation")

    if start_time < 0 or current_time < 0:
        raise ValueError("Invalid timestamp")

    if duration <= 0:
        raise ValueError("Invalid vesting duration")

    if current_time <= start_time:
        return 0

    elapsed = min(
        current_time - start_time,
        duration
    )

    return allocation * elapsed // duration


def founder_unlocked(genesis_time, block_time):
    return unlocked_amount(
        FOUNDER_ALLOCATION,
        genesis_time,
        block_time,
        FOUNDER_VESTING_DURATION
    )


def founder_available(
    genesis_time,
    block_time,
    already_released
):
    if type(already_released) is not int:
        raise ValueError("Invalid released amount")

    unlocked = founder_unlocked(
        genesis_time,
        block_time
    )

    if not 0 <= already_released <= unlocked:
        raise ValueError("Invalid vesting state")

    return unlocked - already_released


def validate_founder_release(
    amount,
    genesis_time,
    block_time,
    already_released
):
    if type(amount) is not int or amount <= 0:
        raise ValueError("Invalid release amount")

    available = founder_available(
        genesis_time,
        block_time,
        already_released
    )

    if amount > available:
        raise ValueError("Founder allocation is locked")

    return True
