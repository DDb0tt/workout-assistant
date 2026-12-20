from copy import deepcopy
from datetime import timedelta
from itertools import combinations
import unittest
from algorithm.domain import candidates, dt, evaluate, session, stamp
from algorithm.solver import solve
from algorithm.validate import validate
from .fixtures import sample


def tiny():
    d = sample()
    d["modules"] = {k: d["modules"][k] for k in ("chest", "back")}
    d["goals"] = {k: dict(target=1, max=1, weight=1) for k in ("chest", "back")}
    d["windows"] = [dict(start=f"2026-12-{day}T18:00", end=f"2026-12-{day}T19:00")
                    for day in (21, 22, 23)]
    return d


class SchedulingTests(unittest.TestCase):
    def test_exhaustive_matches_cp(self):
        d = tiny()
        items = candidates(d)
        self.assertEqual(len(items), 6)
        tuples = []
        for n in range(len(items)+1):
            for subset in combinations(items, n):
                if not validate(d, subset):
                    m = evaluate(d, subset)
                    tuples.append(tuple(m[k] for k in ("D", "P")))
        r = solve(d)
        self.assertEqual(r["status"], "OPTIMAL")
        self.assertEqual(tuple(r["metrics"][k] for k in ("D", "P")), min(tuples))

    def test_stable_zero_event_keeps_reference(self):
        d = tiny()
        r = solve(d)
        stable = solve(d, "stable", r["sessions"])
        self.assertEqual(stable["metrics"]["M"], 0)
        self.assertEqual(stable["metrics"]["D"], 0)

    def test_stable_dynamic_matches_exhaustive(self):
        d = tiny()
        old = solve(d)["sessions"]
        d["events"].append(dict(start=old[0]["start"], end=old[0]["end"]))
        opts = []
        items = candidates(d)
        for n in range(len(items)+1):
            for subset in combinations(items, n):
                if not validate(d, subset):
                    m = evaluate(d, subset, old)
                    opts.append(tuple(m[k] for k in ("D", "P", "M")))
        r = solve(d, "stable", old)
        self.assertEqual(tuple(r["metrics"][k] for k in ("D", "P", "M")), min(opts))

    def test_event_boundary_and_one_minute_overlap(self):
        d = tiny()
        s = session(d, "chest", "2026-12-21T18:00")
        d["events"] = [dict(start="2026-12-21T17:00", end="2026-12-21T18:00")]
        self.assertFalse(validate(d, [s]))
        d["events"][0]["end"] = "2026-12-21T18:01"
        self.assertTrue(validate(d, [s]))

    def test_rounding_and_real_training_end(self):
        d = sample()
        s = session(d, "chest_arms", "2026-12-21T18:00")
        self.assertEqual(s["training_end"], "2026-12-21T19:10")
        self.assertEqual(s["end"], "2026-12-21T19:30")
        self.assertFalse(validate(d, [s]))
        bad = dict(s, end="2026-12-21T19:00")
        self.assertTrue(validate(d, [bad]))

    def test_recovery_boundary_and_cross_week(self):
        d = sample(4)
        d["now"] = "2026-12-28T00:00"
        d["history"] = [dict(combo="chest", start="2026-12-27T18:00", status="completed")]
        exact = session(d, "chest", "2026-12-29T19:00")
        early = session(d, "chest", "2026-12-29T18:30")
        self.assertFalse(validate(d, [exact]))
        self.assertTrue(validate(d, [early]))
        self.assertNotIn(early, candidates(d))

    def test_completed_vs_missed(self):
        d = tiny()
        d["now"] = "2026-12-22T00:00"
        d["history"] = [dict(combo="chest", start="2026-12-21T18:00", status="completed")]
        self.assertEqual(evaluate(d, [])["D"], 1)
        d["history"][0]["status"] = "missed"
        self.assertEqual(evaluate(d, [])["D"], 2)

    def test_removed_invalid_candidate_still_counts(self):
        d = tiny()
        old = [session(d, "chest", "2026-12-21T18:00")]
        new = [session(d, "chest", "2026-12-23T18:00")]
        d["events"] = [dict(start=old[0]["start"], end=old[0]["end"])]
        self.assertEqual(evaluate(d, new, old)["M"], 2)

    def test_lock_conflict_and_preservation(self):
        d = tiny()
        d["locked"] = [dict(combo="chest", start="2026-12-21T18:00")]
        for method in ("greedy", "cp", "stable"):
            r = solve(d, method)
            self.assertIn(session(d, "chest", "2026-12-21T18:00"), r["sessions"])
        d["events"] = [dict(start="2026-12-21T18:00", end="2026-12-21T19:00")]
        self.assertEqual(solve(d)["status"], "INPUT_CONFLICT")

    def test_empty_window_returns_gap_not_infeasible(self):
        d = tiny()
        d["windows"] = []
        for method in ("greedy", "cp", "stable"):
            r = solve(d, method)
            self.assertEqual(r["sessions"], [])
            self.assertEqual(r["metrics"]["D"], 2)

    def test_history_consumes_training_day(self):
        d = tiny()
        d["weekly_days"] = 1
        d["now"] = "2026-12-22T00:00"
        d["history"] = [dict(combo="chest", start="2026-12-21T18:00", status="completed")]
        for method in ("greedy", "cp"):
            r = solve(d, method)
            self.assertFalse(r["sessions"])
            self.assertEqual(r["metrics"]["D"], 1)

    def test_no_extra_training_above_goals(self):
        d = tiny()
        r = solve(d)
        self.assertEqual(len(r["sessions"]), 2)
        self.assertEqual(r["metrics"]["D"], 0)

    def test_independent_validator_rejects_violation(self):
        d = tiny()
        first = session(d, "chest", "2026-12-21T18:00")
        other = session(d, "back", "2026-12-21T18:00")
        self.assertTrue(validate(d, [first, other]))

    def test_shortage_is_reported_as_gap(self):
        d = tiny()
        d["windows"] = d["windows"][:1]
        result = solve(d)
        self.assertEqual(result["status"], "OPTIMAL")
        self.assertEqual(result["metrics"]["D"], 1)

    def test_tiny_timeout_is_not_infeasible(self):
        result = solve(tiny(), limit=1e-9)
        self.assertEqual(result["status"], "UNKNOWN")
        self.assertIsNone(result["metrics"])

    def test_collaborating_muscle_is_not_direct_credit(self):
        d = sample()
        s = session(d, "chest", "2026-12-21T18:00")
        result = evaluate(d, [s])
        self.assertEqual(result["gaps"]["0:arms"], 1)
        self.assertEqual(result["gaps"]["0:chest"], 1)


if __name__ == "__main__":
    unittest.main()
