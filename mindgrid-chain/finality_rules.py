from finality_config import (
    FINALITY_ENABLED,
    FINALITY_ACTIVATION_HEIGHT,
    FINALITY_ROUND
)

from validator_set import (
    get_initial_validators,
    validate_validator_set
)

from finality import prepare_certificate


def validate_network_checkpoint(
    certificate,
    expected_hash,
    expected_height,
    previous_checkpoint=None,
    finalized_validators=None
):

    if FINALITY_ENABLED is not True:
        raise ValueError("Network finality disabled")

    if type(expected_height) is not int:
        raise ValueError("Invalid height")

    initial = get_initial_validators()

    if previous_checkpoint is None:

        if expected_height != FINALITY_ACTIVATION_HEIGHT:
            raise ValueError("Invalid activation height")

        validators = initial

    else:

        if expected_height != previous_checkpoint["height"] + 1:
            raise ValueError("Invalid checkpoint sequence")

        validators = validate_validator_set(
            finalized_validators
        )

    return prepare_certificate(
        certificate,
        validators,
        expected_hash,
        expected_height,
        FINALITY_ROUND
    )
