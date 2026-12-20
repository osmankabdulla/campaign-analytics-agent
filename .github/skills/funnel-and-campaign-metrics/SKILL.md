---
name: funnel-and-campaign-metrics
description: Calculate traceable campaign and funnel metrics with compatible cohorts, unique entities and explicit undefined denominators.
---

# Funnel and campaign metrics

**Purpose / triggers:** Compare campaign performance after integration passes.

**Required inputs:** Reconciled campaign/lead/deal data, stage/status mapping, cohort/as-of date, revenue units and attribution policy.

**Steps:**
1. Define distinct lead, opportunity, won/lost/open deal and customer grains. Handle multiple opportunities per lead explicitly.
2. Compute supported spend, distinct leads, MQLs, SQLs, opportunities, wins, losses, open deals and won revenue. Count unique leads reaching stages only from supported history/flags, never infer past stages from current status without evidence.
3. Compute CPL, cost per MQL/SQL/opportunity, marketing acquisition cost (label deal versus customer denominator), conversion rates, average won deal size and ROAS. Separate lead-to-win from wins/(wins+losses); show every denominator and compatible window.
4. Missing or undefined metrics remain null/NOT TESTABLE, not zero. Zero spend yields undefined cost-based revenue ratios; absent wins does not prove future probability is exactly zero.
5. Explain rankings through volume, efficiency and lead quality, sample size, outliers and cohort maturity. Keep pipeline separate; ROAS is revenue/spend, not profit ROI.

**Outputs:** `outputs/campaign_metrics.csv`, metric definitions and cohort caveats alongside the output.

**Acceptance checks:** Hand-checked toy funnel, zero spend and repeated-opportunity cases; spend not inflated; unique-entity counts and rates are explainable.

**Failure behavior:** Leave unsupported stages undefined and disclose missing evidence. Block invalid denominators or unresolved reconciliation rather than substituting values.

**Invocation:** "Compute funnel-and-campaign-metrics with definitions and counts behind every rate."
