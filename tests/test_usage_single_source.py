"""Synthetic owner and mirror evidence for single-source windows."""

from dataclasses import replace
from datetime import UTC, datetime, timedelta
from unittest import TestCase

from ctm.engine.usage_coverage import Coverage
from ctm.engine.usage_policy import Scope, SourcePolicy
from ctm.engine.usage_replay import Delivery
from ctm.engine.usage_resolution import TokenCounts, UsageHold
from ctm.engine.usage_single_source import resolve_single_source

T = datetime(2026, 12, 1, tzinfo=UTC)
MID = T + timedelta(minutes=30)
END = T + timedelta(hours=1)
S = Scope("t", 1)
P = SourcePolicy(S, 1, 1, T, END, "single_source", "g", (("r", "mirror"),))
G = Delivery(S, "g", "AB", 1, T, END, TokenCounts(output_tokens=100), 2, 0)
R = replace(G, producer_id="r")
A = replace(G, record_id="A", end=MID, tokens=TokenCounts(output_tokens=50), requests=1)
B = replace(A, record_id="B", start=MID, end=END)
PROOF = Coverage(S, 1, "g", T, END, 1, "complete", "full")
ZERO = replace(PROOF, evidence_ref="zero")
REVERSE = SourcePolicy(S, 2, 1, T, END, "single_source", "r", (("g", "mirror"),))
OTHER = replace(PROOF, policy_id=2, producer_id="r")


def owner(policy, proof, rows):
    return (policy, proof, rows) in ((P, PROOF, (G,)), (P, PROOF, (A, B)), (P, ZERO, ()), (REVERSE, OTHER, (R,)))


def mirror(policy, rows, row):
    return (policy, rows, row) in ((P, (G,), R), (REVERSE, (R,), G))


def resolve(*rows, policies=(P,), history=(PROOF,)):
    return resolve_single_source(policies, S, T, END, rows, history, verify_owner=owner, verify_mirror=mirror)


class TestSingleSource(TestCase):
    def test_owner_and_mirror(self):
        result = resolve(R, G, G, R)
        self.assertEqual(result.contributions, (G,))
        self.assertEqual(result.mirrors, (R,))
        self.assertEqual(result, resolve(G, R))

    def test_reversed_ownership(self):
        result = resolve(G, R, policies=(REVERSE,), history=(OTHER,))
        self.assertEqual(result.contributions, (R,))
        self.assertEqual(result.mirrors, (G,))

    def test_no_fallback(self):
        with self.assertRaisesRegex(UsageHold, "OWNER_INCOMPLETE"):
            resolve(R, history=())
        with self.assertRaisesRegex(UsageHold, "UNVERIFIED_COVERAGE"):
            resolve(R)

    def test_zero_requires_proof(self):
        self.assertEqual(resolve(history=(ZERO,)).contributions, ())
        with self.assertRaisesRegex(UsageHold, "OWNER_INCOMPLETE"):
            resolve(history=())

    def test_equal_totals_do_not_prove_mirroring(self):
        with self.assertRaisesRegex(UsageHold, "UNVERIFIED_MIRROR"):
            resolve(G, replace(R, record_id="independent"))

    def test_adjacent_and_replay(self):
        self.assertEqual(resolve(B, A, B).contributions, (A, B))

    def test_distinct_overlaps(self):
        for other in (replace(G, record_id="new"), A, replace(B, start=MID - timedelta(seconds=1))):
            with self.assertRaisesRegex(UsageHold, "OWNER_OVERLAP"):
                resolve(A if other.record_id == "B" else G, other)

    def test_incomplete_owner(self):
        with self.assertRaisesRegex(UsageHold, "UNVERIFIED_COVERAGE"):
            resolve(A)

    def test_unresolved_revisions(self):
        with self.assertRaisesRegex(UsageHold, "MULTIPLE_ACTIVE_REVISIONS"):
            resolve(G, replace(G, revision=2, supersedes=1))

    def test_scope_and_source(self):
        for row in (replace(G, scope=Scope("other", 1)), replace(G, scope=Scope("t", 2))):
            with self.assertRaisesRegex(UsageHold, "SCOPE_MISMATCH"):
                resolve(row)
        with self.assertRaisesRegex(UsageHold, "UNAUTHORIZED_PRODUCER"):
            resolve(G, replace(R, producer_id="unknown"))

    def test_boundaries(self):
        with self.assertRaisesRegex(UsageHold, "AMBIGUOUS_INTERVAL"):
            resolve(replace(G, end=END + timedelta(seconds=1)))
        with self.assertRaisesRegex(UsageHold, "AMBIGUOUS_INTERVAL"):
            resolve(G, policies=(replace(P, valid_to=MID), replace(REVERSE, valid_from=MID)))

    def test_event_mode(self):
        event = replace(P, mode="event_identity", feeds=(("r", "required"),), event_namespace="origin")
        with self.assertRaisesRegex(UsageHold, "OWNER_POLICY_REQUIRED"):
            resolve(G, policies=(event,))
