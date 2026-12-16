import unittest
import urllib.parse

from orbitsplit import (
    Group,
    contributions_from_records,
    encode_account_id,
    is_valid_account_id,
    split_pot,
    stroops_to_xlm,
    xlm_to_stroops,
)

DEST = encode_account_id(bytes(range(32)))


class TestStrKey(unittest.TestCase):
    def test_roundtrip_valid(self):
        self.assertTrue(DEST.startswith("G"))
        self.assertEqual(len(DEST), 56)
        self.assertTrue(is_valid_account_id(DEST))

    def test_tampered_checksum_rejected(self):
        bad = DEST[:-1] + ("A" if DEST[-1] != "A" else "B")
        self.assertFalse(is_valid_account_id(bad))

    def test_garbage_rejected(self):
        for bad in ["", "G123", "S" + DEST[1:], DEST.lower(), None]:
            self.assertFalse(is_valid_account_id(bad))


class TestMoney(unittest.TestCase):
    def test_parse_and_format(self):
        self.assertEqual(xlm_to_stroops("1"), 10_000_000)
        self.assertEqual(xlm_to_stroops("0.0000001"), 1)
        self.assertEqual(xlm_to_stroops("12.5"), 125_000_000)
        self.assertEqual(stroops_to_xlm(125_000_000), "12.5")
        self.assertEqual(stroops_to_xlm(1), "0.0000001")

    def test_parse_rejects_bad(self):
        for bad in ["-1", "1.00000001", "abc", "1.2.3", ""]:
            with self.assertRaises(ValueError):
                xlm_to_stroops(bad)

    def test_split_invariant(self):
        shares = split_pot(100, ["a", "b", "c"])
        self.assertEqual(sum(shares.values()), 100)
        self.assertEqual(shares, {"a": 34, "b": 33, "c": 33})

    def test_split_rejects_duplicates(self):
        with self.assertRaises(ValueError):
            split_pot(100, ["a", "a"])


class TestGroup(unittest.TestCase):
    def setUp(self):
        self.group = Group("arisan-rt", DEST, ["ani", "budi", "citra"],
                           xlm_to_stroops("30"))

    def test_memo_within_limit(self):
        self.assertEqual(self.group.memo_for("ani"), "OS:arisan-rt:ani")
        self.assertLessEqual(len(self.group.memo_for("citra").encode()), 28)

    def test_payment_uri_is_sep7_testnet(self):
        uri = self.group.payment_uri("ani")
        self.assertTrue(uri.startswith("web+stellar:pay?"))
        q = urllib.parse.parse_qs(urllib.parse.urlparse(uri).query)
        self.assertEqual(q["destination"], [DEST])
        self.assertEqual(q["amount"], ["10"])
        self.assertEqual(q["memo"], ["OS:arisan-rt:ani"])
        self.assertIn("Test SDF Network", q["network_passphrase"][0])

    def test_invalid_destination_rejected(self):
        with self.assertRaises(ValueError):
            Group("x", "Ginvalid", ["a"], 100)


class TestVerification(unittest.TestCase):
    def setUp(self):
        self.group = Group("arisan-rt", DEST, ["ani", "budi"],
                           xlm_to_stroops("20"))

    def test_counts_only_matching_successful_native_payments(self):
        records = [
            {"hash": "h1", "successful": True, "memo": "OS:arisan-rt:ani",
             "payments": [{"to": DEST, "asset_type": "native",
                           "amount_stroops": xlm_to_stroops("10")}]},
            {"hash": "h2", "successful": False, "memo": "OS:arisan-rt:budi",
             "payments": [{"to": DEST, "asset_type": "native",
                           "amount_stroops": xlm_to_stroops("10")}]},
            {"hash": "h3", "successful": True, "memo": "OS:arisan-rt:budi",
             "payments": [{"to": DEST, "asset_type": "credit_alphanum4",
                           "amount_stroops": xlm_to_stroops("10")},
                          {"to": DEST, "asset_type": "native",
                           "amount_stroops": xlm_to_stroops("4")}]},
            {"hash": "h4", "successful": True, "memo": "unrelated",
             "payments": [{"to": DEST, "asset_type": "native",
                           "amount_stroops": xlm_to_stroops("99")}]},
        ]
        report = contributions_from_records(self.group, records)
        self.assertTrue(report["ani"]["complete"])
        self.assertEqual(report["ani"]["tx_hashes"], ["h1"])
        self.assertFalse(report["budi"]["complete"])
        self.assertEqual(report["budi"]["paid_stroops"], xlm_to_stroops("4"))
        self.assertEqual(report["budi"]["remaining_stroops"], xlm_to_stroops("6"))


if __name__ == "__main__":
    unittest.main()
