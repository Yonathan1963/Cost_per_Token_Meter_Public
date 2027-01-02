"""Cross-window checks on synthetic, internally resolved event windows."""

from dataclasses import replace
from datetime import UTC, datetime, timedelta
from unittest import TestCase

from ctm.engine.usage_coverage import Coverage
from ctm.engine.usage_event_batch import ExpectedWindow, reconcile_event_batch
from ctm.engine.usage_event_window import EventWindow
from ctm.engine.usage_policy import Scope, SourcePolicy
from ctm.engine.usage_resolution import EventClaim, TokenCounts, UsageEvent, UsageHold, merge_event_claims

T = datetime(2026, 12, 1, tzinfo=UTC)
H = timedelta(hours=1)
P = SourcePolicy(Scope("t", 1), 1, 1, T, None, "event_identity", "g", (("r", "required"),), "ns")
Q = replace(P, scope=Scope("t", 2), policy_id=2)


def fixture(policy=P, start=T, oid=1, name="A"):
    scope = policy.scope
    slot = ExpectedWindow(policy, start, start + H)
    proofs = tuple(Coverage(scope, policy.policy_id, p, start, start + H, 1, "complete", p) for p in ("g", "r"))
    event = UsageEvent(scope.tenant_id, policy.event_namespace, name, scope.scope_id, start, "ok", TokenCounts(1))
    claims = (EventClaim(oid, event), EventClaim(oid + 1, event))
    return slot, EventWindow(policy, proofs, claims, merge_event_claims(claims))


S, W = fixture()


class TestEventBatch(TestCase):
    def test_adjacent_windows_and_lineage(self):
        slot, window = fixture(start=T + H, oid=3, name="B")
        result = reconcile_event_batch([slot, S], [W, window])
        self.assertEqual(result, reconcile_event_batch([S, slot], [window, W]))
        self.assertEqual([e.observation_ids for e in result], [(1, 2), (3, 4)])

    def test_scope_and_time_conflicts(self):
        for slot, window in (fixture(Q, oid=3), fixture(start=T + H, oid=3)):
            for pair in ((W, window), (window, W)):
                with self.assertRaisesRegex(UsageHold, "EVENT_CONFLICT") as caught:
                    reconcile_event_batch([S, slot], pair)
                self.assertEqual(caught.exception.conflicts, (("t", "ns", "A"),))

    def test_independent_authorities(self):
        for policy in (replace(Q, event_namespace="other"), replace(Q, scope=Scope("other", 2))):
            slot, window = fixture(policy, oid=3)
            self.assertEqual(len(reconcile_event_batch([S, slot], [W, window])), 2)

    def test_confirmed_zero(self):
        zero = replace(W, events=(), claims=())
        self.assertEqual(reconcile_event_batch([S], [zero]), ())
        with self.assertRaisesRegex(UsageHold, "MISSING_WINDOW"):
            reconcile_event_batch([S], [])

    def test_missing_window_blocks_valid_peer(self):
        slot, _ = fixture(Q)
        with self.assertRaisesRegex(UsageHold, "MISSING_WINDOW"):
            reconcile_event_batch([S, slot], [W])

    def test_empty_or_duplicate_schedule(self):
        for schedule in ([], [S, S]):
            with self.assertRaises(UsageHold):
                reconcile_event_batch(schedule, [W])

    def test_overlap(self):
        slot, _ = fixture(start=T + H / 2)
        with self.assertRaisesRegex(UsageHold, "OVERLAPPING_WINDOWS"):
            reconcile_event_batch([slot, S], [W])

    def test_duplicate_window(self):
        with self.assertRaisesRegex(UsageHold, "UNEXPECTED_WINDOW"):
            reconcile_event_batch([S], [W, W])

    def test_stale_policy(self):
        with self.assertRaisesRegex(UsageHold, "STALE_POLICY"):
            reconcile_event_batch([replace(S, policy=replace(P, revision=2))], [W])

    def test_invalid_receipts(self):
        g, r = W.receipts
        for receipts in ((), (g,), (g, g), (g, replace(r, state="invalidated")), (g, replace(r, end=T + 2 * H))):
            with self.assertRaises(UsageHold):
                reconcile_event_batch([S], [replace(W, receipts=receipts)])

    def test_reused_observation(self):
        slot, window = fixture(Q, name="B")
        with self.assertRaisesRegex(UsageHold, "AMBIGUOUS_OBSERVATION"):
            reconcile_event_batch([S, slot], [W, window])

    def test_inconsistent_events_or_claims(self):
        _, other = fixture(Q)
        for row in (replace(W, events=()), replace(W, claims=other.claims)):
            with self.assertRaises(UsageHold):
                reconcile_event_batch([S], [row])
