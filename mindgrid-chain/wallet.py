
import hashlib
import json
import secrets

from cryptography.hazmat.primitives.asymmetric import ed25519
from cryptography.hazmat.primitives import serialization
from cryptography.exceptions import InvalidSignature


NETWORK = "mindgrid-testnet-v1"


def create_wallet():
    private_key = ed25519.Ed25519PrivateKey.generate()
    public_key = private_key.public_key()

    private_bytes = private_key.private_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PrivateFormat.Raw,
        encryption_algorithm=serialization.NoEncryption()
    )

    public_bytes = public_key.public_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PublicFormat.Raw
    )

    address_hash = hashlib.sha256(public_bytes).hexdigest()
    address = "mgrd_test_" + address_hash[:40]

    return {
        "address": address,
        "private_key": private_bytes.hex(),
        "public_key": public_bytes.hex()
    }


def transaction_message(sender, recipient, amount, nonce):
    if not isinstance(amount, int) or isinstance(amount, bool) or amount <= 0:
        raise ValueError("Amount must be a positive integer")

    if not isinstance(nonce, int) or isinstance(nonce, bool) or nonce < 0:
        raise ValueError("Invalid nonce")

    transaction = {
        "network": NETWORK,
        "sender": sender,
        "recipient": recipient,
        "amount": amount,
        "nonce": nonce
    }

    return json.dumps(
        transaction,
        sort_keys=True,
        separators=(",", ":")
    ).encode("utf-8")


def sign_transaction(wallet, recipient, amount, nonce):
    message = transaction_message(
        wallet["address"], recipient, amount, nonce
    )

    private_key = ed25519.Ed25519PrivateKey.from_private_bytes(
        bytes.fromhex(wallet["private_key"])
    )

    signature = private_key.sign(message)

    return {
        "network": NETWORK,
        "sender": wallet["address"],
        "recipient": recipient,
        "amount": amount,
        "nonce": nonce,
        "public_key": wallet["public_key"],
        "signature": signature.hex()
    }


def verify_transaction(transaction):
    try:
        public_bytes = bytes.fromhex(transaction["public_key"])

        expected_address = (
            "mgrd_test_" +
            hashlib.sha256(public_bytes).hexdigest()[:40]
        )

        if transaction["sender"] != expected_address:
            return False

        if transaction["network"] != NETWORK:
            return False

        message = transaction_message(
            transaction["sender"],
            transaction["recipient"],
            transaction["amount"],
            transaction["nonce"]
        )

        public_key = ed25519.Ed25519PublicKey.from_public_bytes(
            public_bytes
        )

        public_key.verify(
            bytes.fromhex(transaction["signature"]),
            message
        )

        return True

    except (ValueError, KeyError, TypeError, InvalidSignature):
        return False


if __name__ == "__main__":
    alice = create_wallet()
    bob = create_wallet()

    transaction = sign_transaction(
        alice,
        bob["address"],
        amount=100,
        nonce=0
    )

    print("MindGrid Wallet Testnet")
    print("Sender:", alice["address"])
    print("Recipient:", bob["address"])
    print("Transaction valid:", verify_transaction(transaction))
