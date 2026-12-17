"""Classify this KR260 flow's completed post-route reports, validity first.

Only ``timing_failed`` permits the coordinator to try LAT_CONV=3. Tool failures,
missing reports and incomplete constraints are ``invalid`` and must stop it.
This module reads reports; it never runs Vivado or programs hardware.
"""
from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path
import re


REPORTS = (
    "timing_summary", "check_timing", "route_status", "drc",
    "methodology", "bus_skew", "clocks",
)
CHECKS = {
    "no_clock", "constant_clock", "pulse_width_clock",
    "unconstrained_internal_endpoints", "no_input_delay", "no_output_delay",
    "multiple_clock", "generated_clocks", "loops", "partial_input_delay",
    "partial_output_delay", "latch_loops",
}
METRICS = (
    "wns_ns", "tns_ns", "setup_failing_endpoints", "setup_total_endpoints",
    "whs_ns", "ths_ns", "hold_failing_endpoints", "hold_total_endpoints",
    "wpws_ns", "tpws_ns", "pulse_failing_endpoints", "pulse_total_endpoints",
)


def _number(value):
    if isinstance(value, bool):
        raise ValueError("boolean numeric value")
    result = float(value)
    if not math.isfinite(result):
        raise ValueError("non-finite numeric value")
    return result


def _timing(text, metrics, reasons):
    if not re.search(r"Design State\s*:\s*(?:Fully Routed|Physopt postRoute)\b", text):
        reasons.append("timing_not_post_route")
    if "-delay_type min_max" not in text:
        reasons.append("timing_min_max_not_verified")
    headers = list(re.finditer(r"^\s*WNS\(ns\)\s+TNS\(ns\)[^\n]*$", text, re.M))
    if len(headers) != 1:
        reasons.append("design_timing_summary_missing_or_ambiguous")
        return None
    lines = text[headers[0].end():].splitlines()
    row = next((line.split() for line in lines if line.strip() and
                not set(line.strip()) <= {"-", " "}), [])
    try:
        if len(row) != 12:
            raise ValueError("expected 12 timing columns")
        values = [_number(value) for value in row]
        for index in (2, 3, 6, 7, 10, 11):
            if not re.fullmatch(r"\d+", row[index]):
                raise ValueError("invalid endpoint count")
            values[index] = int(row[index])
        for failing, total in ((2, 3), (6, 7), (10, 11)):
            if values[total] <= 0 or not 0 <= values[failing] <= values[total]:
                raise ValueError("missing endpoints or inconsistent counts")
        if any(values[index] > 0 for index in (1, 5, 9)):
            raise ValueError("positive total negative slack")
    except (ValueError, TypeError, OverflowError):
        reasons.append("timing_metrics_invalid")
        return None
    metrics.update(zip(METRICS, values))
    failed = any(values[index] < 0 for index in (0, 1, 4, 5, 8, 9)) or any(
        values[index] != 0 for index in (2, 6, 10))
    met_text = "All user specified timing constraints are met." in text
    failed_text = "Timing constraints are not met." in text
    if met_text == failed_text or met_text == failed:
        reasons.append("timing_verdict_missing_or_inconsistent")
    return failed


def _constraints(text, metrics, reasons):
    found = {}
    for name, value in re.findall(r"checking\s+(\w+)\s+\((\d+)\)", text):
        count = int(value)
        if name in found and found[name] != count:
            reasons.append("constraint_counts_inconsistent")
        found[name] = count
    metrics["constraint_counts"] = found
    if not CHECKS.issubset(found):
        reasons.append("constraint_checks_missing")
        return
    for name, count in found.items():
        if count and name != "unconstrained_internal_endpoints":
            reasons.append(f"constraint_{name}={count}")
    section = re.search(
        r"^\d+\.\s+checking unconstrained_internal_endpoints\s+\(\d+\)\s*\n-+\s*\n"
        r"(.*?)(?=^\d+\.\s+checking|\Z)", text, re.M | re.S)
    if not section:
        reasons.append("unconstrained_details_missing")
        return
    body = section[1]
    active = re.findall(r"There are (\d+) pins that are not constrained for maximum delay\.", body)
    constant = re.findall(
        r"There are (\d+) pins that are not constrained for maximum delay due to constant clock\.", body)
    if len(active) != 1 or int(active[0]) != 0:
        reasons.append("active_unconstrained_endpoints")
    pins = [line.strip() for line in body.splitlines()
            if re.fullmatch(r"\S+/\S+", line.strip())]
    try:
        allowed = json.loads(Path(__file__).with_name("allowed_constant_clock_pins.json").read_text())["pin_names"]
        if len(allowed) != len(set(allowed)) or len(allowed) != 75:
            raise ValueError("invalid frozen list")
    except (OSError, ValueError, KeyError, TypeError):
        reasons.append("constant_clock_allowlist_invalid")
        return
    count = found["unconstrained_internal_endpoints"]
    metrics["constant_clock_pin_count"] = len(pins)
    if count == 0:
        if pins or (constant and any(int(n) for n in constant)):
            reasons.append("constant_clock_pin_count_inconsistent")
    elif (constant != [str(count)] or count != len(pins) or len(pins) != len(set(pins))
          or set(pins) != set(allowed)):
        reasons.append("constant_clock_pin_set_or_cause_changed")


