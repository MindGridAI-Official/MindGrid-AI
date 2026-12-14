import asyncio
import copy

import chain as chain_module
import finality_config
from consensus import PROTOCOL_VERSION, valid_hash
from wallet import NETWORK, canonical
from p2p import DEFAULT_PORT, MESSAGE_TIMEOUT

MAX_SYNC_BLOCKS = 1000
MAX_SYNC_BYTES = 64 * 1024 * 1024
MAX_SYNC_CERTIFICATES = 32


class MindGridSync:
    def __init__(self, p2p):
        self.p2p = p2p
        self.node = p2p.node
        self.lock = asyncio.Lock()

    def validate_peer_status(self, status):
        if not isinstance(status, dict):
            raise ValueError("Invalid peer status")
        local = self.node.get_status()
        if status.get("network") != NETWORK:
            raise ValueError("Wrong network")
        if status.get("protocol_version") != PROTOCOL_VERSION:
            raise ValueError("Wrong protocol version")
        if status.get("genesis_hash") != local["genesis_hash"]:
            raise ValueError("Genesis mismatch")
        height = status.get("height")
        work = status.get("cumulative_work")
        if type(height) is not int or height < 0:
            raise ValueError("Invalid peer height")
        if type(work) is not int or work < 0:
            raise ValueError("Invalid peer work")
        if not valid_hash(status.get("latest_hash")):
            raise ValueError("Invalid peer hash")
        return height, work

    async def request_block(self, reader, writer, height):
        await self.p2p.send_message(writer, "get_block", {"height": height})
        message = await self.p2p.read_message(reader)
        if message["type"] != "block_response":
            raise ValueError("Invalid block response")
        block = message["payload"]
        if not isinstance(block, dict):
            raise ValueError("Missing block")
        if block["header"]["height"] != height:
            raise ValueError("Unexpected block height")
        if not valid_hash(block.get("hash")):
            raise ValueError("Invalid block hash")
        return block

    async def find_common_ancestor(self, reader, writer, local_blocks, remote_height):
        low = 0
        high = min(len(local_blocks) - 1, remote_height)
        ancestor = 0
        while low <= high:
            middle = (low + high) // 2
            remote_block = await self.request_block(reader, writer, middle)
            if remote_block["hash"] == local_blocks[middle]["hash"]:
                ancestor = middle
                low = middle + 1
            else:
                high = middle - 1
        return ancestor

    async def synchronize_certificates(self, reader, writer, remote_height):
        if chain_module.FINALITY_ENABLED is not True:
            return 0
        activation = finality_config.FINALITY_ACTIVATION_HEIGHT
        if type(activation) is not int or activation < 1:
            raise ValueError("Invalid finality activation height")
        accepted = 0
        received_bytes = 0
        for _ in range(MAX_SYNC_CERTIFICATES):
            history = await asyncio.to_thread(self.node.get_network_finality_history)
            height = history[-1]["height"] + 1 if history else activation
            if height > min(remote_height, self.node.chain.get_height()):
                break
            await self.p2p.send_message(writer, "get_network_checkpoint", {"height": height})
            message = await self.p2p.read_message(reader)
            if message["type"] != "network_checkpoint_response":
                raise ValueError("Invalid checkpoint response")
            payload = message["payload"]
            if (not isinstance(payload, dict) or set(payload) != {"height", "certificate"}
                    or type(payload["height"]) is not int or payload["height"] != height):
                raise ValueError("Unexpected checkpoint response")
            certificate = payload["certificate"]
            if certificate is None:
                break
            if (not isinstance(certificate, dict) or type(certificate.get("height")) is not int
                    or certificate["height"] != height):
                raise ValueError("Invalid checkpoint height")
            received_bytes += len(canonical(certificate))
            if received_bytes > MAX_SYNC_BYTES:
                break
            if await asyncio.to_thread(self.node.submit_network_checkpoint, certificate):
                accepted += 1
        return accepted

    async def synchronize(self, host, port=DEFAULT_PORT):
        async with self.lock:
            reader, writer = await asyncio.wait_for(asyncio.open_connection(host, port), timeout=MESSAGE_TIMEOUT)
            downloaded = 0
            downloaded_bytes = 0
            try:
                status = await self.p2p.handshake(reader, writer)
                remote_height, remote_work = self.validate_peer_status(status)
                with self.node.chain.lock:
                    local_status = self.node.get_status()
                    local_blocks = copy.deepcopy(self.node.chain.chain)
                local_height = local_status["height"]
                if remote_work <= local_status["cumulative_work"]:
                    certificates = await self.synchronize_certificates(reader, writer, remote_height)
                    return {"downloaded": 0, "height": local_height, "status": "no_update",
                            "certificates_downloaded": certificates}
                ancestor = await self.find_common_ancestor(reader, writer, local_blocks, remote_height)
                candidate = local_blocks[:ancestor + 1]
                end_height = min(remote_height, ancestor + MAX_SYNC_BLOCKS)
                for height in range(ancestor + 1, end_height + 1):
                    block = await self.request_block(reader, writer, height)
                    if block["header"]["previous_hash"] != candidate[-1]["hash"]:
                        raise ValueError("Broken remote chain")
                    block_bytes = len(canonical(block))
                    if downloaded_bytes + block_bytes > MAX_SYNC_BYTES:
                        break
                    candidate.append(block)
                    downloaded += 1
                    downloaded_bytes += block_bytes
                candidate_height = len(candidate) - 1
                if candidate_height == remote_height and candidate[-1]["hash"] != status["latest_hash"]:
                    raise ValueError("Remote chain changed")
                decision = await asyncio.to_thread(self.node.submit_chain, candidate)
                certificates = await self.synchronize_certificates(reader, writer, remote_height)
                current_height = self.node.chain.get_height()
                if not decision["replaced"]:
                    return {"downloaded": downloaded, "height": current_height, "remote_height": remote_height,
                            "certificates_downloaded": certificates,
                            "status": "candidate_not_preferred" if candidate_height == remote_height else "partial_candidate_not_preferred"}
                return {"downloaded": downloaded, "height": current_height, "remote_height": remote_height,
                        "common_ancestor": decision["common_ancestor"], "rollback_blocks": decision["rollback_blocks"],
                        "restored_transactions": decision["restored_transactions"], "certificates_downloaded": certificates,
                        "status": "synchronized" if candidate_height == remote_height else "partial"}
            finally:
                writer.close()
                try:
                    await writer.wait_closed()
                except OSError:
                    pass
