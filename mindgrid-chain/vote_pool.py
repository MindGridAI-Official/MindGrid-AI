import copy
import threading

from staking import (
    verify_vote,
    validate_quorum,
    voting_message,
    MINIMUM_STAKE
)

from emission import MAX_SUPPLY
from wallet import valid_address


class MindGridVotePool:

    def __init__(
        self,
        height,
        round_number,
        active_stakes
    ):

        if type(height) is not int or height < 1:
            raise ValueError("Invalid height")

        if type(round_number) is not int or round_number < 0:
            raise ValueError("Invalid round")

        if not isinstance(active_stakes, dict):
            raise ValueError("Invalid validator state")

        if not active_stakes:
            raise ValueError("No active validators")

        self.active_stakes = dict(active_stakes)

        for address, amount in self.active_stakes.items():

            if not valid_address(address):
                raise ValueError("Invalid validator")

            if type(amount) is not int:
                raise ValueError("Invalid stake")

            if not MINIMUM_STAKE <= amount <= MAX_SUPPLY:
                raise ValueError("Invalid stake amount")

        self.total_stake = sum(
            self.active_stakes.values()
        )

        if not 0 < self.total_stake <= MAX_SUPPLY:
            raise ValueError("Invalid total stake")

        self.height = height
        self.round_number = round_number

        self.lock = threading.RLock()
        self.votes = {}
        self.conflicts = {}

    def add_vote(self, block_hash, vote):

        vote = copy.deepcopy(vote)

        if not verify_vote(
            vote,
            block_hash,
            self.height,
            self.round_number
        ):
            raise ValueError("Invalid validator signature")

        address = vote["validator"]

        with self.lock:

            if address not in self.active_stakes:
                raise ValueError("Inactive validator")

            previous = self.votes.get(address)

            if previous is not None:

                if previous["block_hash"] == block_hash:
                    return False

                if address not in self.conflicts:

                    self.conflicts[address] = {
                        "first": copy.deepcopy(previous),
                        "second": {
                            "block_hash": block_hash,
                            "vote": vote
                        }
                    }

                raise ValueError("Conflicting validator vote")

            self.votes[address] = {
                "block_hash": block_hash,
                "vote": vote
            }

            return True

    def get_votes(self, block_hash):

        voting_message(
            block_hash,
            self.height,
            self.round_number
        )

        with self.lock:

            return [
                copy.deepcopy(entry["vote"])
                for entry in self.votes.values()
                if entry["block_hash"] == block_hash
            ]

    def get_approved_stake(self, block_hash):

        with self.lock:

            return sum(
                self.active_stakes[vote["validator"]]
                for vote in self.get_votes(block_hash)
            )

    def has_quorum(self, block_hash):

        with self.lock:

            return validate_quorum(
                self.get_votes(block_hash),
                self.active_stakes,
                block_hash,
                self.height,
                self.round_number
            )

    def get_certificate(self, block_hash):

        with self.lock:

            if not self.has_quorum(block_hash):
                raise ValueError("Quorum not reached")

            return {
                "height": self.height,
                "round": self.round_number,
                "block_hash": block_hash,
                "votes": self.get_votes(block_hash)
            }

    def get_conflicts(self):

        with self.lock:

            return copy.deepcopy(self.conflicts)

    def get_status(self, block_hash):

        with self.lock:

            approved = self.get_approved_stake(
                block_hash
            )

            return {
                "height": self.height,
                "round": self.round_number,
                "block_hash": block_hash,
                "total_validators": len(
                    self.active_stakes
                ),
                "total_stake": self.total_stake,
                "approved_stake": approved,
                "required_stake": (
                    self.total_stake * 2 // 3 + 1
                ),
                "quorum": self.has_quorum(block_hash),
                "conflicting_validators": len(
                    self.conflicts
                )
            }
