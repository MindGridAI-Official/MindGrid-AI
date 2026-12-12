
import hashlib
import json
import time


class MindGridChain:
    def __init__(self):
        self.chain = []
        self.create_block(
            data={"message": "MindGrid Chain Testnet Genesis"},
            previous_hash="0" * 64
        )

    def calculate_hash(self, block):
        content = json.dumps(
            {k: v for k, v in block.items() if k != "hash"},
            sort_keys=True,
            separators=(",", ":")
        )
        return hashlib.sha256(content.encode()).hexdigest()

    def create_block(self, data, previous_hash=None):
        if previous_hash is None:
            previous_hash = self.chain[-1]["hash"]

        block = {
            "index": len(self.chain),
            "timestamp": time.time(),
            "data": data,
            "previous_hash": previous_hash
        }

        block["hash"] = self.calculate_hash(block)
        self.chain.append(block)
        return block

    def validate_chain(self):
        for index, block in enumerate(self.chain):
            if block["hash"] != self.calculate_hash(block):
                return False

            if index == 0:
                if block["previous_hash"] != "0" * 64:
                    return False
            elif block["previous_hash"] != self.chain[index - 1]["hash"]:
                return False

        return True


if __name__ == "__main__":
    blockchain = MindGridChain()

    blockchain.create_block({
        "type": "test",
        "message": "First MindGrid block"
    })

    blockchain.create_block({
        "type": "test",
        "message": "Second MindGrid block"
    })

    print(json.dumps(blockchain.chain, indent=2))
    print("Chain valid:", blockchain.validate_chain())
