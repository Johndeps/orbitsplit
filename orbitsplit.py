#!/usr/bin/env python3
"""OrbitSplit — transparent group savings (arisan/patungan) on Stellar testnet.

Pure Python standard library. No keys are generated or stored by this tool:
it builds SEP-7 payment requests for a destination account the group already
controls, and verifies contributions by reading Stellar Horizon (testnet)
transactions + payment operations, matching each payment's memo to a member.

Money is handled in stroops (1 XLM = 10_000_000 stroops) as integers, so
splits never lose or invent value to floating-point rounding.
"""
from __future__ import annotations

import argparse
import base64
import json
import sys
import urllib.parse
import urllib.request
from dataclasses import dataclass

STROOPS_PER_XLM = 10_000_000
HORIZON_TESTNET = "https://horizon-testnet.stellar.org"
TESTNET_PASSPHRASE = "Test SDF Network ; September 2015"
ACCOUNT_VERSION_BYTE = 0x30  # StrKey version for account ids ("G...")


# ---------------------------------------------------------------- StrKey ---
def _crc16_xmodem(data: bytes) -> int:
    crc = 0
    for byte in data:
        crc ^= byte << 8
        for _ in range(8):
            crc = ((crc << 1) ^ 0x1021) & 0xFFFF if crc & 0x8000 else (crc << 1) & 0xFFFF
    return crc


def encode_account_id(raw32: bytes) -> str:
    """Encode 32 raw bytes as a Stellar account StrKey (for tests/demo)."""
    if len(raw32) != 32:
        raise ValueError("account id payload must be 32 bytes")
    body = bytes([ACCOUNT_VERSION_BYTE]) + raw32
    checksum = _crc16_xmodem(body).to_bytes(2, "little")
    return base64.b32encode(body + checksum).decode().rstrip("=")


def is_valid_account_id(address: str) -> bool:
    """Validate a Stellar 'G...' address: base32, version byte, CRC16."""
    if not isinstance(address, str) or len(address) != 56 or not address.startswith("G"):
        return False
    try:
        decoded = base64.b32decode(address + "=" * (-len(address) % 8))
    except Exception:
        return False
    if len(decoded) != 35 or decoded[0] != ACCOUNT_VERSION_BYTE:
        return False
    body, checksum = decoded[:-2], decoded[-2:]
    return _crc16_xmodem(body).to_bytes(2, "little") == checksum


# ------------------------------------------------------------------ money ---
def xlm_to_stroops(text: str) -> int:
    """Parse an XLM decimal string (max 7 dp) into integer stroops."""
    text = text.strip()
    if not text or text.startswith("-"):
        raise ValueError(f"invalid amount: {text!r}")
    whole, dot, frac = text.partition(".")
    if not whole.isdigit() or (dot and (not frac.isdigit() or len(frac) > 7)):
        raise ValueError(f"invalid amount: {text!r}")
    return int(whole) * STROOPS_PER_XLM + int((frac + "0000000")[:7] or 0)


def stroops_to_xlm(stroops: int) -> str:
    whole, frac = divmod(stroops, STROOPS_PER_XLM)
    return f"{whole}.{frac:07d}".rstrip("0").rstrip(".") or "0"


def split_pot(total_stroops: int, members: list[str]) -> dict[str, int]:
    """Split a pot equally; remainder stroops go one each to early members.

    Invariant: sum(shares) == total_stroops, shares differ by at most 1.
    """
    if total_stroops <= 0:
        raise ValueError("pot must be positive")
    if not members or len(set(members)) != len(members):
        raise ValueError("members must be non-empty and unique")
    base, remainder = divmod(total_stroops, len(members))
    return {m: base + (1 if i < remainder else 0) for i, m in enumerate(members)}


# ------------------------------------------------------------------ group ---
@dataclass
class Group:
    name: str
    destination: str  # Stellar account the group controls (testnet)
    members: list[str]
    target_stroops: int

    def __post_init__(self) -> None:
        if not is_valid_account_id(self.destination):
            raise ValueError("destination is not a valid Stellar account id")
        if len(self.name) > 12:
            raise ValueError("group name max 12 chars (memo budget)")

    def memo_for(self, member: str) -> str:
        memo = f"OS:{self.name}:{member}"
        if len(memo.encode()) > 28:  # Stellar MEMO_TEXT limit
            raise ValueError(f"memo too long (>28 bytes): {memo}")
        return memo

    def shares(self) -> dict[str, int]:
        return split_pot(self.target_stroops, self.members)

    def payment_uri(self, member: str) -> str:
        """SEP-7 pay URI a member's wallet can open to contribute."""
        params = {
            "destination": self.destination,
            "amount": stroops_to_xlm(self.shares()[member]),
            "memo": self.memo_for(member),
            "memo_type": "MEMO_TEXT",
            "network_passphrase": TESTNET_PASSPHRASE,
            "msg": f"OrbitSplit {self.name} share for {member}",
        }
        return "web+stellar:pay?" + urllib.parse.urlencode(params)


