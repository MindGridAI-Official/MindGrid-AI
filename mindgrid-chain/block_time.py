
from statistics import median_low

MEDIAN_TIME_WINDOW = 11
MAX_FUTURE_SECONDS = 120
MAX_TIMESTAMP = (1 << 63) - 1


def validate_timestamp(timestamp):

    if type(timestamp) is not int:
        raise ValueError("Invalid timestamp")

    if not 0 <= timestamp <= MAX_TIMESTAMP:
        raise ValueError("Timestamp out of range")

    return True


def median_past_time(headers):

    if not isinstance(headers, list) or not headers:
        raise ValueError("Missing block history")

    timestamps = []

    for header in headers[-MEDIAN_TIME_WINDOW:]:
        timestamp = header["timestamp"]
        validate_timestamp(timestamp)
        timestamps.append(timestamp)

    return median_low(timestamps)


def validate_block_time(timestamp, headers):

    validate_timestamp(timestamp)

    previous_time = median_past_time(headers)

    if timestamp <= previous_time:
        raise ValueError("Block time below median")

    if timestamp <= headers[-1]["timestamp"]:
        raise ValueError("Invalid block time sequence")

    return True


def validate_live_block_time(timestamp, network_time):

    validate_timestamp(timestamp)
    validate_timestamp(network_time)

    if timestamp > network_time + MAX_FUTURE_SECONDS:
        raise ValueError("Block timestamp too far ahead")

    return True
