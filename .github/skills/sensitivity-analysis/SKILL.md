---
name: sensitivity-analysis
description: Stress-test fixed and re-optimized campaign allocations, quantify revenue at risk and identify ranking-reversal thresholds.
---

# Sensitivity analysis

**Purpose / triggers:** Test recommendation robustness before finalization and after a pivotal assumption changes.

**Required inputs:** Validated base allocation, forecast assumptions, bounds/eligibility/horizon and sourced plausible scenario inputs.

**Steps:**
1. Vary CPL, lead-to-win probability, deal size, capacity and attribution where applicable; include campaign-specific downside, not just uniform multipliers.
2. Label each input observed, business-confirmed or assumed. Remove a large won-deal outlier where records permit, recompute metrics and explain sample/cohort limitations.
3. Evaluate both revenue from the original fixed allocation and a newly optimized allocation under each scenario, using identical scenario assumptions. A capacity reduction can render the fixed allocation infeasible: flag it rather than valuing it as feasible.
4. Report revenue at risk versus base and ranking reversals/break-even marginal returns; quantify whether and why allocation dollars change.
5. Explain scenario limitations. Arbitrary downside cases are not confidence intervals or statistical certainty.

**Outputs:** `outputs/scenarios.csv` plus a concise robustness summary with fixed/re-optimized allocations and feasibility flags.

**Acceptance checks:** A stable-ranking synthetic scenario and a ranking-reversal case; changes in capacity checked; fixed and re-optimized values separately traceable.

**Failure behavior:** Invalid or infeasible scenarios are flagged; missing evidence prevents outlier tests and is disclosed. Never invent scenario probabilities.

**Invocation:** "Run sensitivity-analysis with fixed and re-optimized outcomes and break-even thresholds."
