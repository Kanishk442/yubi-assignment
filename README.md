# Yubi Engineering Campus Challenge — Problem 1: High-Precision Bond Pricing Engine

Deterministic, vectorized fixed-income valuation engine supporting complex term-sheet conventions, multi-standard day-count fractions, backward-anchored cash-flow schedules, analytical sensitivities, and institutional price elasticity of demand modeling.

## Repository Structure

```text
yubi-challenge-1/
├── README.md               # Execution instructions & system overview
├── SUBMISSION.md           # Technical engineering report (<= 800 words)
├── Dockerfile              # Reproducible Python 3.11 container definition
├── pyproject.toml          # Strictly pinned dependencies
├── Makefile                # Single-command execution entrypoint
├── src/bond_engine/        # Core modular pricing library
│   ├── conventions.py      # Day-count fractions & business-day roll rules
│   ├── models.py           # Strict Pydantic domain schemas & zero-curve interpolation
│   ├── schedule.py         # Backward-anchored schedule & amortization builder
│   └── engine.py           # Vectorized PV, Brent YTM/Z-spread solvers, Greeks & elasticity
├── tests/                  # Automated invariant & edge-case verification suite
│   └── test_invariants.py
├── data/                   # Sample corporate & sovereign bond portfolio
│   └── sample_portfolio.json
└── benchmarks/             # End-to-end valuation & latency percentile harness
    └── run_demo.py
```

## One-Command Execution

### Local Environment (Python 3.11+)
```bash
pip install -e ".[dev]" && make run
```

### Containerized Execution (Docker)
```bash
docker build -t yubi-bond-engine . && docker run --rm yubi-bond-engine
```
