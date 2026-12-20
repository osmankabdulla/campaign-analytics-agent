---
name: tradeoff-evaluation
description: Compare feasible campaign allocations, marginal opportunity costs and decision-changing trade-offs under shared assumptions.
---

# Trade-off evaluation

**Purpose / triggers:** Challenge a candidate allocation before and after optimization.

**Required inputs:** Eligible campaigns, confirmed budget/bounds/commitments, forecast assumptions and validated metrics.

**Steps:**
1. Build a campaign matrix covering revenue efficiency, lead quality, sample reliability, scalability, time to close, concentration and strategic restrictions. Unknown context is unknown, not a low score.
2. Compare equal, historical-spend-proportional and highest-marginal-return-first allocations when feasible. Use identical budget, horizon, eligibility, constraints and forecast assumptions. Validate rounding and totals for every alternative.
3. Flag infeasible baselines; do not pretend an unconstrained equal split is a fair feasible competitor. If constructing a constrained adaptation, label its rule.
4. Quantify opportunity cost of shifting dollars using marginal expected returns, not just historical rankings. Explain why a lower historical ROAS campaign may merit funding (capacity, maturity, strategic eligibility or better marginal returns) only when supported or explicitly assumed.
5. Avoid arbitrary score weights/risk penalties. Label and justify any judgment-based diversification and its modeled revenue cost. Rank trade-offs and thresholds that could change the allocation.

**Outputs:** `outputs/tradeoffs.md` with decision matrix, comparable alternatives and ranked decision-changing trade-offs.

**Acceptance checks:** Alternatives share budget/horizon/model; infeasibility explicit; funded and zero-funded campaigns both explained.

**Failure behavior:** Report missing comparison evidence and do not invent a superior strategy or numerical opportunity cost.

**Invocation:** "Run tradeoff-evaluation and explain why this allocation beats feasible alternatives."
