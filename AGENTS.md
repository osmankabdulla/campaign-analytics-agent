# Campaign analytics workspace

Use the orchestrator and audit agent definitions in .github/agents with the skills in .github/skills. These are reusable instructions for an AI coding environment, not a hosted autonomous service.

- Use only explicitly authorized data. Keep raw inputs read-only and private. Never commit local data or generated business outputs.
- Establish the metric definitions, entity grain, decision horizon, and constraints before analysis.
- Prefer deterministic local calculations over model-generated arithmetic. Surface data defects rather than silently dropping records.
- Distinguish historical outcomes, assumptions, forecasts and causal effects. Never infer future incremental return from historical averages.
- Verify source reconciliation, allocation feasibility, and presentation claims. When a separate audit agent is unavailable, identify checks as self-review.
- Treat synthetic examples as demonstrations only. Do not mix them with operational data.
