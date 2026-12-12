
import copy

from wallet import NETWORK
from consensus import (
    PROTOCOL_VERSION,
    calculate_block_hash,
    validate_header,
    validate_block_limits
)
from merkle import (
    merkle_root,
    validate_merkle_root
)
from difficulty import validate_target
from block_time import validate_timestamp


HEADER_FIELDS = {
    "network",
    "version",
    "height",
    "previous_hash",
    "timestamp",
    "producer",
    "target",
    "nonce",
    "transactions_root",
    "total_supply"
}


def create_block(
    height,
    previous_hash,
    timestamp,
    producer,
    target,
    transactions,
    total_supply,
    nonce=0
):

    validate_target(target)
    validate_timestamp(timestamp)

    transactions = copy.deepcopy(transactions)

    header = {
        "network": NETWORK,
        "version": PROTOCOL_VERSION,
        "height": height,
        "previous_hash": previous_hash,
        "timestamp": timestamp,
        "producer": producer,
        "target": target,
        "nonce": nonce,
        "transactions_root": merkle_root(transactions),
        "total_supply": total_supply
    }

    block = {
        "header": header,
        "transactions": transactions,
        "total_supply": total_supply,
        "hash": calculate_block_hash(header)
    }

    validate_block_limits(block)

    return block


def validate_block(
    block,
    previous_header,
    previous_hash,
    expected_target
):

    if not isinstance(block, dict):
        raise ValueError("Invalid block")

    if set(block) != {
        "header",
        "transactions",
        "total_supply",
        "hash"
    }:
        raise ValueError("Invalid block fields")

    header = block["header"]

    if not isinstance(header, dict):
        raise ValueError("Invalid header")

    if set(header) != HEADER_FIELDS:
        raise ValueError("Invalid header fields")

    validate_block_limits(block)
    validate_target(expected_target)
    validate_timestamp(header["timestamp"])

    if type(header["total_supply"]) is not int:
        raise ValueError("Invalid header supply")

    if header["total_supply"] != block["total_supply"]:
        raise ValueError("Supply mismatch")

    validate_header(
        header,
        previous_header,
        previous_hash,
        expected_target
    )

    validate_merkle_root(
        block["transactions"],
        header["transactions_root"]
    )

    if block["hash"] != calculate_block_hash(header):
        raise ValueError("Block hash mismatch")

    return True
