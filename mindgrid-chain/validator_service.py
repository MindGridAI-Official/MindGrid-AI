import copy

from vote_storage import MindGridVoteStorage
from wallet import NETWORK, valid_address


class MindGridValidatorService:

    def __init__(self, node, wallet, storage_path):

        if wallet["network"] != NETWORK:
            raise ValueError("Wrong network")

        if not valid_address(wallet["address"]):
            raise ValueError("Invalid validator")

        self.node = node
        self._wallet = copy.deepcopy(wallet)
        self.address = wallet["address"]

        self.storage = MindGridVoteStorage(
            storage_path
        )

    def get_status(self):

        with self.node.chain.lock:

            context = self.node.get_network_vote_context()

            return {
                "address": self.address,
                "automatic_voting": False,
                "eligible": (
                    context is not None
                    and self.address in context["active_stakes"]
                ),
                "height": (
                    context["height"]
                    if context is not None
                    else None
                )
            }

    def prepare_vote(self):

        with self.node.chain.lock:

            context = self.node.get_network_vote_context()

            if context is None:
                raise ValueError("No finality candidate")

            if self.address not in context["active_stakes"]:
                raise ValueError("Inactive validator")

            if not self.node.validate():
                raise ValueError("Invalid blockchain")

            vote = self.storage.sign_and_store_network(
                self._wallet,
                context["block_hash"],
                context["height"],
                context["round"],
                context["previous_hash"],
                context["config_hash"],
                context["validator_set_hash"]
            )

            return {
                "context": copy.deepcopy(context),
                "vote": copy.deepcopy(vote)
            }
