"""Offline demo tools for chronological price replay."""
import argparse
import csv
import hashlib
import io
import json
import math
import random
from datetime import datetime, timedelta, timezone
from pathlib import Path


def generate(count, seed):
    if count < 3:
        raise ValueError("use at least three bars")
    rng = random.Random(seed)
    start = datetime(2025, 1, 1, tzinfo=timezone.utc)
    price = 100.0
    out = io.StringIO(newline="")
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(["timestamp", "close"])
    for i in range(count):
        price *= 1 + (0.002 if (i // 12) % 2 == 0 else -0.002) + rng.uniform(-0.006, 0.006)
        writer.writerow([(start + timedelta(hours=i)).isoformat(), f"{price:.6f}"])
    return out.getvalue()


def prices(raw):
    rows = csv.DictReader(io.StringIO(raw.decode("utf-8-sig"), newline=""))
    if rows.fieldnames != ["timestamp", "close"]:
        raise ValueError("CSV header must be timestamp,close")
    result, previous = [], None
    for row in rows:
        try:
            if None in row:
                raise ValueError("extra fields")
            stamp = datetime.fromisoformat(row["timestamp"].replace("Z", "+00:00"))
            close = float(row["close"])
            if stamp.utcoffset() is None or (previous is not None and stamp <= previous):
                raise ValueError("timestamps must have offsets and increase strictly")
            if not math.isfinite(close) or close <= 0:
                raise ValueError("close must be finite and positive")
        except (ValueError, TypeError, AttributeError) as exc:
            raise ValueError(f"CSV line {rows.line_num}: {exc}") from exc
        previous = stamp
        result.append(close)
    if len(result) < 3:
        raise ValueError("use at least three bars")
    return result


def replay(series, strategy, cost_bps):
    if strategy not in {"trend", "hold"}:
        raise ValueError("unknown strategy")
    if not math.isfinite(cost_bps) or not 0 <= cost_bps < 10000:
        raise ValueError("cost-bps must be in [0, 10000)")
    fee = cost_bps / 10000
    cash, qty, fills, peak, drawdown = 1.0, 0.0, 0, 1.0, 0.0
    equity = [1.0]
    for i, current in enumerate(series[1:], 1):
        # Only earlier closes inform the decision. Fill at close i.
        # Both strategies first qualify at i=2. Liquidate at the last close.
        want = 2 <= i < len(series) - 1 and (
            strategy == "hold" or series[i - 1] > series[i - 2]
        )
        if want and not qty:
            qty, cash = cash * (1 - fee) / current, 0.0
            fills += 1
        elif not want and qty:
            cash, qty = qty * current * (1 - fee), 0.0
            fills += 1
        value = cash + qty * current
        if not math.isfinite(value):
            raise ValueError("price range exceeds numeric limits")
        equity.append(value)
        peak = max(peak, value)
        drawdown = max(drawdown, 1 - value / peak)
    return {"strategy": strategy, "cost_bps": cost_bps, "bars": len(series),
            "fills": fills, "net_return_pct": 100 * (equity[-1] - 1),
            "max_drawdown_pct": 100 * drawdown, "equity": equity}


def predict(series, window):
    if not 1 <= window <= len(series) - 2:
        raise ValueError("window must leave at least one evaluable forecast")
    drift_errors, flat_errors = [], []
    for i in range(window, len(series) - 1):
        # Average past price change; no access to the target close until scoring.
        change = (series[i] - series[i - window]) / window
        observed_next = series[i + 1]
        forecast_next = max(0.0, series[i] + change)
        drift_errors.append(abs(forecast_next - observed_next))
        flat_errors.append(abs(series[i] - observed_next))
    n = len(drift_errors)
    return {"window": window, "forecasts": n,
            "drift_mae": math.fsum(drift_errors) / n,
            "flat_mae": math.fsum(flat_errors) / n}


def compare(left, right):
    for key in ("schema", "data_sha256", "cost_bps", "bars"):
        if key not in left or key not in right or left[key] != right[key]:
            raise ValueError(f"incomparable reports: {key}")
    if left["schema"] != "autosim-replay-v1":
        raise ValueError("unsupported report schema")
    return {"left": left["strategy"], "right": right["strategy"],
            "net_return_diff_pp": left["net_return_pct"] - right["net_return_pct"],
            "drawdown_diff_pp": left["max_drawdown_pct"] - right["max_drawdown_pct"],
            "fill_diff": left["fills"] - right["fills"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    gen = sub.add_parser("generate", help="generate synthetic CSV")
    gen.add_argument("--bars", type=int, default=120)
    gen.add_argument("--seed", type=int, default=42)
    rep = sub.add_parser("replay", help="simulate historical fills")
    rep.add_argument("csv", type=Path)
    rep.add_argument("--strategy", choices=["trend", "hold"], default="trend")
    rep.add_argument("--cost-bps", type=float, default=10)
    pred = sub.add_parser("predict", help="score one-step forecasts against a flat baseline")
    pred.add_argument("csv", type=Path)
    pred.add_argument("--window", type=int, default=5)
    comp = sub.add_parser("compare", help="compare two compatible replay reports")
    comp.add_argument("left", type=Path)
    comp.add_argument("right", type=Path)
    args = parser.parse_args()
    try:
        if args.command == "generate":
            print(generate(args.bars, args.seed), end="")
            return
        if args.command == "compare":
            report = compare(*(json.loads(p.read_bytes()) for p in (args.left, args.right)))
        else:
            raw = args.csv.read_bytes()
            series = prices(raw)
            if args.command == "replay":
                report = replay(series, args.strategy, args.cost_bps)
                report["schema"] = "autosim-replay-v1"
            else:
                report = predict(series, args.window)
            report["data_sha256"] = hashlib.sha256(raw).hexdigest()
        print(json.dumps(report, indent=2, allow_nan=False))
    except (OSError, ValueError, TypeError, KeyError, OverflowError) as exc:
        parser.exit(2, f"error: {exc}\n")


if __name__ == "__main__":
    main()
