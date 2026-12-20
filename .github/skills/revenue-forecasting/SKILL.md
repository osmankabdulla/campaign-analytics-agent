---
name: revenue-forecasting
description: Build reproducible attributed-revenue scenarios from explicit funnel assumptions while separating pipeline, new spend and causal incrementality.
---

# Revenue forecasting

**Purpose / triggers:** Translate validated metrics into decision scenarios, not promises.

**Required inputs:** Supported campaign metrics, horizon/cohort maturity, new discretionary spend, pipeline separately, sourced forecast assumptions.

**Steps:**
1. When one win per converted lead is appropriate, use spend / CPL x lead-to-win probability x average won deal value. Otherwise model expected revenue per lead or expected deals per lead explicitly; never silently cap multiple deals to one.
2. Cross-check implied historical revenue/spend against observed ROAS at compatible grain/cohort. Explain differences rather than forcing agreement.
3. Separate existing pipeline forecasts from revenue associated with new spend. Apply historical close rates to pipeline only with justified cohort/stage/horizon comparability.
4. Record conservative, base and optimistic CPL, probability, deal size, lag, capacity and marginal-return assumptions with source and classification (observed, business-confirmed, assumed).
5. Flag missing dates, immature cohorts, large-deal dependence, attribution and scaling limitations. Historical average is not established marginal return; observational attribution is not causal incrementality.

**Outputs:** `outputs/forecast_assumptions.csv` and reproducible scenario calculations with units/horizon and assumption provenance.

**Acceptance checks:** Recompute forecasts from saved assumptions; valid probability/positive CPL checks; disclose unsupported probabilities or missing dates.

**Failure behavior:** Do not fabricate probabilities or revenue definitions. Block the affected forecast or provide an explicitly conditional, stakeholder-approved scenario.

**Invocation:** "Run revenue-forecasting with conservative, base and optimistic sourced assumptions."
