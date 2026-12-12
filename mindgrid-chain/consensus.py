
import hashlib
import re

from wallet import canonical, NETWORK, valid_address
from emission import MAX_SUPPLY


PROTOCOL_VERSION = 1
TARGET_BLOCK_TIME = 60
MAX_BLOCK_BYTES = 2_000_000
MAX_BLOCK_TRANSACTIONS = 100

HASH_PATTERN = re.compile(r"[0-9a-f]{64}")


def valid_hash(value):
    return (
        isinstance(value, str)
        and HASH_PATTERN.fullmatch(value) is not None
    )


def calculate_block_hash(header):
    return hashlib.sha3_256(
        b"MindGrid:Block:v1:" + canonical(header)
    ).hexdigest()


def validate_pow(header, expected_target):

    if not isinstance(header, dict):
        return False

    if type(expected_target) is not int:
        return False

    if not 0 < expected_target < 2**256:
        return False

    nonce = header.get("nonce")

    if type(nonce) is not int:
        return False

    if not 0 <= nonce < 2**64:
        return False

    if header.get("network") != NETWORK:
        return False

    if header.get("target") != expected_target:
        return False

    try:
        block_hash = calculate_block_hash(header)
        return int(block_hash, 16) <= expected_target

    except (ValueError, TypeError, OverflowError):
        return False


def validate_block_limits(block):

    if not isinstance(block, dict):
        raise ValueError("Invalid block")

    if len(canonical(block)) > MAX_BLOCK_BYTES:
        raise ValueError("Block size exceeded")

    transactions = block.get("transactions")

    if not isinstance(transactions, list):
        raise ValueError("Invalid transactions")

    if len(transactions) > MAX_BLOCK_TRANSACTIONS:
        raise ValueError("Too many transactions")

    supply = block.get("total_supply")

    if type(supply) is not int:
        raise ValueError("Invalid supply")

    if not 0 <= supply <= MAX_SUPPLY:
        raise ValueError("Supply limit exceeded")

    return True


def validate_header(header, previous_header,
                    previous_hash, expected_target):

    if not isinstance(header, dict):
        raise ValueError("Invalid header")

    if header.get("network") != NETWORK:
        raise ValueError("Wrong network")

    if type(header.get("version")) is not int:
        raise ValueError("Invalid version")

    if header["version"] != PROTOCOL_VERSION:
        raise ValueError("Unsupported protocol")

    if not valid_hash(previous_hash):
        raise ValueError("Invalid previous hash")

    if header.get("previous_hash") != previous_hash:
        raise ValueError("Broken chain")

    height = header.get("height")

    if type(height) is not int:
        raise ValueError("Invalid block height")

    if height != previous_header["height"] + 1:
        raise ValueError("Incorrect block height")

    timestamp = header.get("timestamp")

    if type(timestamp) is not int:
        raise ValueError("Invalid timestamp")

    if timestamp <= previous_header["timestamp"]:
        raise ValueError("Invalid block time")

    if not valid_address(header.get("producer")):
        raise ValueError("Invalid producer")

    if not valid_hash(header.get("transactions_root")):
        raise ValueError("Invalid transactions root")

    if not validate_pow(header, expected_target):
        raise ValueError("Invalid proof of work")

    return True