# ------------------------------------------------------------- verification ---
def contributions_from_records(
    group: Group, records: list[dict]
) -> dict[str, dict]:
    """Match Horizon-shaped records to members by memo.

    Each record: {"hash", "successful", "memo", "payments":
                  [{"to", "amount_stroops", "asset_type"}]}
    Only successful native payments to the group destination count.
    """
    paid = {m: 0 for m in group.members}
    hashes: dict[str, list[str]] = {m: [] for m in group.members}
    memo_to_member = {group.memo_for(m): m for m in group.members}
    for rec in records:
        member = memo_to_member.get(rec.get("memo") or "")
        if member is None or not rec.get("successful", True):
            continue
        for pay in rec.get("payments", []):
            if pay.get("to") == group.destination and pay.get("asset_type") == "native":
                paid[member] += int(pay["amount_stroops"])
                hashes[member].append(rec["hash"])
    shares = group.shares()
    return {
        m: {
            "due_stroops": shares[m],
            "paid_stroops": paid[m],
            "remaining_stroops": max(shares[m] - paid[m], 0),
            "complete": paid[m] >= shares[m],
            "tx_hashes": hashes[m],
        }
        for m in group.members
    }


def _get_json(url: str, timeout: float = 15.0) -> dict:
    req = urllib.request.Request(url, headers={"Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310 (fixed Horizon host)
        return json.load(resp)


def fetch_contribution_records(
    destination: str, horizon: str = HORIZON_TESTNET, limit: int = 50
) -> list[dict]:
    """Read recent transactions for the destination from Horizon testnet."""
    tx_url = (
        f"{horizon}/accounts/{destination}/transactions"
        f"?limit={limit}&order=desc&include_failed=false"
    )
    records = []
    for tx in _get_json(tx_url)["_embedded"]["records"]:
        ops = _get_json(f"{horizon}/transactions/{tx['hash']}/operations?limit=100")
        payments = [
            {
                "to": op.get("to"),
                "asset_type": op.get("asset_type"),
                "amount_stroops": xlm_to_stroops(op["amount"]),
            }
            for op in ops["_embedded"]["records"]
            if op.get("type") == "payment"
        ]
        records.append(
            {
                "hash": tx["hash"],
                "successful": tx.get("successful", True),
                "memo": tx.get("memo"),
                "payments": payments,
            }
        )
    return records


def horizon_status(horizon: str = HORIZON_TESTNET) -> dict:
    """Live check that Horizon testnet answers (used by `status` command)."""
    root = _get_json(horizon + "/")
    return {"horizon": horizon, "core_version": root.get("core_version"),
            "network_passphrase": root.get("network_passphrase")}


# -------------------------------------------------------------------- CLI ---
def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("status", help="check live Horizon testnet")
    p = sub.add_parser("plan", help="show shares + SEP-7 payment URIs")
    p.add_argument("--name", required=True)
    p.add_argument("--destination", required=True)
    p.add_argument("--target-xlm", required=True)
    p.add_argument("--members", required=True, help="comma-separated names")
    p = sub.add_parser("verify", help="verify contributions on Horizon testnet")
    p.add_argument("--name", required=True)
    p.add_argument("--destination", required=True)
    p.add_argument("--target-xlm", required=True)
    p.add_argument("--members", required=True)
    args = parser.parse_args(argv)

    if args.cmd == "status":
        print(json.dumps(horizon_status(), indent=2))
        return 0

    group = Group(
        name=args.name,
        destination=args.destination,
        members=[m.strip() for m in args.members.split(",") if m.strip()],
        target_stroops=xlm_to_stroops(args.target_xlm),
    )
    if args.cmd == "plan":
        for member, share in group.shares().items():
            print(f"{member}: {stroops_to_xlm(share)} XLM  memo={group.memo_for(member)}")
            print(f"  {group.payment_uri(member)}")
        return 0
    if args.cmd == "verify":
        report = contributions_from_records(
            group, fetch_contribution_records(group.destination)
        )
        print(json.dumps(report, indent=2))
        return 0 if all(r["complete"] for r in report.values()) else 1
    return 2


if __name__ == "__main__":
    sys.exit(main())
