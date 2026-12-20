"""Offline, standard-library campaign analytics helpers (Python 3.11+).

CLI (run from the project directory; inputs are read-only):
  python scripts\\campaign_tools.py profile --input-root data --output-root outputs
  python scripts\\campaign_tools.py reconcile --input-root data --output-root outputs --mapping mapping.json
  python scripts\\campaign_tools.py allocate --assumptions assumptions.csv --budget 100 --revenue-definition "booked USD" --horizon "next quarter" --rationale "explicit experimental assumption"
  python scripts\\campaign_tools.py present --report outputs\\metrics.json --output outputs\\presentation.html

Data commands default to live mode: any practice/test/synthetic/fixture path is
rejected, including symlink targets. Use --mode synthetic for explicitly isolated
fixtures. Output roots must not overlap input roots in either direction. Profile
writes schema_summary.json and data_profile.md; reconcile writes metrics.json,
campaign_metrics.csv, reconciliation.md, audit.md and three *_clean.csv projections;
allocate writes allocation.csv, forecast_assumptions.csv, scenarios.csv,
forecast.json and audit.md. present writes the requested HTML and sibling audit.md.
Existing output files are replaced, never appended. An audit.md describes only
that command's scope; use attach_plan before present for a combined plan audit.

Explicit reconciliation mapping (file paths relative to input root):
  {"campaigns": {"file": "spend.csv", "id": "campaign", "spend": "cost",
                  "grain": "campaign"},
   "leads": {"file": "leads.csv", "id": "lead", "campaign_id": "campaign"},
   "opportunities": {"file": "deals.csv", "id": "deal", "lead_id": "lead",
                       "status": "state", "revenue": "booked"},
   "status_labels": {"won": ["Won"], "lost": ["Lost"], "open": ["Open"]},
   "revenue_definition": "first-year booked USD", "cohort_definition": "...",
   "as_of": "2025-06-30"}
Campaign grain requires unique IDs. For multiple spend records per campaign use
grain="spend_record" and record_id="explicit transaction ID column". Leads are
unique; a lead may have many opportunities. Only byte-for-byte-equivalent parsed
opportunity records may collapse, with counts disclosed. All links must match.
Statuses are exact, case-sensitive labels. Mapping objects require exactly the
documented fields; unknown mappings/filters are rejected. No mapping is inferred. Blank,
NA, N/A, null and none are null labels; currency must be plain decimal amounts
in a single explicitly understood unit, not formatted money or mixed currencies.

Assumptions CSV has exactly these headers:
campaign_id,marginal_return,min_dollars,max_dollars,eligible
Eligibility is true/false. Bounds and budget are nonnegative integer dollars;
returns are finite Decimal revenue/dollar assumptions, not historical causal
estimates. allocate also requires --revenue-definition, --horizon and --rationale.
Optional --scenarios JSON maps scenario names to {campaign_id: assumed_return}.
Nonempty --constraints JSON is explicitly unsupported. Greedy optimization is
exact ONLY for constant linear marginal returns and independent integer bounds.

APIs: profile_inputs, reconcile, safe_divide, optimize, forecast, sensitivity,
attach_plan, audit_report, render_html. audit_report returns a
content-bound validation receipt; render_html refuses missing/stale receipts.
Use expected_totals from an independent calculation when auditing. A receipt is
an arithmetic check, not cryptographic provenance or proof of data truth.
present optionally accepts --expected-totals controls.json with exactly spend,
won_revenue, spend_records, leads, opportunities, wins, losses and open.
All subcommands accept --help. Reconciliation optional output_root writes the
same files as the reconcile CLI. Without it, the API performs no writes.

Limits: one header/table per CSV, UTF-8 or BOM-marked UTF-16, comma/tab/semicolon/
pipe delimiters and double-quote escaping, in-memory processing. Profiling flags
rather than repairs bad rows/date ambiguity (ISO and D/M/YYYY detection only);
candidate keys are single/pairs (pairs only <=12 columns).
No date parsing/cohort filtering in calculations; supply a curated, defined
cohort. No multi-touch attribution, stage history, qualified-stage counts,
multiple currencies, diminishing returns, extra linear constraints, or services.
HTML is escaped static text with no scripts or remote assets.
"""

from __future__ import annotations

import argparse
import codecs
import csv
from dataclasses import asdict, dataclass, replace
from datetime import date
from decimal import Decimal, InvalidOperation, localcontext
import hashlib
import html
import io
import itertools
import json
from pathlib import Path
import re
from typing import Any, Mapping, Sequence


NULLS = {"", "na", "n/a", "null", "none"}
BLOCKED_PATH_WORDS = {"practice", "test", "tests", "synthetic", "fixture", "fixtures"}
COUNT_FIELDS = ("spend_records", "leads", "opportunities", "wins", "losses", "open")
TOTAL_FIELDS = ("spend", "won_revenue", *COUNT_FIELDS)


def is_null(value: str) -> bool:
    return value.strip().casefold() in NULLS


