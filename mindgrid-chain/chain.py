
import copy
import hashlib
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


CHAIN_FILE = Path(__file__).with_name("mindgrid-chain.json")
ZERO_HASH = "0" * 64
MAX_BLOCK_TRANSACTIONS = 100


class MindGridChain:

    def __init__(self, path=CHAIN_FILE):
        self.path = Path(path)
        self.lock = threading.RLock()
        self.chain = []
        self.balances = {}
        self.nonces = {}
        self.total_supply = 0

        if self.path.exists():
            self.load()
        else:
            self.chain = [self.genesis()]

    @staticmethod
    def calculate_hash(block):
        payload = {
            key: value
            for key, value in block.items()
            if key != "hash"
        }

        return hashlib.sha3_256(
            canonical(payload)
        ).hexdigest()

    def genesis(self):
        block = {
            "network": NETWORK,
            "version": 1,
            "index": 0,
            "previous_hash": ZERO_HASH,
            "transactions": [],
            "total_supply": 0
        }

        block["hash"] = self.calculate_hash(block)
        return block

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
            raise ValueError("Amount out of range")

        if type(nonce) is not int:
            raise ValueError("Invalid nonce")

        if nonce != nonces.get(sender, 0):
            raise ValueError("Invalid or repeated nonce")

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

        required = {
            "network",
            "version",
            "index",
            "previous_hash",
            "transactions",
            "total_supply",
            "hash"
        }

        for index, block in enumerate(blocks):

            if not isinstance(block, dict):
                raise ValueError("Invalid block")

            if set(block) != required:
                raise ValueError("Invalid block fields")

            if block["network"] != NETWORK:
                raise ValueError("Wrong network")

            if type(block["version"]) is not int:
                raise ValueError("Invalid version")

            if block["version"] != 1:
                raise ValueError("Unsupported version")

            if type(block["index"]) is not int:
                raise ValueError("Invalid index")

            if block["index"] != index:
                raise ValueError("Incorrect block index")

            if block["hash"] != self.calculate_hash(block):
                raise ValueError("Block hash mismatch")

            if index == 0:
                continue

            if block["previous_hash"] != blocks[index - 1]["hash"]:
                raise ValueError("Broken blockchain")

            transactions = block["transactions"]

            if not isinstance(transactions, list):
                raise ValueError("Invalid transactions")

            if not 1 <= len(transactions) <= MAX_BLOCK_TRANSACTIONS:
                raise ValueError("Invalid block size")

            for tx in transactions:
                self.apply_transaction(
                    tx, balances, nonces
                )

            if type(block["total_supply"]) is not int:
                raise ValueError("Invalid supply")

            if block["total_supply"] != supply:
                raise ValueError("Unauthorized issuance")

            if not 0 <= supply <= MAX_AMOUNT:
                raise ValueError("Supply limit exceeded")

            if sum(balances.values()) != supply:
                raise ValueError("Balance integrity failure")

        return balances, nonces, supply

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
                OverflowError
            ):
                return False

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

            if set(payload) != {"network", "chain"}:
                raise ValueError("Invalid storage format")

            if payload["network"] != NETWORK:
                raise ValueError("Wrong network")

            blocks = copy.deepcopy(payload["chain"])

            balances, nonces, supply = self.replay(
                blocks
            )

            self.chain = blocks
            self.balances = balances
            self.nonces = nonces
            self.total_supply = supply
