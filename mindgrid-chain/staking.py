from pqcrypto.sign import ml_dsa_65

from wallet import (
    NETWORK,
    canonical,
    valid_address,
    derive_address,
    decode_hex
)

from emission import UNIT, MAX_SUPPLY
from consensus import valid_hash


MINIMUM_STAKE = 1000 * UNIT
UNBONDING_BLOCKS = 10080


def validate_stake(amount, available_balance):

    if type(amount) is not int:
        raise ValueError("Invalid stake amount")

    if type(available_balance) is not int:
        raise ValueError("Invalid balance")

    if not MINIMUM_STAKE <= amount <= MAX_SUPPLY:
        raise ValueError("Invalid stake size")

    if amount > available_balance:
        raise ValueError("Insufficient balance")

    return True


def voting_message(block_hash, height, round_number):

    if not valid_hash(block_hash):
        raise ValueError("Invalid block hash")

    if type(height) is not int or height < 1:
        raise ValueError("Invalid height")

    if type(round_number) is not int or round_number < 0:
        raise ValueError("Invalid round")

    return canonical({
        "network": NETWORK,
        "type": "block_vote",
        "version": 1,
        "block_hash": block_hash,
        "height": height,
        "round": round_number
    })


def verify_vote(vote, block_hash, height, round_number):

    try:

        if not isinstance(vote, dict):
            return False

        if set(vote) != {
            "validator", "public_key", "signature"
        }:
            return False

        address = vote["validator"]

        if not valid_address(address):
            return False

        public_key = decode_hex(
            vote["public_key"],
            ml_dsa_65.PUBLIC_KEY_SIZE
        )

        signature = decode_hex(
            vote["signature"],
            ml_dsa_65.SIGNATURE_SIZE
        )

        if derive_address(public_key) != address:
            return False

        message = voting_message(
            block_hash, height, round_number
        )

        return ml_dsa_65.verify(
            public_key, message, signature
        )

    except (
        ValueError,
        TypeError,
        KeyError,
        OverflowError
    ):
        return False


def validate_quorum(
    votes,
    active_stakes,
    block_hash,
    height,
    round_number
):

    if not isinstance(active_stakes, dict):
        raise ValueError("Invalid validator state")

    if not isinstance(votes, list):
        raise ValueError("Invalid votes")

    if not active_stakes:
        raise ValueError("No active validators")

    for address, amount in active_stakes.items():

        if not valid_address(address):
            raise ValueError("Invalid validator")

        if type(amount) is not int:
            raise ValueError("Invalid stake")

        if not MINIMUM_STAKE <= amount <= MAX_SUPPLY:
            raise ValueError("Stake out of range")

    total_stake = sum(active_stakes.values())

    if not 0 < total_stake <= MAX_SUPPLY:
        raise ValueError("Invalid total stake")

    if len(votes) > len(active_stakes):
        raise ValueError("Too many votes")

    seen = set()
    approved_stake = 0

    for vote in votes:

        if not verify_vote(
            vote, block_hash, height, round_number
        ):
            raise ValueError("Invalid validator signature")

        address = vote["validator"]

        if address in seen:
            raise ValueError("Duplicate validator vote")

        if address not in active_stakes:
            raise ValueError("Unknown validator")

        seen.add(address)
        approved_stake += active_stakes[address]

    return approved_stake * 3 > total_stake * 2
