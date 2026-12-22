"""End-to-end exercise planning through the public Python API."""
from datetime import timedelta
import json
from pathlib import Path
import unittest

from algorithm.catalog import compile_selection
from algorithm.domain import dt, stamp
from algorithm.validate import validate
from algorithm import config, plan as build_plan


class ServiceTests(unittest.TestCase):
    def setUp(self):
        sample = Path(__file__).resolve().parents[1] / "examples/selected.json"
        self.raw = json.loads(sample.read_text(encoding="utf-8"))

    def test_catalog_fields_and_sample(self):
        ui = config()
        self.assertEqual(len(ui['items']), 44)
        self.assertEqual(ui['sample'], self.raw['selected'])
        self.assertTrue(all('id' not in item and 'source_ids' not in item for item in ui['items']))
        r = build_plan(self.raw)
        self.assertEqual(r['selection']['unscheduled_selected'], [])
        self.assertNotIn('accepted', r['selection'])
        self.assertEqual(r['metrics']['training_minutes'], 170)
        self.assertEqual(r['metrics']['T'], 230)
        self.assertNotIn('臂（二头）', r['parameters']['goals'])

    def test_event_lock_and_replan(self):
        plan = build_plan(self.raw)['sessions']
        self.raw['locked'] = [plan[0]]
        self.raw['events'] = [self.raw['windows'][1]]
        r = build_plan(self.raw, reference=plan)
        self.assertEqual(r['method'], 'stable')
        self.assertIn(plan[0], r['sessions'])
        self.assertEqual(r['metrics']['D'], 1)
        self.assertTrue(r['selection']['unscheduled_selected'])
        self.assertEqual(validate(compile_selection(self.raw), r['sessions']), [])
        self.raw['events'] = [self.raw['windows'][0]]
        with self.assertRaisesRegex(ValueError, '锁定'):
            build_plan(self.raw, reference=plan)

    def test_bad_week_or_window(self):
        for change in (dict(start='2026-12-22T00:00'), dict(weeks=0), dict(weeks=9),
                       dict(weeks=True), dict(weeks=1.5), dict(windows=[]),
                       dict(events=[dict(start='2026-12-22T20:00', end='2026-12-22T19:00')]),
                       dict(windows=[dict(start='2026-12-20T18:00', end='2026-12-20T20:00')])):
            with self.assertRaises(ValueError):
                build_plan(self.raw | change)

    def test_long_windows_enforce_recovery(self):
        origin = dt(self.raw['start'])
        windows = [dict(start=stamp(origin+timedelta(days=i,hours=8)),
                        end=stamp(origin+timedelta(days=i,hours=20))) for i in range(7)]
        raw = self.raw | dict(windows=windows, selected=['杠铃深蹲'],
                              settings=dict(weekly_days=7, goals={'臀腿':dict(target=7)}))
        r = build_plan(raw)
        self.assertEqual(r['candidate_count'], 7)
        self.assertEqual(r['metrics']['D'], 4)
        self.assertEqual(validate(compile_selection(raw), r['sessions']), [])

    def test_done_counts_toward_goals_and_is_not_reported_as_missing(self):
        first = build_plan(self.raw)
        past, *future = first["sessions"]
        record = dict(combo=past["combo"], planned_start=past["start"],
                      start="2026-12-21T18:15", status="completed")
        raw = self.raw | dict(now="2026-12-22T09:00", history=[record], locked=future[:1])
        r = build_plan(raw, reference=first["sessions"])
        self.assertEqual(r["sessions"], future)
        self.assertEqual((r["metrics"]["D"], r["metrics"]["M"], r["metrics"]["Q"]), (0, 0, 3))
        self.assertEqual(r["progress"]["completed"], 1)
        self.assertEqual(r["progress"]["completed_minutes"] + r["metrics"]["training_minutes"], 170)
        self.assertEqual(r["progress"]["uncovered_selected"], [])
        # Equally good weeks can start with different body parts.
        session = first["plan"][0]
        self.assertEqual(r["progress"]["records"][0]["training_end"],
                         stamp(dt(record["start"]) + timedelta(minutes=session["duration"])))
        self.assertEqual(r["progress"]["completed_counts"],
                         {p: int(p in session["contributions"]) for p in first["parameters"]["goals"]})

    def test_missed_then_make_up_without_redrawing_suggestions(self):
        initial = build_plan(self.raw)
        old = initial["sessions"]
        selection = initial["selection"]
        raw = self.raw | dict(now="2026-12-22T09:00", locked=[old[1]],
                              history=[dict(combo=old[0]["combo"], start=old[0]["start"], status="missed")])
        r = build_plan(raw, reference=old)
        self.assertEqual((r["metrics"]["D"], r["progress"]["missed"]), (1, 1))
        self.assertEqual(r["progress"]["completed_minutes"], 0)
        self.assertIn(old[1], r["sessions"])
        raw["windows"].append(dict(start="2026-12-22T18:00", end="2026-12-22T19:30"))
        updated = build_plan(raw, reference=r["sessions"])
        self.assertEqual(updated["metrics"]["D"], 0)
        self.assertEqual(updated["selection"]["offered"], selection["offered"])
        self.assertEqual(updated["progress"]["uncovered_selected"], [])
        self.assertIn(old[1], updated["sessions"])
        self.assertTrue(all(s["start"] >= raw["now"] for s in updated["sessions"]))

    def test_calendar_recovery_and_future_locks(self):
        raw = self.raw | dict(selected=["平板卧推"],
                              settings=dict(part_minutes={"胸": 10}, goals={"胸": dict(target=2)}),
                              now="2026-12-22T00:00", windows=self.raw["windows"][:2] + [
                                  dict(start="2026-12-22T18:00", end="2026-12-22T19:30")],
                              history=[dict(combo="胸", status="completed", planned_start="2026-12-21T18:00",
                                            start="2026-12-21T18:20")])
        result = build_plan(raw)
        self.assertEqual(result["sessions"][0]["start"], "2026-12-23T18:10")
        lock = dict(combo="胸", start="2026-12-22T18:30")
        with self.assertRaisesRegex(ValueError, "锁定"):
            build_plan(raw | dict(locked=[lock]), reference=[lock])
        raw["history"][0].update(start="2026-12-21T18:00", status="missed")
        self.assertIn(lock["start"], [s["start"] for s in build_plan(raw | dict(locked=[lock]), reference=[lock])["sessions"]])

    def test_history_requires_explicit_valid_status_for_past_sessions(self):
        past = dict(combo="臀腿", start="2026-12-21T18:00")
        record = past | dict(status="completed")
        raw = self.raw | dict(now="2026-12-22T09:00")
        for records in ([], [record, record], [record | dict(status="unknown")],
                        [record | dict(start="2026-12-22T10:00")],
                        [record | dict(start="2026-12-22T08:55", planned_start=past["start"])],
                        [record | dict(start="2026-12-20T18:00")]):
            with self.subTest(records=records), self.assertRaises(ValueError):
                build_plan(raw | dict(history=records), reference=[past])

    def test_all_finished_or_missed_no_future_slots(self):
        raw = self.raw | dict(now="2026-12-27T23:59", windows=[])
        original = build_plan(self.raw)["sessions"]
        for status, gap in (("completed", 0), ("missed", 4)):
            raw["history"] = [dict(combo=s["combo"], start=s["start"], status=status) for s in original]
            r = build_plan(raw, reference=original)
            self.assertFalse(r["sessions"])
            self.assertEqual(r["metrics"]["D"], gap)
            self.assertEqual(r["metrics"]["M"], 0)
            self.assertEqual(len(r["progress"]["records"]), 3)

    def leg_weeks(self):
        return self.raw | dict(weeks=2, selected=["杠铃深蹲"],
            settings=dict(weekly_days=1, part_minutes={"臀腿": 10}, recovery_days={"臀腿": 2}),
            windows=[
            dict(start="2026-12-27T18:00", end="2026-12-27T18:40"),
            dict(start="2026-12-28T18:00", end="2026-12-28T18:40"),
            dict(start="2026-12-30T18:00", end="2026-12-30T19:20")])

    def test_joint_recovery_over_sunday_and_actual_completion(self):
        raw = self.leg_weeks()
        # Two full rest days after Sunday. A later completion still permits Wednesday.
        raw["windows"][2]["end"] = "2026-12-30T18:50"
        first = build_plan(raw)
        self.assertEqual([s["start"] for s in first["sessions"]],
                         ["2026-12-27T18:10", "2026-12-30T18:10"])
        self.assertEqual(first["weekly"][1]["recovery_until"], {"臀腿": "2026-12-30T00:00"})
        raw["windows"][2]["end"] = "2026-12-30T19:20"
        raw.update(now="2026-12-28T09:00", history=[
            dict(status="completed", combo="臀腿", planned_start="2026-12-27T18:10",
                 start="2026-12-27T18:20")])
        reference = first["sessions"]
        r = build_plan(raw, reference=reference)
        self.assertEqual(r["sessions"][0]["start"], "2026-12-30T18:10")
        self.assertEqual(r["weekly"][1]["recovery_until"]["臀腿"], "2026-12-30T00:00")
        self.assertEqual([s["completed"] for s in r["weekly"]], [1, 0])
        self.assertEqual([s["pending"] for s in r["weekly"]], [0, 1])
        self.assertEqual(r["metrics"]["M"], 0)
        locked = build_plan(raw | dict(locked=reference[1:]), reference=reference)
        self.assertEqual(locked["sessions"], reference[1:])

    def test_expired_miss_stays_in_its_week(self):
        raw = self.leg_weeks()
        raw.update(now="2026-12-28T00:00", history=[
            dict(status="missed", combo="臀腿", start="2026-12-27T18:00")])
        raw["windows"].pop()
        r = build_plan(raw)
        old, current = r["weekly"]
        self.assertTrue(old["closed"])
        self.assertEqual((old["missed"], old["gaps"]["臀腿"], old["weighted_gap"]), (1, 1, 1))
        self.assertEqual(old["uncovered_selected"], ["杠铃深蹲"])
        self.assertFalse(current["closed"])
        self.assertEqual(current["recovery_until"], {})
        self.assertEqual((current["counts"]["臀腿"], current["weighted_gap"], r["metrics"]["D"]), (1, 0, 0))
        self.assertEqual(r["sessions"][0]["start"], "2026-12-28T18:10")

    def test_year_boundary_and_week_specific_events(self):
        raw = self.leg_weeks()
        raw["start"] = "2026-12-28T00:00"
        raw["windows"] = [dict(start=d+"T18:00", end=d+"T18:40")
                          for d in ("2026-12-28", "2027-01-04")]
        raw["events"] = raw["windows"][1:]
        result = build_plan(raw)
        self.assertEqual([w["pending_minutes"] for w in result["weekly"]], [20, 0])
        self.assertEqual(result["weekly"][0]["end"], "2027-01-03")
        self.assertEqual(result["weekly"][1]["weighted_gap"], 1)
        self.assertEqual(result["metrics"]["D"], 1)
        with self.assertRaises(ValueError):
            build_plan(raw | dict(weeks=1))

    def test_four_weeks_counts_locks_and_distinct_pair_rewards(self):
        raw = self.raw | dict(weeks=4, windows=[
            {k: stamp(dt(v)+timedelta(weeks=i)) for k, v in w.items()}
            for i in range(4) for w in self.raw["windows"]])
        r = build_plan(raw)
        self.assertEqual((r["metrics"]["D"], r["metrics"]["Q"], r["metrics"]["T"]), (0, 12, 920))
        self.assertEqual([w["pending"] for w in r["weekly"]], [3]*4)
        self.assertTrue(all(w["counts"]["臀腿"] == 1 for w in r["weekly"]))
        first, last = r["sessions"][0], r["sessions"][-1]
        raw.update(locked=[last], events=[dict(start=first["start"], end=first["end"])])
        updated = build_plan(raw, reference=r["sessions"])
        self.assertIn(last, updated["sessions"])
        self.assertNotIn(first, updated["sessions"])
        self.assertEqual(validate(compile_selection(raw), updated["sessions"]), [])

    def test_eight_week_limit_and_empty_middle_weeks(self):
        raw = self.raw | dict(weeks=8, selected=["卷腹"], windows=[
            dict(start="2027-02-14T18:00", end="2027-02-14T18:50")])
        r = build_plan(raw)
        self.assertEqual(len(r["weekly"]), 8)
        self.assertEqual([w["weighted_gap"] for w in r["weekly"]], [1]*7+[0])
        self.assertEqual(r["metrics"]["D"], 7)
