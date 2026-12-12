
import hashlib
import json
import time

from wallet import create_wallet, sign_transaction, verify_transaction


class MindGridChain:
    def __init__(self):
        self.chain = []
        self.balances = {}
        self.nonces = {}
        self.create_block(
            {"message": "MindGrid Chain Testnet Genesis"},
            "0" * 64
        )

    def calculate_hash(self, block):
        content = json.dumps(
            {k: v for k, v in block.items() if k != "hash"},
            sort_keys=True,
            separators=(",", ":")
        )
        return hashlib.sha256(content.encode()).hexdigest()

    def create_block(self, data, previous_hash=None):
        if previous_hash is None:
            previous_hash = self.chain[-1]["hash"]

        block = {
            "index": len(self.chain),
            "timestamp": time.time(),
            "data": data,
            "previous_hash": previous_hash
        }
        block["hash"] = self.calculate_hash(block)
        self.chain.append(block)
        return block

    def validate_chain(self):
        for index, block in enumerate(self.chain):
            if block["hash"] != self.calculate_hash(block):
                return False
            if index == 0:
                if block["previous_hash"] != "0" * 64:
                    return False
            elif block["previous_hash"] != self.chain[index - 1]["hash"]:
                return False
        return True

    def test_fund(self, address, amount):
        if not isinstance(amount, int) or isinstance(amount, bool) or amount <= 0:
            raise ValueError("Invalid test funding")
        self.balances[address] = self.balances.get(address, 0) + amount
        self.create_block({
            "type": "test_funding",
            "recipient": address,
            "amount": amount
        })

    def get_balance(self, address):
        return self.balances.get(address, 0)

    def transfer(self, tx):
        if not verify_transaction(tx):
            raise ValueError("Invalid signature")

        sender = tx["sender"]
        recipient = tx["recipient"]
        amount = tx["amount"]
        nonce = tx["nonce"]

        if not isinstance(recipient, str) or not recipient.startswith("mgrd_test_") or len(recipient) != 50:
            raise ValueError("Invalid recipient")

        expected_nonce = self.nonces.get(sender, 0)
        if nonce != expected_nonce:
            raise ValueError("Invalid or repeated nonce")

        if self.get_balance(sender) < amount:
            raise ValueError("Insufficient balance")

        self.balances[sender] = self.get_balance(sender) - amount
        self.balances[recipient] = self.get_balance(recipient) + amount
        self.nonces[sender] = expected_nonce + 1

        return self.create_block({
            "type": "transfer",
            "transaction": tx
        })


if __name__ == "__main__":
    chain = MindGridChain()
    alice = create_wallet()
    bob = create_wallet()

    chain.test_fund(alice["address"], 1000)

    print("MindGrid Chain Testnet")
    print("Alice before:", chain.get_balance(alice["address"]))
    print("Bob before:", chain.get_balance(bob["address"]))

    tx = sign_transaction(alice, bob["address"], 100, 0)
    chain.transfer(tx)

    print("Alice after:", chain.get_balance(alice["address"]))
    print("Bob after:", chain.get_balance(bob["address"]))

    assert chain.get_balance(alice["address"]) == 900
    assert chain.get_balance(bob["address"]) == 100

    try:
        chain.transfer(tx)
        raise AssertionError("Replay was accepted")
    except ValueError:
        print("Replay protection: OK")

    assert chain.validate_chain()
    print("Chain valid: True")
    print("Transfer test: PASSED")
