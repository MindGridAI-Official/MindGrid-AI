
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

        if not isinstance(self.used_proofs, set):
            raise ValueError("Invalid proof history")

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

    def clone(self):

        return self.restore(self.snapshot())

    def total_issued(self):

        self.validate()

        return sum(self.issued.values())

    def prepare_reward_update(
        self,
        rewards,
        proof_ids
    ):

        self.validate()

        if not isinstance(rewards, dict):
            raise ValueError("Invalid rewards")

        if set(rewards) != set(REWARD_TYPES):
            raise ValueError("Invalid reward categories")

        if not isinstance(proof_ids, list):
            raise ValueError("Invalid proof list")

        candidate = self.clone()

        for proof_id in proof_ids:

            if not valid_hash(proof_id):
                raise ValueError("Invalid proof ID")

            if candidate.is_used(proof_id):
                raise ValueError("Duplicate reward proof")

            candidate.used_proofs.add(proof_id)

        total = 0

        for category, amount in rewards.items():

            if type(amount) is not int or amount < 0:
                raise ValueError("Invalid reward amount")

            candidate.issued_rewards[category] += amount
            total += amount

        if total > 0 and not proof_ids:
            raise ValueError("Missing reward proofs")

        if total == 0 and proof_ids:
            raise ValueError("Empty reward")

        candidate.issued[REWARD_CATEGORY] += total

        candidate.validate()

        return candidate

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

        if not isinstance(data["issued"], dict):
            raise ValueError("Invalid issuance data")

        if not isinstance(data["issued_rewards"], dict):
            raise ValueError("Invalid reward data")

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
