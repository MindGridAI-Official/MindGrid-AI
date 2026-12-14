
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
from reward_claims import validate_reward_claim


MAX_REWARD_CLAIMS = 100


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
    "rewards_root",
    "total_supply"
}


BLOCK_FIELDS = {
    "header",
    "transactions",
    "reward_claims",
    "total_supply",
    "hash"
}


def validate_reward_claims_structure(claims, height):

    if not isinstance(claims, list):
        raise ValueError("Invalid reward claims")

    if len(claims) > MAX_REWARD_CLAIMS:
        raise ValueError("Too many reward claims")

    seen = set()

    for claim in claims:

        validate_reward_claim(claim)

        if claim["height"] != height:
            raise ValueError("Invalid reward height")

        proof_id = claim["proof_id"]

        if proof_id in seen:
            raise ValueError("Duplicate reward proof")

        seen.add(proof_id)

    return True


def create_block(
    height,
    previous_hash,
    timestamp,
    producer,
    target,
    transactions,
    total_supply,
    nonce=0,
    reward_claims=None
):

    validate_target(target)
    validate_timestamp(timestamp)

    transactions = copy.deepcopy(transactions)

    if reward_claims is None:
        reward_claims = []

    reward_claims = copy.deepcopy(reward_claims)

    validate_reward_claims_structure(
        reward_claims,
        height
    )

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
        "rewards_root": merkle_root(reward_claims),
        "total_supply": total_supply
    }

    block = {
        "header": header,
        "transactions": transactions,
        "reward_claims": reward_claims,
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

    if set(block) != BLOCK_FIELDS:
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

    if type(block["total_supply"]) is not int:
        raise ValueError("Invalid block supply")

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

    validate_reward_claims_structure(
        block["reward_claims"],
        header["height"]
    )

    validate_merkle_root(
        block["reward_claims"],
        header["rewards_root"]
    )

    if block["hash"] != calculate_block_hash(header):
        raise ValueError("Block hash mismatch")

    return True
