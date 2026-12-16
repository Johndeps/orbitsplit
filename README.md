# OrbitSplit — transparent arisan / patungan on Stellar

Group savings circles (Indonesia's *arisan*, bill-splitting *patungan*) run on
trust and a treasurer's notebook. OrbitSplit makes every contribution publicly
verifiable on Stellar: each member gets an equal share (integer stroops, no
rounding loss), a SEP-7 payment URI carrying a member memo, and anyone can
re-check who has paid by reading Horizon — no account, no custody, no fees
beyond Stellar's own.

Built for **Stellar Hacks: Full Orbit** (submission window 14–29 Dec 2026).
DoraHacks submission: https://dorahacks.io/build/54899
Pure Python 3 standard library — nothing to install.

## Run it (one command each)

```bash
python3 orbitsplit.py status          # live check: Horizon testnet answers
python3 -m unittest -v                # 11 tests

# Plan a group: exact share, memo and SEP-7 URI per member
python3 orbitsplit.py plan \
  --name arisan-rt \
  --destination GDKXNQ56MGWHGB73VD5O7KG4XGAGDJUHDQ622O5LCJY64PYWIC6LXW7D \
  --target-xlm 30 --members ani,budi,citra

# Verify contributions live from Horizon testnet
python3 orbitsplit.py verify \
  --name arisan-rt \
  --destination GDKXNQ56MGWHGB73VD5O7KG4XGAGDJUHDQ622O5LCJY64PYWIC6LXW7D \
  --target-xlm 30 --members ani,budi,citra
```

`plan` prints each member's exact share, memo (`OS:arisan-rt:ani`, within
Stellar's 28-byte MEMO_TEXT limit) and a `web+stellar:pay?...` SEP-7 URI a
wallet can open. `verify` reads the destination's recent transactions and
payment operations from Horizon testnet and reports, per member: due, paid,
remaining, complete, and the transaction hashes that prove it. Only
successful native-XLM payments to the group destination with the member's
memo count.

## Live testnet demo (verified 16 Dec 2026)

Group `arisan-rt`, target 30 XLM, three members paying 10 XLM each to the
group destination
`GDKXNQ56MGWHGB73VD5O7KG4XGAGDJUHDQ622O5LCJY64PYWIC6LXW7D`
on Stellar **testnet** (Friendbot-funded throwaway accounts, no real funds).
Machine-readable copy: [`demo-evidence.json`](demo-evidence.json).

| Member | Memo | Amount | Transaction hash (Horizon testnet) |
|---|---|---|---|
| ani | `OS:arisan-rt:ani` | 10 XLM | [`acae782896f77c74a0baff064a7e3bc5e70e9e3f05dc957642b48cec8ed5eefe`](https://horizon-testnet.stellar.org/transactions/acae782896f77c74a0baff064a7e3bc5e70e9e3f05dc957642b48cec8ed5eefe) |
| budi | `OS:arisan-rt:budi` | 10 XLM | [`fc74d19211d35b6ee4ca54ea2e8da73d75b5d5f8744b730fe0f063fe889df2a7`](https://horizon-testnet.stellar.org/transactions/fc74d19211d35b6ee4ca54ea2e8da73d75b5d5f8744b730fe0f063fe889df2a7) |
| citra | `OS:arisan-rt:citra` | 10 XLM | [`fc0e1d30f02cd325241149738305e3487405c4af13adc22bb796bef30473c542`](https://horizon-testnet.stellar.org/transactions/fc0e1d30f02cd325241149738305e3487405c4af13adc22bb796bef30473c542) |

Ledgers 6275230–6275232. Running the `verify` command above against live
Horizon testnet returns, for each member: `paid_stroops: 100000000`,
`remaining_stroops: 0`, `complete: true`, with the matching tx hash.
Unit tests: **11/11 PASS** (`python3 -m unittest -v`).

## Design choices

- **Integer stroops everywhere** (1 XLM = 10,000,000 stroops): a 100 XLM pot
  split three ways is 33.3333334 + 33.3333333 + 33.3333333 — sums exactly.
- **StrKey validation** (base32 + version byte + CRC16-XModem) so a mistyped
  destination is rejected before anyone pays the wrong account.
- **No keys in the tool.** It never generates or stores secrets; members pay
  from their own wallets via SEP-7, the group account is theirs. No secret
  keys are in this repository.

## Honest status

Working and verified: split math, address validation, SEP-7 URIs, Horizon
testnet reads, contribution matching against the live demo above
(11/11 unit tests, live `verify` complete for all three members,
16 Dec 2026). This is a testnet demo with throwaway accounts; no real
funds were used. Mainnet use would point the same tool at a mainnet
destination and Horizon mainnet — not claimed as tested here.

## License

MIT — see LICENSE.