def decimal_value(value: Any, label: str = "value") -> Decimal:
    if isinstance(value, bool) or not isinstance(value, (str, int, Decimal)):
        raise ValueError(f"{label}: require a decimal string, integer or Decimal")
    try:
        result = Decimal(value)
    except InvalidOperation as exc:
        raise ValueError(f"{label}: invalid decimal {value!r}") from exc
    if not result.is_finite():
        raise ValueError(f"{label}: must be finite")
    return result


def exact_sum(values: Sequence[Decimal]) -> Decimal:
    if not values:
        return Decimal(0)
    low = min(v.as_tuple().exponent for v in values)
    high = max(v.adjusted() for v in values)
    with localcontext() as ctx:
        ctx.prec = max(28, int(high - low) + len(str(len(values))) + 3)
        return sum(values, Decimal(0))


def exact_product(value: Decimal, dollars: int) -> Decimal:
    with localcontext() as ctx:
        ctx.prec = max(28, len(value.as_tuple().digits) + len(str(abs(dollars))) + 2)
        return value * dollars


def safe_divide(numerator: Any, denominator: Any) -> Decimal | None:
    """Undefined rates return None, never infinity or a misleading zero."""
    numerator = decimal_value(numerator)
    denominator = decimal_value(denominator)
    if denominator == 0:
        return None
    with localcontext() as ctx:
        ctx.prec = 28
        return numerator / denominator


def json_text(value: Any) -> str:
    def encode(obj: Any) -> Any:
        if isinstance(obj, Decimal):
            return str(obj)
        if isinstance(obj, Assumption):
            return asdict(obj)
        raise TypeError(f"Cannot serialize {type(obj).__name__}")
    return json.dumps(value, default=encode, indent=2, sort_keys=True, ensure_ascii=False)


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, value: Any) -> None:
    write_text(path, json_text(value) + "\n")


def _guard_output(path: Path) -> None:
    if path.is_symlink() or (path.exists() and path.stat().st_nlink > 1):
        raise ValueError(f"Refusing symlink/hardlink output file: {path}")


def write_text(path: Path, text: str) -> None:
    _guard_output(path)
    path.write_text(text, encoding="utf-8")


def write_csv(path: Path, columns: Sequence[str], rows: Sequence[Mapping[str, Any]]) -> None:
    _guard_output(path)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)


def _live_path(path: Path, mode: str) -> None:
    if mode not in {"live", "synthetic"}:
        raise ValueError("mode must be live or synthetic")
    if mode == "live":
        for part in path.parts:
            if BLOCKED_PATH_WORDS.intersection(re.split(r"[^a-z0-9]+", part.casefold())):
                raise ValueError(f"Live mode refuses practice/test/synthetic path: {path}")


def _overlap(first: Path, second: Path) -> bool:
    return first == second or first in second.parents or second in first.parents


def validate_paths(input_root: Path | str, output_root: Path | str,
                   mode: str = "live") -> tuple[Path, Path]:
    original_root, original_output = Path(input_root).absolute(), Path(output_root).absolute()
    root, output = original_root.resolve(), original_output.resolve()
    for path in (original_root, original_output, root, output):
        _live_path(path, mode)
    if not root.is_dir():
        raise ValueError(f"Input root does not exist: {root}")
    if _overlap(root, output):
        raise ValueError("Input/output overlap is forbidden in both directions")
    return root, output


def input_file(root: Path, relative: str, mode: str) -> Path:
    requested = root / relative
    target = requested.resolve()
    _live_path(requested, mode)
    _live_path(target, mode)
    if target == root or root not in target.parents or not target.is_file():
        raise ValueError(f"Input file missing or outside input root: {relative}")
    return target


def _read_csv(path: Path) -> tuple[list[str], list[dict[str, str]], dict[str, Any]]:
    raw = path.read_bytes()
    encoding = "utf-16" if raw.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)) else "utf-8-sig"
    text = raw.decode(encoding)
    try:
        dialect = csv.Sniffer().sniff(text[:65536], delimiters=",;\t|")
        delimiter = dialect.delimiter
        dialect_source = "sniffed"
    except csv.Error:
        delimiter, dialect_source = ",", "fallback comma; verify manually"
    reader = csv.reader(io.StringIO(text, newline=""), delimiter=delimiter, strict=True)
    issues: list[dict[str, Any]] = []
    rows: list[dict[str, str]] = []
    header: list[str] = []
    try:
        header = next(reader, [])
        if not header or len(set(header)) != len(header) or any(is_null(h) for h in header):
            issues.append({"line": reader.line_num, "error": "missing/duplicate/null header"})
        for row in reader:
            if len(row) != len(header):
                issues.append({"line": reader.line_num, "error": "wrong field count",
                               "expected": len(header), "actual": len(row)})
            elif row == header:
                issues.append({"line": reader.line_num, "error": "repeated header/table section"})
            else:
                rows.append(dict(zip(header, row)))
    except csv.Error as exc:
        issues.append({"line": reader.line_num, "error": f"CSV parse stopped: {exc}"})
    return header, rows, {"encoding": encoding, "delimiter": delimiter,
                          "quotechar": '"', "doublequote": True,
                          "delimiter_detection": dialect_source, "malformed_rows": issues}


