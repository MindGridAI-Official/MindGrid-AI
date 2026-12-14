import copy
import threading
from types import MappingProxyType

from staking import (
    verify_vote, validate_quorum, voting_message, MINIMUM_STAKE,
    verify_network_vote, network_voting_message
)
from emission import MAX_SUPPLY
from wallet import valid_address


class MindGridVotePool:
    def __init__(self, height, round_number, active_stakes):
        if type(height) is not int or height < 1:
            raise ValueError('Invalid height')
        if type(round_number) is not int or round_number < 0:
            raise ValueError('Invalid round')
        if not isinstance(active_stakes, dict) or not active_stakes:
            raise ValueError('Invalid validator state')
        stakes = dict(active_stakes)
        for address, amount in stakes.items():
            if not valid_address(address):
                raise ValueError('Invalid validator')
            if type(amount) is not int or not MINIMUM_STAKE <= amount <= MAX_SUPPLY:
                raise ValueError('Invalid stake amount')
        self.total_stake = sum(stakes.values())
        if not 0 < self.total_stake <= MAX_SUPPLY:
            raise ValueError('Invalid total stake')
        self.active_stakes = MappingProxyType(stakes)
        self.height = height
        self.round_number = round_number
        self.lock = threading.RLock()
        self.votes = {}
        self.conflicts = {}

    def _message(self, block_hash):
        return voting_message(block_hash, self.height, self.round_number)

    def _verify(self, vote, block_hash):
        return verify_vote(vote, block_hash, self.height, self.round_number)

    def add_vote(self, block_hash, vote):
        vote = copy.deepcopy(vote)
        if not self._verify(vote, block_hash):
            raise ValueError('Invalid validator signature')
        address = vote['validator']
        with self.lock:
            if address not in self.active_stakes:
                raise ValueError('Inactive validator')
            previous = self.votes.get(address)
            if previous is not None:
                if previous['block_hash'] == block_hash:
                    return False
                if address not in self.conflicts:
                    self.conflicts[address] = {
                        'first': copy.deepcopy(previous),
                        'second': {'block_hash': block_hash, 'vote': vote}
                    }
                raise ValueError('Conflicting validator vote')
            self.votes[address] = {'block_hash': block_hash, 'vote': vote}
            return True

    def get_votes(self, block_hash):
        self._message(block_hash)
        with self.lock:
            return [copy.deepcopy(entry['vote']) for entry in self.votes.values()
                    if entry['block_hash'] == block_hash]

    def get_approved_stake(self, block_hash):
        with self.lock:
            return sum(self.active_stakes[v['validator']] for v in self.get_votes(block_hash))

    def has_quorum(self, block_hash):
        with self.lock:
            return validate_quorum(self.get_votes(block_hash), dict(self.active_stakes),
                                   block_hash, self.height, self.round_number)

    def get_certificate(self, block_hash):
        with self.lock:
            if not self.has_quorum(block_hash):
                raise ValueError('Quorum not reached')
            return {'height': self.height, 'round': self.round_number,
                    'block_hash': block_hash, 'votes': self.get_votes(block_hash)}

    def get_conflicts(self):
        with self.lock:
            return copy.deepcopy(self.conflicts)

    def get_status(self, block_hash):
        with self.lock:
            return {'height': self.height, 'round': self.round_number,
                    'block_hash': block_hash, 'total_validators': len(self.active_stakes),
                    'total_stake': self.total_stake,
                    'approved_stake': self.get_approved_stake(block_hash),
                    'required_stake': self.total_stake * 2 // 3 + 1,
                    'quorum': self.has_quorum(block_hash),
                    'conflicting_validators': len(self.conflicts)}


class MindGridNetworkVotePool(MindGridVotePool):
    """Collect network votes for a single consensus-derived context.

    The caller must obtain the context and validator set from validated chain
    state. This pool does not authorize signing or activate finality.
    """
    def __init__(self, height, round_number, active_stakes, previous_hash,
                 config_hash, validator_set_hash):
        super().__init__(height, round_number, active_stakes)
        self._context = (previous_hash, config_hash, validator_set_hash)
        self._message('0' * 64)

    def _message(self, block_hash):
        return network_voting_message(block_hash, self.height, self.round_number,
                                      *self._context)

    def _verify(self, vote, block_hash):
        return verify_network_vote(vote, block_hash, self.height, self.round_number,
                                   *self._context)

    def has_quorum(self, block_hash):
        with self.lock:
            votes = self.get_votes(block_hash)
            seen = set()
            approved = 0
            for vote in votes:
                if not self._verify(vote, block_hash):
                    raise ValueError('Invalid network vote')
                address = vote['validator']
                if address in seen or address not in self.active_stakes:
                    raise ValueError('Invalid validator membership')
                seen.add(address)
                approved += self.active_stakes[address]
            return approved * 3 > self.total_stake * 2

    def get_certificate(self, block_hash):
        # Return the signed vote bundle; the consensus layer must construct
        # and validate the final network certificate in its canonical format.
        with self.lock:
            bundle = super().get_certificate(block_hash)
            bundle['votes'].sort(key=lambda vote: vote['validator'])
            return bundle

    def add_vote_and_collect(self, block_hash, vote):
        with self.lock:
            added = self.add_vote(block_hash, vote)
            if added and self.has_quorum(block_hash):
                return self.get_certificate(block_hash)
            return None
