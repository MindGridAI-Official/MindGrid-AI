from pqcrypto.sign import ml_dsa_65
from wallet import NETWORK, canonical, valid_address, derive_address, decode_hex
from emission import UNIT, MAX_SUPPLY
from consensus import valid_hash

MINIMUM_STAKE = 1000 * UNIT
UNBONDING_BLOCKS = 10080


def validate_stake(amount, available_balance):
    if type(amount) is not int:
        raise ValueError('Invalid stake amount')
    if type(available_balance) is not int:
        raise ValueError('Invalid balance')
    if not MINIMUM_STAKE <= amount <= MAX_SUPPLY:
        raise ValueError('Invalid stake size')
    if amount > available_balance:
        raise ValueError('Insufficient balance')
    return True


def voting_message(block_hash, height, round_number):
    if not valid_hash(block_hash):
        raise ValueError('Invalid block hash')
    if type(height) is not int or height < 1:
        raise ValueError('Invalid height')
    if type(round_number) is not int or round_number < 0:
        raise ValueError('Invalid round')
    return canonical({'network': NETWORK, 'type': 'block_vote', 'version': 1,
                      'block_hash': block_hash, 'height': height, 'round': round_number})


def _verify_signature(vote, message):
    if not isinstance(vote, dict) or set(vote) != {'validator', 'public_key', 'signature'}:
        return False
    address = vote['validator']
    if not valid_address(address):
        return False
    public_key = decode_hex(vote['public_key'], ml_dsa_65.PUBLIC_KEY_SIZE)
    signature = decode_hex(vote['signature'], ml_dsa_65.SIGNATURE_SIZE)
    return derive_address(public_key) == address and ml_dsa_65.verify(public_key, message, signature)


def verify_vote(vote, block_hash, height, round_number):
    try:
        return _verify_signature(vote, voting_message(block_hash, height, round_number))
    except (ValueError, TypeError, KeyError, OverflowError):
        return False


def _validate_quorum(votes, active_stakes, verifier):
    if not isinstance(active_stakes, dict):
        raise ValueError('Invalid validator state')
    if not isinstance(votes, list):
        raise ValueError('Invalid votes')
    if not active_stakes:
        raise ValueError('No active validators')
    for address, amount in active_stakes.items():
        if not valid_address(address):
            raise ValueError('Invalid validator')
        if type(amount) is not int:
            raise ValueError('Invalid stake')
        if not MINIMUM_STAKE <= amount <= MAX_SUPPLY:
            raise ValueError('Stake out of range')
    total_stake = sum(active_stakes.values())
    if not 0 < total_stake <= MAX_SUPPLY:
        raise ValueError('Invalid total stake')
    if len(votes) > len(active_stakes):
        raise ValueError('Too many votes')
    seen = set()
    approved_stake = 0
    for vote in votes:
        if not verifier(vote):
            raise ValueError('Invalid validator signature')
        address = vote['validator']
        if address in seen:
            raise ValueError('Duplicate validator vote')
        if address not in active_stakes:
            raise ValueError('Unknown validator')
        seen.add(address)
        approved_stake += active_stakes[address]
    return approved_stake * 3 > total_stake * 2


def validate_quorum(votes, active_stakes, block_hash, height, round_number):
    return _validate_quorum(votes, active_stakes,
                            lambda vote: verify_vote(vote, block_hash, height, round_number))


def network_voting_message(block_hash, height, round_number, previous_hash,
                           config_hash, validator_set_hash):
    # Separate signature domain. Context must be derived by the consensus layer.
    for value in (block_hash, previous_hash, config_hash, validator_set_hash):
        if not valid_hash(value):
            raise ValueError('Invalid finality context hash')
    if type(height) is not int or not 1 <= height <= 2**63 - 1:
        raise ValueError('Invalid height')
    if type(round_number) is not int or round_number != 0:
        raise ValueError('Unsupported finality round')
    return b'MindGrid:NetworkFinality:v1:' + canonical({
        'network': NETWORK, 'type': 'network_finality_vote', 'version': 1,
        'block_hash': block_hash, 'height': height, 'round': round_number,
        'previous_hash': previous_hash, 'config_hash': config_hash,
        'validator_set_hash': validator_set_hash,
    })


def verify_network_vote(vote, block_hash, height, round_number, previous_hash,
                        config_hash, validator_set_hash):
    try:
        message = network_voting_message(block_hash, height, round_number,
                                         previous_hash, config_hash, validator_set_hash)
        return _verify_signature(vote, message)
    except (ValueError, TypeError, KeyError, OverflowError):
        return False
