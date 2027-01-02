"""F-01 producer delivery identity and conflict tests."""

from dataclasses import replace
from datetime import UTC, datetime, timedelta
from unittest import TestCase

from ctm.engine.usage_policy import Scope
from ctm.engine.usage_replay import Delivery, unique_deliveries
from ctm.engine.usage_resolution import TokenCounts, UsageEvent, UsageHold

T = datetime(2026, 12, 1, tzinfo=UTC)
H = timedelta(hours=1)
A = UsageEvent("t", "ns", "A", 1, T, "ok", TokenCounts(output_tokens=50))
B = replace(A, event_id="B")
ROW = Delivery(Scope("t", 1), "g", "record", 1, T, T + H, TokenCounts(output_tokens=100), 2, 0)
EVENTS = replace(ROW, members=(A, B))


class TestReplay(TestCase):
    def conflict(self, first, second):
        for pair in ((first, second), (second, first)):
            with self.assertRaisesRegex(UsageHold, "DELIVERY_CONFLICT"):
                unique_deliveries(pair)

    def test_owner_retry(self):
        self.assertEqual(unique_deliveries([ROW] * 3), (ROW,))

    def test_member_order(self):
        self.assertEqual(unique_deliveries([replace(EVENTS, members=(B, A)), EVENTS]), (EVENTS,))

    def test_distinct_identities(self):
        rows = (ROW, replace(ROW, record_id="other"), replace(ROW, producer_id="r"),
                replace(ROW, scope=Scope("another", 1)))
        self.assertEqual(len(unique_deliveries(rows)), 4)
        self.assertEqual(unique_deliveries(rows), unique_deliveries(reversed(rows)))

    def test_scope_and_time_not_part_of_key(self):
        for other in (replace(ROW, scope=Scope("t", 2)), replace(ROW, start=T - H), replace(ROW, end=T + H + H)):
            self.conflict(ROW, other)

    def test_quantities(self):
        for other in (replace(ROW, tokens=TokenCounts(input_tokens=100)), replace(ROW, requests=3),
                      replace(ROW, failed_requests=1)):
            self.conflict(ROW, other)

    def test_changed_membership(self):
        self.conflict(EVENTS, ROW)
        self.conflict(EVENTS, replace(EVENTS, members=(A, replace(B, event_id="C"))))
        self.conflict(EVENTS, replace(EVENTS, members=(A, replace(B, outcome="error"))))

    def test_duplicate_member(self):
        with self.assertRaisesRegex(UsageHold, "DUPLICATE_MEMBER"):
            replace(EVENTS, members=(A, A))

    def test_preserve_revisions(self):
        correction = replace(ROW, revision=2, supersedes=12)
        self.assertEqual(unique_deliveries([correction, ROW, correction]), (ROW, correction))
        self.conflict(correction, replace(correction, supersedes=13))

    def test_old_conflict_survives_new_revision(self):
        with self.assertRaisesRegex(UsageHold, "DELIVERY_CONFLICT"):
            unique_deliveries([ROW, replace(ROW, revision=2, supersedes=12), replace(ROW, requests=3)])

    def test_invalid_delivery(self):
        for change in ({"record_id": " "}, {"revision": True}, {"producer_id": ""}, {"supersedes": 0},
                       {"requests": False}, {"failed_requests": 3}, {"end": T}, {"members": [A]}):
            with self.assertRaises(ValueError):
                replace(ROW, **change)
