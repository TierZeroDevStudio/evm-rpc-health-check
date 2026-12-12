#!/usr/bin/env python3
"""Compare EVM RPC endpoints: chain ID, block lag, latency percentiles and error rate.

Zero dependencies (Python 3.9+ standard library only). Exits non-zero when an
endpoint is unhealthy, so it works as a cron or CI check.

    python3 evm_rpc_health.py https://ethereum-rpc.publicnode.com https://1rpc.io/eth
    python3 evm_rpc_health.py --samples 20 --max-lag 3 --max-p95 800 URL [URL ...]
    python3 evm_rpc_health.py --json URL [URL ...]
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from typing import Callable

Caller = Callable[[str, str], str]


def rpc_call(url: str, method: str, timeout: float = 8) -> str:
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": []}).encode()
    req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json", "User-Agent": "evm-rpc-health-check"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        payload = json.load(resp)
    if "error" in payload:
        raise RuntimeError(payload["error"].get("message", "rpc error"))
    return payload["result"]


def redact(url: str) -> str:
    """Hide API keys in paths and query strings when printing endpoints."""
    p = urllib.parse.urlsplit(url)
    path = "/".join(seg if len(seg) < 20 else seg[:4] + "…" for seg in p.path.split("/"))
    return urllib.parse.urlunsplit((p.scheme, p.netloc, path, "", ""))


def percentile(values: list[float], pct: float) -> float | None:
    if not values:
        return None
    s = sorted(values)
    return s[min(len(s) - 1, int(round((len(s) - 1) * pct / 100)))]


def probe(url: str, samples: int, caller: Caller = rpc_call, pause_s: float = 0.2) -> dict:
    """Call eth_blockNumber `samples` times, eth_chainId once."""
    latencies, errors, blocks = [], [], []
    chain_id = None
    try:
        chain_id = int(caller(url, "eth_chainId"), 16)
    except Exception as e:  # noqa: BLE001 - report any transport or RPC failure
        errors.append(f"eth_chainId: {e}")
    for i in range(samples):
        t0 = time.perf_counter()
        try:
            blocks.append(int(caller(url, "eth_blockNumber"), 16))
            latencies.append((time.perf_counter() - t0) * 1000)
        except Exception as e:  # noqa: BLE001
            errors.append(str(e))
        if pause_s and i < samples - 1:
            time.sleep(pause_s)
    return {
        "endpoint": redact(url),
        "chain_id": chain_id,
        "latest_block": max(blocks) if blocks else None,
        "p50_ms": round(statistics.median(latencies), 1) if latencies else None,
        "p95_ms": round(percentile(latencies, 95), 1) if latencies else None,
        "error_rate": round(len(errors) / (samples + 1), 3),
        "errors": errors[:3],
    }


def evaluate(results: list[dict], max_lag: int, max_p95: float | None, max_error_rate: float,
             expected_chain: int | None = None) -> list[dict]:
    """Add block lag vs the best endpoint on the same chain and a healthy flag with reasons."""
    best_by_chain: dict[int, int] = {}
    for r in results:
        if r["chain_id"] is not None and r["latest_block"] is not None:
            best_by_chain[r["chain_id"]] = max(best_by_chain.get(r["chain_id"], 0), r["latest_block"])
    for r in results:
        reasons = []
        best = best_by_chain.get(r["chain_id"])
        r["block_lag"] = None if best is None or r["latest_block"] is None else best - r["latest_block"]
        if r["latest_block"] is None:
            reasons.append("no successful responses")
        elif r["block_lag"] is not None and r["block_lag"] > max_lag:
            reasons.append(f"{r['block_lag']} blocks behind the best endpoint on chain {r['chain_id']}")
        if expected_chain is not None and r["chain_id"] is not None and r["chain_id"] != expected_chain:
            reasons.append(f"chain ID {r['chain_id']}, expected {expected_chain}")
        if max_p95 is not None and r["p95_ms"] is not None and r["p95_ms"] > max_p95:
            reasons.append(f"p95 {r['p95_ms']} ms > {max_p95} ms")
        if r["error_rate"] > max_error_rate:
            reasons.append(f"error rate {r['error_rate']:.0%}")
        r["healthy"], r["reasons"] = not reasons, reasons
    return results


def render(results: list[dict]) -> str:
    lines = [f"{'status':7} {'chain':>6} {'block':>10} {'lag':>4} {'p50':>7} {'p95':>7} {'err':>5}  endpoint"]
    for r in results:
        fmt = lambda v, suf="": "-" if v is None else f"{v}{suf}"
        lines.append(f"{'OK' if r['healthy'] else 'FAIL':7} {fmt(r['chain_id']):>6} {fmt(r['latest_block']):>10} {fmt(r['block_lag']):>4} "
                     f"{fmt(r['p50_ms'], 'ms'):>7} {fmt(r['p95_ms'], 'ms'):>7} {r['error_rate']:>5.0%}  {r['endpoint']}")
        for why in r["reasons"]:
            lines.append(f"{'':9}- {why}")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("endpoints", nargs="+")
    p.add_argument("--samples", type=int, default=10, help="eth_blockNumber calls per endpoint")
    p.add_argument("--max-lag", type=int, default=2, help="blocks behind the best endpoint before failing")
    p.add_argument("--max-p95", type=float, help="fail when p95 latency exceeds this many ms")
    p.add_argument("--max-error-rate", type=float, default=0.1)
    p.add_argument("--chain-id", type=int, help="fail endpoints that report a different chain ID (1 = Ethereum, 8453 = Base)")
    p.add_argument("--json", action="store_true")
    a = p.parse_args(argv)
    with ThreadPoolExecutor(max_workers=min(8, len(a.endpoints))) as pool:
        results = list(pool.map(lambda u: probe(u, a.samples), a.endpoints))
    results = evaluate(results, a.max_lag, a.max_p95, a.max_error_rate, a.chain_id)
    print(json.dumps(results, indent=2) if a.json else render(results))
    return 0 if all(r["healthy"] for r in results) else 1


if __name__ == "__main__":
    sys.exit(main())
