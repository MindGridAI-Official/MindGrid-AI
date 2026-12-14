
import time
import threading

from wallet import valid_address
from block import create_block
from consensus import calculate_block_hash
from difficulty import expected_target
from rewards import available_rewards
from reward_proofs import pow_proof_id
from block_time import validate_live_block_time


MAX_NONCE = (1 << 64) - 1


class MindGridMiner:

    def __init__(self, chain, address):

        if not valid_address(address):
            raise ValueError("Invalid mining address")

        self.chain = chain
        self.address = address
        self.stop_event = threading.Event()

    def stop(self):

        self.stop_event.set()

    def create_candidate(self):

        with self.chain.lock:

            height = self.chain.get_height() + 1

            previous = self.chain.chain[-1]

            previous_hash = previous["hash"]

            headers = [
                block["header"]
                for block in self.chain.chain[1:]
            ]

            target = expected_target(
                height,
                headers
            )

            network_time = int(time.time())

            timestamp = max(
                network_time,
                previous["header"]["timestamp"] + 1
            )

            validate_live_block_time(
                timestamp,
                network_time
            )

            available = available_rewards(
                height,
                self.chain.reward_state.issued_rewards
            )

            amount = available["pow"]

            claims = []

            if amount > 0:

                claims.append({
                    "category": "pow",
                    "recipient": self.address,
                    "amount": amount,
                    "proof_id": pow_proof_id(
                        height,
                        previous_hash
                    ),
                    "height": height
                })

            total_supply = (
                self.chain.get_total_supply()
                + amount
            )

            return create_block(
                height=height,
                previous_hash=previous_hash,
                timestamp=timestamp,
                producer=self.address,
                target=target,
                transactions=[],
                total_supply=total_supply,
                nonce=0,
                reward_claims=claims
            )

    def mine_block(self):

        self.stop_event.clear()

        block = self.create_candidate()

        header = block["header"]

        target = header["target"]

        previous_hash = header["previous_hash"]

        started = time.monotonic()

        for nonce in range(MAX_NONCE + 1):

            if self.stop_event.is_set():
                return None

            if nonce % 1024 == 0:

                with self.chain.lock:

                    if self.chain.chain[-1]["hash"] != previous_hash:
                        return None

                if time.monotonic() - started >= 30:

                    return None

            header["nonce"] = nonce

            block_hash = calculate_block_hash(
                header
            )

            if int(block_hash, 16) <= target:

                block["hash"] = block_hash

                with self.chain.lock:

                    if self.chain.chain[-1]["hash"] != previous_hash:
                        return None

                    if self.stop_event.is_set():
                        return None

                    self.chain.add_block(
                        block,
                        int(time.time())
                    )

                return block

        return None
