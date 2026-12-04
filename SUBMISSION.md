Submission Header: Problem 1 - High-Precision Bond Pricing Engine
Candidate Name: Kanishk Tomar
Institution & Roll Identifier: VIT Bhopal | 23BCE10588
GitHub Repository Link: https://github.com/Kanishk442/yubi-assignment
Target Commit Hash: 5852b39585239c5952fca32d69338242cc564592

## 1. Problem Definition
Institutional fixed-income platforms require deterministic valuation across heterogeneous debt instruments—ranging from sovereign bullet bonds to amortizing, callable, and irregular-stub corporate debentures. Small discrepancies in day-count conventions, business-day adjustments, or root-finding tolerances cause multi-basis-point pricing drift and settlement disputes. Furthermore, primary issuance and secondary desk quoting require quantifying **price elasticity of demand** to measure how institutional order-book notional responds to clean-price shifts[cite: 1].

## 2. Solution Approach with Usecase
From an institutional desk user's perspective, the workflow executes in four deterministic steps:
1. **Curve Ingestion:** Load an arbitrary tenor-indexed zero-coupon curve (`MarketCurve`).
2. **Term-Sheet Validation:** Parse bond specifications (`BondSpec`) enforcing strict schema invariants (positive notional, valid issue/maturity ordering, day-count, frequency, amortization, and call schedules).
3. **Schedule & Valuation:** Generate backward-anchored accrual periods, adjust payment dates for business-day conventions, discount cash flows via continuous zero rates, and invert clean prices for Yield-to-Maturity (YTM) and Z-spread.
4. **Risk & Demand Analytics:** Output Clean/Dirty prices, Accrued Interest, Macaulay/Modified Duration, Convexity, DV01, and iso-elastic demand sensitivity ($dQ/dP$).

**Decision Trade-off & Rationale:** We selected vectorized NumPy cash-flow evaluation paired with bounded Brent's method (`scipy.optimize.brentq`) over Newton-Raphson alone. While Newton-Raphson converges quadratically near the root, extreme distressed yields or zero-coupon edge cases can cause derivative overshoot; Brent's method guarantees bracketed convergence within `1e-12` tolerance in <12 iterations.

## 3. User Interface Design wherever applicable
The engine exposes a strongly typed Python SDK (`BondPricingEngine.price_bond` and `price_portfolio_batch`) alongside a CLI tabular valuation reporter (`benchmarks/run_demo.py`) outputting clean/dirty prices, YTM, Modified Duration, DV01, marginal demand delta ($dQ/dP$), and latency percentiles.

## 4. System Architecture & Technical Approach
* **Mathematical Formulation:**
  * Dirty Price: $P_{\text{dirty}} = \sum_{i=1}^{N} CF_i \cdot e^{-(r(t_i) + s) t_i}$ where $r(t_i)$ is piecewise-linearly interpolated from the zero curve and $s$ is the Z-spread.
  * Clean Price: $P_{\text{clean}} = P_{\text{dirty}} - AI$, where $AI = N_{\text{rem}} \cdot c \cdot \alpha(t_{\text{prev}}, t_{\text{settle}})$.
  * Price Elasticity of Demand: Modeling institutional demand via constant-elasticity curve $Q(P) = Q_0 (P / P_{\text{par}})^{-\epsilon}$, yielding marginal demand shift $\frac{dQ}{dP} = -\epsilon \frac{Q(P)}{P}$ and revenue sensitivity $\frac{d(P \cdot Q)}{dP} = Q(P)(1 - \epsilon)$.
* **Data Structures & Primitives:** Immutable Pydantic v2 models validate inputs at boundaries, while contiguous `float64` NumPy arrays execute dot-product discounting and analytical second-order convexity calculations without Python loop overhead inside solvers.

## 5. Invariants, Concurrency & Edge Conditions
* **Guaranteed Invariants:**
  1. Exact Dirty-Clean-Accrued parity: $|P_{\text{dirty}} - (P_{\text{clean}} + AI)| \le 10^{-8}$.
  2. Par-bond consistency: On coupon dates with $P_{\text{clean}} = 100$, $\text{YTM} \equiv c$.
  3. Z-spread round-trip invertibility within $10^{-4}$ bps.
  4. Principal conservation across amortizing schedules ($\sum \text{Principal}_i \equiv \text{Face Value}$).
* **Edge Cases Tested:** Leap-year boundary splits under `ACT/ACT_ISDA` (366 vs. 365 denominator), February end-of-month rollover under `30/360_US`, short front stubs, zero-coupon bonds, and callable price capping.

## 6. Empirical Benchmarks & Performance Metrics
* **Environment:** Python 3.11.9, NumPy 1.26.4, SciPy 1.13.0, Windows x86_64 single-threaded execution.
* **Results (2,000 full bond valuations including schedule generation, Brent YTM solve, Greeks, and elasticity):**
  * Throughput: 2,631 bonds/sec (0.760s total elapsed).
  * Latency: P50 = 351.3 $\mu$s, P95 = 687.8 $\mu$s, P99 = 912.2 $\mu$s.
  * Numerical Accuracy: Analytical Modified Duration and Convexity match central finite-difference revaluation within `1e-5` relative error.

## 7. Trade-Off Analysis & Scalability Limits
* **Trade-Off:** Pydantic validation and per-bond schedule construction prioritize auditability and arbitrary stub/amortization support over raw C++ array packing.
* **10x Scale Bottleneck & Remediation:** At 10x–100x throughput (e.g., real-time tick repricing across 50,000 ISINs), per-tick date arithmetic becomes the primary CPU bottleneck. Remediation: cache static cash-flow time vectors (`cf_times`) keyed by `(isin, settlement_date)` and pack homogeneous instruments into a 2D padded matrix `(N_bonds, Max_CFs)` evaluated via a single BLAS `gemv` call.

## 8. AI Assistance Audit Log (Mandatory)
* **Tools Utilized:** Gemini AI engineering assistant for boilerplate scaffolding, test fixture generation, and day-count edge-case verification[cite: 3].
* **Diagnosed AI Flaw & Fix:** During initial generation of `30/360_US` day-count logic in `conventions.py`, the AI omitted the ISDA/PSA February end-of-month rule (where `D1` is February 28/29 and `D2` is February 28/29, requiring `D2` to be adjusted to 30 *before* setting `D1` to 30). Without this check, `year_fraction(2025-02-28, 2025-03-31)` computed `31/360` instead of `30/360`. We diagnosed this via an explicit EOM unit test and corrected the conditional ordering in `year_fraction()`.
