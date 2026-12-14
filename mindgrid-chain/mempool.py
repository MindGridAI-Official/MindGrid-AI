import copy
import threading

from wallet import canonical, transaction_id
from stake_transaction import stake_transaction_id


MAX_PENDING_TRANSACTIONS = 10000
MAX_TRANSACTION_BYTES = 32768


class MindGridMempool:

    def __init__(self, chain):
        self.chain = chain
        self.lock = threading.RLock()
        self.pending = {}

    @staticmethod
    def operation_id(tx):
        if isinstance(tx, dict):
            if tx.get("type") == "stake_transaction":
                return stake_transaction_id(tx)

        return transaction_id(tx)

    def _rebuild(self):

        balances = dict(self.chain.balances)
        nonces = dict(self.chain.nonces)
        stakes = self.chain.stake_state.clone()
        height = self.chain.get_height() + 1

        valid = {}

        for txid, tx in self.pending.items():

            try:
                self.chain.apply_operation(
                    tx,
                    balances,
                    nonces,
                    stakes,
                    height
                )

                valid[txid] = tx

            except (
                ValueError,
                TypeError,
                KeyError,
                OverflowError
            ):
                continue

        self.pending = valid

        return balances, nonces, stakes

    def add_transaction(self, transaction):

        tx = copy.deepcopy(transaction)

        if len(canonical(tx)) > MAX_TRANSACTION_BYTES:
            raise ValueError("Transaction too large")

        txid = self.operation_id(tx)

        with self.chain.lock, self.lock:

            balances, nonces, stakes = self._rebuild()

            if txid in self.pending:
                raise ValueError("Duplicate transaction")

            if len(self.pending) >= MAX_PENDING_TRANSACTIONS:
                raise ValueError("Mempool is full")

            self.chain.apply_operation(
                tx,
                balances,
                nonces,
                stakes,
                self.chain.get_height() + 1
            )

            self.pending[txid] = tx

            return txid

    def get_transactions(self, limit=100):

        if type(limit) is not int or not 1 <= limit <= 100:
            raise ValueError("Invalid transaction limit")

        with self.chain.lock, self.lock:

            self._rebuild()

            return copy.deepcopy(
                list(self.pending.values())[:limit]
            )

    def remove_confirmed(self, transactions):

        with self.chain.lock, self.lock:

            for tx in transactions:

                txid = self.operation_id(tx)

                self.pending.pop(txid, None)

            self._rebuild()

    def get_pending_balance(self, address):

        with self.chain.lock, self.lock:

            balances, _, _ = self._rebuild()

            return balances.get(address, 0)

    def get_pending_nonce(self, address):

        with self.chain.lock, self.lock:

            _, nonces, _ = self._rebuild()

            return nonces.get(address, 0)

    def get_pending_stake(self, address):

        with self.chain.lock, self.lock:

            _, _, stakes = self._rebuild()

            return stakes.get_active_stake(address)

    def get_pending_stake_state(self):

        with self.chain.lock, self.lock:

            _, _, stakes = self._rebuild()

            return stakes.snapshot()

    def get_transaction(self, txid):

        with self.chain.lock, self.lock:

            self._rebuild()

            return copy.deepcopy(
                self.pending.get(txid)
            )

    def size(self):

        with self.chain.lock, self.lock:

            self._rebuild()

            return len(self.pending)
