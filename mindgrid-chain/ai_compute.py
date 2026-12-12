
import hashlib

from pqcrypto.sign import ml_dsa_65

from wallet import (
    NETWORK,
    canonical,
    valid_address,
    derive_address,
    decode_hex
)

from consensus import valid_hash


MAX_RESULT_BYTES = 1_000_000


def result_hash(result):
    payload = canonical(result)

    if len(payload) > MAX_RESULT_BYTES:
        raise ValueError("Result size exceeded")

    return hashlib.sha3_256(payload).hexdigest()


def compute_message(job_id, worker, input_hash,
                    output_hash):

    if not valid_hash(job_id):
        raise ValueError("Invalid job ID")

    if not valid_address(worker):
        raise ValueError("Invalid worker address")

    if not valid_hash(input_hash):
        raise ValueError("Invalid input hash")

    if not valid_hash(output_hash):
        raise ValueError("Invalid output hash")

    return canonical({
        "network": NETWORK,
        "version": 1,
        "type": "ai_compute_result",
        "job_id": job_id,
        "worker": worker,
        "input_hash": input_hash,
        "output_hash": output_hash
    })


def verify_compute_result(receipt):

    try:
        if not isinstance(receipt, dict):
            return False

        required = {
            "job_id",
            "worker",
            "input_hash",
            "output_hash",
            "public_key",
            "signature"
        }

        if set(receipt) != required:
            return False

        public_key = decode_hex(
            receipt["public_key"],
            ml_dsa_65.PUBLIC_KEY_SIZE
        )

        signature = decode_hex(
            receipt["signature"],
            ml_dsa_65.SIGNATURE_SIZE
        )

        if derive_address(public_key) != receipt["worker"]:
            return False

        message = compute_message(
            receipt["job_id"],
            receipt["worker"],
            receipt["input_hash"],
            receipt["output_hash"]
        )

        return ml_dsa_65.verify(
            public_key,
            message,
            signature
        )

    except (ValueError, TypeError, KeyError, OverflowError):
        return False


def validate_compute_submission(
    receipt,
    expected_job_id,
    expected_input_hash,
    result
):

    if not verify_compute_result(receipt):
        raise ValueError("Invalid compute signature")

    if receipt["job_id"] != expected_job_id:
        raise ValueError("Wrong compute job")

    if receipt["input_hash"] != expected_input_hash:
        raise ValueError("Wrong compute input")

    if receipt["output_hash"] != result_hash(result):
        raise ValueError("Result hash mismatch")

    return True
