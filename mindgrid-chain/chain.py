
import copy
import json
import os
import tempfile
import threading
import time
from pathlib import Path

from wallet import (
    NETWORK,
    MAX_AMOUNT,
    canonical,
    valid_address,
    verify_transaction
)

from consensus import (
    PROTOCOL_VERSION,
    calculate_block_hash
)

from block import validate_block
from difficulty import expected_target, INITIAL_TARGET

from block_time import (
    validate_block_time,
    validate_live_block_time
)

from merkle import merkle_root
from rewards import available_rewards
from reward_state import RewardState
from reward_claims import validate_claims
from reward_proofs import verify_reward_proof
from fork_choice import MindGridForkChoice
from stake_state import MindGridStakeState
from stake_transaction import verify_stake_transaction

from issuance import (
    validate_scheduled_issuance,
    emission_status
)


CHAIN_FILE = Path(__file__).with_name(
    "mindgrid-chain.json"
)

ZERO_HASH = "0" * 64


class MindGridChain:

    def __init__(self, path=CHAIN_FILE):

        self.path = Path(path)
        self.lock = threading.RLock()

        self.chain = []
        self.balances = {}
        self.nonces = {}
        self.total_supply = 0
        self.reward_state = RewardState()
        self.stake_state = MindGridStakeState()

        self.fork_choice = MindGridForkChoice(self)

        if self.path.exists():
            self.load()
        else:
            self.chain = [self.genesis()]

    def genesis(self):

        header = {
            "network": NETWORK,
            "version": PROTOCOL_VERSION,
            "height": 0,
            "previous_hash": ZERO_HASH,
            "timestamp": 0,
            "producer": None,
            "target": INITIAL_TARGET,
            "nonce": 0,
            "transactions_root": merkle_root([]),
            "rewards_root": merkle_root([]),
            "total_supply": 0
        }

        return {
            "header": header,
            "transactions": [],
            "reward_claims": [],
            "total_supply": 0,
            "hash": calculate_block_hash(header)
        }

    @staticmethod
    def apply_transaction(tx, balances, nonces):

        if not verify_transaction(tx):
            raise ValueError("Invalid transaction signature")

        sender = tx["sender"]
        recipient = tx["recipient"]
        amount = tx["amount"]
        nonce = tx["nonce"]

        if not valid_address(sender):
            raise ValueError("Invalid sender")

        if not valid_address(recipient):
            raise ValueError("Invalid recipient")

        if type(amount) is not int:
            raise ValueError("Invalid amount")

        if not 0 < amount <= MAX_AMOUNT:
            raise ValueError("Invalid amount")

        if type(nonce) is not int:
            raise ValueError("Invalid nonce")

        if nonce != nonces.get(sender, 0):
            raise ValueError("Invalid transaction nonce")

        if balances.get(sender, 0) < amount:
            raise ValueError("Insufficient balance")

        balances[sender] -= amount

        balances[recipient] = (
            balances.get(recipient, 0) + amount
        )

        nonces[sender] = nonce + 1

    @staticmethod
    def apply_operation(tx, balances, nonces, stakes, height):
        if not isinstance(tx, dict) or tx.get("type") != "stake_transaction":
            return MindGridChain.apply_transaction(tx, balances, nonces)
        if not verify_stake_transaction(tx):
            raise ValueError("Invalid stake signature")
        address = tx["address"]
        nonce = tx["nonce"]
        if nonce != nonces.get(address, 0):
            raise ValueError("Invalid transaction nonce")
        amount = tx["amount"]
        balance = balances.get(address, 0)
        if tx["action"] == "stake":
            stakes.lock_stake(address, amount, balance)
            balances[address] = balance - amount
        elif tx["action"] == "unbond":
            stakes.request_unbonding(address, amount, height)
        elif tx["action"] == "release":
            released = stakes.release_stake(address, height)
            balances[address] = balance + released
        else:
            raise ValueError("Unknown stake action")
        nonces[address] = nonce + 1

    @staticmethod
    def apply_rewards(
        block,
        balances,
        reward_state,
        target
    ):

        header = block["header"]
        height = header["height"]
        claims = block["reward_claims"]

        available = available_rewards(
            height,
            reward_state.issued_rewards
        )

        seen, totals = validate_claims(
            claims,
            available,
            height,
            reward_state.used_proofs
        )

        validate_scheduled_issuance(
            height,
            totals,
            reward_state.issued,
            reward_state.issued_rewards
        )

        proof_ids = []

        for claim in claims:

            verify_reward_proof(
                claim,
                header,
                target,
                available
            )

            proof_ids.append(claim["proof_id"])

        candidate = reward_state.prepare_reward_update(
            totals,
            proof_ids
        )

        if candidate.used_proofs != seen:
            raise ValueError("Proof history mismatch")

        for claim in claims:

            recipient = claim["recipient"]
            amount = claim["amount"]

            balances[recipient] = (
                balances.get(recipient, 0) + amount
            )

        return candidate

    def replay(self, blocks):

        if not isinstance(blocks, list) or not blocks:
            raise ValueError("Empty blockchain")

        if blocks[0] != self.genesis():
            raise ValueError("Invalid genesis block")

        balances = {}
        nonces = {}
        supply = 0
        reward_state = RewardState()
        stakes = MindGridStakeState()

        headers = [blocks[0]["header"]]

        for height, block in enumerate(blocks[1:], 1):

            target = expected_target(
                height,
                headers[1:]
            )

            validate_block(
                block,
                headers[-1],
                blocks[height - 1]["hash"],
                target
            )

            header = block["header"]

            validate_block_time(
                header["timestamp"],
                headers
            )

            for tx in block["transactions"]:

                self.apply_operation(
                    tx, balances, nonces, stakes, height
                )

            reward_state = self.apply_rewards(
                block,
                balances,
                reward_state,
                target
            )

            supply = reward_state.total_issued()

            if block["total_supply"] != supply:
                raise ValueError("Unauthorized issuance")

            if not 0 <= supply <= MAX_AMOUNT:
                raise ValueError("Supply limit exceeded")

            if sum(balances.values()) + stakes.get_total_locked() != supply:
                raise ValueError("Balance integrity failure")

            headers.append(header)

        reward_state.validate()

        stakes.validate()
        return balances, nonces, supply, reward_state, stakes

    def scheduled_reward(self, height, issued_rewards):

        return available_rewards(
            height,
            issued_rewards
        )

    def get_reward_state(self):

        with self.lock:
            return self.reward_state.snapshot()

    def get_emission_status(self):

        with self.lock:

            return emission_status(
                self.get_height(),
                self.reward_state.issued,
                self.reward_state.issued_rewards
            )

    def validate_chain(self):

        with self.lock:

            try:

                balances, nonces, supply, rewards, stakes = (
                    self.replay(self.chain)
                )

                return (
                    balances == self.balances
                    and nonces == self.nonces
                    and supply == self.total_supply
                    and rewards.snapshot()
                    == self.reward_state.snapshot()
                    and stakes.snapshot() == self.stake_state.snapshot()
                )

            except (
                ValueError,
                TypeError,
                KeyError,
                OverflowError,
                IndexError
            ):
                return False

    def validate_candidate(self, block, network_time):

        with self.lock:

            block = copy.deepcopy(block)

            validate_live_block_time(
                block["header"]["timestamp"],
                network_time
            )

            self.replay(self.chain + [block])

            return True

    def _commit_chain(self, candidate, state):

        balances, nonces, supply, rewards, stakes = state

        previous_state = (
            self.chain,
            self.balances,
            self.nonces,
            self.total_supply,
            self.reward_state,
            self.stake_state
        )

        self.chain = candidate
        self.balances = balances
        self.nonces = nonces
        self.total_supply = supply
        self.reward_state = rewards
        self.stake_state = stakes

        try:

            self.save()

        except Exception:

            (
                self.chain,
                self.balances,
                self.nonces,
                self.total_supply,
                self.reward_state,
                self.stake_state
            ) = previous_state

            raise

    def add_block(self, block, network_time):

        with self.lock:

            block = copy.deepcopy(block)

            validate_live_block_time(
                block["header"]["timestamp"],
                network_time
            )

            candidate = self.chain + [block]

            state = self.replay(candidate)

            self._commit_chain(candidate, state)

            return block["hash"]

    def evaluate_chain(self, candidate):

        with self.lock:

            return self.fork_choice.evaluate(
                candidate
            )

    def replace_chain(self, candidate, network_time=None):

        candidate = copy.deepcopy(candidate)

        if network_time is None:
            network_time = int(time.time())

        with self.lock:

            if not isinstance(candidate, list) or not candidate:
                raise ValueError("Invalid candidate chain")

            for block in candidate[1:]:

                validate_live_block_time(
                    block["header"]["timestamp"],
                    network_time
                )

            decision = self.fork_choice.evaluate(
                candidate
            )

            if not decision["preferred"]:

                return {
                    **decision,
                    "replaced": False,
                    "status": "local_chain_retained"
                }

            ancestor = decision["common_ancestor"]

            orphaned_blocks = copy.deepcopy(
                self.chain[ancestor + 1:]
            )

            state = self.replay(candidate)

            self._commit_chain(candidate, state)

            return {
                **decision,
                "replaced": True,
                "status": "chain_replaced",
                "height": self.get_height(),
                "latest_hash": self.chain[-1]["hash"],
                "orphaned_blocks": orphaned_blocks
            }

    def get_stake_state(self):
        with self.lock:
            return self.stake_state.snapshot()

    def get_balance(self, address):

        if not valid_address(address):
            raise ValueError("Invalid address")

        with self.lock:
            return self.balances.get(address, 0)

    def get_nonce(self, address):

        if not valid_address(address):
            raise ValueError("Invalid address")

        with self.lock:
            return self.nonces.get(address, 0)

    def get_height(self):

        with self.lock:
            return len(self.chain) - 1

    def get_total_supply(self):

        with self.lock:
            return self.total_supply

    def save(self):

        with self.lock:

            if not self.validate_chain():
                raise ValueError("Invalid blockchain")

            self.path.parent.mkdir(
                parents=True,
                exist_ok=True
            )

            payload = canonical({
                "network": NETWORK,
                "chain": self.chain,
                "reward_state": self.reward_state.snapshot()
            })

            temp_name = None

            try:

                with tempfile.NamedTemporaryFile(
                    mode="wb",
                    dir=self.path.parent,
                    delete=False
                ) as handle:

                    temp_name = handle.name
                    handle.write(payload)
                    handle.flush()
                    os.fsync(handle.fileno())

                os.replace(temp_name, self.path)

            finally:

                if temp_name and os.path.exists(temp_name):
                    os.unlink(temp_name)

    def load(self):

        with self.lock:

            with self.path.open(
                "r",
                encoding="utf-8"
            ) as handle:

                payload = json.load(handle)

            if not isinstance(payload, dict):
                raise ValueError("Invalid storage")

            if set(payload) != {
                "network",
                "chain",
                "reward_state"
            }:
                raise ValueError("Invalid storage format")

            if payload["network"] != NETWORK:
                raise ValueError("Wrong network")

            blocks = copy.deepcopy(payload["chain"])

            balances, nonces, supply, rewards, stakes = (
                self.replay(blocks)
            )

            stored_rewards = RewardState.restore(
                payload["reward_state"]
            )

            if stored_rewards.snapshot() != rewards.snapshot():
                raise ValueError("Reward state integrity failure")

            self.chain = blocks
            self.balances = balances
            self.nonces = nonces
            self.total_supply = supply
            self.reward_state = rewards
            self.stake_state = stakes
