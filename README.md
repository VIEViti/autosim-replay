# AutoSim Replay

An independent, offline demo for reproducible replay and forecast comparisons.
It has no exchange connection, live execution, credentials, or private strategy code.

## Quick start (Python 3.11+, no packages required)

On Windows run these commands in Command Prompt (cmd.exe) or PowerShell 7+.

```sh
python autosim.py generate --bars 120 --seed 42 > sample.csv
python autosim.py replay sample.csv --strategy trend --cost-bps 10 > trend.json
python autosim.py replay sample.csv --strategy hold --cost-bps 10 > hold.json
python autosim.py compare trend.json hold.json
python autosim.py predict sample.csv --window 5
python -m unittest -v
```

- **Generate** creates synthetic hourly prices, not real market data.
- **Replay** uses an illustrative long-or-cash trend rule or a buy-and-hold
  baseline. A decision at close *i* uses closes through *i−1*. It fills at close
  *i*, charges the given cost on every fill, and liquidates on the last bar.
  Results include net return, maximum close-to-close drawdown and fill count.
- **Compare** requires the same input bytes, replay schema and cost assumptions.
  Reported differences are left minus right; returns and drawdown use percentage points.
- **Prediction demo** evaluates a fixed trailing-average price change against an
  unchanged-price forecast on the same one-step targets. MAE is in price units;
  lower is better. This measures error, not trading returns.

Input: CSV columns `timestamp,close`, strictly increasing ISO 8601 timestamps
with time-zone offsets, positive finite prices. Each row represents one period;
use evenly spaced data for comparable forecasting horizons. Use data you have
permission to use. For experiments, choose parameters before evaluation and
reserve an untouched later period. No slippage model beyond the configurable
flat cost, no leverage, and no claim of predictive power.
