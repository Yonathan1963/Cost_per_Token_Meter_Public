"""Structural checks for persisted F-01 correction histories."""

from dataclasses import replace
from datetime import UTC, datetime, timedelta
from unittest import TestCase

from ctm.engine.usage_corrections import Observation, correction_chains
from ctm.engine.usage_policy import Scope
from ctm.engine.usage_replay import Delivery
from ctm.engine.usage_resolution import TokenCounts, UsageHold

T = datetime(2026, 12, 1, tzinfo=UTC)
H = timedelta(hours=1)
D = Delivery(Scope("t", 1), "g", "a", 1, T, T + H, TokenCounts(output_tokens=100), 1, 0)
ROOT = Observation(10, D)
NEXT = Observation(20, replace(D, revision=3, supersedes=10, tokens=TokenCounts(output_tokens=50)))
TIP = Observation(30, replace(NEXT.delivery, revision=4, supersedes=20))


def check(*rows):
    return correction_chains(rows, unresolved_ids=())


class TestCorrections(TestCase):
    def test_order_and_duplicate_read(self):
        self.assertEqual(check(TIP, ROOT, NEXT, ROOT), ((ROOT, NEXT, TIP),))

    def test_independent_records(self):
        other = Observation(15, replace(D, record_id="b"))
        self.assertEqual(check(other, NEXT, ROOT), ((ROOT, NEXT), (other,)))

    def test_preserve_old_and_new_context(self):
        moved = Observation(21, replace(NEXT.delivery, scope=Scope("t", 2), start=T + H, end=T + 2 * H))
        self.assertEqual(check(moved, ROOT), ((ROOT, moved),))

    def test_missing_history(self):
        with self.assertRaisesRegex(UsageHold, "MISSING_OBSERVATION"):
            check()
        with self.assertRaisesRegex(UsageHold, "INVALID_PREDECESSOR"):
            check(ROOT, TIP)

    def test_self_or_forward_link(self):
        for parent in (20, 30):
            with self.assertRaisesRegex(UsageHold, "INVALID_PREDECESSOR"):
                check(ROOT, Observation(20, replace(NEXT.delivery, supersedes=parent)), TIP)

    def test_unrelated_parent(self):
        for change in ({"scope": Scope("other", 1)}, {"producer_id": "r"}, {"record_id": "b"}):
            with self.assertRaisesRegex(UsageHold, "UNRELATED_PREDECESSOR"):
                check(ROOT, Observation(20, replace(NEXT.delivery, **change)))

    def test_second_root(self):
        with self.assertRaisesRegex(UsageHold, "MULTIPLE_ROOTS"):
            check(ROOT, Observation(20, replace(D, revision=2)))

    def test_fork(self):
        with self.assertRaisesRegex(UsageHold, "CORRECTION_FORK"):
            check(ROOT, NEXT, Observation(30, replace(TIP.delivery, supersedes=10)))

    def test_non_increasing_revision(self):
        for revision in (2, 3):
            with self.assertRaisesRegex(UsageHold, "INVALID_REVISION"):
                check(ROOT, NEXT, Observation(30, replace(TIP.delivery, revision=revision)))

    def test_changed_observation(self):
        with self.assertRaisesRegex(UsageHold, "OBSERVATION_CONFLICT"):
            check(ROOT, Observation(10, replace(D, requests=2)))

    def test_unresolved_conflict_blocks_chain(self):
        with self.assertRaisesRegex(UsageHold, "DELIVERY_CONFLICT"):
            correction_chains([TIP, ROOT, NEXT], unresolved_ids=[10])

    def test_invalid_identity(self):
        for oid in (True, 0, -1):
            with self.assertRaises(ValueError):
                Observation(oid, D)
