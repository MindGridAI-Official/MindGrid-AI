from staking import MINIMUM_STAKE, UNBONDING_BLOCKS
from emission import MAX_SUPPLY
from wallet import valid_address


class MindGridStakeState:

    def __init__(self):
        self.active = {}
        self.unbonding = {}

    def validate_height(self, height):
        if type(height) is not int or height < 0:
            raise ValueError("Invalid block height")

    def validate_address(self, address):
        if not valid_address(address):
            raise ValueError("Invalid validator address")

    def validate_amount(self, amount):
        if type(amount) is not int:
            raise ValueError("Invalid amount")

        if not 0 < amount <= MAX_SUPPLY:
            raise ValueError("Amount out of range")

    def get_active_stake(self, address):
        self.validate_address(address)
        return self.active.get(address, 0)

    def get_active_validators(self):
        return dict(self.active)

    def get_total_active(self):
        return sum(self.active.values())

    def get_total_unbonding(self):
        return sum(
            entry["amount"]
            for entries in self.unbonding.values()
            for entry in entries
        )

    def get_total_locked(self):
        return (
            self.get_total_active()
            + self.get_total_unbonding()
        )

    def lock_stake(
        self,
        address,
        amount,
        available_balance
    ):
        self.validate_address(address)
        self.validate_amount(amount)

        if type(available_balance) is not int:
            raise ValueError("Invalid balance")

        if not 0 <= available_balance <= MAX_SUPPLY:
            raise ValueError("Invalid balance")

        if amount > available_balance:
            raise ValueError("Insufficient balance")

        current = self.get_active_stake(address)
        updated = current + amount

        if updated < MINIMUM_STAKE:
            raise ValueError("Minimum stake required")

        if self.get_total_locked() + amount > MAX_SUPPLY:
            raise ValueError("Stake supply exceeded")

        self.active[address] = updated

        return amount

    def request_unbonding(
        self,
        address,
        amount,
        height
    ):
        self.validate_address(address)
        self.validate_amount(amount)
        self.validate_height(height)

        current = self.get_active_stake(address)

        if amount > current:
            raise ValueError("Insufficient stake")

        remaining = current - amount

        if 0 < remaining < MINIMUM_STAKE:
            raise ValueError("Remaining stake below minimum")

        release_height = height + UNBONDING_BLOCKS

        if remaining:
            self.active[address] = remaining
        else:
            self.active.pop(address, None)

        entries = self.unbonding.setdefault(
            address, []
        )

        entries.append({
            "amount": amount,
            "release_height": release_height
        })

        return release_height

    def get_releasable(self, address, height):
        self.validate_address(address)
        self.validate_height(height)

        return sum(
            entry["amount"]
            for entry in self.unbonding.get(address, [])
            if entry["release_height"] <= height
        )

    def release_stake(self, address, height):
        self.validate_address(address)
        self.validate_height(height)

        amount = self.get_releasable(
            address, height
        )

        if amount == 0:
            raise ValueError("No releasable stake")

        remaining = [
            entry
            for entry in self.unbonding.get(address, [])
            if entry["release_height"] > height
        ]

        if remaining:
            self.unbonding[address] = remaining
        else:
            self.unbonding.pop(address, None)

        return amount

    def validate(self):

        for address, amount in self.active.items():
            self.validate_address(address)
            self.validate_amount(amount)

            if amount < MINIMUM_STAKE:
                raise ValueError("Invalid active stake")

        for address, entries in self.unbonding.items():

            self.validate_address(address)

            if not isinstance(entries, list) or not entries:
                raise ValueError("Invalid unbonding entries")

            for entry in entries:

                if not isinstance(entry, dict):
                    raise ValueError("Invalid entry")

                if set(entry) != {
                    "amount",
                    "release_height"
                }:
                    raise ValueError("Invalid entry fields")

                self.validate_amount(entry["amount"])

                self.validate_height(
                    entry["release_height"]
                )

                if entry["release_height"] < UNBONDING_BLOCKS:
                    raise ValueError("Invalid release height")

        if self.get_total_locked() > MAX_SUPPLY:
            raise ValueError("Stake supply exceeded")

        return True

    def snapshot(self):

        self.validate()

        return {
            "active": dict(self.active),
            "unbonding": {
                address: [
                    dict(entry)
                    for entry in entries
                ]
                for address, entries
                in self.unbonding.items()
            }
        }

    @classmethod
    def restore(cls, data):

        if not isinstance(data, dict):
            raise ValueError("Invalid stake state")

        if set(data) != {"active", "unbonding"}:
            raise ValueError("Invalid state fields")

        if not isinstance(data["active"], dict):
            raise ValueError("Invalid active state")

        if not isinstance(data["unbonding"], dict):
            raise ValueError("Invalid unbonding state")

        state = cls()

        state.active = dict(data["active"])

        for address, entries in data["unbonding"].items():

            if not isinstance(entries, list):
                raise ValueError("Invalid entries")

            state.unbonding[address] = []

            for entry in entries:

                if not isinstance(entry, dict):
                    raise ValueError("Invalid entry")

                state.unbonding[address].append(
                    dict(entry)
                )

        state.validate()

        return state

    def clone(self):
        return self.restore(self.snapshot())
