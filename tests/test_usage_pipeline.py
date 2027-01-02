"""Synthetic composition tests only. No database, tariff or invoice path."""

from dataclasses import replace
from datetime import UTC, datetime, timedelta
from unittest import TestCase

from ctm.engine.usage_corrections import Observation, correction_chains
from ctm.engine.usage_coverage import Coverage
from ctm.engine.usage_event_batch import reconcile_event_batch
from ctm.engine.usage_event_window import resolve_event_window
from ctm.engine.usage_policy import Scope, SourcePolicy
from ctm.engine.usage_replay import Delivery
from ctm.engine.usage_resolution import TokenCounts, UsageEvent, UsageHold
from ctm.engine.usage_schedule import ScopePeriod, plan_usage_windows
from ctm.engine.usage_single_source import resolve_single_source

T = datetime(2026, 12, 1, 10, tzinfo=UTC)
CUT = T + timedelta(minutes=30)
END = T + timedelta(hours=1)
S = Scope("tenant", 1)
OWNER = SourcePolicy(S, 1, 1, T, CUT, "single_source", "g", (("r", "mirror"),))
EVENT = SourcePolicy(S, 2, 2, CUT, END, "event_identity", "g", (("r", "required"),), "origin")
POLICIES = (EVENT, OWNER)
PERIOD = ScopePeriod(S, T, END)
PROOF = Coverage(S, 1, "g", T, CUT, 1, "complete", "owner")
G = Coverage(S, 2, "g", CUT, END, 1, "complete", "gateway")
R = replace(G, producer_id="r", evidence_ref="requests")
RESTORED = replace(R, revision=3, evidence_ref="restored")
HISTORY = (PROOF, G, R)
OLD = Delivery(S, "g", "owner", 1, T, CUT, TokenCounts(output_tokens=90), 1, 0)
CURRENT = replace(OLD, revision=2, supersedes=1, tokens=TokenCounts(output_tokens=40))
MIRROR = replace(OLD, producer_id="r", tokens=TokenCounts(output_tokens=40))
A, B, C = (UsageEvent("tenant", "origin", key, 1, CUT, "ok", TokenCounts(output_tokens=50)) for key in "ABC")
AB = Delivery(S, "g", "ab", 1, CUT, END, TokenCounts(output_tokens=100), 2, 0, members=(A, B))
BC = replace(AB, producer_id="r", record_id="bc", members=(B, C))
ROWS = tuple(Observation(i, row) for i, row in enumerate((OLD, CURRENT, MIRROR, AB, BC), 1))
LEDGER = {4: (A, B), 5: (B, C)}


def run_fixture(rows=ROWS, history=HISTORY, conflicts=()):
    """Connect only the two planned windows of this fixture."""
    first, second = plan_usage_windows([PERIOD], POLICIES)
    chains = correction_chains(rows, unresolved_ids=conflicts)
    active = tuple(chain[-1] for chain in chains)
    owner = resolve_single_source(
        POLICIES, S, first.start, first.end,
        (item.delivery for item in active if item.delivery.start < CUT), history,
        verify_owner=lambda p, proof, data: (p, proof, data) == (OWNER, PROOF, (CURRENT,)),
        verify_mirror=lambda p, data, row: (p, data, row) == (OWNER, (CURRENT,), MIRROR),
    )
    def verify(p, proof, data):
        return p == EVENT and (proof, data) in ((G, (ROWS[3],)), (R, (ROWS[4],)), (RESTORED, (ROWS[4],)))

    window = resolve_event_window(
        POLICIES, S, second.start, second.end,
        (item for item in active if item.delivery.start >= CUT), history,
        verify_feed=verify,
        authority=lambda p, item: LEDGER.get(item.observation_id, ()),
        failed_by_outcome={"ok": False},
    )
    return owner, reconcile_event_batch([second.as_event_window()], [window])


class TestUsagePipeline(TestCase):
    def test_corrected_owner_then_event_union(self):
        owner, events = run_fixture()
        self.assertEqual(owner.contributions, (CURRENT,))
        self.assertEqual(owner.mirrors, (MIRROR,))
        self.assertEqual(tuple(row.event for row in events), (A, B, C))
        self.assertEqual(events[1].observation_ids, (4, 5))
        total = sum(row.tokens.output_tokens for row in owner.contributions)
        self.assertEqual(total + sum(row.event.tokens.output_tokens for row in events), 190)

    def test_replay_and_reverse_order(self):
        self.assertEqual(run_fixture(ROWS[::-1] + ROWS), run_fixture())

    def test_unresolved_original(self):
        with self.assertRaisesRegex(UsageHold, "DELIVERY_CONFLICT"):
            run_fixture(conflicts=(1,))

    def test_missing_predecessor(self):
        with self.assertRaisesRegex(UsageHold, "INVALID_PREDECESSOR"):
            run_fixture(ROWS[1:])

    def test_mirror_cannot_fill_missing_owner(self):
        with self.assertRaisesRegex(UsageHold, "UNVERIFIED_COVERAGE"):
            run_fixture(ROWS[2:])

    def test_missing_required_feed(self):
        with self.assertRaisesRegex(UsageHold, "UNVERIFIED_COVERAGE"):
            run_fixture(ROWS[:-1])

    def test_incomplete_then_restored(self):
        pending = replace(R, revision=2, state="pending", evidence_ref=None)
        with self.assertRaisesRegex(UsageHold, "FEED_INCOMPLETE"):
            run_fixture(history=HISTORY + (pending,))
        self.assertEqual(run_fixture(history=HISTORY + (RESTORED, pending)), run_fixture())

    def test_unsplit_cutover(self):
        crossing = Observation(2, replace(CURRENT, end=CUT + timedelta(microseconds=1)))
        with self.assertRaisesRegex(UsageHold, "AMBIGUOUS_INTERVAL"):
            run_fixture((ROWS[0], crossing) + ROWS[2:])

    def test_equal_total_substitution(self):
        altered = Observation(5, replace(BC, members=(A, C)))
        with self.assertRaisesRegex(UsageHold, "MEMBERSHIP_MISMATCH"):
            run_fixture(ROWS[:-1] + (altered,))
