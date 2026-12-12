
from consensus import TARGET_BLOCK_TIME

MAX_TARGET = (1 << 240) - 1
MIN_TARGET = 1
INITIAL_TARGET = MAX_TARGET

ADJUSTMENT_INTERVAL = 120

EXPECTED_TIMESPAN = (
    ADJUSTMENT_INTERVAL * TARGET_BLOCK_TIME
)


def validate_target(target):

    if type(target) is not int:
        raise ValueError("Invalid target")

    if not MIN_TARGET <= target <= MAX_TARGET:
        raise ValueError("Target out of range")

    return True


def calculate_target(
    previous_target,
    actual_timespan
):

    validate_target(previous_target)

    if type(actual_timespan) is not int:
        raise ValueError("Invalid timespan")

    if actual_timespan <= 0:
        raise ValueError("Invalid block time")

    bounded_timespan = max(
        EXPECTED_TIMESPAN // 4,
        min(
            actual_timespan,
            EXPECTED_TIMESPAN * 4
        )
    )

    new_target = (
        previous_target * bounded_timespan
        // EXPECTED_TIMESPAN
    )

    return max(
        MIN_TARGET,
        min(new_target, MAX_TARGET)
    )


def expected_target(height, headers):

    if type(height) is not int or height < 1:
        raise ValueError("Invalid block height")

    if height == 1:
        return INITIAL_TARGET

    if len(headers) != height - 1:
        raise ValueError("Incomplete block history")

    previous_target = headers[-1]["target"]

    validate_target(previous_target)

    if (height - 1) % ADJUSTMENT_INTERVAL != 0:
        return previous_target

    first = headers[-ADJUSTMENT_INTERVAL]
    last = headers[-1]

    actual_timespan = (
        last["timestamp"] - first["timestamp"]
    )

    actual_timespan = (
        actual_timespan * ADJUSTMENT_INTERVAL
        // (ADJUSTMENT_INTERVAL - 1)
    )

    return calculate_target(
        previous_target,
        actual_timespan
    )


def block_work(target):

    validate_target(target)

    return (1 << 256) // (target + 1)
