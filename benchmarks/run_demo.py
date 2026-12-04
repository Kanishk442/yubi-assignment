import json
import time
from datetime import date
from pathlib import Path
import numpy as np

from bond_engine import BondPricingEngine, BondSpec, MarketCurve


def main():
    data_path = Path(__file__).resolve().parent.parent / "data" / "sample_portfolio.json"
    raw = json.loads(data_path.read_text())

    curve = MarketCurve(
        valuation_date=date.fromisoformat(raw["valuation_date"]),
        tenors=raw["curve"]["tenors"],
        zero_rates=raw["curve"]["zero_rates"],
    )
    bonds = [BondSpec(**b) for b in raw["bonds"]]
    engine = BondPricingEngine()

    print("=" * 88)
    print("YUBI HIGH-PRECISION BOND PRICING & ELASTICITY ENGINE — EVALUATION OUTPUT")
    print("=" * 88)

    for b in bonds:
        res = engine.price_bond(b, curve)
        print(
            f"ISIN: {res.isin:<14} | Clean: {res.clean_price:9.4f} | Dirty: {res.dirty_price:9.4f} | "
            f"YTM: {res.ytm*100:6.3f}% | ModDur: {res.modified_duration:6.3f} | "
            f"DV01: {res.dv01:7.5f} | dQ/dP: {res.marginal_demand_delta:10.2f}"
        )

    # Throughput benchmark across 2,000 instrument evaluations
    n_iter = 2000
    latencies_us = []
    t0_total = time.perf_counter()
    for i in range(n_iter):
        b = bonds[i % len(bonds)]
        t0 = time.perf_counter()
        engine.price_bond(b, curve)
        latencies_us.append((time.perf_counter() - t0) * 1e6)
    elapsed = time.perf_counter() - t0_total

    arr = np.array(latencies_us)
    print("-" * 88)
    print(f"Benchmark ({n_iter} valuations in {elapsed:.3f}s | {n_iter/elapsed:,.0f} bonds/sec):")
    print(
        f"Latency Percentiles -> P50: {np.percentile(arr, 50):.1f} us | "
        f"P95: {np.percentile(arr, 95):.1f} us | P99: {np.percentile(arr, 99):.1f} us"
    )
    print("=" * 88)


if __name__ == "__main__":
    main()