def _dates(values: Sequence[str]) -> dict[str, Any]:
    ambiguous, invalid, shaped = [], [], 0
    for value in values:
        if re.fullmatch(r"\d{1,2}/\d{1,2}/\d{4}", value):
            shaped += 1
            a, b, y = map(int, value.split("/"))
            possibilities = set()
            for month, day in ((a, b), (b, a)):
                try:
                    possibilities.add(date(y, month, day).isoformat())
                except ValueError:
                    pass
            if len(possibilities) > 1:
                ambiguous.append(value)
            elif not possibilities:
                invalid.append(value)
        elif re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
            shaped += 1
            try:
                date.fromisoformat(value)
            except ValueError:
                invalid.append(value)
    return {"date_shaped_count": shaped, "ambiguous_count": len(ambiguous),
            "ambiguous_examples": sorted(set(ambiguous))[:5],
            "invalid_count": len(invalid), "invalid_examples": sorted(set(invalid))[:5],
            "policy": "No automatic date interpretation; slash dates require an explicit convention."}


def profile_inputs(input_root: Path | str = "data", output_root: Path | str = "outputs",
                   mode: str = "live") -> dict[str, Any]:
    root, output = validate_paths(input_root, output_root, mode)
    files = sorted((p for p in root.rglob("*") if p.is_file() and p.suffix.casefold() == ".csv"),
                   key=lambda p: str(p.relative_to(root)))
    if not files:
        raise ValueError(f"No CSV inputs discovered beneath {root}")
    for path in files:
        input_file(root, str(path.relative_to(root)), mode)
    profiles = []
    for path in files:
        entry: dict[str, Any] = {"file": str(path.relative_to(root))}
        try:
            header, rows, details = _read_csv(path)
            entry.update(details)
            entry.update({"columns": header, "parsed_rows": len(rows),
                          "duplicate_rows": len(rows) - len({tuple(r.items()) for r in rows})})
            keys = []
            widths = (1, 2) if len(header) <= 12 else (1,)
            for width in widths:
                for columns in itertools.combinations(header, width):
                    values = [tuple(row[c] for c in columns) for row in rows]
                    if rows and not any(is_null(v) for row in values for v in row) and len(set(values)) == len(rows):
                        keys.append(list(columns))
            entry["candidate_keys"] = keys
            entry["grain"] = "Candidate keys only; business grain requires human confirmation."
            entry["column_profiles"] = {}
            for column in header:
                values = [r[column] for r in rows]
                nonnull = [v for v in values if not is_null(v)]
                summary = {"nulls": len(values) - len(nonnull), "distinct_nonnull": len(set(nonnull)),
                           "dates": _dates(nonnull)}
                if re.search(r"status|stage", column, re.I):
                    summary["labels"] = {v: values.count(v) for v in sorted(set(values))}
                entry["column_profiles"][column] = summary
        except (UnicodeError, OSError) as exc:
            entry["read_error"] = str(exc)
        profiles.append(entry)
    result = {"mode": mode, "files": profiles,
              "limitations": "One table/header per CSV. No summary-row guessing or automatic repair. "
                              "Malformed rows are excluded from parsed counts and explicitly listed. "
                              "Candidate keys do not establish business grain; no calculation mapping inferred."}
    output.mkdir(parents=True, exist_ok=True)
    write_json(output / "schema_summary.json", result)
    write_text(output / "data_profile.md",
        "# Data profile\n\nReview all issues before reconciliation. Raw inputs were not modified.\n\n"
        + "```json\n" + json_text(result) + "\n```\n")
    return result


def _required_text(mapping: Mapping[str, Any], key: str) -> str:
    value = mapping.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"Explicit nonblank {key} is required")
    return value


def _exact_fields(mapping: Mapping[str, Any], fields: set[str], label: str) -> None:
    if not isinstance(mapping, Mapping) or set(mapping) != fields:
        raise ValueError(f"{label}: require exactly the documented fields {sorted(fields)}")


def _mapped_table(root: Path, spec: Mapping[str, Any], fields: Sequence[str],
                  mode: str) -> list[dict[str, str]]:
    path = input_file(root, _required_text(spec, "file"), mode)
    header, rows, details = _read_csv(path)
    if details["malformed_rows"]:
        raise ValueError(f"{path.name}: malformed CSV: {details['malformed_rows']}")
    columns = [_required_text(spec, f) for f in fields]
    if len(set(columns)) != len(columns) or any(c not in header for c in columns):
        raise ValueError(f"{path.name}: mapped columns missing or reused: {columns}")
    return rows


def _key(row: Mapping[str, str], column: str) -> str:
    value = row[column]
    if is_null(value):
        raise ValueError(f"Null key in column {column}")
    return value


def _nonnegative(value: str, label: str) -> Decimal:
    result = decimal_value(value, label)
    if result < 0:
        raise ValueError(f"{label}: negative amount unsupported")
    return result


