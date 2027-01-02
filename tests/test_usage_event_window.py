"""Synthetic event windows with separate receipt and membership fixtures."""

from dataclasses import replace
from datetime import UTC, datetime, timedelta
from unittest import TestCase

from ctm.engine.usage_corrections import Observation
from ctm.engine.usage_coverage import Coverage
from ctm.engine.usage_event_window import resolve_event_window
from ctm.engine.usage_policy import Scope, SourcePolicy
from ctm.engine.usage_replay import Delivery
from ctm.engine.usage_resolution import TokenCounts, UsageEvent, UsageHold

T = datetime(2026, 12, 1, tzinfo=UTC)
END = T + timedelta(hours=1)
S = Scope("t", 1)
P = SourcePolicy(S, 1, 1, T, END, "event_identity", "g", (("r", "required"),), "ns")
G = Coverage(S, 1, "g", T, END, 1, "complete", "g-proof")
R = replace(G, producer_id="r", evidence_ref="r-proof")
A, B, C, D = (UsageEvent("t", "ns", key, 1, T, "ok", TokenCounts(output_tokens=50)) for key in "ABCD")


def feed(oid, producer, *members):
    total = sum(event.tokens.output_tokens for event in members)
    return Observation(oid, Delivery(S, producer, str(oid), 1, T, END, TokenCounts(output_tokens=total),
                                     len(members), 0, members=members))


AB = feed(1, "g", A, B)
BC = feed(2, "r", B, C)


def changed(row, **values):
    return replace(row, delivery=replace(row.delivery, **values))


def resolve(rows, expected=(AB, BC), history=(G, R), ledger=None, policy=P):
    if ledger is None:
        ledger = {1: (A, B), 2: (B, C)}

    def verify(selected, receipt, actual):
        required = tuple(x for x in expected if x.delivery.producer_id == receipt.producer_id)
        return selected == P and receipt in (G, R) and actual == required

    return resolve_event_window(
        [policy], S, T, END, rows, history, verify_feed=verify,
        authority=lambda selected, item: ledger.get(item.observation_id, ()), failed_by_outcome={"ok": False},
    )


class TestEventWindow(TestCase):
    def test_overlap_controls_both_orders_and_replay(self):
        for pair, keys, total in (((A, B), "AB", 100), ((B, C), "ABC", 150), ((C, D), "ABCD", 200)):
            rows = (AB, feed(2, "r", *pair))
            for inputs in (rows, rows[::-1], rows * 2, rows[::-1] * 2):
                result = resolve(inputs, rows, ledger={1: (A, B), 2: pair})
                self.assertEqual("".join(e.event.event_id for e in result.events), keys)
                self.assertEqual(sum(e.event.tokens.output_tokens for e in result.events), total)
                self.assertEqual(len(result.claims), 4)

    def test_shared_lineage(self):
        result = resolve([BC, AB])
        self.assertEqual([e.observation_ids for e in result.events], [(1,), (1, 2), (2,)])

    def test_different_interval_lengths(self):
        short = changed(AB, end=T + timedelta(minutes=1))
        self.assertEqual(resolve([short, BC], (short, BC)).events, resolve([AB, BC]).events)

    def test_unequal_contributions(self):
        b = replace(B, tokens=TokenCounts(output_tokens=80))
        c = replace(C, tokens=TokenCounts(output_tokens=20))
        rows = (feed(1, "g", A, b), feed(2, "r", b, c))
        result = resolve(rows, rows, ledger={1: (A, b), 2: (b, c)})
        self.assertEqual(sum(e.event.tokens.output_tokens for e in result.events), 150)

    def test_missing_receipt_or_rows(self):
        with self.assertRaisesRegex(UsageHold, "FEED_INCOMPLETE"):
            resolve([AB, BC], history=(G,))
        with self.assertRaisesRegex(UsageHold, "UNVERIFIED_COVERAGE"):
            resolve([AB])

    def test_zero_only_with_independent_confirmation(self):
        self.assertEqual(resolve([], expected=()).events, ())
        with self.assertRaisesRegex(UsageHold, "FEED_INCOMPLETE"):
            resolve([], expected=(), history=())

    def test_missing_membership(self):
        with self.assertRaisesRegex(UsageHold, "MISSING_MEMBERSHIP"):
            resolve([changed(AB, members=None), BC])
        with self.assertRaisesRegex(UsageHold, "MISSING_MEMBERSHIP"):
            resolve([AB, BC], ledger={})

    def test_conflicting_shared_event(self):
        b = replace(B, tokens=TokenCounts(output_tokens=51))
        rows = (AB, feed(2, "r", b, C))
        with self.assertRaisesRegex(UsageHold, "EVENT_CONFLICT"):
            resolve(rows, rows, ledger={1: (A, B), 2: (b, C)})

    def test_unrelated_context(self):
        for change in ({"scope": Scope("other", 1)}, {"producer_id": "unregistered"}, {"start": T - timedelta(days=1)}):
            with self.assertRaises(UsageHold):
                resolve([changed(AB, **change), BC])

    def test_storage_identity(self):
        with self.assertRaisesRegex(UsageHold, "OBSERVATION_CONFLICT"):
            resolve([AB, replace(BC, observation_id=1)])
        with self.assertRaisesRegex(UsageHold, "DUPLICATE_OBSERVATION"):
            resolve([AB, replace(AB, observation_id=3)])

    def test_revisions(self):
        with self.assertRaisesRegex(UsageHold, "MULTIPLE_ACTIVE_REVISIONS"):
            resolve([AB, Observation(3, replace(AB.delivery, revision=2, supersedes=1))])

    def test_wrong_mode(self):
        with self.assertRaisesRegex(UsageHold, "EVENT_POLICY_REQUIRED"):
            resolve([], policy=SourcePolicy(S, 2, 1, T, END, "single_source", "g"))
