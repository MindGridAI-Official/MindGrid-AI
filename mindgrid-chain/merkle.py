
import hashlib

from wallet import canonical
from consensus import valid_hash


def sha3(data):
    return hashlib.sha3_256(data).digest()


EMPTY_ROOT = sha3(b"\x02").hex()


def leaf_hash(transaction):
    return sha3(b"\x00" + canonical(transaction))


def parent_hash(left, right):
    return sha3(b"\x01" + left + right)


def merkle_root(transactions):

    if not isinstance(transactions, list):
        raise ValueError("Invalid transactions")

    if not transactions:
        return EMPTY_ROOT

    nodes = [
        leaf_hash(tx)
        for tx in transactions
    ]

    count = len(nodes)

    while len(nodes) > 1:

        if len(nodes) % 2:
            nodes.append(nodes[-1])

        nodes = [
            parent_hash(nodes[i], nodes[i + 1])
            for i in range(0, len(nodes), 2)
        ]

    return sha3(
        b"\x03"
        + count.to_bytes(8, "big")
        + nodes[0]
    ).hex()


def validate_merkle_root(transactions, expected_root):

    if not valid_hash(expected_root):
        raise ValueError("Invalid Merkle root")

    if merkle_root(transactions) != expected_root:
        raise ValueError("Transaction integrity failure")

    return True