def _finish_metrics(base: Mapping[str, Any]) -> dict[str, Any]:
    result = dict(base)
    spend, revenue = decimal_value(base["spend"]), decimal_value(base["won_revenue"])
    result.update({"cost_per_lead": safe_divide(spend, base["leads"]),
                   "cost_per_win": safe_divide(spend, base["wins"]),
                   "lead_to_win": safe_divide(base["wins"], base["leads"]),
                   "opportunity_win_rate": safe_divide(base["wins"], base["opportunities"]),
                   "won_revenue_per_win": safe_divide(revenue, base["wins"]),
                   "won_revenue_per_opportunity": safe_divide(revenue, base["opportunities"]),
                   "revenue_per_spend": safe_divide(revenue, spend),
                   "qualified_leads": None})
    return result


def _aggregate_metrics(campaigns: Mapping[str, Mapping[str, Any]]) -> dict[str, Any]:
    totals = {field: sum(c[field] for c in campaigns.values()) for field in COUNT_FIELDS}
    for field in ("spend", "won_revenue"):
        totals[field] = exact_sum([decimal_value(c[field]) for c in campaigns.values()])
    return _finish_metrics(totals)


def reconcile(input_root: Path | str, mapping: Mapping[str, Any],
              mode: str = "live", output_root: Path | str | None = None) -> dict[str, Any]:
    """Aggregate proper grains BEFORE linking; spend is never joined to lead rows."""
    root = Path(input_root).resolve()
    _live_path(Path(input_root).absolute(), mode)
    _live_path(root, mode)
    if not root.is_dir():
        raise ValueError(f"Input root does not exist: {root}")
    output = validate_paths(input_root, output_root, mode)[1] if output_root is not None else None
    _exact_fields(mapping, {"campaigns", "leads", "opportunities", "status_labels",
                            "revenue_definition", "cohort_definition", "as_of"}, "mapping")
    for key in ("revenue_definition", "cohort_definition", "as_of"):
        _required_text(mapping, key)
    date.fromisoformat(mapping["as_of"])
    cs, ls, ospec = (mapping[key] for key in ("campaigns", "leads", "opportunities"))
    grain = _required_text(cs, "grain")
    if grain not in {"campaign", "spend_record"}:
        raise ValueError("Campaign grain must be campaign or spend_record")
    cfields = ["id", "spend"] + (["record_id"] if grain == "spend_record" else [])
    _exact_fields(cs, {"file", "grain", *cfields}, "campaigns mapping")
    _exact_fields(ls, {"file", "id", "campaign_id"}, "leads mapping")
    _exact_fields(ospec, {"file", "id", "lead_id", "status", "revenue"}, "opportunities mapping")
    crows = _mapped_table(root, cs, cfields, mode)
    lrows = _mapped_table(root, ls, ["id", "campaign_id"], mode)
    orows = _mapped_table(root, ospec, ["id", "lead_id", "status", "revenue"], mode)
    if not crows:
        raise ValueError("No campaign/spend records")
    labels = mapping.get("status_labels", {})
    if set(labels) != {"won", "lost", "open"}:
        raise ValueError("Explicit won/lost/open status label lists are required")
    status_map: dict[str, str] = {}
    for category, values in labels.items():
        if not isinstance(values, list) or not values:
            raise ValueError("Each status category requires a nonempty list")
        for value in values:
            if not isinstance(value, str) or is_null(value) or value in status_map:
                raise ValueError("Status labels must be nonnull and disjoint")
            status_map[value] = category
    campaigns: dict[str, dict[str, Any]] = {}
    spend_values: list[Decimal] = []
    seen_spend = set()
    for row in crows:
        campaign = _key(row, cs["id"])
        record = _key(row, cs["record_id"] if grain == "spend_record" else cs["id"])
        if record in seen_spend:
            raise ValueError(f"Duplicate campaign/spend record ID: {record}")
        seen_spend.add(record)
        amount = _nonnegative(row[cs["spend"]], "spend")
        spend_values.append(amount)
        metric = campaigns.setdefault(campaign, {**dict.fromkeys(COUNT_FIELDS, 0),
                                                "spend": Decimal(0), "won_revenue": Decimal(0)})
        metric["spend"] = exact_sum([metric["spend"], amount])
        metric["spend_records"] += 1
    leads: dict[str, str] = {}
    for row in lrows:
        lead, campaign = _key(row, ls["id"]), _key(row, ls["campaign_id"])
        if lead in leads:
            raise ValueError(f"Duplicate lead ID: {lead}")
        if campaign not in campaigns:
            raise ValueError(f"Unmatched lead campaign key: {campaign}")
        leads[lead] = campaign
        campaigns[campaign]["leads"] += 1
    opportunities: dict[str, dict[str, str]] = {}
    collapsed = 0
    won_values: list[Decimal] = []
    status_counts = dict.fromkeys(("wins", "losses", "open"), 0)
    for row in orows:
        opportunity = _key(row, ospec["id"])
        if opportunity in opportunities:
            if opportunities[opportunity] != row:
                raise ValueError(f"Conflicting duplicate opportunity ID: {opportunity}")
            collapsed += 1
            continue
        opportunities[opportunity] = row
        lead = _key(row, ospec["lead_id"])
        if lead not in leads:
            raise ValueError(f"Unmatched opportunity lead key: {lead}")
        status = row[ospec["status"]]
        if status not in status_map:
            raise ValueError(f"Unmapped opportunity status: {status!r}")
        category = status_map[status]
        raw_revenue = row[ospec["revenue"]]
        revenue = None if is_null(raw_revenue) else _nonnegative(raw_revenue, "revenue")
        if category == "won" and revenue is None:
            raise ValueError(f"Won opportunity {opportunity} has null revenue")
        metric = campaigns[leads[lead]]
        metric["opportunities"] += 1
        count_key = {"won": "wins", "lost": "losses", "open": "open"}[category]
        metric[count_key] += 1
        status_counts[count_key] += 1
        if category == "won":
            assert revenue is not None
            won_values.append(revenue)
            metric["won_revenue"] = exact_sum([metric["won_revenue"], revenue])
    campaigns = {key: _finish_metrics(value) for key, value in sorted(campaigns.items())}
    source_totals = {"spend": exact_sum(spend_values), "won_revenue": exact_sum(won_values),
                     "spend_records": len(crows), "leads": len(leads),
                     "opportunities": len(opportunities), **status_counts}
    report = {"campaigns": campaigns, "totals": _aggregate_metrics(campaigns),
              "source_totals": source_totals,
              "reconciliation": {"raw_spend_rows": len(crows), "raw_lead_rows": len(lrows),
                                 "raw_opportunity_rows": len(orows),
                                 "identical_opportunity_rows_collapsed": collapsed,
                                 "policy": "Unique spend/lead IDs; identical full opportunity records collapse; conflicts/unmatched keys fail."},
              "semantics": {key: mapping[key] for key in ("as_of", "cohort_definition", "revenue_definition")}}
    report["semantics"].update({
        "stage_counts": "qualified_leads and stages-ever-reached unsupported; only explicit current opportunity status is counted.",
        "denominators": "Distinct leads; unique opportunities/wins/losses/open. Won revenue only; per-win divides by wins; per-opportunity includes lost/open. lead_to_win is wins/leads and may exceed 1 with multiple deals per lead.",
        "causality": "Historical revenue/spend is not profit, ROI, incrementality or a marginal return estimate."})
    receipt = audit_report(report)
    if output is not None:
        output.mkdir(parents=True, exist_ok=True)
        write_json(output / "metrics.json", report)
        write_csv(output / "campaign_metrics.csv", ["campaign_id", *report["totals"]],
                  [{"campaign_id": key, **metric} for key, metric in campaigns.items()])
        write_csv(output / "campaign_spend_clean.csv", ["campaign_id", "spend_record_id", "spend"],
                  [{"campaign_id": row[cs["id"]],
                    "spend_record_id": row[cs["record_id"]] if grain == "spend_record" else row[cs["id"]],
                    "spend": row[cs["spend"]]} for row in crows])
        write_csv(output / "leads_clean.csv", ["lead_id", "campaign_id"],
                  [{"lead_id": key, "campaign_id": value} for key, value in leads.items()])
        write_csv(output / "opportunities_clean.csv", ["opportunity_id", "lead_id", "campaign_id", "status", "revenue"],
                  [{"opportunity_id": key, "lead_id": row[ospec["lead_id"]],
                    "campaign_id": leads[row[ospec["lead_id"]]], "status": row[ospec["status"]],
                    "revenue": row[ospec["revenue"]]} for key, row in opportunities.items()])
        write_text(output / "reconciliation.md", "# Reconciliation\n\nClean CSVs project explicitly mapped fields only; "
                   "unmapped fields remain in raw inputs. Identical full opportunity records collapse; "
                   "spend/lead IDs remain unique. Blank metric cells mean undefined or unsupported, not zero.\n\n"
                   + "```json\n" + json_text({"source_totals": source_totals,
                                                  "reconciliation": report["reconciliation"],
                                                  "semantics": report["semantics"]}) + "\n```\n")
        write_text(output / "audit.md", "# Metrics audit\n\n```json\n" + json_text(receipt) + "\n```\n")
    return report


