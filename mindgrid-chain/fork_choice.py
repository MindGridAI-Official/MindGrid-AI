
import copy

from difficulty import block_work
from consensus import valid_hash


def cumulative_work(blocks):

    if not isinstance(blocks, list) or not blocks:
        raise ValueError("Invalid blockchain")

    total = 0

    for height, block in enumerate(blocks):

        header = block["header"]

        if header["height"] != height:
            raise ValueError("Invalid block height")

        if not valid_hash(block["hash"]):
            raise ValueError("Invalid block hash")

        if height == 0:
            continue

        if header["previous_hash"] != blocks[height - 1]["hash"]:
            raise ValueError("Broken blockchain")

        total += block_work(header["target"])

    return total


def common_ancestor(local, candidate):

    ancestor = -1

    for height in range(min(len(local), len(candidate))):

        if local[height]["hash"] != candidate[height]["hash"]:
            break

        ancestor = height

    return ancestor


class MindGridForkChoice:

    def __init__(self, chain):

        self.chain = chain

    def evaluate(self, candidate):

        candidate = copy.deepcopy(candidate)

        with self.chain.lock:

            local = self.chain.chain

            if not self.chain.validate_chain():
                raise ValueError("Invalid local blockchain")

            self.chain.replay(candidate)

            ancestor = common_ancestor(
                local,
                candidate
            )

            if ancestor < 0:
                raise ValueError("Genesis mismatch")

            local_work = cumulative_work(local)

            candidate_work = cumulative_work(candidate)

            preferred = candidate_work > local_work

            return {
                "preferred": preferred,
                "local_height": len(local) - 1,
                "candidate_height": len(candidate) - 1,
                "local_work": local_work,
                "candidate_work": candidate_work,
                "common_ancestor": ancestor,
                "rollback_blocks": len(local) - 1 - ancestor,
                "new_blocks": len(candidate) - 1 - ancestor
            }
