---
name: iterative-analysis
description: Run a bounded hypothesis-and-evidence loop focused on findings that can change the marketing allocation.
---

# Iterative analysis

**Purpose / triggers:** Explore decision-relevant patterns after reconciliation, or investigate an anomaly revealed by metrics/audit.

**Required inputs:** Reconciled data, definitions, objective/constraints, initial campaign metrics.

**Steps:**
1. State a falsifiable business hypothesis, not a conclusion. Start with broad volume, efficiency and quality comparisons.
2. Execute targeted local Python; inspect actual outputs and compare with source counts. Challenge cohort maturity, attribution, outliers and alternative explanations.
3. Log evidence, source path and relevant records, metric/numerator/denominator, interpretation, uncertainty and next action. Separate observations from hypotheses and business-confirmed explanations.
4. Investigate only segments/campaigns/anomalies that could change the allocation. After each iteration explicitly ask whether more analysis could change the decision.
5. Stop when it cannot, at the stage deadline, or after two distinct unsuccessful fixes to the same check. Preserve failed checks rather than erasing them.

**Outputs:** `outputs/findings.md` with a numbered evidence loop and the three most consequential supported findings.

**Acceptance checks:** Each finding traces to executed evidence and sources; competing explanations and stop reason are recorded; no endless exploration.

**Failure behavior:** Mark unsupported findings unresolved and route data defects to integration. Never elevate a hypothesis to a fact to meet a deadline.

**Invocation:** "Run iterative-analysis; investigate only findings that could change the allocation."
