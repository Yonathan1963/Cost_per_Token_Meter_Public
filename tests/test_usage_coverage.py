"""Synthetic completion receipts, independent of production credentials."""

from dataclasses import replace
from datetime import UTC, datetime, timedelta
from unittest import TestCase

from ctm.engine.usage_coverage import Coverage, require_coverage
from ctm.engine.usage_policy import Scope, SourcePolicy
from ctm.engine.usage_resolution import UsageHold

START = datetime(2026, 12, 1, tzinfo=UTC)
END = START + timedelta(hours=1)
MID = START + timedelta(minutes=30)
S = Scope("tenant", 1)
OWNER = SourcePolicy(S, 1, 1, START, END, "single_source", "gateway", (("requests", "mirror"),))
EVENT = SourcePolicy(S, 2, 1, START, END, "event_identity", "gateway", (("requests", "required"),), "origin")
ZERO = Coverage(S, 1, "gateway", START, END, 1, "complete", "zero-receipt")
G = replace(ZERO, policy_id=2, evidence_ref="gateway-receipt")
R = replace(G, producer_id="requests", evidence_ref="requests-receipt", revision=3)


def trusted(policy, row):
    return (policy, row) in {(OWNER, ZERO), (EVENT, G), (EVENT, R)}


def check(*rows, policy=OWNER, verify=trusted):
    return require_coverage([policy], S, START, END, rows, verify=verify)


class TestCoverage(TestCase):
    def test_explicit_zero(self):
        self.assertEqual(check(ZERO), (ZERO,))
        with self.assertRaisesRegex(UsageHold, "OWNER_INCOMPLETE"):
            check()

    def test_mirror_cannot_replace_owner(self):
        mirror = replace(ZERO, producer_id="requests")
        with self.assertRaisesRegex(UsageHold, "OWNER_INCOMPLETE"):
            check(mirror)
        self.assertEqual(check(mirror, ZERO), (ZERO,))

    def test_exact_identity(self):
        for row in (replace(ZERO, scope=Scope("other", 1)), replace(ZERO, scope=Scope("tenant", 2)), G):
            with self.assertRaisesRegex(UsageHold, "OWNER_INCOMPLETE"):
                check(row)

    def test_exact_window(self):
        with self.assertRaisesRegex(UsageHold, "OWNER_INCOMPLETE"):
            check(replace(ZERO, end=MID), replace(ZERO, start=MID), replace(ZERO, end=END + timedelta(hours=1)))

    def test_policy_boundary(self):
        with self.assertRaisesRegex(UsageHold, "AMBIGUOUS_INTERVAL"):
            check(ZERO, policy=replace(OWNER, valid_to=MID))

    def test_newer_incomplete_blocks_old_proof(self):
        for state in ("invalidated", "pending"):
            newer = replace(ZERO, state=state, revision=2)
            for rows in ((ZERO, newer), (newer, ZERO)):
                with self.assertRaisesRegex(UsageHold, "OWNER_INCOMPLETE"):
                    check(*rows)

    def test_event_recovery(self):
        pending = replace(R, state="pending", revision=2, evidence_ref=None)
        for rows in ((G,), (R,), (G, pending)):
            with self.assertRaisesRegex(UsageHold, "FEED_INCOMPLETE"):
                check(*rows, policy=EVENT)
        self.assertEqual(check(R, pending, G, R, policy=EVENT), (G, R))
        self.assertEqual(check(G, R, policy=EVENT), (G, R))

    def test_conflicting_revision(self):
        with self.assertRaisesRegex(UsageHold, "COVERAGE_CONFLICT"):
            check(ZERO, replace(ZERO, evidence_ref="other"))

    def test_untrusted_or_stale_receipt(self):
        for row in (replace(ZERO, evidence_ref="unknown", revision=2), replace(ZERO, revision=2)):
            with self.assertRaisesRegex(UsageHold, "UNVERIFIED_COVERAGE"):
                check(ZERO, row)
        with self.assertRaisesRegex(UsageHold, "UNVERIFIED_COVERAGE"):
            check(ZERO, policy=replace(OWNER, revision=2))

    def test_invalid_receipts(self):
        for change in ({"state": "timeout"}, {"revision": True}, {"revision": 0}, {"end": START},
                       {"start": START.replace(tzinfo=None)}, {"evidence_ref": None}, {"evidence_ref": " "}):
            with self.assertRaises(ValueError):
                replace(ZERO, **change)
