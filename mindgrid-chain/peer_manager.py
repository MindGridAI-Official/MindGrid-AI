import asyncio
import logging
import random

from p2p import DEFAULT_PORT
from sync import MindGridSync


MIN_RECONNECT_DELAY = 2
MAX_RECONNECT_DELAY = 60
MAX_MANAGED_PEERS = 16
STABLE_CONNECTION_TIME = 60
SYNC_INTERVAL = 15
MAX_SYNC_ROUNDS = 10

logger = logging.getLogger("mindgrid.peers")


class MindGridPeerManager:

    def __init__(self, p2p):

        self.p2p = p2p
        self.sync = MindGridSync(p2p)
        self.tasks = {}
        self.running = False
        self.sync_results = {}

    def validate_peer(self, host, port):

        if not isinstance(host, str):
            raise ValueError("Invalid peer host")

        host = host.strip()

        if not host or len(host) > 253:
            raise ValueError("Invalid peer host")

        if any(char.isspace() for char in host):
            raise ValueError("Invalid peer host")

        if type(port) is not int:
            raise ValueError("Invalid peer port")

        if not 1 <= port <= 65535:
            raise ValueError("Invalid peer port")

        return host, port

    async def synchronize_peer(self, host, port):

        peer = (host, port)

        for _ in range(MAX_SYNC_ROUNDS):

            if not self.running:
                return

            result = await self.sync.synchronize(
                host,
                port
            )

            self.sync_results[peer] = dict(result)

            logger.info(
                "Peer synchronization %s:%s: %s",
                host,
                port,
                result
            )

            if result["status"] != "partial":
                return result

            await asyncio.sleep(0.1)

        return self.sync_results.get(peer)

    async def periodic_sync(self, host, port):

        while self.running:

            try:

                await self.synchronize_peer(
                    host,
                    port
                )

            except asyncio.CancelledError:
                raise

            except (
                ConnectionError,
                asyncio.TimeoutError,
                asyncio.IncompleteReadError,
                OSError,
                ValueError,
                TypeError,
                KeyError
            ) as error:

                logger.warning(
                    "Synchronization failed %s:%s: %s",
                    host,
                    port,
                    error
                )

            await asyncio.sleep(SYNC_INTERVAL)

    async def maintain_connection(self, host, port):

        delay = MIN_RECONNECT_DELAY
        loop = asyncio.get_running_loop()

        while self.running:

            started = loop.time()
            sync_task = None

            try:

                logger.info(
                    "Connecting to %s:%s",
                    host,
                    port
                )

                sync_task = asyncio.create_task(
                    self.periodic_sync(host, port)
                )

                await self.p2p.connect(
                    host,
                    port
                )

            except asyncio.CancelledError:
                raise

            except (
                ConnectionError,
                asyncio.TimeoutError,
                OSError,
                ValueError
            ) as error:

                logger.warning(
                    "Peer connection failed: %s:%s: %s",
                    host,
                    port,
                    error
                )

            finally:

                if sync_task is not None:

                    sync_task.cancel()

                    await asyncio.gather(
                        sync_task,
                        return_exceptions=True
                    )

            if not self.running:
                break

            if loop.time() - started >= STABLE_CONNECTION_TIME:
                delay = MIN_RECONNECT_DELAY

            wait_time = min(
                MAX_RECONNECT_DELAY,
                delay + random.uniform(0, delay * 0.2)
            )

            await asyncio.sleep(wait_time)

            delay = min(
                delay * 2,
                MAX_RECONNECT_DELAY
            )

    async def start(self):

        self.running = True

    async def add_peer(
        self,
        host,
        port=DEFAULT_PORT
    ):

        if not self.running:
            raise RuntimeError("Peer manager not running")

        peer = self.validate_peer(host, port)

        existing = self.tasks.get(peer)

        if existing is not None:

            if not existing.done():
                return False

            self.tasks.pop(peer, None)

        if len(self.tasks) >= MAX_MANAGED_PEERS:
            raise ValueError("Peer limit reached")

        self.tasks[peer] = asyncio.create_task(
            self.maintain_connection(*peer)
        )

        return True

    async def remove_peer(
        self,
        host,
        port=DEFAULT_PORT
    ):

        peer = self.validate_peer(host, port)

        task = self.tasks.pop(peer, None)

        if task is None:
            return False

        task.cancel()

        await asyncio.gather(
            task,
            return_exceptions=True
        )

        self.sync_results.pop(peer, None)

        return True

    def get_peers(self):

        return [
            {
                "host": host,
                "port": port,
                "task_running": not task.done(),
                "last_sync": dict(
                    self.sync_results.get(
                        (host, port),
                        {}
                    )
                )
            }
            for (host, port), task
            in self.tasks.items()
        ]

    async def get_status(self):

        return {
            "running": self.running,
            "managed_peers": len(self.tasks),
            "connected_peers": await self.p2p.peer_count(),
            "peers": self.get_peers()
        }

    async def stop(self):

        self.running = False

        tasks = list(self.tasks.values())

        self.tasks.clear()

        for task in tasks:
            task.cancel()

        if tasks:

            await asyncio.gather(
                *tasks,
                return_exceptions=True
            )

        self.sync_results.clear()