def _routing(text, metrics, reasons):
    counts = {}
    for label, key in (("routable nets", "routable_nets"),
                       ("fully routed nets", "fully_routed_nets"),
                       ("nets with routing errors", "routing_errors")):
        found = re.findall(r"# of " + label + r"\.*\s*:\s*(\d+)\s*:", text, re.I)
        if len(found) != 1:
            reasons.append(f"route_{key}_missing_or_ambiguous")
        else:
            counts[key] = int(found[0])
    metrics.update(counts)
    if len(counts) == 3 and (counts["routing_errors"] or counts["routable_nets"] <= 0
                            or counts["routable_nets"] != counts["fully_routed_nets"]):
        reasons.append("routing_incomplete_or_errors")


def _rule_report(text, title, name, metrics, reasons):
    if title not in text:
        reasons.append(f"{name}_report_invalid")
        return
    section = re.search(r"^1\. REPORT SUMMARY\s*\n-+\s*\n(.*?)"
                        r"(?=^2\. REPORT DETAILS|\Z)", text, re.M | re.S)
    summary = section[1] if section else text
    counts = re.findall(r"Checks found:\s*(\d+)", summary)
    rows = re.findall(r"\|\s*([\w-]+)\s*\|\s*([^|]+?)\s*\|[^|]*\|\s*(\d+)\s*\|", summary)
    if not counts and re.search(r"No (?:DRC |methodology )?violations found\.?", text, re.I):
        metrics[f"{name}_checks"] = 0
        return
    if len(counts) != 1 or sum(int(n) for _, _, n in rows) != int(counts[0]):
        reasons.append(f"{name}_summary_incomplete")
        return
    metrics[f"{name}_checks"] = int(counts[0])
    if any(severity.strip().lower() not in {"warning", "advisory", "info"}
           for _, severity, count in rows if int(count)):
        reasons.append(f"{name}_errors_or_critical_warnings")


def _bus_skew(text, metrics, reasons):
    section = re.search(r"^1\. Bus Skew Report Summary\s*\n-+\s*\n(.*?)"
                        r"^2\. Bus Skew Report Per Constraint\s*\n-+", text, re.M | re.S)
    if not section:
        reasons.append("bus_skew_report_incomplete")
        return None
    rows = re.findall(r"\b(?:Slow|Fast)\s+(\S+)\s+(\S+)\s+(\S+)\s*$", section[1], re.M)
    ids = re.findall(r"^\s*(\d+)\s+\d+\s+", section[1], re.M)
    details = re.findall(r"^Id:\s*(\d+)\s*$", text, re.M)
    verdicts = re.findall(r"^Slack\s+\((MET|VIOLATED)\)\s*:\s*(\S+)ns", text, re.M)
    try:
        # This frozen debug-hub design contains four set_bus_skew constraints.
        if len(rows) != 4 or ids != ["1", "2", "3", "4"] or details != ids or len(verdicts) != 4:
            raise ValueError("missing bus-skew constraints or details")
        entries = [tuple(_number(value) for value in row) for row in rows]
        for (requirement, actual, slack), (verdict, detail_slack) in zip(entries, verdicts):
            if requirement <= 0 or actual < 0 or abs(requirement - actual - slack) > 0.0021:
                raise ValueError("invalid bus-skew metrics")
            if abs(_number(detail_slack) - slack) > 0.0021 or (slack >= 0) != (verdict == "MET"):
                raise ValueError("inconsistent bus-skew result")
    except (ValueError, TypeError, OverflowError):
        reasons.append("bus_skew_metrics_invalid")
        return None
    metrics["bus_skew_min_slack_ns"] = min(row[2] for row in entries)
    metrics["bus_skew_constraints"] = len(entries)
    return metrics["bus_skew_min_slack_ns"] < 0


