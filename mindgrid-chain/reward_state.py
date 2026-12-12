
from issuance import (
    initial_issuance_state,
    initial_reward_state,
    validate_issuance_state
)

from rewards import (
    REWARD_CATEGORY,
    REWARD_TYPES,
    validate_reward_state
)

from consensus import valid_hash


class RewardState:

    def __init__(self):

        self.issued = initial_issuance_state()
        self.issued_rewards = initial_reward_state()
        self.used_proofs = set()

    def validate(self):

        validate_issuance_state(self.issued)
        validate_reward_state(self.issued_rewards)

        if (
            sum(self.issued_rewards.values())
            != self.issued[REWARD_CATEGORY]
        ):
            raise ValueError("Reward state mismatch")

        for proof_id in self.used_proofs:

            if not valid_hash(proof_id):
                raise ValueError("Invalid proof ID")

        return True

    def is_used(self, proof_id):

        if not valid_hash(proof_id):
            raise ValueError("Invalid proof ID")

        return proof_id in self.used_proofs

    def snapshot(self):

        self.validate()

        return {
            "issued": dict(self.issued),
            "issued_rewards": dict(self.issued_rewards),
            "used_proofs": sorted(self.used_proofs)
        }

    @classmethod
    def restore(cls, data):

        if not isinstance(data, dict):
            raise ValueError("Invalid reward state")

        if set(data) != {
            "issued",
            "issued_rewards",
            "used_proofs"
        }:
            raise ValueError("Invalid state fields")

        if not isinstance(data["used_proofs"], list):
            raise ValueError("Invalid proof history")

        for proof_id in data["used_proofs"]:

            if not valid_hash(proof_id):
                raise ValueError("Invalid proof ID")

        state = cls()

        state.issued = dict(data["issued"])
        state.issued_rewards = dict(data["issued_rewards"])
        state.used_proofs = set(data["used_proofs"])

        if len(state.used_proofs) != len(data["used_proofs"]):
            raise ValueError("Duplicate proofs")

        state.validate()

        return state
