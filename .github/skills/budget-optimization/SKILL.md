---
name: budget-optimization
description: Optimize exact whole-dollar incremental allocations under confirmed eligibility and bounds, and validate feasibility before and after solving.
---

# Budget optimization

**Purpose / triggers:** Choose a defensible exact allocation from explicit marginal-revenue assumptions.

**Required inputs:** Confirmed whole-dollar discretionary budget, every eligible campaign, minimum/maximum incremental spend, commitments/capacity, explicit marginal revenue per dollar and units/horizon.

**Steps:**
1. Check feasibility before solving: nonnegative integer dollars, min <= max, sum(min) <= budget <= sum(max), eligibility, increments and any cross-campaign/sales constraints. Convert total-spend capacity to incremental bounds after committed spending; do not subtract commitments from the discretionary budget twice.
2. For constant returns and simple bounds use `scripts/campaign_tools.py`'s ranked greedy optimizer: fund minima, then descending assumed marginal return with deterministic ties. Do not call it a general solver.
3. Additional linear constraints require an actual verified linear-programming formulation/tool; if unavailable, report unsupported constraints and do not silently ignore them. Dollar-integrality must be validated, not assumed after rounding an LP. Use piecewise marginal returns only with evidence or a labeled scenario.
4. Recheck every bound/constraint, exact whole-dollar total and eligible campaign coverage, including zero allocations. Compare feasible baselines under the same model.
5. Explain every campaign's allocation and expected attributed revenue. Separate model-optimal output from judgment-based diversification and quantify the modeled cost of overrides.

**Outputs:** `outputs/allocation.csv` with every eligible campaign, exact incremental dollars, expected attributed revenue and rationale; solver assumptions in decision log.

**Acceptance checks:** Synthetic infeasible caps, minimum spends, deterministic tied returns and exact totals tested; no overspend; zero allocations included.

**Failure behavior:** Infeasible/unsupported constraints or invalid inputs fail visibly. Ask for a business decision if budget cannot be spent feasibly; never relax constraints silently.

**Invocation:** "Run budget-optimization for the confirmed budget and validate every constraint."
