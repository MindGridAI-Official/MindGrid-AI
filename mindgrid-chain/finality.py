import copy
import hashlib

from consensus import valid_hash
from wallet import canonical
from staking import validate_quorum, verify_network_vote
from validator_set import validate_validator_set

MAX_CERTIFICATE_VOTES = 10000


def validate_certificate(certificate, active_stakes, expected_hash,
                         expected_height, expected_round):
    if not isinstance(certificate, dict) or set(certificate) != {
        'height', 'round', 'block_hash', 'votes'
    }:
        raise ValueError('Invalid certificate fields')
    if not valid_hash(expected_hash):
        raise ValueError('Invalid expected hash')
    if type(expected_height) is not int or expected_height < 1:
        raise ValueError('Invalid expected height')
    if type(expected_round) is not int or expected_round < 0:
        raise ValueError('Invalid expected round')
    if type(certificate['height']) is not int or certificate['height'] != expected_height:
        raise ValueError('Certificate height mismatch')
    if type(certificate['round']) is not int or certificate['round'] != expected_round:
        raise ValueError('Certificate round mismatch')
    if certificate['block_hash'] != expected_hash:
        raise ValueError('Certificate hash mismatch')
    votes = certificate['votes']
    if not isinstance(votes, list) or not 0 < len(votes) <= MAX_CERTIFICATE_VOTES:
        raise ValueError('Invalid vote count')
    if not validate_quorum(votes, active_stakes, expected_hash, expected_height, expected_round):
        raise ValueError('Insufficient validator quorum')
    return True


def prepare_certificate(certificate, active_stakes, expected_hash,
                        expected_height, expected_round):
    candidate = copy.deepcopy(certificate)
    validate_certificate(candidate, active_stakes, expected_hash, expected_height, expected_round)
    candidate['votes'].sort(key=lambda vote: vote['validator'])
    return candidate


def validator_set_commitment(active_stakes):
    validators = validate_validator_set(active_stakes)
    return hashlib.sha3_256(b'MindGrid:ValidatorSet:v1:' + canonical(validators)).hexdigest()


def validate_network_certificate(certificate, active_stakes, expected_hash,
                                 expected_height, previous_hash, config_hash):
    # Expected context must come from verified chain state and network configuration.
    validators = validate_validator_set(active_stakes)
    commitment = validator_set_commitment(validators)
    if not all(valid_hash(h) for h in (expected_hash, previous_hash, config_hash)):
        raise ValueError('Invalid finality context')
    if type(expected_height) is not int or not 1 <= expected_height <= 2**63 - 1:
        raise ValueError('Invalid expected height')
    expected = {'height': expected_height, 'round': 0, 'block_hash': expected_hash,
                'previous_hash': previous_hash, 'config_hash': config_hash,
                'validator_set_hash': commitment}
    if not isinstance(certificate, dict) or set(certificate) != set(expected) | {'votes'}:
        raise ValueError('Invalid network certificate fields')
    for key, value in expected.items():
        if type(certificate[key]) is not type(value) or certificate[key] != value:
            raise ValueError('Network certificate context mismatch: ' + key)
    votes = certificate['votes']
    if not isinstance(votes, list) or not 0 < len(votes) <= min(MAX_CERTIFICATE_VOTES, len(validators)):
        raise ValueError('Invalid vote count')
    seen = set()
    approved = 0
    for vote in votes:
        if not verify_network_vote(vote, expected_hash, expected_height, 0,
                                   previous_hash, config_hash, commitment):
            raise ValueError('Invalid network vote signature')
        address = vote['validator']
        if address in seen or address not in validators:
            raise ValueError('Duplicate or unknown validator')
        seen.add(address)
        approved += validators[address]
    if approved * 3 <= sum(validators.values()) * 2:
        raise ValueError('Insufficient network quorum')
    return True


def prepare_network_certificate(certificate, active_stakes, expected_hash,
                                expected_height, previous_hash, config_hash):
    candidate = copy.deepcopy(certificate)
    validate_network_certificate(candidate, active_stakes, expected_hash,
                                 expected_height, previous_hash, config_hash)
    candidate['votes'].sort(key=lambda vote: vote['validator'])
    return candidate
