
import copy
import threading

from wallet import (
    canonical,
    verify_transaction,
    transaction_id
)


MAX_PENDING_TRANSACTIONS = 10000
MAX_TRANSACTION_BYTES = 32768


class MindGridMempool:

    def __init__(self, chain):

        self.chain = chain
        self.lock = threading.RLock()
        self.pending = {}

    def _rebuild(self):

        balances = dict(self.chain.balances)
        nonces = dict(self.chain.nonces)

        valid = {}

        for txid, tx in self.pending.items():

            try:

                self.chain.apply_transaction(
                    tx,
                    balances,
                    nonces
                )

                valid[txid] = tx

            except (ValueError, TypeError, KeyError):
                continue

        self.pending = valid

        return balances, nonces

    def add_transaction(self, transaction):

        tx = copy.deepcopy(transaction)

        if len(canonical(tx)) > MAX_TRANSACTION_BYTES:
            raise ValueError("Transaction too large")

        if not verify_transaction(tx):
            raise ValueError("Invalid transaction signature")

        txid = transaction_id(tx)

        with self.chain.lock, self.lock:

            balances, nonces = self._rebuild()

            if txid in self.pending:
                raise ValueError("Duplicate transaction")

            if len(self.pending) >= MAX_PENDING_TRANSACTIONS:
                raise ValueError("Mempool is full")

            self.chain.apply_transaction(
                tx,
                balances,
                nonces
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

                txid = transaction_id(tx)

                self.pending.pop(txid, None)

            self._rebuild()

    def get_pending_balance(self, address):

        with self.chain.lock, self.lock:

            balances, _ = self._rebuild()

            return balances.get(address, 0)

    def get_pending_nonce(self, address):

        with self.chain.lock, self.lock:

            _, nonces = self._rebuild()

            return nonces.get(address, 0)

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
