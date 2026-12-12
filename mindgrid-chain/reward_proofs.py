
import hashlib

from wallet import canonical
from consensus import (
    valid_hash,
    validate_pow,
    calculate_block_hash
)
from reward_claims import validate_reward_claim


def pow_proof_id(height, previous_hash):

    return hashlib.sha3_256(
        canonical({
            "type": "pow_reward",
            "height": height,
            "previous_hash": previous_hash
        })
    ).hexdigest()


def verify_pow_claim(claim, header, expected_target,
                     expected_reward):

    validate_reward_claim(claim)

    if claim["category"] != "pow":
        raise ValueError("Invalid reward category")

    if not validate_pow(header, expected_target):
        raise ValueError("Invalid proof of work")

    if claim["recipient"] != header["producer"]:
        raise ValueError("Invalid reward recipient")

    if claim["height"] != header["height"]:
        raise ValueError("Invalid reward height")

    if type(expected_reward) is not int:
        raise ValueError("Invalid expected reward")

    if claim["amount"] != expected_reward:
        raise ValueError("Incorrect mining reward")

    expected_proof = pow_proof_id(
        header["height"],
        header["previous_hash"]
    )

    if claim["proof_id"] != expected_proof:
        raise ValueError("Invalid mining proof")

    return True


def verify_reward_proof(
    claim,
    header,
    expected_target,
    expected_rewards
):

    validate_reward_claim(claim)

    category = claim["category"]

    if category == "pow":

        return verify_pow_claim(
            claim,
            header,
            expected_target,
            expected_rewards["pow"]
        )

    if category == "pos":
        raise ValueError("PoS verification not enabled")

    if category == "ai_compute":
        raise ValueError("AI verification not enabled")

    raise ValueError("Unsupported reward proof")
