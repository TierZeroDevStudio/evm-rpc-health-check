import unittest

import evm_rpc_health as h


def fake_caller(block_hex="0x10", chain_hex="0x1", fail_every=0):
    state = {"n": 0}

    def call(url, method):
        state["n"] += 1
        if fail_every and state["n"] % fail_every == 0:
            raise TimeoutError("timed out")
        return chain_hex if method == "eth_chainId" else block_hex
    return call


class HealthTest(unittest.TestCase):
    def test_probe_ok(self):
        r = h.probe("https://rpc.example/v2/abcdefghijklmnopqrstuvwxyz123", 5, fake_caller(), pause_s=0)
        self.assertEqual((r["chain_id"], r["latest_block"], r["error_rate"]), (1, 16, 0.0))
        self.assertNotIn("abcdefghijklmnopqrstuvwxyz", r["endpoint"])  # key redacted

    def test_lag_and_errors_fail(self):
        a = h.probe("a", 4, fake_caller("0x64"), pause_s=0)
        b = h.probe("b", 4, fake_caller("0x60", fail_every=2), pause_s=0)
        res = {r["endpoint"]: r for r in h.evaluate([a, b], max_lag=2, max_p95=None, max_error_rate=0.1)}
        self.assertTrue(res["a"]["healthy"])
        self.assertFalse(res["b"]["healthy"])
        self.assertEqual(res["b"]["block_lag"], 4)
        self.assertTrue(any("error rate" in x for x in res["b"]["reasons"]))

    def test_mixed_chains_lag_is_per_chain(self):
        eth = h.probe("eth", 2, fake_caller("0x10", chain_hex="0x1"), pause_s=0)
        base = h.probe("base", 2, fake_caller("0x99999", chain_hex="0x2105"), pause_s=0)
        res = h.evaluate([eth, base], 2, None, 0.1)
        self.assertTrue(all(r["healthy"] for r in res))
        self.assertEqual([r["block_lag"] for r in res], [0, 0])

    def test_expected_chain(self):
        base = h.probe("base", 2, fake_caller(chain_hex="0x2105"), pause_s=0)
        self.assertFalse(h.evaluate([base], 2, None, 0.1, expected_chain=1)[0]["healthy"])

    def test_percentile(self):
        self.assertEqual(h.percentile([1, 2, 3, 4, 100], 95), 100)
        self.assertIsNone(h.percentile([], 50))


if __name__ == "__main__":
    unittest.main()
