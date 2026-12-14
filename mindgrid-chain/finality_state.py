import copy

from consensus import valid_hash
from finality_rules import validate_network_checkpoint


class MindGridFinalityState:

    def __init__(self):
        self._certificates = []

    def get_latest(self):
        if not self._certificates:
            return None

        return copy.deepcopy(self._certificates[-1])

    def snapshot(self):
        return copy.deepcopy(self._certificates)

    def append_verified(
        self,
        certificate,
        expected_hash,
        expected_height,
        finalized_validators=None
    ):

        prepared = validate_network_checkpoint(
            certificate=certificate,
            expected_hash=expected_hash,
            expected_height=expected_height,
            previous_checkpoint=self.get_latest(),
            finalized_validators=finalized_validators
        )

        self._certificates.append(prepared)

        return copy.deepcopy(prepared)

    def get_finalized_height(self):

        latest = self.get_latest()

        return latest["height"] if latest else 0

    def get_finalized_hash(self):

        latest = self.get_latest()

        if latest is None:
            return None

        block_hash = latest["block_hash"]

        if not valid_hash(block_hash):
            raise ValueError("Invalid finalized hash")

        return block_hash
