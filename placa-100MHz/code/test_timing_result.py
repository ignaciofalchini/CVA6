"""Classifier fault injection and regression against real historical reports.

The optional historical tests copy report text into temporary parser fixtures.
Their dummy DCP/marker do not assert that a new Vivado implementation ran.
"""
import json
from pathlib import Path
import shutil
import tempfile
import unittest

from timing_result import CHECKS, REPORTS, classify_reports


ROOT = Path(__file__).resolve().parent
FPGA = Path("/home/nachofalchi/data/fpga-work")
PASSED_91 = FPGA / "timing-preparation/pl0_91mhz_20261022/reports_aggressive"
FAILED_100 = FPGA / "timing-preparation/focused_physical_20261021/satp004_recovery/runs/signoff003"


def fixture(folder, *, failed=False, period=10.0, constant_pins=False, bus_failed=False):
    """Representative text layout with four real-shaped bus-skew constraints."""
    (folder / "execution.json").write_text(json.dumps({
        "execution": "complete", "period_ns": period, "variant_regs": 2,
    }))
    (folder / "final.dcp").write_text("parser fixture only; not a real checkpoint")
    columns = ("WNS(ns) TNS(ns) TNS Failing Endpoints TNS Total Endpoints "
               "WHS(ns) THS(ns) THS Failing Endpoints THS Total Endpoints "
               "WPWS(ns) TPWS(ns) TPWS Failing Endpoints TPWS Total Endpoints")
    row = "-0.553 -434.730 1716 96451" if failed else "0.123 0.000 0 96451"
    verdict = "Timing constraints are not met." if failed else "All user specified timing constraints are met."
    (folder / "timing_summary.rpt").write_text(
        "| Design State : Physopt postRoute\n"
        "| Command : report_timing_summary -delay_type min_max -report_unconstrained\n"
        "Design Timing Summary\n" + columns + "\n------- ------- -------\n"
        + row + " 0.004 0.000 0 96435 3.500 0.000 0 35286\n\n" + verdict + "\n")
    pins = json.loads((ROOT / "allowed_constant_clock_pins.json").read_text())["pin_names"] if constant_pins else []
    count = len(pins)
    checks = [f"{i}. checking {name} ({count if name == 'unconstrained_internal_endpoints' else 0})"
              for i, name in enumerate(sorted(CHECKS), 1)]
    details = (
        f"4. checking unconstrained_internal_endpoints ({count})\n------------------------\n"
        " There are 0 pins that are not constrained for maximum delay.\n\n"
        f" There are {count} pins that are not constrained for maximum delay due to constant clock. (MEDIUM)\n\n"
        + "\n".join(pins) + "\n\n5. checking no_input_delay (0)\n----------------\n")
    (folder / "check_timing.rpt").write_text("check_timing report\n" + "\n".join(checks) + "\n\n" + details)
    (folder / "route_status.rpt").write_text(
        "Design Route Status\n"
        "# of routable nets..................... : 88351 :\n"
        "# of fully routed nets................. : 88351 :\n"
        "# of nets with routing errors.......... : 0 :\n")
    for name, title in (("drc", "Report DRC"), ("methodology", "Report Methodology")):
        (folder / f"{name}.rpt").write_text(
            f"{title}\n1. REPORT SUMMARY\n-----------------\n"
            "Checks found: 2\n| Rule | Severity | Description | Checks |\n"
            "| DPIP-2 | Warning | Input pipelining | 2 |\n"
            "2. REPORT DETAILS\n-----------------\nDPIP-2#1 Warning\n")
    bus = "Bus Skew Report\n1. Bus Skew Report Summary\n--------------------------\n"
    slack = -0.25 if bus_failed else 8.5
    actual = 10.25 if bus_failed else 1.5
    for index in range(1, 5):
        bus += f"{index} {index + 60} [get_cells from] [get_cells to]\n   Slow 10.000 {actual:.3f} {slack:.3f}\n"
    bus += "\n2. Bus Skew Report Per Constraint\n---------------------------------\n"
    for index in range(1, 5):
        bus += f"Id: {index}\nSlack ({'VIOLATED' if bus_failed else 'MET'}) : {slack:.3f}ns (requirement - actual skew)\n"
    (folder / "bus_skew.rpt").write_text(bus)
    (folder / "clocks.rpt").write_text(
        "Clock Report\nClock Period(ns) Waveform(ns) Attributes Sources\n"
        f"clk_pl_0 {period:.3f} {{0.000 {period / 2:.3f}}} P "
        "{i_ps_ddr/kr260_ps_ddr_bd_i/zynq_ultra_ps_e_0/inst/PS8_i/PLCLK[0]}\n")


class ClassifierTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.folder = Path(self.temp.name)
        fixture(self.folder)

    def result(self):
        return classify_reports(self.folder)

    def change(self, name, before, after):
        path = self.folder / name
        text = path.read_text()
        self.assertIn(before, text)
        path.write_text(text.replace(before, after))

    def invalid(self, reason=None):
        result = self.result()
        self.assertEqual(result["status"], "invalid", result)
        self.assertFalse(result["fallback_allowed"])
        if reason:
            self.assertIn(reason, result["reasons"])

    def test_pass_means_stop_without_fallback(self):
        result = self.result()
        self.assertEqual(result["status"], "timing_passed", result)
        self.assertFalse(result["fallback_allowed"])
        self.assertEqual(result["metrics"]["bus_skew_constraints"], 4)

    def test_120mhz_report_rounding_is_valid(self):
        period = 1000.0 / 120.0
        fixture(self.folder, period=period)
        result = classify_reports(self.folder, expected_period=period)
        self.assertEqual(result['status'], 'timing_passed', result)

    def test_120mhz_report_rejects_wrong_rounded_clock(self):
        period = 1000.0 / 120.0
        fixture(self.folder, period=period)
        self.change('clocks.rpt', '8.333', '8.334')
        result = classify_reports(self.folder, expected_period=period)
        self.assertEqual(result['status'], 'invalid', result)
        self.assertIn('primary_clock_invalid', result['reasons'])

    def test_120mhz_unrounded_execution_target_stays_strict(self):
        period = 1000.0 / 120.0
        fixture(self.folder, period=period)
        path = self.folder / 'execution.json'
        marker = json.loads(path.read_text())
        marker['period_ns'] = 8.333
        path.write_text(json.dumps(marker))
        result = classify_reports(self.folder, expected_period=period)
        self.assertEqual(result['status'], 'invalid', result)
        self.assertIn('execution_period_invalid', result['reasons'])
        self.assertEqual(len(result["report_sha256"]), 7)

    def test_valid_negative_timing_allows_fallback(self):
        fixture(self.folder, failed=True)
        result = self.result()
        self.assertEqual(result["status"], "timing_failed", result)
        self.assertTrue(result["fallback_allowed"])
        self.assertEqual(result["metrics"]["wns_ns"], -0.553)

    def test_invalid_timing_failure_never_allows_fallback(self):
        fixture(self.folder, failed=True)
        (self.folder / "drc.rpt").unlink()
        self.invalid("drc_missing_or_unreadable")

    def test_hold_and_pulse_failure_allow_fallback_after_validation(self):
        for before, after in (("0.004 0.000 0 96435", "-0.004 -0.010 2 96435"),
                              ("3.500 0.000 0 35286", "-0.010 -0.100 2 35286")):
            with self.subTest(before=before):
                fixture(self.folder)
                self.change("timing_summary.rpt", before, after)
                self.change("timing_summary.rpt", "All user specified timing constraints are met.",
                            "Timing constraints are not met.")
                self.assertEqual(self.result()["status"], "timing_failed", self.result())

    def test_incomplete_execution(self):
        self.change("execution.json", '"complete"', '"running"')
        self.invalid("execution_incomplete")

    def test_corrupt_marker(self):
        (self.folder / "execution.json").write_text("{broken")
        self.invalid("execution_marker_invalid")

    def test_nonzero_returncode_even_with_reports(self):
        marker = json.loads((self.folder / "execution.json").read_text())
        marker["returncode"] = 1
        (self.folder / "execution.json").write_text(json.dumps(marker))
        self.invalid("tool_returncode_nonzero")

    def test_missing_or_empty_checkpoint(self):
        (self.folder / "final.dcp").unlink()
        self.invalid("final_checkpoint_missing")
        (self.folder / "final.dcp").touch()
        self.invalid("final_checkpoint_empty")

    def test_corrupt_or_empty_report(self):
        (self.folder / "clocks.rpt").write_bytes(b"\xff")
        self.invalid("clocks_missing_or_unreadable")
        (self.folder / "clocks.rpt").write_text("")
        self.invalid("clocks_missing_or_unreadable")

    def test_nan_infinite_and_malformed_timing(self):
        for value in ("NaN", "inf", "-inf", "bad"):
            with self.subTest(value=value):
                fixture(self.folder)
                self.change("timing_summary.rpt", "0.123", value)
                self.invalid("timing_metrics_invalid")

    def test_no_endpoints_or_missing_timing_columns(self):
        self.change("timing_summary.rpt", "0 96451", "0 0")
        self.invalid("timing_metrics_invalid")
        fixture(self.folder)
        self.change("timing_summary.rpt", "0.123 0.000", "0.123")
        self.invalid("timing_metrics_invalid")

    def test_duplicate_design_summary_invalid(self):
        path = self.folder / "timing_summary.rpt"
        path.write_text(path.read_text() + "\nWNS(ns) TNS(ns)\n---\n0 0\n")
        self.invalid("design_timing_summary_missing_or_ambiguous")

    def test_synthesis_report_is_not_final_timing(self):
        self.change("timing_summary.rpt", "Physopt postRoute", "Synthesized")
        self.invalid("timing_not_post_route")

    def test_metrics_and_text_must_agree(self):
        self.change("timing_summary.rpt", "All user specified timing constraints are met.",
                    "Timing constraints are not met.")
        self.invalid("timing_verdict_missing_or_inconsistent")

    def test_incomplete_routing_with_zero_errors_invalid(self):
        self.change("route_status.rpt", "fully routed nets................. : 88351", "fully routed nets................. : 88350")
        self.invalid("routing_incomplete_or_errors")

    def test_nonzero_routing_errors_invalid(self):
        self.change("route_status.rpt", "errors.......... : 0", "errors.......... : 1")
        self.invalid("routing_incomplete_or_errors")

    def test_missing_route_counts_invalid(self):
        self.change("route_status.rpt", "# of routable nets", "# of unknown nets")
        self.invalid("route_routable_nets_missing_or_ambiguous")

    def test_wrong_clock_or_marker_period_invalid(self):
        self.change("clocks.rpt", "clk_pl_0 10.000", "clk_pl_0 11.000")
        self.invalid("primary_clock_invalid")
        fixture(self.folder)
        self.change("execution.json", '"period_ns": 10.0', '"period_ns": 11.0')
        self.invalid("execution_period_invalid")

    def test_wrong_clock_source_invalid(self):
        self.change("clocks.rpt", "/PS8_i/PLCLK[0]", "/wrong_clock")
        self.invalid("primary_clock_invalid")

    def test_active_unconstrained_or_missing_checks_invalid(self):
        self.change("check_timing.rpt", "There are 0 pins that are not constrained", "There are 1 pins that are not constrained")
        self.invalid("active_unconstrained_endpoints")
        fixture(self.folder)
        self.change("check_timing.rpt", "checking no_clock (0)", "checking omitted_clock (0)")
        self.invalid("constraint_checks_missing")

    def test_exact_audited_constant_pins_accepted(self):
        fixture(self.folder, constant_pins=True)
        self.assertEqual(self.result()["status"], "timing_passed", self.result())
        self.assertEqual(self.result()["metrics"]["constant_clock_pin_count"], 75)

    def test_same_constant_pin_count_different_pin_invalid(self):
        fixture(self.folder, constant_pins=True)
        self.change("check_timing.rpt", "ack_q_reg/D", "other_q_reg/D")
        self.invalid("constant_clock_pin_set_or_cause_changed")

    def test_same_pins_wrong_unconstrained_cause_invalid(self):
        fixture(self.folder, constant_pins=True)
        self.change("check_timing.rpt", "due to constant clock.", "due to another cause.")
        self.invalid("constant_clock_pin_set_or_cause_changed")

    def test_constraint_problem_invalid_before_negative_timing(self):
        fixture(self.folder, failed=True)
        self.change("check_timing.rpt", "checking no_clock (0)", "checking no_clock (2)")
        self.invalid("constraint_no_clock=2")

    def test_existing_rule_warnings_are_allowed(self):
        for name in ("drc", "methodology"):
            self.change(f"{name}.rpt", "Input pipelining", "Existing asynchronous reset warning")
        self.assertEqual(self.result()["status"], "timing_passed", self.result())

    def test_drc_and_methodology_critical_findings_invalid(self):
        for name in ("drc", "methodology"):
            with self.subTest(name=name):
                fixture(self.folder)
                self.change(f"{name}.rpt", "| Warning |", "| Critical Warning |")
                self.invalid(f"{name}_errors_or_critical_warnings")

    def test_truncated_rule_summary_invalid(self):
        self.change("drc.rpt", "Checks found: 2", "Checks found: 3")
        self.invalid("drc_summary_incomplete")

    def test_bus_skew_failure_is_timing_failure(self):
        fixture(self.folder, bus_failed=True)
        result = self.result()
        self.assertEqual(result["status"], "timing_failed", result)
        self.assertTrue(result["fallback_allowed"])
        self.assertIn("bus_skew_violation", result["reasons"])

    def test_truncated_or_nan_bus_skew_invalid(self):
        self.change("bus_skew.rpt", "Id: 4", "missing: 4")
        self.invalid("bus_skew_metrics_invalid")
        fixture(self.folder)
        self.change("bus_skew.rpt", "Slow 10.000", "Slow NaN")
        self.invalid("bus_skew_metrics_invalid")

    def test_error_report_invalid(self):
        with (self.folder / "drc.rpt").open("a") as stream:
            stream.write("\nERROR: [Mock 1-1] failed\n")
        self.invalid("drc_tool_error")

    def historical(self, source, period, expected_status):
        if not all((source / f"{name}.rpt").is_file() for name in REPORTS):
            self.skipTest("historical reports unavailable on this machine")
        for name in REPORTS:
            shutil.copyfile(source / f"{name}.rpt", self.folder / f"{name}.rpt")
        (self.folder / "execution.json").write_text(json.dumps({
            "execution": "complete", "period_ns": period, "variant_regs": 2,
        }))
        result = classify_reports(self.folder, period)
        self.assertEqual(result["status"], expected_status, result)
        self.assertEqual(result["fallback_allowed"], expected_status == "timing_failed")

    def test_real_historical_90_9mhz_passed_reports(self):
        self.historical(PASSED_91, 11.0, "timing_passed")

    def test_real_historical_100mhz_failed_reports(self):
        self.historical(FAILED_100, 10.0, "timing_failed")


if __name__ == "__main__":
    unittest.main()
