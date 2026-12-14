import copy
import time
import threading

from chain import MindGridChain
from mempool import MindGridMempool
from miner import MindGridMiner
from wallet import NETWORK, valid_address
from consensus import PROTOCOL_VERSION
from fork_choice import cumulative_work
from stake_transaction import verify_stake_transaction
from finality_engine import MindGridFinalityEngine


class MindGridNode:
    def __init__(self, chain_path, mining_address=None):
        self.chain = MindGridChain(chain_path)
        self.mempool = MindGridMempool(self.chain)
        self.finality_engine = MindGridFinalityEngine(self.chain)
        self.lock = threading.RLock()
        self.started_at = int(time.time())
        self.miner = None
        if mining_address is not None:
            self.configure_miner(mining_address)

    def configure_miner(self, address):
        if not valid_address(address):
            raise ValueError('Invalid mining address')
        with self.lock:
            if self.miner is not None:
                self.miner.stop()
            self.miner = MindGridMiner(self.chain, address, self.mempool)

    def submit_transaction(self, transaction):
        return self.mempool.add_transaction(transaction)

    def submit_stake_transaction(self, transaction):
        if not verify_stake_transaction(transaction):
            raise ValueError('Invalid stake transaction')
        return self.mempool.add_transaction(transaction)

    def submit_block(self, block):
        block = copy.deepcopy(block)
        with self.chain.lock:
            block_hash = self.chain.add_block(block, int(time.time()))
            self.mempool.remove_confirmed(block['transactions'])
            return block_hash

    def submit_chain(self, candidate):
        candidate = copy.deepcopy(candidate)
        with self.chain.lock:
            decision = self.chain.replace_chain(candidate, int(time.time()))
            if not decision['replaced']:
                return decision
            confirmed = [
                tx for block in self.chain.chain[1:]
                for tx in block['transactions']
            ]
            confirmed_ids = {
                self.mempool.operation_id(tx)
                for tx in confirmed
            }
            self.mempool.remove_confirmed(confirmed)
            restored = 0
            rejected = 0
            for block in decision['orphaned_blocks']:
                for tx in block['transactions']:
                    try:
                        txid = self.mempool.operation_id(tx)
                        if txid in confirmed_ids:
                            continue
                        self.mempool.add_transaction(tx)
                        restored += 1
                    except (ValueError, TypeError, KeyError, OverflowError):
                        rejected += 1
            return {
                **decision,
                'restored_transactions': restored,
                'rejected_transactions': rejected
            }

    def mine_block(self):
        with self.lock:
            miner = self.miner
        if miner is None:
            raise ValueError('Miner not configured')
        return miner.mine_block()

    def stop_mining(self):
        with self.lock:
            if self.miner is not None:
                self.miner.stop()

    def submit_checkpoint(self, certificate):
        with self.chain.lock:
            return self.chain.accept_checkpoint(
                copy.deepcopy(certificate)
            )

    def get_checkpoint(self):
        with self.chain.lock:
            return copy.deepcopy(self.chain.get_checkpoint())

    def submit_network_checkpoint(self, certificate):
        with self.chain.lock:
            return self.chain.accept_network_checkpoint(
                copy.deepcopy(certificate)
            )

    def get_network_finality_history(self):
        return self.chain.get_network_finality_history()

    def get_network_vote_context(self):
        return self.finality_engine.get_context()

    def get_network_voting_status(self):
        return self.finality_engine.get_status()

    def submit_network_vote(self, context, vote):
        context = copy.deepcopy(context)
        vote = copy.deepcopy(vote)

        with self.chain.lock:
            result = self.finality_engine.submit_vote(
                context,
                vote
            )

            certificate = result['certificate']
            finalized = False

            if certificate is not None:
                finalized = self.chain.accept_network_checkpoint(
                    copy.deepcopy(certificate)
                )

            return {
                'added': result['added'],
                'finalized': finalized,
                'certificate': copy.deepcopy(certificate)
            }

    def get_balance(self, address):
        if not valid_address(address):
            raise ValueError('Invalid address')
        with self.chain.lock:
            return {
                'address': address,
                'confirmed': self.chain.get_balance(address),
                'pending': self.mempool.get_pending_balance(address),
                'nonce': self.chain.get_nonce(address),
                'pending_nonce': self.mempool.get_pending_nonce(address)
            }

    def get_stake(self, address):
        if not valid_address(address):
            raise ValueError('Invalid address')
        with self.chain.lock:
            state = self.chain.stake_state
            height = self.chain.get_height()
            entries = copy.deepcopy(
                state.unbonding.get(address, [])
            )
            active = state.get_active_stake(address)
            unbonding = sum(
                entry['amount'] for entry in entries
            )
            return {
                'address': address,
                'height': height,
                'active_stake': active,
                'pending_stake': self.mempool.get_pending_stake(address),
                'unbonding': unbonding,
                'total_locked': active + unbonding,
                'releasable': state.get_releasable(address, height),
                'unbonding_entries': entries
            }

    def get_validators(self):
        with self.chain.lock:
            return self.chain.stake_state.get_active_validators()

    def get_staking_status(self):
        with self.chain.lock:
            state = self.chain.stake_state
            return {
                'height': self.chain.get_height(),
                'active_validators': len(state.get_active_validators()),
                'total_active': state.get_total_active(),
                'total_unbonding': state.get_total_unbonding(),
                'total_locked': state.get_total_locked()
            }

    def get_block(self, height):
        if type(height) is not int or height < 0:
            raise ValueError('Invalid block height')
        with self.chain.lock:
            if height >= len(self.chain.chain):
                return None
            return copy.deepcopy(self.chain.chain[height])

    def get_blocks(self, start_height, limit=100):
        if type(start_height) is not int or start_height < 0:
            raise ValueError('Invalid start height')
        if type(limit) is not int or not 1 <= limit <= 100:
            raise ValueError('Invalid block limit')
        with self.chain.lock:
            return copy.deepcopy(
                self.chain.chain[start_height:start_height + limit]
            )

    def get_pending_transactions(self, limit=100):
        return self.mempool.get_transactions(limit)

    def get_emission_status(self):
        return self.chain.get_emission_status()

    def get_status(self):
        with self.chain.lock:
            return {
                'network': NETWORK,
                'protocol_version': PROTOCOL_VERSION,
                'height': self.chain.get_height(),
                'latest_hash': self.chain.chain[-1]['hash'],
                'genesis_hash': self.chain.chain[0]['hash'],
                'total_supply': self.chain.get_total_supply(),
                'cumulative_work': cumulative_work(self.chain.chain),
                'pending_transactions': self.mempool.size(),
                'uptime': int(time.time()) - self.started_at
            }

    def validate(self):
        return self.chain.validate_chain()
