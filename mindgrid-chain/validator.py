from pqcrypto.sign import ml_dsa_65

from wallet import (
    NETWORK,
    ALGORITHM,
    derive_address,
    decode_hex
)

from staking import (
    voting_message,
    verify_vote
)


def sign_vote(wallet, block_hash, height, round_number):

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

    message = voting_message(
        block_hash,
        height,
        round_number
    )

    signature = ml_dsa_65.sign(
        private_key,
        message
    )

    vote = {
        "validator": address,
        "public_key": public_key.hex(),
        "signature": signature.hex()
    }

    if not verify_vote(
        vote,
        block_hash,
        height,
        round_number
    ):
        raise ValueError("Invalid validator signature")

    return vote
