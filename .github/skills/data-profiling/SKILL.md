---
name: data-profiling
description: Discover and profile supplied CSVs with executed local Python, preserving raw inputs and surfacing blocking defects.
---

# Data profiling

**Purpose / triggers:** Inspect new or changed project inputs before calculating metrics.

**Required inputs:** Explicit input/output roots, live versus synthetic mode, actual CSV files; no assumed filenames or columns.

**Steps:**
1. Discover CSVs recursively within the approved input root only. In live mode exclude/reject practice, test and synthetic sources. Preserve raw files.
2. Execute the local profiling helper in `scripts/campaign_tools.py` (inspect `--help`). Report shape, inferred types with caveats, representative rows, candidate keys/grain, nulls, duplicate rows/IDs, invalid values, labels and date coverage.
3. Inspect delimiters, encoding, quoting, repeated headers, summaries and multiple logical tables. The helper is a starting point, not proof that every business layout is supported. Do not silently repair malformed records.
4. Identify ambiguous day/month dates, currencies/units, possible joins and events versus snapshots. Classify each issue WARNING or BLOCKING and propose a treatment for approval before applying it downstream. Mask sensitive representative values in shared outputs.

**Outputs:** `outputs/data_profile.md`, `outputs/schema_summary.json`; source paths and executed commands in decision log.

**Acceptance checks:** Synthetic duplicate IDs, nulls and ambiguous dates are detected; every reported figure is executed output, not inferred from a glance; empty input visibly fails.

**Failure behavior:** Stop calculations affected by parsing/key/currency ambiguity; retain error evidence and request explicit mapping or business clarification. Do not claim the helper automatically understands arbitrary CSV structure.

**Invocation:** "Run data-profiling on live inputs and show blockers before calculating."
