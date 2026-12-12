# EVM RPC Health Check

A zero-dependency command-line check for EVM RPC endpoints: chain ID, latest block and lag behind the best endpoint on the same chain, latency percentiles and error rate. It exits non-zero when an endpoint is unhealthy, so it drops straight into cron, CI or a monitoring script.

```
$ python3 evm_rpc_health.py --samples 8 https://ethereum-rpc.publicnode.com https://1rpc.io/eth https://eth.llamarpc.com https://base-rpc.publicnode.com
status   chain      block  lag     p50     p95   err  endpoint
OK           1   26614479    1  23.0ms  32.2ms    0%  https://ethereum-rpc.publicnode.com
OK           1   26614480    0 169.9ms 3914.1ms    0%  https://1rpc.io/eth
FAIL         -          -    -       -       -  100%  https://eth.llamarpc.com
         - no successful responses
         - error rate 100%
OK        8453   69460156    0  25.6ms  47.5ms    0%  https://base-rpc.publicnode.com
```

The median alone hides problems. In the run above, one endpoint has a fine p50 but a p95 near four seconds: one call in twenty stalls. That matters for any bot that reads state right before sending a transaction.

## Usage

```bash
python3 evm_rpc_health.py URL [URL ...]
python3 evm_rpc_health.py --samples 20 --max-lag 3 --max-p95 800 --chain-id 1 URL [URL ...]
python3 evm_rpc_health.py --json URL [URL ...]
```

| Option | Default | Meaning |
|---|---|---|
| `--samples` | 10 | `eth_blockNumber` calls per endpoint |
| `--max-lag` | 2 | blocks behind the best endpoint on the same chain before failing |
| `--max-p95` | off | fail when p95 latency exceeds this many ms |
| `--max-error-rate` | 0.1 | fail above this share of failed calls |
| `--chain-id` | off | fail endpoints reporting a different chain (1 Ethereum, 8453 Base, 42161 Arbitrum) |

Endpoints on different chains can be checked in one run; block lag is compared only within each chain. API keys in URL paths and query strings are redacted in the output. Endpoints are probed in parallel.

Python 3.9+ and nothing else.

## Tests

```bash
python3 -m unittest -v
```

## Beyond a health check

A production setup needs continuous scoring, automatic failover between providers, and alerting before users notice. [TierZero](https://tierzero.dev) builds that as client-owned infrastructure:

- [RPC benchmarking, health scoring and failover](https://tierzero.dev/services/solana-rpc-benchmark-failover)
- [Blockchain infrastructure and data pipelines](https://tierzero.dev/services/infra-data)
- [Trading bot support and maintenance](https://tierzero.dev/services/support-maintenance)

See also our [Solana RPC benchmark](https://github.com/TierZeroDevStudio/solana-rpc-benchmark).

Contact: info@tierzero.dev · [project form](https://tierzero.dev/contact)

## License

MIT