@dataclass(frozen=True)
class Assumption:
    campaign_id: str
    marginal_return: Decimal
    min_dollars: int
    max_dollars: int
    eligible: bool = True


def _integer(value: Any, label: str) -> int:
    if type(value) is not int or value < 0:
        raise ValueError(f"{label} must be a nonnegative integer")
    return value


def _assumptions(assumptions: Sequence[Assumption]) -> dict[str, Assumption]:
    checked = {}
    for item in assumptions:
        if not isinstance(item.campaign_id, str) or is_null(item.campaign_id) or item.campaign_id in checked:
            raise ValueError("Campaign IDs must be unique, nonnull strings")
        _integer(item.min_dollars, "minimum")
        _integer(item.max_dollars, "maximum")
        if item.min_dollars > item.max_dollars or type(item.eligible) is not bool:
            raise ValueError("Invalid bounds or eligibility")
        if not item.eligible and item.min_dollars:
            raise ValueError("Ineligible campaign cannot have a positive minimum")
        checked[item.campaign_id] = replace(item, marginal_return=decimal_value(item.marginal_return, "marginal return"))
    if not checked:
        raise ValueError("At least one campaign assumption is required")
    return checked


def optimize(assumptions: Sequence[Assumption], budget: int,
             additional_constraints: Any = None) -> dict[str, int]:
    """Exact full-budget dollars; lexical campaign ID breaks equal-return ties."""
    if additional_constraints is not None and additional_constraints != [] and additional_constraints != {}:
        raise NotImplementedError("Additional linear constraints are unsupported; none were ignored")
    _integer(budget, "budget")
    items = _assumptions(assumptions)
    eligible = [a for a in items.values() if a.eligible]
    minimum = sum(a.min_dollars for a in eligible)
    maximum = sum(a.max_dollars for a in eligible)
    if not minimum <= budget <= maximum:
        raise ValueError(f"Infeasible budget {budget}: minimum {minimum}, capacity {maximum}")
    allocation = {key: a.min_dollars if a.eligible else 0 for key, a in sorted(items.items())}
    remaining = budget - minimum
    # A separate stable sort avoids negating/rounding high-precision Decimals.
    ranked = sorted(sorted(eligible, key=lambda a: a.campaign_id),
                    key=lambda a: a.marginal_return, reverse=True)
    for item in ranked:
        added = min(remaining, item.max_dollars - allocation[item.campaign_id])
        allocation[item.campaign_id] += added
        remaining -= added
    return allocation


