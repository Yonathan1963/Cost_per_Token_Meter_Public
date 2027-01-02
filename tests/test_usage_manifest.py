"""Synthetic origin ledger for manifest reconciliation."""

from dataclasses import replace
from datetime import UTC, datetime, timedelta
from unittest import TestCase

from ctm.engine.usage_manifest import reconcile_manifest
from ctm.engine.usage_policy import Scope, SourcePolicy
from ctm.engine.usage_resolution import TokenCounts, UsageEvent, UsageHold, merge_event_claims

T = datetime(2026, 12, 1, tzinfo=UTC)
END = T + timedelta(hours=1)
POLICY = SourcePolicy(Scope("t", 1), 1, 1, T, END, "event_identity", "g", (("r", "required"),), "ns")
A = UsageEvent("t", "ns", "A", 1, T, "ok", TokenCounts(1, 2, 3, 4, 5))
B = replace(A, event_id="B", outcome="error")
C = replace(A, event_id="C")
AB = (A, B)


def check(rows=AB, ledger=AB, **changes):
    args = dict(observation_id=1, policy=POLICY, producer="g", start=T, end=END,
                tokens=TokenCounts(2, 4, 6, 8, 10), requests=2, failed_requests=1,
                failed_by_outcome={"ok": False, "error": True})
    return reconcile_manifest(rows, ledger, **(args | changes))


class TestManifest(TestCase):
    def test_order_and_lineage(self):
        claims = check(reversed(AB))
        self.assertEqual(claims, check())
        self.assertEqual(tuple(c.event for c in claims), AB)
        self.assertEqual([c.observation_id for c in claims], [1, 1])

    def test_partial_union(self):
        right = check((B, C), (C, B), producer="r", observation_id=2)
        merged = merge_event_claims(right + check())
        self.assertEqual(tuple(m.event for m in merged), (A, B, C))
        self.assertEqual(merged[1].observation_ids, (1, 2))

    def test_missing_evidence(self):
        for rows, ledger in (((), AB), (AB, ()), (("A", "B"), AB)):
            with self.assertRaisesRegex(UsageHold, "MISSING_MEMBERSHIP"):
                check(rows, ledger)

    def test_duplicate_on_either_side(self):
        for rows, ledger in ((AB + (A,), AB), (AB, AB + (B,))):
            with self.assertRaisesRegex(UsageHold, "DUPLICATE_MEMBER"):
                check(rows, ledger)

    def test_omit_add_equal_total_substitution(self):
        for rows in ((A,), AB + (C,), (C, B)):
            with self.assertRaisesRegex(UsageHold, "MEMBERSHIP_MISMATCH"):
                check(rows)

    def test_same_identity_changed_payload(self):
        for row in (replace(A, tokens=TokenCounts()), replace(A, scope_id=2),
                    replace(A, outcome="error"), replace(A, occurred_at=END)):
            with self.assertRaisesRegex(UsageHold, "EVENT_CONFLICT"):
                check((row, B))

    def test_class_totals(self):
        for index in range(5):
            counts = [2, 4, 6, 8, 10]
            counts[index] += 1
            counts[(index + 1) % 5] -= 1
            with self.assertRaisesRegex(UsageHold, "TOKEN_MISMATCH"):
                check(tokens=TokenCounts(*counts))

    def test_request_totals(self):
        for change in ({"requests": 3}, {"failed_requests": 0}):
            with self.assertRaisesRegex(UsageHold, "REQUEST_MISMATCH"):
                check(**change)

    def test_unknown_outcome(self):
        with self.assertRaisesRegex(UsageHold, "UNKNOWN_OUTCOME"):
            check(failed_by_outcome={"ok": False})

    def test_context_and_exclusive_end(self):
        for row in (replace(A, tenant_id="other"), replace(A, scope_id=2),
                    replace(A, event_namespace="other"), replace(A, occurred_at=END)):
            with self.assertRaisesRegex(UsageHold, "EVENT_CONTEXT_MISMATCH"):
                check((row, B), (row, B))

    def test_source_and_mode(self):
        with self.assertRaisesRegex(UsageHold, "UNAUTHORIZED_PRODUCER"):
            check(producer="other")
        with self.assertRaisesRegex(UsageHold, "EVENT_POLICY_REQUIRED"):
            check(policy=SourcePolicy(Scope("t", 1), 2, 1, T, END, "single_source", "g"))

    def test_invalid_counts(self):
        for change in ({"requests": True}, {"failed_requests": False}, {"failed_requests": 3}):
            with self.assertRaises(ValueError):
                check(**change)
