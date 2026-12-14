
import asyncio

from consensus import PROTOCOL_VERSION
from wallet import NETWORK
from p2p import DEFAULT_PORT, MESSAGE_TIMEOUT


MAX_SYNC_BLOCKS = 1000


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

        if type(height) is not int or height < 0:
            raise ValueError("Invalid peer height")

        return height

    async def request_block(
        self,
        reader,
        writer,
        height
    ):

        await self.p2p.send_message(
            writer,
            "get_block",
            {"height": height}
        )

        message = await self.p2p.read_message(reader)

        if message["type"] != "block_response":
            raise ValueError("Invalid block response")

        block = message["payload"]

        if not isinstance(block, dict):
            raise ValueError("Missing block")

        if block["header"]["height"] != height:
            raise ValueError("Unexpected block height")

        return block

    async def synchronize(
        self,
        host,
        port=DEFAULT_PORT
    ):

        async with self.lock:

            reader, writer = await asyncio.wait_for(
                asyncio.open_connection(host, port),
                timeout=MESSAGE_TIMEOUT
            )

            downloaded = 0

            try:

                status = await self.p2p.handshake(
                    reader,
                    writer
                )

                remote_height = self.validate_peer_status(
                    status
                )

                local_height = self.node.chain.get_height()

                if remote_height <= local_height:

                    return {
                        "downloaded": 0,
                        "height": local_height,
                        "status": "no_update"
                    }

                common_block = await self.request_block(
                    reader,
                    writer,
                    local_height
                )

                local_block = self.node.get_block(
                    local_height
                )

                if common_block["hash"] != local_block["hash"]:
                    raise ValueError("Chain fork detected")

                end_height = min(
                    remote_height,
                    local_height + MAX_SYNC_BLOCKS
                )

                for height in range(
                    local_height + 1,
                    end_height + 1
                ):

                    block = await self.request_block(
                        reader,
                        writer,
                        height
                    )

                    await asyncio.to_thread(
                        self.node.submit_block,
                        block
                    )

                    downloaded += 1

                current_height = self.node.chain.get_height()

                return {
                    "downloaded": downloaded,
                    "height": current_height,
                    "remote_height": remote_height,
                    "status": (
                        "synchronized"
                        if current_height == remote_height
                        else "partial"
                    )
                }

            finally:

                writer.close()

                try:
                    await writer.wait_closed()
                except OSError:
                    pass