def _check_allocation(items: Mapping[str, Assumption], allocation: Mapping[str, int]) -> None:
    if set(items) != set(allocation):
        raise ValueError("Allocation must include every campaign, including zeroes")
    for key, amount in allocation.items():
        _integer(amount, "allocation")
        item = items[key]
        if (not item.eligible and amount != 0) or (item.eligible and not item.min_dollars <= amount <= item.max_dollars):
            raise ValueError(f"Allocation violates eligibility/bounds: {key}")


def forecast(assumptions: Sequence[Assumption], allocation: Mapping[str, int],
             context: Mapping[str, str]) -> dict[str, Any]:
    """Conditional incremental revenue, not a causal estimate or promise."""
    for key in ("revenue_definition", "horizon", "rationale"):
        _required_text(context, key)
    items = _assumptions(assumptions)
    _check_allocation(items, allocation)
    values = {key: exact_product(item.marginal_return, allocation[key]) for key, item in sorted(items.items())}
    return {"campaign_revenue": values, "total_revenue": exact_sum(list(values.values())),
            "budget": sum(allocation.values()), "context": dict(context),
            "warning": "Conditional constant-marginal-return scenario; historical averages do not establish causal incremental returns."}


def sensitivity(assumptions: Sequence[Assumption], budget: int,
                scenarios: Mapping[str, Mapping[str, Any]], context: Mapping[str, str]) -> dict[str, Any]:
    items = _assumptions(assumptions)
    fixed = optimize(list(items.values()), budget)
    results = {}
    for name, overrides in scenarios.items():
        if not isinstance(name, str) or not name.strip() or not isinstance(overrides, Mapping):
            raise ValueError("Scenarios require nonblank names and campaign-return mappings")
        if set(overrides) - set(items):
            raise ValueError("Scenario contains unknown campaign IDs")
        changed = [replace(a, marginal_return=decimal_value(overrides.get(key, a.marginal_return)))
                   for key, a in items.items()]
        reoptimized = optimize(changed, budget)
        ranked = sorted(sorted((a for a in changed if a.eligible), key=lambda a: a.campaign_id),
                        key=lambda a: a.marginal_return, reverse=True)
        results[name] = {"ranking": [a.campaign_id for a in ranked],
                         "fixed_allocation": fixed,
                         "fixed_forecast": forecast(changed, fixed, context),
                         "reoptimized_allocation": reoptimized,
                         "reoptimized_forecast": forecast(changed, reoptimized, context),
                         "allocation_changed": fixed != reoptimized}
    return results


def attach_plan(report: Mapping[str, Any], assumptions: Sequence[Assumption], budget: int,
                scenarios: Mapping[str, Mapping[str, Any]], context: Mapping[str, str]) -> dict[str, Any]:
    """Attach reproducible assumptions/forecasts for the optional presentation audit."""
    if set(a.campaign_id for a in assumptions) != set(report["campaigns"]):
        raise ValueError("Plan campaigns must match reconciled campaigns, including zeroes")
    allocation = optimize(assumptions, budget)
    result = dict(report)
    result["plan"] = {"assumptions": [asdict(a) for a in assumptions], "budget": budget,
                      "scenario_overrides": dict(scenarios), "context": dict(context),
                      "allocation": allocation, "forecast": forecast(assumptions, allocation, context),
                      "scenarios": sensitivity(assumptions, budget, scenarios, context)}
    return result


