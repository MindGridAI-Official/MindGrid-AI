import hashlib

from pqcrypto.sign import ml_dsa_65

from wallet import (
    NETWORK,
    ALGORITHM,
    MAX_AMOUNT,
    canonical,
    valid_address,
    derive_address,
    decode_hex
)


STAKE_ACTIONS = frozenset({
    "stake",
    "unbond",
    "release"
})


def stake_message(address, action, amount, nonce):

    if not valid_address(address):
        raise ValueError("Invalid validator address")

    if not isinstance(action, str):
        raise ValueError("Invalid stake action")

    if action not in STAKE_ACTIONS:
        raise ValueError("Unknown stake action")

    if type(amount) is not int:
        raise ValueError("Invalid amount")

    if action == "release":
        if amount != 0:
            raise ValueError("Release amount must be zero")
    elif not 0 < amount <= MAX_AMOUNT:
        raise ValueError("Amount out of range")

    if type(nonce) is not int or not 0 <= nonce < 2**64:
        raise ValueError("Invalid nonce")

    return canonical({
        "network": NETWORK,
        "algorithm": ALGORITHM,
        "version": 1,
        "type": "stake_transaction",
        "address": address,
        "action": action,
        "amount": amount,
        "nonce": nonce
    })


def sign_stake_transaction(wallet, action, amount, nonce):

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

    address = derive_address(public_key)

    if address != wallet["address"]:
        raise ValueError("Wallet address mismatch")

    message = stake_message(
        address,
        action,
        amount,
        nonce
    )

    signature = ml_dsa_65.sign(
        private_key,
        message
    )

    if not ml_dsa_65.verify(
        public_key,
        message,
        signature
    ):
        raise ValueError("Wallet key mismatch")

    return {
        "network": NETWORK,
        "algorithm": ALGORITHM,
        "version": 1,
        "type": "stake_transaction",
        "address": address,
        "action": action,
        "amount": amount,
        "nonce": nonce,
        "public_key": public_key.hex(),
        "signature": signature.hex()
    }


def verify_stake_transaction(transaction):

    try:

        if not isinstance(transaction, dict):
            return False

        required = {
            "network",
            "algorithm",
            "version",
            "type",
            "address",
            "action",
            "amount",
            "nonce",
            "public_key",
            "signature"
        }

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

        if transaction["type"] != "stake_transaction":
            return False

        public_key = decode_hex(
            transaction["public_key"],
            ml_dsa_65.PUBLIC_KEY_SIZE
        )

        signature = decode_hex(
            transaction["signature"],
            ml_dsa_65.SIGNATURE_SIZE
        )

        if derive_address(public_key) != transaction["address"]:
            return False

        message = stake_message(
            transaction["address"],
            transaction["action"],
            transaction["amount"],
            transaction["nonce"]
        )

        return ml_dsa_65.verify(
            public_key,
            message,
            signature
        )

    except (
        ValueError,
        TypeError,
        KeyError,
        OverflowError
    ):
        return False


def stake_transaction_id(transaction):

    if not verify_stake_transaction(transaction):
        raise ValueError("Invalid stake transaction")

    return hashlib.sha3_256(
        b"MindGrid:StakeTransaction:v1:"
        + canonical(transaction)
    ).hexdigest()
