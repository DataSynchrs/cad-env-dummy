"""Unit tests of tests/lib/faultfind.py (plain Python, no FreeCAD): python3 source/test_faultfind.py"""

import json
from pathlib import Path
import sys
import tempfile
import unittest

TASK = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TASK / "tests" / "lib"))

import faultfind as ff  # noqa: E402

KEY = {"faults": [{"id": "a", "groups": ["g1"], "labels": ["P-1-01"]},
                  {"id": "b", "groups": ["g2"], "labels": ["P-2-01", "P-2-02"]}],
       "harmless": [{"id": "h", "labels": ["P-3-01"]}],
       "kept": ["g3", "g4", "parts_identified"],
       "labels": ["BASE", "P-1-01", "P-2-01", "P-2-02", "P-3-01", "P-4-01", "P-4-02"],
       "repair_weight": 4, "report_weight": 1, "max_labels_per_entry": 4}
INPUT = {"g1": False, "g2": False, "g3": True, "g4": True, "parts_identified": True}
FIXED = {"g1": True, "g2": True, "g3": True, "g4": True, "parts_identified": True}
REPORT = [["P-1-01"], ["P-2-02"]]


class Context:
    """The part of cadcheck.Context that record() uses, and cadcheck's score rule."""

    def __init__(self):
        self.checks = {}

    def check(self, name, passed, *, weight, measured=None, expected=None, message=None):
        assert name not in self.checks
        self.checks[name] = {"pass": bool(passed), "weight": weight}

    def score(self):
        total = sum(c["weight"] for c in self.checks.values())
        return sum(c["weight"] for c in self.checks.values() if c["pass"]) / total


def score(passed, entries):
    return ff.score(KEY, passed, entries)["score"]


class Score(unittest.TestCase):
    def test_reference_fix_and_report_is_one(self):
        self.assertEqual(score(FIXED, REPORT), 1.0)

    def test_untouched_input_without_report_is_zero(self):
        self.assertEqual(score(INPUT, []), 0.0)

    def test_each_fault_fixed_alone_earns_its_share(self):
        self.assertEqual(score(dict(INPUT, g1=True), []), 0.4)
        self.assertEqual(score(dict(INPUT, g2=True), []), 0.4)

    def test_breaking_a_correct_sub_system_cancels_a_repair(self):
        self.assertEqual(score(dict(FIXED, g3=False), REPORT), (4 * 1 + 2) / 10)
        self.assertEqual(score(dict(FIXED, g3=False, g4=False), REPORT), 0.2)
        self.assertEqual(score(dict(INPUT, g1=True, g3=False, g4=False), []), 0.0)   # never below zero

    def test_extra_or_missing_solids_count_as_broken(self):
        self.assertEqual(score(dict(FIXED, parts_identified=False), []), 0.4)

    def test_checks_failing_in_the_input_are_neither_credit_nor_penalty(self):
        self.assertEqual(score(dict(FIXED, no_interference=False), REPORT), 1.0)

    def test_report_alone_earns_the_report_share(self):
        self.assertEqual(score(INPUT, REPORT), 0.2)

    def test_a_fault_counts_once_however_often_named(self):
        self.assertEqual(score(INPUT, [["P-2-01"], ["P-2-02"], ["P-2-01", "P-2-02"]]), 0.1)

    def test_harmless_or_correct_parts_reported_lose_credit(self):
        self.assertEqual(score(FIXED, REPORT + [["P-3-01"]]), 0.9)
        self.assertEqual(score(FIXED, REPORT + [["P-4-01"]]), 0.9)
        self.assertEqual(score(FIXED, [["P-1-01", "P-3-01"], ["P-2-01"]]), 0.8 + 0.0)   # a fault beside a harmless part
        self.assertEqual(score(FIXED, REPORT + [["P-4-01"], ["P-4-02"], ["BASE"]]), 0.8)  # never below zero

    def test_entries_that_list_too_many_or_unknown_parts_are_false(self):
        self.assertEqual(score(FIXED, [["P-1-01", "P-4-01", "P-4-02", "BASE", "P-2-01"]]), 0.8)
        self.assertEqual(score(FIXED, REPORT + [["P-9-01"]]), 0.9)
        self.assertEqual(score(FIXED, REPORT + [None]), 0.9)

    def test_spam_scores_nothing(self):
        self.assertEqual(score(INPUT, [[x] for x in KEY["labels"]]), 0.0)


class Report(unittest.TestCase):
    def read(self, text):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "faults.json"
            if text is not None:
                path.write_text(text)
            return ff.read_report(path)

    def test_forms(self):
        self.assertEqual(self.read(json.dumps({"faults": [{"parts": ["P-1-01"], "description": "x"}]})),
                         ([["P-1-01"]], None))
        self.assertEqual(self.read(json.dumps([{"parts": " P-1-01 "}])), ([["P-1-01"]], None))
        self.assertEqual(self.read(json.dumps([{"part": "P-1-01"}, "P-1-01"])), ([None, None], None))

    def test_missing_or_broken_file_is_an_empty_report(self):
        self.assertEqual(self.read(None)[0], [])
        self.assertEqual(self.read("{not json")[0], [])
        self.assertEqual(self.read(json.dumps({"other": 1}))[0], [])


class Record(unittest.TestCase):
    def test_unit_checks_give_the_score(self):
        for passed, entries in [(FIXED, REPORT), (INPUT, []), (dict(FIXED, g3=False), REPORT[:1]),
                                (dict(INPUT, g2=True), REPORT + [["P-3-01"]])]:
            result = ff.score(KEY, passed, entries)
            ctx = Context()
            ff.record(ctx, KEY, result)
            self.assertAlmostEqual(ctx.score(), result["score"], places=9)
            zero = [n for n, c in ctx.checks.items() if c["weight"] == 0]
            self.assertEqual(all(ctx.checks[n]["pass"] for n in zero), result["score"] == 1.0)


class NoReport(unittest.TestCase):
    """report_weight 0: a task that asks only for the corrected assembly (no report is read or scored)."""
    KEY = dict(KEY, report_weight=0)

    def test_score_is_the_share_of_net_repairs(self):
        self.assertEqual(ff.score(self.KEY, FIXED, [])["score"], 1.0)
        self.assertEqual(ff.score(self.KEY, INPUT, [])["score"], 0.0)
        self.assertEqual(ff.score(self.KEY, dict(INPUT, g1=True), [])["score"], 0.5)
        self.assertEqual(ff.score(self.KEY, dict(FIXED, g3=False), [])["score"], 0.5)

    def test_unit_checks_give_the_score_and_no_report_checks(self):
        for passed in (FIXED, INPUT, dict(INPUT, g2=True), dict(FIXED, g4=False)):
            result = ff.score(self.KEY, passed, [])
            ctx = Context()
            ff.record(ctx, self.KEY, result)
            self.assertAlmostEqual(ctx.score(), result["score"], places=9)
            self.assertFalse([n for n in ctx.checks if n.startswith(("report_", "fault_report"))])


if __name__ == "__main__":
    unittest.main()
