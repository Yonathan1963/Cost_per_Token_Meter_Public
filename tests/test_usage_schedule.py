"""Independent expected windows using synthetic active scope periods."""

from dataclasses import replace
from datetime import UTC, datetime, timedelta
from unittest import TestCase

from ctm.engine.usage_event_batch import ExpectedWindow, reconcile_event_batch
from ctm.engine.usage_policy import Scope, SourcePolicy
from ctm.engine.usage_resolution import UsageHold
from ctm.engine.usage_schedule import ScopePeriod, plan_usage_windows

T = datetime(2026, 12, 1, 23, tzinfo=UTC)
H = timedelta(hours=1)
MID = T + H / 2
S = Scope("tenant", 1)
P = SourcePolicy(S, 1, 1, T, None, "single_source", "g")
Q = SourcePolicy(S, 2, 2, MID, None, "event_identity", "g", (("r", "required"),), "ns")
PERIOD = ScopePeriod(S, T, T + H)


class TestSchedule(TestCase):
    def test_partial_hours_across_midnight(self):
        end = MID + 2 * H
        rows = plan_usage_windows([ScopePeriod(S, MID, end)], [P])
        self.assertEqual([(r.start, r.end) for r in rows], [(MID, T + H), (T + H, T + 2 * H), (T + 2 * H, end)])

    def test_exact_hour_end(self):
        rows = plan_usage_windows([PERIOD], [P])
        self.assertEqual(len(rows), 1)
        self.assertEqual((rows[0].start, rows[0].end), (T, T + H))

    def test_mode_change(self):
        first = replace(P, valid_to=MID)
        rows = plan_usage_windows([PERIOD], [Q, first])
        self.assertEqual([(r.policy, r.start, r.end) for r in rows], [(first, T, MID), (Q, MID, T + H)])
        self.assertEqual(rows[1].as_event_window(), ExpectedWindow(Q, MID, T + H))
        with self.assertRaises(ValueError):
            rows[0].as_event_window()

    def test_explicit_cuts(self):
        cut = MID + timedelta(microseconds=1)
        period = replace(PERIOD, boundaries=(cut, T, MID, MID, T + H))
        rows = plan_usage_windows([period], [P])
        self.assertEqual([r.start for r in rows], [T, MID, cut])
        self.assertEqual(sum((r.end - r.start for r in rows), timedelta()), H)

    def test_policy_gap(self):
        for history in ([], [Q], [replace(P, valid_to=MID)], [replace(P, valid_to=MID - H / 4), Q]):
            with self.assertRaisesRegex(UsageHold, "POLICY_GAP"):
                plan_usage_windows([PERIOD], history)

    def test_conflict_inside_period(self):
        with self.assertRaisesRegex(UsageHold, "POLICY_CONFLICT"):
            plan_usage_windows([PERIOD], [P, Q])

    def test_tenant_isolation_and_order(self):
        other = Scope("other", 1)
        p2 = replace(P, scope=other, policy_id=3)
        second = replace(PERIOD, scope=other)
        rows = plan_usage_windows([PERIOD, second], [P, p2])
        self.assertEqual(rows, plan_usage_windows([second, PERIOD], [p2, P]))
        self.assertEqual([r.policy for r in rows], [p2, P])
        with self.assertRaisesRegex(UsageHold, "POLICY_GAP"):
            plan_usage_windows([PERIOD, second], [P])

    def test_overlapping_periods(self):
        with self.assertRaisesRegex(UsageHold, "OVERLAPPING_WINDOWS"):
            plan_usage_windows([PERIOD, ScopePeriod(S, MID, MID + H)], [P])

    def test_adjacent_periods(self):
        rows = plan_usage_windows([ScopePeriod(S, MID, T + H), ScopePeriod(S, T, MID)], [P])
        self.assertEqual([r.start for r in rows], [T, MID])

    def test_missing_inventory(self):
        with self.assertRaisesRegex(UsageHold, "MISSING_SCHEDULE"):
            plan_usage_windows([], [P])

    def test_missing_event_window(self):
        rows = plan_usage_windows([PERIOD], [replace(Q, valid_from=T)])
        with self.assertRaisesRegex(UsageHold, "MISSING_WINDOW"):
            reconcile_event_batch([r.as_event_window() for r in rows], [])

    def test_invalid_bounds(self):
        for change in ({"end": T}, {"start": T.replace(tzinfo=None)}, {"boundaries": (T - H,)}):
            with self.assertRaises(ValueError):
                replace(PERIOD, **change)
