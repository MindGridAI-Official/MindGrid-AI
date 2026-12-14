from pqcrypto.sign import ml_dsa_65

from wallet import NETWORK, ALGORITHM, derive_address, decode_hex
from staking import (
    voting_message, verify_vote,
    network_voting_message, verify_network_vote
)


def _sign_message(wallet, message):
    if wallet['network'] != NETWORK:
        raise ValueError('Wrong network')
    if wallet['algorithm'] != ALGORITHM:
        raise ValueError('Wrong signature algorithm')
    public_key = decode_hex(wallet['public_key'], ml_dsa_65.PUBLIC_KEY_SIZE)
    private_key = decode_hex(wallet['private_key'], ml_dsa_65.SECRET_KEY_SIZE)
    address = derive_address(public_key)
    if address != wallet['address']:
        raise ValueError('Wallet address mismatch')
    return {
        'validator': address,
        'public_key': public_key.hex(),
        'signature': ml_dsa_65.sign(private_key, message).hex()
    }


def sign_vote(wallet, block_hash, height, round_number):
    vote = _sign_message(wallet, voting_message(block_hash, height, round_number))
    if not verify_vote(vote, block_hash, height, round_number):
        raise ValueError('Invalid validator signature')
    return vote


def _sign_network_vote(wallet, block_hash, height, round_number,
                       previous_hash, config_hash, validator_set_hash):
    # Internal primitive: production callers must use durable vote storage
    # and derive all context from verified consensus state.
    context = (block_hash, height, round_number, previous_hash,
               config_hash, validator_set_hash)
    vote = _sign_message(wallet, network_voting_message(*context))
    if not verify_network_vote(vote, *context):
        raise ValueError('Invalid network validator signature')
    return vote
