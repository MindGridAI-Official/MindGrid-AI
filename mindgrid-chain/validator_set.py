from collections.abc import Mapping

from wallet import valid_address
from staking import MINIMUM_STAKE
from emission import MAX_SUPPLY

from finality_config import (
    FINALITY_ENABLED,
    FINALITY_ACTIVATION_HEIGHT,
    INITIAL_VALIDATORS
)

MAX_VALIDATORS = 10000


def validate_validator_set(validators):
    if not isinstance(validators, Mapping):
        raise ValueError("Invalid validator set")

    if not validators:
        raise ValueError("Empty validator set")

    if len(validators) > MAX_VALIDATORS:
        raise ValueError("Too many validators")

    total = 0

    for address, amount in validators.items():
        if not valid_address(address):
            raise ValueError("Invalid validator address")

        if type(amount) is not int:
            raise ValueError("Invalid stake amount")

        if not MINIMUM_STAKE <= amount <= MAX_SUPPLY:
            raise ValueError("Stake outside limits")

        total += amount

    if not 0 < total <= MAX_SUPPLY:
        raise ValueError("Invalid total stake")

    return dict(validators)


def get_initial_validators():
    if FINALITY_ENABLED is not True:
        raise ValueError("Network finality disabled")

    if (
        type(FINALITY_ACTIVATION_HEIGHT) is not int
        or not 1 <= FINALITY_ACTIVATION_HEIGHT <= 2**63 - 1
    ):
        raise ValueError("Invalid activation height")

    return validate_validator_set(INITIAL_VALIDATORS)


def validate_initial_stakes(active_stakes):
    configured = get_initial_validators()
    actual = validate_validator_set(active_stakes)

    for address, amount in configured.items():
        if actual.get(address) != amount:
            raise ValueError(
                "Initial validator stake mismatch"
            )

    return configured


def required_quorum(validators):
    validated = validate_validator_set(validators)
    return sum(validated.values()) * 2 // 3 + 1