def _clock(text, expected_period, metrics, reasons):
    matches = re.findall(r"^clk_pl_0\s+(\S+)\s+\{(\S+)\s+(\S+)\}\s+(\S+)\s+\{([^\n]+)\}\s*$", text, re.M)
    try:
        if len(matches) != 1:
            raise ValueError("primary clock absent or ambiguous")
        period, rise, fall, attrs, source = matches[0]
        period, rise, fall = map(_number, (period, rise, fall))
        metrics["reported_period_ns"] = period
        # report_clocks rounds ns values to three decimal places. The execution
        # marker separately checks the unrounded target; allow only the report's
        # half-unit rounding here (e.g. 8.333 / 4.167 for 120 MHz).
        if (abs(period - expected_period) > 0.00051 or abs(rise) > 0.00051
                or abs(fall - expected_period / 2) > 0.00051
                or "G" in attrs or "V" in attrs or not source.endswith("/PS8_i/PLCLK[0]")):
            raise ValueError("wrong primary clock period, waveform or source")
    except (ValueError, TypeError, OverflowError):
        reasons.append("primary_clock_invalid")


def classify_reports(folder: Path, expected_period=10.0) -> dict:
    """Return status/reasons/metrics; invalid reports never permit fallback.

    ``execution.json`` is the Tcl completion marker, written after all reports
    and ``final.dcp``. ``period_ns`` is checked independently against clocks.rpt.
    A process nonzero exit must also be rejected by the calling coordinator.
    """
    folder = Path(folder)
    reasons, metrics, reports = [], {}, {}
    result = {"status": "invalid", "reasons": reasons, "metrics": metrics,
              "fallback_allowed": False, "report_sha256": {}}
    try:
        expected_period = _number(expected_period)
        if expected_period <= 0:
            raise ValueError("nonpositive expected period")
        marker = json.loads((folder / "execution.json").read_text())
        if marker.get("execution") != "complete":
            reasons.append("execution_incomplete")
        if abs(_number(marker.get("period_ns")) - expected_period) > 0.00001:
            reasons.append("execution_period_invalid")
        if marker.get("variant_regs") not in (2, 3):
            reasons.append("execution_variant_invalid")
        if marker.get("returncode", 0) != 0:
            reasons.append("tool_returncode_nonzero")
    except (OSError, ValueError, TypeError, AttributeError, OverflowError):
        reasons.append("execution_marker_invalid")
        return result
    try:
        if (folder / "final.dcp").stat().st_size <= 0:
            reasons.append("final_checkpoint_empty")
    except OSError:
        reasons.append("final_checkpoint_missing")
    for report in REPORTS:
        try:
            data = (folder / f"{report}.rpt").read_bytes()
            if not data.strip():
                raise ValueError("empty report")
            reports[report] = data.decode("utf-8")
            result["report_sha256"][report] = hashlib.sha256(data).hexdigest()
        except (OSError, ValueError, UnicodeError):
            reasons.append(f"{report}_missing_or_unreadable")
    if len(reports) != len(REPORTS):
        return result
    for name, report in reports.items():
        if re.search(r"^\s*ERROR\s*:", report, re.M):
            reasons.append(f"{name}_tool_error")
    failed = _timing(reports["timing_summary"], metrics, reasons)
    _constraints(reports["check_timing"], metrics, reasons)
    _routing(reports["route_status"], metrics, reasons)
    _rule_report(reports["drc"], "Report DRC", "drc", metrics, reasons)
    _rule_report(reports["methodology"], "Report Methodology", "methodology", metrics, reasons)
    bus_failed = _bus_skew(reports["bus_skew"], metrics, reasons)
    _clock(reports["clocks"], expected_period, metrics, reasons)
    if reasons:
        return result
    result["status"] = "timing_failed" if failed or bus_failed else "timing_passed"
    result["fallback_allowed"] = result["status"] == "timing_failed"
    if failed:
        reasons.append("setup_hold_or_pulse_violation")
    if bus_failed:
        reasons.append("bus_skew_violation")
    return result
