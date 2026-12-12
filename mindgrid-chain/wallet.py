
import hashlib
import json
import re

from pqcrypto.sign import ml_dsa_65


NETWORK = "mindgrid-mainnet-v1"
ALGORITHM = "ML-DSA-65"
MAX_SUPPLY = 1_000_000_000
DECIMALS = 8
MAX_AMOUNT = MAX_SUPPLY * 10**DECIMALS

ADDRESS_PATTERN = re.compile(r"mgrd1[0-9a-f]{64}")


def canonical(data):
    return json.dumps(
        data,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True,
        allow_nan=False
    ).encode("utf-8")


def valid_address(address):
    return (
        isinstance(address, str)
        and ADDRESS_PATTERN.fullmatch(address) is not None
    )


def decode_hex(value, size):
    if not isinstance(value, str):
        raise ValueError("Invalid hexadecimal value")

    if len(value) != size * 2:
        raise ValueError("Invalid cryptographic size")

    if re.fullmatch(r"[0-9a-f]+", value) is None:
        raise ValueError("Invalid hexadecimal encoding")

    return bytes.fromhex(value)


def derive_address(public_key):
    if len(public_key) != ml_dsa_65.PUBLIC_KEY_SIZE:
        raise ValueError("Invalid public key")

    digest = hashlib.sha3_256(
        b"MindGrid:ML-DSA-65:address:v1:" + public_key
    ).hexdigest()

    return "mgrd1" + digest


def create_wallet():
    public_key, private_key = ml_dsa_65.generate_keypair()

    return {
        "network": NETWORK,
        "algorithm": ALGORITHM,
        "address": derive_address(public_key),
        "public_key": public_key.hex(),
        "private_key": private_key.hex()
    }


def transaction_message(sender, recipient, amount, nonce):
    if not valid_address(sender):
        raise ValueError("Invalid sender")

    if not valid_address(recipient):
        raise ValueError("Invalid recipient")

    if type(amount) is not int or not 0 < amount <= MAX_AMOUNT:
        raise ValueError("Invalid amount")

    if type(nonce) is not int or not 0 <= nonce < 2**64:
        raise ValueError("Invalid nonce")

    return canonical({
        "network": NETWORK,
        "algorithm": ALGORITHM,
        "version": 1,
        "sender": sender,
        "recipient": recipient,
        "amount": amount,
        "nonce": nonce
    })


def sign_transaction(wallet, recipient, amount, nonce):
    if wallet["network"] != NETWORK:
        raise ValueError("Wrong network")

    if wallet["algorithm"] != ALGORITHM:
        raise ValueError("Wrong signature algorithm")

    public_key = decode_hex(
        wallet["public_key"],
        ml_dsa_65.PUBLIC_KEY_SIZE
    )

    private_key = decode_hex(
        wallet["private_key"],
        ml_dsa_65.SECRET_KEY_SIZE
    )

    sender = derive_address(public_key)

    if sender != wallet["address"]:
        raise ValueError("Wallet address mismatch")

    message = transaction_message(
        sender, recipient, amount, nonce
    )

    signature = ml_dsa_65.sign(private_key, message)

    if not ml_dsa_65.verify(public_key, message, signature):
        raise ValueError("Wallet key mismatch")

    return {
        "network": NETWORK,
        "algorithm": ALGORITHM,
        "version": 1,
        "sender": sender,
        "recipient": recipient,
        "amount": amount,
        "nonce": nonce,
        "public_key": public_key.hex(),
        "signature": signature.hex()
    }


def verify_transaction(transaction):
    try:
        required = {
            "network",
            "algorithm",
            "version",
            "sender",
            "recipient",
            "amount",
            "nonce",
            "public_key",
            "signature"
        }

        if not isinstance(transaction, dict):
            return False

        if set(transaction) != required:
            return False

        if transaction["network"] != NETWORK:
            return False

        if transaction["algorithm"] != ALGORITHM:
            return False

        if type(transaction["version"]) is not int:
            return False

        if transaction["version"] != 1:
            return False

        public_key = decode_hex(
            transaction["public_key"],
            ml_dsa_65.PUBLIC_KEY_SIZE
        )

        signature = decode_hex(
            transaction["signature"],
            ml_dsa_65.SIGNATURE_SIZE
        )

        if derive_address(public_key) != transaction["sender"]:
            return False

        message = transaction_message(
            transaction["sender"],
            transaction["recipient"],
            transaction["amount"],
            transaction["nonce"]
        )

        return ml_dsa_65.verify(
            public_key,
            message,
            signature
        )

    except (ValueError, KeyError, TypeError, OverflowError):
        return False


def transaction_id(transaction):
    if not verify_transaction(transaction):
        raise ValueError("Invalid transaction")

    return hashlib.sha3_256(
        canonical(transaction)
    ).hexdigest()
