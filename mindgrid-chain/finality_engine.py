"""Round-zero certificate collection; not a complete BFT protocol."""
import copy

from finality import prepare_network_certificate, MAX_CERTIFICATE_VOTES
from vote_pool import MindGridNetworkVotePool


class MindGridFinalityEngine:
    def __init__(self, chain):
        self.chain = chain
        self._context = None
        self._pool = None

    def _refresh(self):
        context = self.chain.get_network_vote_context()
        if context != self._context:
            self._pool = None
            self._context = None
            if context is not None:
                if len(context['active_stakes']) > MAX_CERTIFICATE_VOTES:
                    raise ValueError('Validator set exceeds certificate capacity')
                self._pool = MindGridNetworkVotePool(
                    context['height'], context['round'], context['active_stakes'],
                    context['previous_hash'], context['config_hash'],
                    context['validator_set_hash'])
                self._context = copy.deepcopy(context)
        return context

    def get_context(self):
        with self.chain.lock:
            return copy.deepcopy(self._refresh())

    def submit_vote(self, context, vote):
        """Collect a signed vote for the current canonical candidate only."""
        with self.chain.lock:
            current = self._refresh()
            if current is None or context != current:
                raise ValueError('Stale or invalid vote context')
            block_hash = current['block_hash']
            added = self._pool.add_vote(block_hash, vote)
            certificate = None
            if self._pool.has_quorum(block_hash):
                bundle = self._pool.get_certificate(block_hash)
                bundle.update({key: current[key] for key in (
                    'previous_hash', 'config_hash', 'validator_set_hash')})
                certificate = prepare_network_certificate(
                    bundle, current['active_stakes'], block_hash,
                    current['height'], current['previous_hash'], current['config_hash'])
                certificate = self.chain.verify_network_checkpoint(certificate)
            return {'added': added, 'certificate': copy.deepcopy(certificate)}

    def get_status(self):
        with self.chain.lock:
            context = self._refresh()
            if context is None:
                return None
            return self._pool.get_status(context['block_hash'])
