import copy
import json
import sqlite3
import threading

from wallet import NETWORK, valid_address
from staking import voting_message, verify_vote
from validator import sign_vote


class MindGridVoteStorage:

    def __init__(self, path="validator_votes.db"):

        self.path = str(path)
        self.lock = threading.RLock()

        with self._connect() as db:

            db.execute("""
                CREATE TABLE IF NOT EXISTS validator_votes (
                    network TEXT NOT NULL,
                    validator TEXT NOT NULL,
                    height INTEGER NOT NULL,
                    round_number INTEGER NOT NULL,
                    block_hash TEXT NOT NULL,
                    vote TEXT NOT NULL,

                    PRIMARY KEY (
                        network,
                        validator,
                        height,
                        round_number
                    )
                )
            """)

    def _connect(self):

        db = sqlite3.connect(
            self.path,
            timeout=30
        )

        db.execute("PRAGMA synchronous=FULL")

        return db

    @staticmethod
    def validate_position(height, round_number):

        if type(height) is not int:
            raise ValueError("Invalid height")

        if not 1 <= height <= 2**63 - 1:
            raise ValueError("Invalid height")

        if type(round_number) is not int:
            raise ValueError("Invalid round")

        if not 0 <= round_number <= 2**63 - 1:
            raise ValueError("Invalid round")

    def sign_and_store(
        self,
        wallet,
        block_hash,
        height,
        round_number
    ):

        self.validate_position(
            height,
            round_number
        )

        voting_message(
            block_hash,
            height,
            round_number
        )

        address = wallet["address"]

        if not valid_address(address):
            raise ValueError("Invalid validator")

        if wallet["network"] != NETWORK:
            raise ValueError("Invalid network")

        with self.lock:

            db = self._connect()

            try:

                db.execute("BEGIN IMMEDIATE")

                previous = db.execute("""
                    SELECT block_hash, vote
                    FROM validator_votes
                    WHERE network = ?
                    AND validator = ?
                    AND height = ?
                    AND round_number = ?
                """, (
                    NETWORK,
                    address,
                    height,
                    round_number
                )).fetchone()

                if previous is not None:

                    if previous[0] != block_hash:
                        raise ValueError(
                            "Conflicting vote prohibited"
                        )

                    vote = json.loads(previous[1])

                    if not verify_vote(
                        vote,
                        block_hash,
                        height,
                        round_number
                    ):
                        raise ValueError(
                            "Stored vote is invalid"
                        )

                    if vote["validator"] != address:
                        raise ValueError(
                            "Stored validator mismatch"
                        )

                    db.commit()

                    return copy.deepcopy(vote)

                vote = sign_vote(
                    wallet,
                    block_hash,
                    height,
                    round_number
                )

                db.execute("""
                    INSERT INTO validator_votes (
                        network,
                        validator,
                        height,
                        round_number,
                        block_hash,
                        vote
                    )
                    VALUES (?, ?, ?, ?, ?, ?)
                """, (
                    NETWORK,
                    address,
                    height,
                    round_number,
                    block_hash,
                    json.dumps(
                        vote,
                        sort_keys=True
                    )
                ))

                db.commit()

                return copy.deepcopy(vote)

            except Exception:

                db.rollback()
                raise

            finally:

                db.close()

    def get_vote(
        self,
        address,
        height,
        round_number
    ):

        self.validate_position(
            height,
            round_number
        )

        if not valid_address(address):
            raise ValueError("Invalid validator")

        with self.lock:

            db = self._connect()

            try:

                row = db.execute("""
                    SELECT block_hash, vote
                    FROM validator_votes
                    WHERE network = ?
                    AND validator = ?
                    AND height = ?
                    AND round_number = ?
                """, (
                    NETWORK,
                    address,
                    height,
                    round_number
                )).fetchone()

                if row is None:
                    return None

                vote = json.loads(row[1])

                if not verify_vote(
                    vote,
                    row[0],
                    height,
                    round_number
                ):
                    raise ValueError(
                        "Stored vote is invalid"
                    )

                if vote["validator"] != address:
                    raise ValueError(
                        "Stored validator mismatch"
                    )

                return {
                    "height": height,
                    "round": round_number,
                    "block_hash": row[0],
                    "vote": vote
                }

            finally:

                db.close()
