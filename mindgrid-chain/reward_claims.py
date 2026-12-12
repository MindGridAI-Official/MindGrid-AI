
from wallet import valid_address
from consensus import valid_hash
from rewards import REWARD_TYPES


def validate_reward_claim(claim):

    if not isinstance(claim, dict):
        raise ValueError("Invalid reward claim")

    required = {
        "category",
        "recipient",
        "amount",
        "proof_id",
        "height"
    }

    if set(claim) != required:
        raise ValueError("Invalid claim fields")

    if claim["category"] not in REWARD_TYPES:
        raise ValueError("Invalid reward category")

    if not valid_address(claim["recipient"]):
        raise ValueError("Invalid recipient")

    if type(claim["amount"]) is not int:
        raise ValueError("Invalid reward amount")

    if claim["amount"] <= 0:
        raise ValueError("Invalid reward amount")

    if not valid_hash(claim["proof_id"]):
        raise ValueError("Invalid proof ID")

    if type(claim["height"]) is not int:
        raise ValueError("Invalid block height")

    if claim["height"] < 1:
        raise ValueError("Invalid block height")

    return True


def validate_claims(claims, rewards, height, used_proofs):

    if not isinstance(claims, list):
        raise ValueError("Invalid claims")

    totals = {
        category: 0
        for category in REWARD_TYPES
    }

    seen = set(used_proofs)

    for claim in claims:

        validate_reward_claim(claim)

        if claim["height"] != height:
            raise ValueError("Wrong block height")

        proof_id = claim["proof_id"]

        if proof_id in seen:
            raise ValueError("Duplicate reward proof")

        seen.add(proof_id)

        category = claim["category"]
        totals[category] += claim["amount"]

        if totals[category] > rewards[category]:
            raise ValueError("Reward limit exceeded")

    return seen, totals
