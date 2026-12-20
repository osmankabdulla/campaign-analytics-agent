"""Run the portfolio demonstration with entirely fictional inputs."""
from pathlib import Path
from scripts import campaign_tools as c

def main():
    root = Path("examples/synthetic")
    out = Path("outputs/demo")
    c.profile_inputs(root, out, "synthetic")
    report = c.reconcile(root, c.read_json(root / "mapping.json"), "synthetic", out)
    context = {"revenue_definition": "fictional booked USD", "horizon": "illustrative planning period",
               "rationale": "Made-up constant marginal returns; not estimated from historical data"}
    report = c.attach_plan(report, c.read_assumptions(root / "assumptions.csv"), 1100,
                           c.read_json(root / "scenarios.json"), context)
    receipt = c.audit_report(report, c.read_json(root / "controls.json"))
    c.write_json(out / "plan.json", report)
    c.write_json(out / "validation.json", receipt)
    c.write_text(out / "report.html", c.render_html(report, receipt))
    print(c.json_text({"allocation": report["plan"]["allocation"],
                       "modeled_revenue": report["plan"]["forecast"]["total_revenue"],
                       "validation": receipt}))
if __name__ == "__main__":
    main()
