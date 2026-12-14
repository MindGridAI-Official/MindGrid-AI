import copy
import json
import sqlite3
import threading
from contextlib import closing

from wallet import NETWORK, valid_address
from staking import (voting_message, verify_vote, network_voting_message,
                     verify_network_vote)
from validator import sign_vote, _sign_network_vote


class MindGridVoteStorage:
    def __init__(self, path="validator_votes.db"):
        self.path = str(path)
        self.lock = threading.RLock()
        with closing(self._connect()) as db, db:
            db.execute('''CREATE TABLE IF NOT EXISTS validator_votes (
                network TEXT NOT NULL, validator TEXT NOT NULL,
                height INTEGER NOT NULL, round_number INTEGER NOT NULL,
                block_hash TEXT NOT NULL, vote TEXT NOT NULL,
                PRIMARY KEY(network, validator, height, round_number))''')
            db.execute('''CREATE TABLE IF NOT EXISTS network_votes (
                network TEXT NOT NULL, validator TEXT NOT NULL,
                height INTEGER NOT NULL, context TEXT NOT NULL,
                vote TEXT NOT NULL,
                PRIMARY KEY(network, validator, height))''')

    def _connect(self):
        db = sqlite3.connect(self.path, timeout=30)
        db.execute('PRAGMA synchronous=FULL')
        return db

    @staticmethod
    def validate_position(height, round_number):
        if type(height) is not int or not 1 <= height <= 2**63 - 1:
            raise ValueError('Invalid height')
        if type(round_number) is not int or round_number != 0:
            raise ValueError('Invalid round')

    def sign_and_store(self, wallet, block_hash, height, round_number):
        self.validate_position(height, round_number)
        voting_message(block_hash, height, round_number)
        address = wallet['address']
        if not valid_address(address) or wallet['network'] != NETWORK:
            raise ValueError('Invalid validator or network')
        with self.lock, closing(self._connect()) as db, db:
            db.execute('BEGIN IMMEDIATE')
            row = db.execute('''SELECT block_hash, vote FROM validator_votes
                WHERE network=? AND validator=? AND height=? AND round_number=?''',
                (NETWORK, address, height, round_number)).fetchone()
            if row is not None:
                if row[0] != block_hash:
                    raise ValueError('Conflicting vote prohibited')
                vote = json.loads(row[1])
                if not verify_vote(vote, block_hash, height, round_number) or vote['validator'] != address:
                    raise ValueError('Stored vote is invalid')
            else:
                vote = sign_vote(wallet, block_hash, height, round_number)
                db.execute('INSERT INTO validator_votes VALUES (?, ?, ?, ?, ?, ?)',
                    (NETWORK, address, height, round_number, block_hash, json.dumps(vote, sort_keys=True)))
            db.commit()
            return copy.deepcopy(vote)

    def get_vote(self, address, height, round_number):
        self.validate_position(height, round_number)
        if not valid_address(address):
            raise ValueError('Invalid validator')
        with self.lock, closing(self._connect()) as db:
            row = db.execute('''SELECT block_hash, vote FROM validator_votes
                WHERE network=? AND validator=? AND height=? AND round_number=?''',
                (NETWORK, address, height, round_number)).fetchone()
            if row is None:
                return None
            vote = json.loads(row[1])
            if not verify_vote(vote, row[0], height, round_number) or vote['validator'] != address:
                raise ValueError('Stored vote is invalid')
            return {'height': height, 'round': round_number, 'block_hash': row[0], 'vote': vote}

    def sign_and_store_network(self, wallet, block_hash, height, round_number,
                               previous_hash, config_hash, validator_set_hash):
        # Internal consensus caller must independently verify all context.
        self.validate_position(height, round_number)
        context = (block_hash, height, round_number, previous_hash, config_hash, validator_set_hash)
        network_voting_message(*context)
        encoded = json.dumps(context, separators=(',', ':'))
        address = wallet['address']
        if not valid_address(address) or wallet['network'] != NETWORK:
            raise ValueError('Invalid validator or network')
        with self.lock, closing(self._connect()) as db, db:
            db.execute('BEGIN IMMEDIATE')
            row = db.execute('''SELECT context, vote FROM network_votes
                WHERE network=? AND validator=? AND height=?''',
                (NETWORK, address, height)).fetchone()
            if row is not None:
                if row[0] != encoded:
                    raise ValueError('Conflicting network vote prohibited')
                vote = json.loads(row[1])
                if not verify_network_vote(vote, *context) or vote['validator'] != address:
                    raise ValueError('Stored network vote is invalid')
            else:
                vote = _sign_network_vote(wallet, *context)
                db.execute('INSERT INTO network_votes VALUES (?, ?, ?, ?, ?)',
                    (NETWORK, address, height, encoded, json.dumps(vote, sort_keys=True)))
            db.commit()
            return copy.deepcopy(vote)
