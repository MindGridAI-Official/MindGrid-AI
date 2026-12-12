
import copy
import json
import os
import tempfile
import threading
from pathlib import Path

from wallet import (
    NETWORK,
    MAX_AMOUNT,
    canonical,
    valid_address,
    verify_transaction
)

from consensus import calculate_block_hash
from block import validate_block
from difficulty import expected_target, INITIAL_TARGET
from block_time import (
    validate_block_time,
    validate_live_block_time
)
from merkle import merkle_root
from emission_schedule import block_reward
from rewards import calculate_rewards, REWARD_TYPES
from reward_state import RewardState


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

        if self.path.exists():
            self.load()
        else:
            self.chain = [self.genesis()]

    def genesis(self):

        header = {
            "network": NETWORK,
            "version": 1,
            "height": 0,
            "previous_hash": ZERO_HASH,
            "timestamp": 0,
            "producer": None,
            "target": INITIAL_TARGET,
            "nonce": 0,
            "transactions_root": merkle_root([]),
            "total_supply": 0
        }

        return {
            "header": header,
            "transactions": [],
            "total_supply": 0,
            "hash": calculate_block_hash(header)
        }

    @staticmethod
    def apply_transaction(tx, balances, nonces):

        if not verify_transaction(tx):
            raise ValueError(
                "Invalid transaction signature"
            )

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

    def replay(self, blocks):

        if not isinstance(blocks, list) or not blocks:
            raise ValueError("Empty blockchain")

        if blocks[0] != self.genesis():
            raise ValueError("Invalid genesis block")

        balances = {}
        nonces = {}
        supply = 0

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

                self.apply_transaction(
                    tx,
                    balances,
                    nonces
                )

            if block["total_supply"] != supply:
                raise ValueError(
                    "Unauthorized issuance"
                )

            if not 0 <= supply <= MAX_AMOUNT:
                raise ValueError(
                    "Supply limit exceeded"
                )

            if sum(balances.values()) != supply:
                raise ValueError(
                    "Balance integrity failure"
                )

            headers.append(header)

        return balances, nonces, supply

    def scheduled_reward(self, height, issued_rewards):

        return calculate_rewards(
            block_reward(height),
            issued_rewards
        )

    def validate_chain(self):

        with self.lock:

            try:

                balances, nonces, supply = self.replay(
                    self.chain
                )

                return (
                    balances == self.balances
                    and nonces == self.nonces
                    and supply == self.total_supply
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

            validate_live_block_time(
                block["header"]["timestamp"],
                network_time
            )

            candidate = (
                self.chain + [copy.deepcopy(block)]
            )

            self.replay(candidate)

            return True

    def add_block(self, block, network_time):

        with self.lock:

            block = copy.deepcopy(block)

            self.validate_candidate(
                block,
                network_time
            )

            candidate = self.chain + [block]

            balances, nonces, supply = self.replay(
                candidate
            )

            previous_state = (
                self.chain,
                self.balances,
                self.nonces,
                self.total_supply
            )

            self.chain = candidate
            self.balances = balances
            self.nonces = nonces
            self.total_supply = supply

            try:
                self.save()

            except Exception:

                (
                    self.chain,
                    self.balances,
                    self.nonces,
                    self.total_supply
                ) = previous_state

                raise

            return block["hash"]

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
                "chain": self.chain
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

                if temp_name and os.path.exists(
                    temp_name
                ):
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

            if set(payload) != {"network", "chain"}:
                raise ValueError(
                    "Invalid storage format"
                )

            if payload["network"] != NETWORK:
                raise ValueError("Wrong network")

            blocks = copy.deepcopy(payload["chain"])

            balances, nonces, supply = self.replay(
                blocks
            )

            reward_state = RewardState()

            self.chain = blocks
            self.balances = balances
            self.nonces = nonces
            self.total_supply = supply
            self.reward_state = reward_state
