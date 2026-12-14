import copy

from consensus import valid_hash
from staking import validate_quorum


MAX_CERTIFICATE_VOTES = 10000


def validate_certificate(
    certificate,
    active_stakes,
    expected_hash,
    expected_height,
    expected_round
):

    if not isinstance(certificate, dict):
        raise ValueError("Invalid certificate")

    if set(certificate) != {
        "height",
        "round",
        "block_hash",
        "votes"
    }:
        raise ValueError("Invalid certificate fields")

    if not valid_hash(expected_hash):
        raise ValueError("Invalid expected hash")

    if type(expected_height) is not int or expected_height < 1:
        raise ValueError("Invalid expected height")

    if type(expected_round) is not int or expected_round < 0:
        raise ValueError("Invalid expected round")

    height = certificate["height"]
    round_number = certificate["round"]
    block_hash = certificate["block_hash"]
    votes = certificate["votes"]

    if type(height) is not int or height != expected_height:
        raise ValueError("Certificate height mismatch")

    if type(round_number) is not int or round_number != expected_round:
        raise ValueError("Certificate round mismatch")

    if block_hash != expected_hash:
        raise ValueError("Certificate hash mismatch")

    if not isinstance(votes, list):
        raise ValueError("Invalid certificate votes")

    if not 0 < len(votes) <= MAX_CERTIFICATE_VOTES:
        raise ValueError("Invalid vote count")

    if not validate_quorum(
        votes,
        active_stakes,
        block_hash,
        height,
        round_number
    ):
        raise ValueError("Insufficient validator quorum")

    return True


def prepare_certificate(
    certificate,
    active_stakes,
    expected_hash,
    expected_height,
    expected_round
):

    candidate = copy.deepcopy(certificate)

    validate_certificate(
        candidate,
        active_stakes,
        expected_hash,
        expected_height,
        expected_round
    )

    candidate["votes"].sort(
        key=lambda vote: vote["validator"]
    )

    return candidate
