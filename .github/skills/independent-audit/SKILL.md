---
name: independent-audit
description: Independently recompute marketing claims from raw sources, report PASS FAIL or NOT TESTABLE, and block critical errors.
---

# Independent audit

**Purpose / triggers:** Audit allocation before presentation and re-audit final slides after edits.

**Required inputs:** Actual raw source paths, confirmed business facts/mappings/definitions, proposed outputs/model and presentation if available. Use only authorized sources.

**Steps:**
1. Prefer a bounded separate context using **Campaign Analytics Auditor** when supported/requested. Supply only the explicit current project paths/facts and expected checks. Do not create duplicate reviewers. If unavailable, label the check self-review, not independent audit.
2. Recompute key metrics from raw CSVs rather than trusting prior aggregates: joins/cardinality, unique IDs, stage semantics, numerators/denominators, cohort alignment, units, attribution, exclusions, spend and won revenue.
3. Independently check forecast arithmetic, exact budget, campaign coverage, every bound/cross-constraint, alternative feasibility/comparability and scenario calculations.
4. Trace each presentation figure/claim/chart to validated outputs and back to sources. A reusable total checker is not a substitute for independent recomputation or semantic review.
5. Return checks with PASS, FAIL or NOT TESTABLE, severity, expected/actual evidence, source references and correction. Only executed checks earn PASS. The orchestrator persists the separate review as `outputs/independent_audit.md`, fixes critical errors, reruns affected downstream steps and requests re-audit. Helper commands overwrite their command-scoped `audit.md`; preserve the separate review and consolidate final source, arithmetic and presentation checks into `outputs/audit.md` after the last helper command.

**Outputs:** `outputs/audit.md` saved by the orchestrator if auditor is read-only, including scope, executed commands, limitations and finalization gate.

**Acceptance checks:** Deliberately inflated spend/revenue is detected; missing checks are NOT TESTABLE; critical failure blocks finalization. Independence is claimed only when a separate review actually ran.

**Failure behavior:** Do not certify blocked or untestable critical claims. Return prioritized blockers without silently editing data or results.

**Invocation:** "Run independent-audit from raw sources and block finalization on critical errors."
