"""Synthetic-only tests. All fixture files live in one auto-cleaned local tempdir."""

from copy import deepcopy
import csv
from decimal import Decimal as D
import io
import itertools
import os
from pathlib import Path
import tempfile
import unittest
from contextlib import redirect_stderr

from scripts import campaign_tools as tools


CONTEXT = {"revenue_definition": "first-year booked USD", "horizon": "next quarter",
           "rationale": "Synthetic experimental assumptions, not historical causal evidence"}
EXPECTED = {"spend": D("100"), "won_revenue": D("150"), "spend_records": 2,
            "leads": 3, "opportunities": 4, "wins": 2, "losses": 1, "open": 1}


class SyntheticCase(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="synthetic_", dir=Path(__file__).parent)
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.root = self.base / "raw"
        self.root.mkdir()
        self.output = self.base / "out"
        self.mapping = {
            "campaigns": {"file": "campaigns.csv", "id": "campaign", "spend": "spend", "grain": "campaign"},
            "leads": {"file": "leads.csv", "id": "lead", "campaign_id": "campaign"},
            "opportunities": {"file": "opportunities.csv", "id": "opportunity", "lead_id": "lead", "status": "status", "revenue": "revenue"},
            "status_labels": {"won": ["Won"], "lost": ["Lost"], "open": ["Open"]},
            "revenue_definition": "first-year booked USD", "cohort_definition": "All synthetic records",
            "as_of": "2025-11-30"}
        self.write("campaigns.csv", [["campaign", "spend"], ["A", "100"], ["B", "0"]])
        self.write("leads.csv", [["lead", "campaign"], ["l1", "A"], ["l2", "A"], ["l3", "B"]])
        self.opps = [["opportunity", "lead", "status", "revenue"],
                     ["o1", "l1", "Won", "100"], ["o2", "l1", "Lost", "999"],
                     ["o3", "l2", "Open", ""], ["o4", "l3", "Won", "50"],
                     ["o1", "l1", "Won", "100"]]
        self.write("opportunities.csv", self.opps)

    def write(self, filename, rows):
        path = self.root / filename
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", encoding="utf-8", newline="") as handle:
            csv.writer(handle).writerows(rows)
        return path

    def report(self):
        return tools.reconcile(self.root, self.mapping, mode="synthetic")

    def assumptions(self):
        return [tools.Assumption("A", D("2"), 0, 80), tools.Assumption("B", D("1"), 0, 100)]

    def test_profile_null_duplicate_dates_malformed_and_nested(self):
        self.write("nested/quality.csv", [["id", "status", "created"],
                   ["x", "Won", "01/02/2026"], ["x", "Won", "01/02/2026"],
                   ["", "NA", "2025-02-30"], ["too", "many", "cells", "here"],
                   ["id", "status", "created"]])
        before = {p: p.read_bytes() for p in self.root.rglob("*.csv")}
        profile = tools.profile_inputs(self.root, self.output, "synthetic")
        quality = next(p for p in profile["files"] if p["file"].endswith("quality.csv"))
        self.assertEqual(quality["duplicate_rows"], 1)
        self.assertEqual(quality["candidate_keys"], [])
        self.assertEqual(quality["column_profiles"]["id"]["nulls"], 1)
        self.assertEqual(quality["column_profiles"]["status"]["labels"]["Won"], 2)
        self.assertEqual(quality["column_profiles"]["created"]["dates"]["ambiguous_count"], 2)
        self.assertEqual(quality["column_profiles"]["created"]["dates"]["invalid_count"], 1)
        self.assertEqual(len(quality["malformed_rows"]), 2)
        self.assertTrue((self.output / "schema_summary.json").is_file())
        self.assertTrue((self.output / "data_profile.md").is_file())
        self.assertEqual(before, {p: p.read_bytes() for p in before})

    def test_quoted_fields_multiline_and_candidate_pair(self):
        self.write("quoted.csv", [["a", "b", "note"], ["1", "x", "comma, here\nnext"],
                                  ["1", "y", "same"], ["2", "x", "same"]])
        profile = tools.profile_inputs(self.root, self.output, "synthetic")
        item = next(p for p in profile["files"] if p["file"] == "quoted.csv")
        self.assertEqual(item["parsed_rows"], 3)
        self.assertIn(["a", "b"], item["candidate_keys"])

    def test_no_inputs_and_live_isolation_and_overlap(self):
        empty = self.base / "empty"
        empty.mkdir()
        with self.assertRaisesRegex(ValueError, "No CSV"):
            tools.profile_inputs(empty, self.output, "synthetic")
        with self.assertRaisesRegex(ValueError, "Live mode refuses"):
            tools.profile_inputs(self.root, self.output)
        for output in (self.root, self.root / "out", self.base):
            with self.subTest(output=output), self.assertRaisesRegex(ValueError, "overlap"):
                tools.profile_inputs(self.root, output, "synthetic")
        for word in ("practice", "tests", "synthetic", "fixtures"):
            with self.subTest(word=word), self.assertRaisesRegex(ValueError, "Live mode"):
                tools._live_path(Path("case") / f"{word}_leads.csv", "live")
        self.assertEqual(tools._live_path(Path("data") / "leads.csv", "live"), None)

    def test_hand_calculated_funnel_unique_opportunities_and_zero_spend(self):
        report = self.report()
        for field, expected in EXPECTED.items():
            self.assertEqual(report["totals"][field], expected)
        self.assertEqual(report["reconciliation"]["raw_opportunity_rows"], 5)
        self.assertEqual(report["reconciliation"]["identical_opportunity_rows_collapsed"], 1)
        a, b = report["campaigns"]["A"], report["campaigns"]["B"]
        self.assertEqual(a["cost_per_lead"], D(50))
        self.assertEqual(a["opportunities"], 3)
        self.assertEqual(a["wins"], 1)
        self.assertEqual(a["lead_to_win"], D("0.5"))
        self.assertEqual(report["totals"]["won_revenue_per_opportunity"], D("37.5"))
        self.assertEqual(report["totals"]["won_revenue_per_win"], D(75))
        self.assertEqual(b["revenue_per_spend"], None)
        self.assertEqual(b["cost_per_win"], D(0))
        self.assertIsNone(a["qualified_leads"])
        self.assertIn("unsupported", report["semantics"]["stage_counts"])
        self.assertTrue(tools.audit_report(report, EXPECTED)["independent_totals_checked"])

    def test_spend_record_grain_no_one_to_many_spend_multiplication(self):
        self.write("campaigns.csv", [["transaction", "campaign", "spend"],
                                     ["t1", "A", "40"], ["t2", "A", "60"], ["t3", "B", "0"]])
        self.mapping["campaigns"].update(grain="spend_record", record_id="transaction")
        report = self.report()
        self.assertEqual(report["totals"]["spend"], D(100))
        self.assertEqual(report["totals"]["spend_records"], 3)
        self.assertEqual(report["totals"]["opportunities"], 4)

    def test_conflicting_opportunity_and_duplicate_leads_campaigns_rejected(self):
        self.write("opportunities.csv", self.opps + [["o1", "l1", "Won", "101"]])
        with self.assertRaisesRegex(ValueError, "Conflicting duplicate"):
            self.report()
        self.write("opportunities.csv", self.opps)
        self.write("leads.csv", [["lead", "campaign"], ["l1", "A"], ["l1", "A"]])
        with self.assertRaisesRegex(ValueError, "Duplicate lead"):
            self.report()
        self.write("campaigns.csv", [["campaign", "spend"], ["A", "100"], ["A", "100"]])
        with self.assertRaisesRegex(ValueError, "Duplicate campaign"):
            self.report()

    def test_unmatched_and_null_keys_and_missing_won_revenue_fail(self):
        cases = [(["o9", "missing", "Won", "10"], "Unmatched opportunity"),
                 (["", "l1", "Won", "10"], "Null key"),
                 (["o9", "l1", "Won", ""], "null revenue"),
                 (["o9", "l1", "Unknown", "10"], "Unmapped")]
        for row, error in cases:
            with self.subTest(error=error):
                self.write("opportunities.csv", self.opps + [row])
                with self.assertRaisesRegex(ValueError, error):
                    self.report()
        self.write("leads.csv", [["lead", "campaign"], ["l1", "missing"]])
        with self.assertRaisesRegex(ValueError, "Unmatched lead"):
            self.report()

    def test_explicit_mapping_and_malformed_calculation_failure(self):
        del self.mapping["leads"]["id"]
        with self.assertRaisesRegex(ValueError, "documented fields"):
            self.report()
        self.mapping["leads"]["id"] = "lead"
        self.write("leads.csv", [["lead", "campaign"], ["bad", "A", "extra"]])
        with self.assertRaisesRegex(ValueError, "malformed CSV"):
            self.report()

    def test_empty_funnel_and_safe_division(self):
        self.write("leads.csv", [["lead", "campaign"]])
        self.write("opportunities.csv", [self.opps[0]])
        report = self.report()
        self.assertEqual(report["totals"]["leads"], 0)
        self.assertIsNone(report["totals"]["cost_per_lead"])
        self.assertIsNone(tools.safe_divide(0, 0))

    def test_linked_output_cannot_modify_raw_input(self):
        self.output.mkdir()
        raw = self.root / "campaigns.csv"
        before = raw.read_bytes()
        os.link(raw, self.output / "schema_summary.json")
        with self.assertRaisesRegex(ValueError, "hardlink"):
            tools.profile_inputs(self.root, self.output, "synthetic")
        self.assertEqual(raw.read_bytes(), before)

    def test_optimizer_matches_small_independent_enumeration(self):
        assumptions = [tools.Assumption("A", D("1.5"), 0, 2),
                       tools.Assumption("B", D("2"), 1, 3), tools.Assumption("C", D("0"), 0, 1)]
        for budget in range(1, 7):
            feasible = [values for values in itertools.product(range(3), range(1, 4), range(2))
                        if sum(values) == budget]
            optimum = max(D("1.5") * a + D(2) * b for a, b, c in feasible)
            actual = tools.optimize(assumptions, budget)
            self.assertEqual(sum(actual.values()), budget)
            self.assertEqual(D("1.5") * actual["A"] + D(2) * actual["B"], optimum)

    def test_optimizer_exact_caps_minimums_zeros_and_deterministic_ties(self):
        assumptions = [tools.Assumption("B", D(2), 2, 5), tools.Assumption("A", D(2), 1, 10),
                       tools.Assumption("C", D(0), 0, 100), tools.Assumption("D", D(9), 0, 50, False)]
        allocation = tools.optimize(assumptions, 8)
        self.assertEqual(allocation, {"A": 6, "B": 2, "C": 0, "D": 0})
        self.assertEqual(sum(allocation.values()), 8)
        self.assertEqual(tools.optimize(list(reversed(assumptions)), 8), allocation)
        self.assertEqual(tools.optimize(self.assumptions(), 100), {"A": 80, "B": 20})
        self.assertEqual(tools.optimize([tools.Assumption("A", D(-1), 0, 10)], 5), {"A": 5})
        self.assertEqual(tools.optimize([tools.Assumption("A", D(1), 0, 10, False)], 0), {"A": 0})

    def test_optimizer_infeasible_and_invalid_inputs(self):
        for budget in (-1, 181, True, D(1)):
            with self.subTest(budget=budget), self.assertRaises(ValueError):
                tools.optimize(self.assumptions(), budget)
        for assumption in (tools.Assumption("A", D("NaN"), 0, 10),
                           tools.Assumption("A", D("Infinity"), 0, 10),
                           tools.Assumption("A", D(1), 5, 4),
                           tools.Assumption("A", D(1), 1, 10, False),
                           tools.Assumption("A", D(1), 0, 1.5),
                           tools.Assumption("A", D(1), 0, 10, "false")):
            with self.subTest(assumption=assumption), self.assertRaises(ValueError):
                tools.optimize([assumption], 1)
        with self.assertRaisesRegex(ValueError, "Infeasible"):
            tools.optimize([tools.Assumption("A", D(1), 5, 10)], 4)
        with self.assertRaises(ValueError):
            tools.optimize(self.assumptions() * 2, 100)
        with self.assertRaises(NotImplementedError):
            tools.optimize(self.assumptions(), 100, [{"A+B": "<=50"}])
        with self.assertRaises(NotImplementedError):
            tools.optimize(self.assumptions(), 100, False)

    def test_decimal_precision_not_rounded_for_ranking_or_forecast(self):
        low = D("1.00000000000000000000000000001")
        high = D("1.00000000000000000000000000002")
        assumptions = [tools.Assumption("A", low, 0, 100), tools.Assumption("B", high, 0, 100)]
        allocation = tools.optimize(assumptions, 100)
        self.assertEqual(allocation, {"A": 0, "B": 100})
        self.assertEqual(tools.forecast(assumptions, allocation, CONTEXT)["total_revenue"],
                         D("100.00000000000000000000000000200"))

    def test_sensitivity_stable_and_changed_ranking_fixed_and_reoptimized(self):
        result = tools.sensitivity(self.assumptions(), 100, {"stable": {"A": "1.5"},
                                    "changed": {"A": "0.5"}}, CONTEXT)
        self.assertEqual(result["stable"]["ranking"], ["A", "B"])
        self.assertFalse(result["stable"]["allocation_changed"])
        self.assertEqual(result["stable"]["fixed_forecast"]["total_revenue"], D(140))
        changed = result["changed"]
        self.assertEqual(changed["ranking"], ["B", "A"])
        self.assertEqual(changed["fixed_forecast"]["total_revenue"], D(60))
        self.assertEqual(changed["reoptimized_forecast"]["total_revenue"], D(100))
        self.assertEqual(changed["reoptimized_allocation"], {"A": 0, "B": 100})
        with self.assertRaises(ValueError):
            tools.sensitivity(self.assumptions(), 100, {"bad": {"unknown": "2"}}, CONTEXT)
        with self.assertRaises(ValueError):
            tools.forecast(self.assumptions(), {"A": 80, "B": 20}, {})

    def test_audit_detects_inflated_totals_metrics_and_plan(self):
        report = self.report()
        inflated = deepcopy(report)
        inflated["totals"]["won_revenue"] = D(9999)
        with self.assertRaisesRegex(ValueError, "reported totals"):
            tools.audit_report(inflated)
        inflated = deepcopy(report)
        inflated["campaigns"]["A"]["cost_per_lead"] = D(1)
        with self.assertRaisesRegex(ValueError, "campaign A"):
            tools.audit_report(inflated)
        with self.assertRaisesRegex(ValueError, "independent spend"):
            tools.audit_report(report, {**EXPECTED, "spend": D(1000)})
        planned = tools.attach_plan(report, self.assumptions(), 100, {}, CONTEXT)
        planned["plan"]["forecast"]["total_revenue"] = D(9999)
        with self.assertRaisesRegex(ValueError, "forecast"):
            tools.audit_report(planned)

    def test_offline_html_escaped_and_validation_gate(self):
        report = self.report()
        report["semantics"]["cohort_definition"] = '<script src="https://bad">&x</script>'
        with self.assertRaises(ValueError):
            tools.render_html(report, None)
        receipt = tools.audit_report(report, EXPECTED)
        rendered = tools.render_html(report, receipt)
        self.assertIn("&lt;script", rendered)
        self.assertNotIn("<script", rendered)
        self.assertNotIn("<link", rendered)
        self.assertIn("150", rendered)
        self.assertIn("default-src 'none'", rendered)
        report["semantics"]["as_of"] = "changed"
        with self.assertRaises(ValueError):
            tools.render_html(report, receipt)

    def test_end_to_end_synthetic_smoke_with_independent_controls(self):
        """Raw CSV -> profile -> reconciliation -> metrics -> plan -> audit -> HTML."""
        before = {p: p.read_bytes() for p in self.root.rglob("*.csv")}
        mapping_path = self.base / "mapping.json"
        tools.write_json(mapping_path, self.mapping)
        common = ["--input-root", str(self.root), "--output-root", str(self.output), "--mode", "synthetic"]
        self.assertEqual(tools.main(["profile", *common]), 0)
        self.assertEqual(tools.main(["reconcile", *common, "--mapping", str(mapping_path)]), 0)
        for name in ("reconciliation.md", "campaign_spend_clean.csv", "leads_clean.csv",
                     "opportunities_clean.csv", "campaign_metrics.csv", "audit.md"):
            self.assertTrue((self.output / name).is_file())
        with (self.output / "opportunities_clean.csv").open(newline="", encoding="utf-8") as handle:
            clean = list(csv.DictReader(handle))
        self.assertEqual(len(clean), 4)
        self.assertEqual(sum(D(row["revenue"]) for row in clean if row["status"] == "Won"), D(150))
        report = tools.read_json(self.output / "metrics.json")
        for field, value in EXPECTED.items():
            self.assertEqual(D(str(report["totals"][field])), D(value))
        report = tools.attach_plan(report, self.assumptions(), 100,
                                   {"downside": {"A": "0.5"}}, CONTEXT)
        self.assertEqual(report["plan"]["allocation"], {"A": 80, "B": 20})
        self.assertEqual(report["plan"]["forecast"]["total_revenue"], D(180))
        self.assertEqual(report["plan"]["scenarios"]["downside"]["fixed_forecast"]["total_revenue"], D(60))
        receipt = tools.audit_report(report, EXPECTED)
        html_path = self.output / "report.html"
        html_path.write_text(tools.render_html(report, receipt), encoding="utf-8")
        self.assertIn("180", html_path.read_text(encoding="utf-8"))
        tools.write_json(self.output / "planned.json", report)
        expected_path = self.base / "expected.json"
        tools.write_json(expected_path, EXPECTED)
        self.assertEqual(tools.main(["present", "--report", str(self.output / "planned.json"),
                                    "--output", str(html_path), "--expected-totals", str(expected_path)]), 0)
        self.assertEqual(before, {p: p.read_bytes() for p in before})

    def test_allocation_cli_explicit_assumptions(self):
        self.write("assumptions.csv", [["campaign_id", "marginal_return", "min_dollars", "max_dollars", "eligible"],
                                       ["A", "2", "0", "80", "true"], ["B", "1", "0", "100", "true"]])
        args = ["allocate", "--input-root", str(self.root), "--output-root", str(self.output),
                "--mode", "synthetic", "--assumptions", "assumptions.csv", "--budget", "100",
                "--revenue-definition", "booked USD", "--horizon", "quarter", "--rationale", "toy model"]
        scenario_path = self.base / "scenarios.json"
        tools.write_json(scenario_path, {"downside": {"A": "0.5"}})
        args += ["--scenarios", str(scenario_path)]
        self.assertEqual(tools.main(args), 0)
        with (self.output / "allocation.csv").open(newline="", encoding="utf-8") as handle:
            self.assertEqual(list(csv.DictReader(handle)), [{"campaign_id": "A", "allocation_dollars": "80"},
                                                          {"campaign_id": "B", "allocation_dollars": "20"}])
        self.assertEqual(tools.read_json(self.output / "forecast.json")["forecast"]["total_revenue"], "180")
        self.assertTrue((self.output / "forecast_assumptions.csv").is_file())
        self.assertTrue((self.output / "scenarios.csv").is_file())
        with (self.output / "scenarios.csv").open(newline="", encoding="utf-8") as handle:
            rows = list(csv.DictReader(handle))
        self.assertEqual(sum(D(row["fixed_incremental_revenue"]) for row in rows), D(60))
        self.assertEqual(sum(D(row["reoptimized_incremental_revenue"]) for row in rows), D(100))
        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as error:
            tools.main(args[:args.index("--mode")] + args[args.index("--mode") + 2:])
        self.assertEqual(error.exception.code, 2)


if __name__ == "__main__":
    unittest.main()
