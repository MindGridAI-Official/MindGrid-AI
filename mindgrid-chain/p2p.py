import asyncio
import json
import time

from collections import OrderedDict
from hashlib import sha3_256

from wallet import NETWORK, canonical
from consensus import PROTOCOL_VERSION


DEFAULT_PORT = 18444
MAX_MESSAGE_BYTES = 4_194_304
MAX_PEERS = 32
MESSAGE_TIMEOUT = 30
MAX_SEEN_MESSAGES = 20000


class MindGridP2P:

    def __init__(self, node):

        self.node = node
        self.server = None
        self.peers = {}
        self.lock = asyncio.Lock()
        self.seen = OrderedDict()
        self.processing = set()

    def create_message(self, message_type, payload):

        return {
            "network": NETWORK,
            "version": PROTOCOL_VERSION,
            "type": message_type,
            "payload": payload
        }

    def message_id(self, message_type, payload):

        return sha3_256(
            canonical(
                self.create_message(
                    message_type,
                    payload
                )
            )
        ).hexdigest()

    def remember_message(self, message_id):

        self.seen[message_id] = None
        self.seen.move_to_end(message_id)

        while len(self.seen) > MAX_SEEN_MESSAGES:
            self.seen.popitem(last=False)

    async def send_message(
        self,
        writer,
        message_type,
        payload
    ):

        message = self.create_message(
            message_type,
            payload
        )

        data = canonical(message)

        if not 0 < len(data) <= MAX_MESSAGE_BYTES:
            raise ValueError("Invalid message size")

        writer.write(
            len(data).to_bytes(4, "big") + data
        )

        await asyncio.wait_for(
            writer.drain(),
            timeout=MESSAGE_TIMEOUT
        )

    async def read_message(self, reader):

        header = await asyncio.wait_for(
            reader.readexactly(4),
            timeout=MESSAGE_TIMEOUT
        )

        size = int.from_bytes(header, "big")

        if not 0 < size <= MAX_MESSAGE_BYTES:
            raise ValueError("Invalid message size")

        data = await asyncio.wait_for(
            reader.readexactly(size),
            timeout=MESSAGE_TIMEOUT
        )

        message = json.loads(data)

        if not isinstance(message, dict):
            raise ValueError("Invalid message")

        if set(message) != {
            "network",
            "version",
            "type",
            "payload"
        }:
            raise ValueError("Invalid message fields")

        if message["network"] != NETWORK:
            raise ValueError("Wrong network")

        if message["version"] != PROTOCOL_VERSION:
            raise ValueError("Wrong protocol version")

        if not isinstance(message["type"], str):
            raise ValueError("Invalid message type")

        return message

    async def handshake(self, reader, writer):

        await self.send_message(
            writer,
            "hello",
            self.node.get_status()
        )

        message = await self.read_message(reader)

        if message["type"] != "hello":
            raise ValueError("Handshake required")

        status = message["payload"]

        if not isinstance(status, dict):
            raise ValueError("Invalid peer status")

        local = self.node.get_status()

        if status.get("genesis_hash") != local["genesis_hash"]:
            raise ValueError("Genesis mismatch")

        return status

    async def accept_and_relay(
        self,
        writer,
        kind,
        payload
    ):

        if not isinstance(payload, dict):
            raise ValueError("Invalid payload")

        identifier = self.message_id(
            kind,
            payload
        )

        async with self.lock:

            if (
                identifier in self.seen
                or identifier in self.processing
            ):
                return

            self.processing.add(identifier)

        try:

            if kind == "transaction":

                result = await asyncio.to_thread(
                    self.node.submit_transaction,
                    payload
                )

                response_type = "transaction_accepted"
                response = {"txid": result}

            elif kind == "block":

                result = await asyncio.to_thread(
                    self.node.submit_block,
                    payload
                )

                response_type = "block_accepted"
                response = {"hash": result}

            elif kind == "network_vote":
                if set(payload) != {"context", "vote"}:
                    raise ValueError("Invalid network vote payload")
                if not isinstance(payload["context"], dict) or not isinstance(payload["vote"], dict):
                    raise ValueError("Invalid network vote fields")
                result = await asyncio.to_thread(
                    self.node.submit_network_vote,
                    payload["context"], payload["vote"]
                )
                if result["finalized"]:
                    # The certificate is already stored by the node.
                    # Send it to all peers, including the vote sender.
                    await self.broadcast("network_checkpoint", result["certificate"])
                if not result["added"]:
                    return result
                response_type = "network_vote_accepted"
                response = {"finalized": result["finalized"]}

            elif kind == "network_checkpoint":

                result = await asyncio.to_thread(
                    self.node.submit_network_checkpoint, payload
                )
                if result is not True:
                    return result
                history = await asyncio.to_thread(
                    self.node.get_network_finality_history
                )
                payload = next(cert for cert in history
                               if cert["height"] == payload["height"])
                response_type = "network_checkpoint_accepted"
                response = {"height": payload["height"]}

            else:

                raise ValueError("Unsupported relay type")

            async with self.lock:
                self.remember_message(identifier)

            if kind != "network_vote" or not result["finalized"]:
                await self.broadcast(
                    kind,
                    payload,
                    exclude=writer
                )

            if writer is not None:

                await self.send_message(
                    writer,
                    response_type,
                    response
                )

            return result

        finally:

            async with self.lock:
                self.processing.discard(identifier)

    async def handle_message(self, writer, message):

        kind = message["type"]
        payload = message["payload"]

        if kind == "ping":

            await self.send_message(
                writer,
                "pong",
                {"time": int(time.time())}
            )

        elif kind == "get_status":

            await self.send_message(
                writer,
                "status",
                self.node.get_status()
            )

        elif kind == "get_block":

            if not isinstance(payload, dict):
                raise ValueError("Invalid block request")

            block = self.node.get_block(
                payload["height"]
            )

            await self.send_message(
                writer,
                "block_response",
                block
            )

        elif kind == "get_checkpoint":

            if payload != {}:
                raise ValueError("Invalid checkpoint request")

            checkpoint = await asyncio.to_thread(
                self.node.get_checkpoint
            )

            await self.send_message(
                writer,
                "checkpoint_response",
                checkpoint
            )

        elif kind == "get_network_checkpoint":

            if (not isinstance(payload, dict)
                    or set(payload) != {"height"}
                    or type(payload["height"]) is not int
                    or not 1 <= payload["height"] <= 2**63 - 1):
                raise ValueError("Invalid network checkpoint request")

            height = payload["height"]
            history = await asyncio.to_thread(
                self.node.get_network_finality_history
            )
            certificate = next(
                (cert for cert in history if cert["height"] == height),
                None
            )
            await self.send_message(
                writer, "network_checkpoint_response",
                {"height": height, "certificate": certificate}
            )

        elif kind in {"transaction", "block", "network_checkpoint", "network_vote"}:

            try:
                await self.accept_and_relay(writer, kind, payload)
            except ValueError:
                if kind != "network_vote":
                    raise
                # Votes may arrive after a checkpoint or a reorganization.
                return

        elif kind in {
            "pong",
            "status",
            "block_response",
            "checkpoint_response",
            "network_checkpoint_response",
            "network_checkpoint_accepted",
            "network_vote_accepted",
            "transaction_accepted",
            "block_accepted"
        }:

            return

        else:

            raise ValueError("Unsupported message")

    async def handle_peer(self, reader, writer):

        registered = False

        try:

            async with self.lock:

                if len(self.peers) >= MAX_PEERS:
                    return

                self.peers[writer] = None
                registered = True

            status = await self.handshake(
                reader,
                writer
            )

            async with self.lock:
                self.peers[writer] = status

            while True:

                message = await self.read_message(
                    reader
                )

                await self.handle_message(
                    writer,
                    message
                )

        except (
            asyncio.TimeoutError,
            asyncio.IncompleteReadError,
            ConnectionError,
            ValueError,
            TypeError,
            KeyError,
            OSError
        ):

            pass

        finally:

            if registered:

                async with self.lock:
                    self.peers.pop(writer, None)

            writer.close()

            try:
                await writer.wait_closed()
            except OSError:
                pass

    async def start(
        self,
        host="127.0.0.1",
        port=DEFAULT_PORT
    ):

        if self.server is not None:
            raise RuntimeError("Server already running")

        self.server = await asyncio.start_server(
            self.handle_peer,
            host,
            port
        )

        return self.server

    async def connect(
        self,
        host,
        port=DEFAULT_PORT
    ):

        reader, writer = await asyncio.wait_for(
            asyncio.open_connection(host, port),
            timeout=MESSAGE_TIMEOUT
        )

        await self.handle_peer(reader, writer)

    async def send_to_peer(
        self,
        writer,
        message_type,
        payload
    ):

        try:

            await self.send_message(
                writer,
                message_type,
                payload
            )

        except (
            ConnectionError,
            asyncio.TimeoutError,
            OSError
        ):

            writer.close()

    async def broadcast(
        self,
        message_type,
        payload,
        exclude=None
    ):

        if message_type not in {
            "block",
            "transaction",
            "network_checkpoint",
            "network_vote"
        }:
            raise ValueError("Invalid broadcast type")

        if message_type == "network_checkpoint":
            history = await asyncio.to_thread(
                self.node.get_network_finality_history
            )
            if payload not in history:
                # Certificates may be normalized by the chain; only relay
                # the verified, stored representation.
                raise ValueError("Checkpoint not stored")

        identifier = self.message_id(
            message_type,
            payload
        )

        async with self.lock:

            self.remember_message(identifier)

            writers = [
                writer
                for writer, status in self.peers.items()
                if status is not None
                and writer is not exclude
                and not writer.is_closing()
            ]

        if writers:

            await asyncio.gather(
                *[
                    self.send_to_peer(
                        writer,
                        message_type,
                        payload
                    )
                    for writer in writers
                ]
            )

    async def publish_transaction(self, transaction):

        return await self.accept_and_relay(
            None,
            "transaction",
            transaction
        )

    async def publish_network_checkpoint(self, certificate):

        return await self.accept_and_relay(
            None, "network_checkpoint", certificate
        )

    async def publish_network_vote(self, context, vote):
        return await self.accept_and_relay(
            None, "network_vote", {"context": context, "vote": vote}
        )

    async def mine_and_broadcast(self):

        block = await asyncio.to_thread(
            self.node.mine_block
        )

        if block is not None:

            await self.broadcast(
                "block",
                block
            )

        return block

    async def peer_count(self):

        async with self.lock:

            return sum(
                status is not None
                for status in self.peers.values()
            )

    async def stop(self):

        if self.server is not None:

            self.server.close()
            await self.server.wait_closed()
            self.server = None

        async with self.lock:
            writers = list(self.peers)

        for writer in writers:
            writer.close()

        for writer in writers:

            try:
                await writer.wait_closed()
            except OSError:
                pass
