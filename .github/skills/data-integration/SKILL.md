---
name: data-integration
description: Integrate explicitly mapped marketing sources at compatible grains and reconcile counts, spend and won revenue without join inflation.
---

# Data integration

**Purpose / triggers:** Combine profiled sources before metrics, or repeat after approved corrections.

**Required inputs:** Profile/schema, explicit source-field mappings, key/grain definitions, status/revenue definitions and approved exclusions/attribution rules.

**Steps:**
1. Record each table's grain, primary/candidate keys, join cardinality, date/currency units and explicit canonical field mapping. Never guess business semantics from a header.
2. Validate uniqueness and referential integrity before joining. Aggregate spend once at campaign grain; leads and deals remain at their own grain until appropriately aggregated.
3. Identify repeated opportunity snapshots versus duplicate deals. Reject conflicting duplicates; collapse identical records only under a disclosed rule with counts. Resolve multi-touch attribution explicitly so a deal is not counted twice.
4. Use the local helper when its supported mappings match the source schema; otherwise write narrowly scoped Python for the actual layout and validate it. Save clean datasets separately from raw files.
5. Reconcile raw-to-processed row/entity counts, campaign spend and won revenue, including every exclusion, unmatched key and deduplication. No silent inner-join losses or spend multiplication.

**Outputs:** Clean CSV datasets under `outputs/`, `outputs/reconciliation.md`, mapping and treatment provenance in decision log.

**Acceptance checks:** A one-to-many example retains campaign spend once; an unmatched key fails visibly; counts/spend/won revenue reconcile under stated exclusions.

**Failure behavior:** Stop affected downstream calculations on reconciliation failure. Do not publish success-shaped partial totals; show source, discrepancy and required correction.

**Invocation:** "Run data-integration with explicit mappings and reconcile the raw sources."
