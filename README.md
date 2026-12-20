# Campaign Analytics & Planning Agent

A modular AI-assisted analytics workflow for evaluating marketing performance and comparing resource allocation strategies. It combines configurable coding-agent instructions with deterministic Python utilities, explicit assumptions, and validation checks.

## Capabilities

- **Data quality:** profile CSV files, inspect missing values and duplicated records, and establish entity keys before joining.
- **Campaign measurement:** reconcile spend, leads, and deal outcomes at their correct grain; calculate conversion and efficiency metrics with explicit denominators.
- **Scenario modeling:** compare conditional revenue forecasts and optimize whole-dollar allocations under specified bounds and eligibility rules.
- **Validation:** reconcile source control totals, recompute allocation and forecast results, and require a matching validation receipt before rendering HTML.
- **AI workflow:** load specialized skills for analysis, decision support, and review in a compatible coding-agent environment. A separate reviewer is defined but independence requires an actual separate review.

## Architecture

```
Approved data -> Profile -> Reconcile -> Calculate metrics
                                            |
                         Assumptions -> Plan & stress-test
                                            |
                                 Validate -> Report
```

| Component | Purpose |
| --- | --- |
| [Agent definitions](.github/agents/) | Orchestration and independent review roles |
| [Reusable skills](.github/skills/) | Profiling, integration, measurement, optimization, forecasting and audit |
| [Python analytics engine](scripts/campaign_tools.py) | Deterministic data and planning helpers |
| [Synthetic example](examples/synthetic/) | Small fictional dataset, configuration and control totals |
| [Automated tests](tests/test_campaign_tools.py) | Input integrity, exact arithmetic, scenario and report validation |

## Run locally

Python 3.11+; no external dependencies or API key are needed for the Python demo. Run from the repository root:

```bash
python -m unittest discover -s tests -v
python -m scripts.demo
```

The demo produces local files under `outputs/demo/`: schema profile, reconciliation, metrics, scenario plan, validation receipt and a static HTML report. Generated files and private local data are excluded from version control.

For agent-assisted use, open the project in a compatible coding-agent editor (such as VS Code), load the orchestrator and relevant skill definitions, and specify the approved source files and objective. Native agent discovery and execution depend on the installed editor extensions and model access; the standalone demo does not launch an LLM.

## Demonstration results

All values below are from the included **fictional** example and are not business performance data.

| Channel | Modeled allocation |
| --- | ---: |
| Alpha | $650 |
| Beta | $350 |
| Gamma | $100 |
| Total | $1,100 |

The explicit illustrative return assumptions give a conditional modeled value of $2,240. The demo checks the source control totals and all allocation calculations; 19 automated synthetic tests passed on the public edition.

## Limitations

The optimizer is exact only for constant linear marginal returns and independent integer-dollar bounds. It does not support additional cross-campaign constraints, causal estimation, or diminishing returns. Historical associations do not establish incremental effects. Independent review requires a separate reviewer and appropriate evidence. This is a portfolio prototype, not a production marketing platform; examples do not represent actual customers or company results.

The public edition preserves generalized reusable implementation and agent workflows. Demonstration inputs are fictional, and private source materials are not included. AI assistance was used for development and portfolio preparation.