def _same(actual: Any, expected: Any, label: str) -> None:
    if json_text(actual) != json_text(expected):
        raise ValueError(f"Audit failed: {label}")


def _digest(report: Mapping[str, Any]) -> str:
    return hashlib.sha256(json_text(report).encode("utf-8")).hexdigest()


def audit_report(report: Mapping[str, Any], expected_totals: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """Recompute metrics/plan, reconcile source controls, optionally independent totals."""
    campaigns = report["campaigns"]
    if not campaigns:
        raise ValueError("Audit failed: empty campaign metrics")
    for key, metric in campaigns.items():
        for field in COUNT_FIELDS:
            _integer(metric[field], field)
        for field in ("spend", "won_revenue"):
            if decimal_value(metric[field]) < 0:
                raise ValueError("Audit failed: negative totals")
        if metric["wins"] + metric["losses"] + metric["open"] != metric["opportunities"]:
            raise ValueError("Audit failed: opportunity partition")
        _same(metric, _finish_metrics({f: metric[f] for f in TOTAL_FIELDS}), f"campaign {key} metrics")
    totals = _aggregate_metrics(campaigns)
    _same(report["totals"], totals, "reported totals")
    source = report["source_totals"]
    for field in TOTAL_FIELDS:
        if decimal_value(source[field]) != decimal_value(totals[field]):
            raise ValueError(f"Audit failed: source {field}")
    if expected_totals is not None:
        if set(expected_totals) != set(TOTAL_FIELDS):
            raise ValueError("Independent expected totals must specify every control total")
        for field in TOTAL_FIELDS:
            if decimal_value(expected_totals[field]) != decimal_value(totals[field]):
                raise ValueError(f"Audit failed: independent {field}")
    reconciliation = report["reconciliation"]
    for field in ("raw_spend_rows", "raw_lead_rows", "raw_opportunity_rows", "identical_opportunity_rows_collapsed"):
        _integer(reconciliation[field], field)
    if (reconciliation["raw_spend_rows"] != totals["spend_records"]
            or reconciliation["raw_lead_rows"] != totals["leads"]
            or reconciliation["raw_opportunity_rows"] != totals["opportunities"] + reconciliation["identical_opportunity_rows_collapsed"]):
        raise ValueError("Audit failed: row count reconciliation")
    if "plan" in report:
        plan = report["plan"]
        assumptions = [Assumption(**a) for a in plan["assumptions"]]
        rebuilt = attach_plan({"campaigns": campaigns}, assumptions, plan["budget"],
                              plan["scenario_overrides"], plan["context"])["plan"]
        _same(plan, rebuilt, "allocation, forecast or sensitivity")
    return {"passed": True, "report_sha256": _digest(report),
            "independent_totals_checked": expected_totals is not None,
            "scope": "Arithmetic and source controls; not source authenticity or causal validation."}


def render_html(report: Mapping[str, Any], validation: Mapping[str, Any] | None) -> str:
    if not validation or validation.get("passed") is not True or validation.get("report_sha256") != _digest(report):
        raise ValueError("A passing, content-matched audit receipt is required")
    audit_report(report)
    payload = html.escape(json_text(report), quote=True)
    return ('<!doctype html>\n<html lang="en"><head><meta charset="utf-8">'
            '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'none\'">'
            '<title>Validated campaign analysis</title></head><body>'
            '<h1>Validated campaign analysis</h1><p>Arithmetic validated. Conditional forecasts '
            'are not causal claims. Review source definitions and privacy before sharing.</p>'
            f'<pre>{payload}</pre></body></html>\n')



def read_assumptions(path: Path) -> list[Assumption]:
    header, rows, details = _read_csv(path)
    required = {"campaign_id", "marginal_return", "min_dollars", "max_dollars", "eligible"}
    if set(header) != required or len(header) != len(required) or details["malformed_rows"]:
        raise ValueError("Assumptions require exactly the documented CSV columns and valid rows")
    result = []
    for row in rows:
        if row["eligible"] not in {"true", "false"}:
            raise ValueError("eligible must be exactly true or false")
        if not all(re.fullmatch(r"\d+", row[key]) for key in ("min_dollars", "max_dollars")):
            raise ValueError("Bounds must be nonnegative integer dollar strings")
        result.append(Assumption(row["campaign_id"], decimal_value(row["marginal_return"]),
                                 int(row["min_dollars"]), int(row["max_dollars"]), row["eligible"] == "true"))
    _assumptions(result)
    return result


def _standalone_paths(source: str, destination: str) -> tuple[Path, Path]:
    source_path, destination_path = Path(source).resolve(), Path(destination).absolute()
    _guard_output(destination_path)
    if _overlap(source_path, destination_path.resolve()):
        raise ValueError("Input/output overlap is forbidden")
    return source_path, destination_path


def _configuration_file(path: str, mode: str, output: Path) -> Path:
    original, resolved = Path(path).absolute(), Path(path).resolve()
    _live_path(original, mode)
    _live_path(resolved, mode)
    if _overlap(resolved, output):
        raise ValueError("Configuration input/output overlap is forbidden")
    return resolved


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("profile", "reconcile", "allocate"):
        sub = commands.add_parser(name)
        sub.add_argument("--input-root", default="data")
        sub.add_argument("--output-root", default="outputs")
        sub.add_argument("--mode", choices=("live", "synthetic"), default="live")
        if name == "reconcile":
            sub.add_argument("--mapping", required=True)
        if name == "allocate":
            sub.add_argument("--assumptions", required=True, help="CSV path relative to input root")
            sub.add_argument("--budget", type=int, required=True)
            sub.add_argument("--constraints", help="JSON file; nonempty constraints are rejected")
            sub.add_argument("--scenarios", help="JSON file of explicit return overrides")
            for field in ("revenue-definition", "horizon", "rationale"):
                sub.add_argument("--" + field, required=True)
    present = commands.add_parser("present")
    present.add_argument("--report", required=True)
    present.add_argument("--output", required=True)
    present.add_argument("--expected-totals", help="Independent control-total JSON (recommended)")
    args = parser.parse_args(argv)
    try:
        if args.command in {"profile", "reconcile", "allocate"}:
            root, output = validate_paths(args.input_root, args.output_root, args.mode)
            if args.command == "profile":
                profile_inputs(root, output, args.mode)
            elif args.command == "reconcile":
                reconcile(root, read_json(_configuration_file(args.mapping, args.mode, output)), args.mode, output)
            else:
                assumptions = read_assumptions(input_file(root, args.assumptions, args.mode))
                constraints = read_json(_configuration_file(args.constraints, args.mode, output)) if args.constraints else None
                allocation = optimize(assumptions, args.budget, constraints)
                context = {key: getattr(args, key) for key in ("revenue_definition", "horizon", "rationale")}
                overrides = read_json(_configuration_file(args.scenarios, args.mode, output)) if args.scenarios else {}
                result = {"assumptions": [asdict(a) for a in assumptions],
                          "allocation": allocation, "forecast": forecast(assumptions, allocation, context),
                          "scenarios": sensitivity(assumptions, args.budget,
                                                   overrides, context)}
                output.mkdir(parents=True, exist_ok=True)
                write_csv(output / "allocation.csv", ["campaign_id", "allocation_dollars"],
                          [{"campaign_id": key, "allocation_dollars": value} for key, value in allocation.items()])
                write_csv(output / "forecast_assumptions.csv",
                          ["campaign_id", "marginal_return", "min_dollars", "max_dollars", "eligible"],
                          [{**asdict(a), "eligible": str(a.eligible).lower()} for a in assumptions])
                scenario_rows = []
                for name, scenario in result["scenarios"].items():
                    for assumption in assumptions:
                        key = assumption.campaign_id
                        scenario_rows.append({"scenario": name, "campaign_id": key,
                                              "assumed_marginal_return": overrides[name].get(key, assumption.marginal_return),
                                              "fixed_allocation_dollars": scenario["fixed_allocation"][key],
                                              "reoptimized_allocation_dollars": scenario["reoptimized_allocation"][key],
                                              "fixed_incremental_revenue": scenario["fixed_forecast"]["campaign_revenue"][key],
                                              "reoptimized_incremental_revenue": scenario["reoptimized_forecast"]["campaign_revenue"][key]})
                write_csv(output / "scenarios.csv", ["scenario", "campaign_id", "assumed_marginal_return",
                          "fixed_allocation_dollars", "reoptimized_allocation_dollars", "fixed_incremental_revenue",
                          "reoptimized_incremental_revenue"], scenario_rows)
                write_json(output / "forecast.json", result)
                write_text(output / "audit.md", "# Allocation audit\n\nExact budget, integer bounds, eligibility, finite "
                           "explicit returns and scenario recomputations validated. No additional linear constraints "
                           "supported. Scope: allocation/conditional forecasts only, not source historical metrics.\n\n"
                           + "```json\n" + json_text(result) + "\n```\n")
        elif args.command == "present":
            source, destination = _standalone_paths(args.report, args.output)
            audit_destination = destination.parent / "audit.md"
            protected_inputs = {source}
            if args.expected_totals:
                protected_inputs.add(Path(args.expected_totals).resolve())
            if (destination.resolve() in protected_inputs or audit_destination.resolve() in protected_inputs
                    or destination.resolve() == audit_destination.resolve()):
                raise ValueError("Presentation/audit output overlaps an input or each other")
            _guard_output(audit_destination)
            report = read_json(source)
            validation = audit_report(report, read_json(Path(args.expected_totals)) if args.expected_totals else None)
            write_text(destination, render_html(report, validation))
            write_text(audit_destination, "# Presentation audit\n\n```json\n" + json_text(validation) + "\n```\n")
        return 0
    except (ValueError, KeyError, TypeError, OSError, NotImplementedError) as exc:
        parser.exit(2, f"ERROR: {exc}\n")


if __name__ == "__main__":
    raise SystemExit(main())
