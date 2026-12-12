
    def load(self):

        with self.lock:

            with self.path.open(
                "r",
                encoding="utf-8"
            ) as handle:
                payload = json.load(handle)

            if not isinstance(payload, dict):
                raise ValueError("Invalid storage")

            if set(payload) != {"network", "chain"}:
                raise ValueError("Invalid storage format")

            if payload["network"] != NETWORK:
                raise ValueError("Wrong network")

            blocks = copy.deepcopy(payload["chain"])

            balances, nonces, supply = self.replay(
                blocks
            )

            self.chain = blocks
            self.balances = balances
            self.nonces = nonces
            self.total_supply = supply
            self.reward_state = RewardState()

    def add_block(self, block, network_time):

        with self.lock:

            block = copy.deepcopy(block)

            self.validate_candidate(
                block,
                network_time
            )

            candidate = self.chain + [block]

            balances, nonces, supply = self.replay(
                candidate
            )

            previous_state = (
                self.chain,
                self.balances,
                self.nonces,
                self.total_supply
            )

            self.chain = candidate
            self.balances = balances
            self.nonces = nonces
            self.total_supply = supply

            try:
                self.save()

            except Exception:
                (
                    self.chain,
                    self.balances,
                    self.nonces,
                    self.total_supply
                ) = previous_state

                raise

            return block["hash"]
