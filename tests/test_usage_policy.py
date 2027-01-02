"""Source selection and feed routing without database access."""

from dataclasses import replace
from datetime import UTC, datetime, timedelta
from unittest import TestCase

from ctm.engine.usage_policy import Scope, SourcePolicy, select_policy
from ctm.engine.usage_resolution import UsageHold

T = datetime(2026, 12, 1, 10, tzinfo=UTC)
CUT = T + timedelta(minutes=30)
END = T + timedelta(hours=1)
S = Scope("tenant", 1)
FIRST = SourcePolicy(S, 1, 1, T, CUT, "single_source", "gateway", (("requests", "mirror"),))
NEXT = SourcePolicy(S, 2, 2, CUT, None, "single_source", "requests", (("gateway", "mirror"),))
EVENTS = SourcePolicy(S, 3, 3, T, None, "event_identity", "gateway", (("requests", "required"),), "origin")


class TestUsagePolicy(TestCase):
    def test_owner_and_mirror(self):
        for policy, owner, mirror in ((FIRST, "gateway", "requests"), (NEXT, "requests", "gateway")):
            self.assertEqual(policy.route(owner), "owner")
            self.assertEqual(policy.route(mirror), "mirror")
            self.assertEqual(policy.required_producers, {owner})

    def test_no_fallback_to_unregistered_source(self):
        for p in (FIRST, EVENTS):
            with self.assertRaisesRegex(UsageHold, "UNAUTHORIZED_PRODUCER"):
                p.route("request_rollup")

    def test_event_feeds_have_equal_precedence(self):
        self.assertEqual(EVENTS.required_producers, {"gateway", "requests"})
        for source in EVENTS.required_producers:
            self.assertEqual(EVENTS.route(source, namespace="origin"), "event")

    def test_namespace_mismatch(self):
        for ns in (None, "other"):
            with self.assertRaisesRegex(UsageHold, "NAMESPACE_MISMATCH"):
                EVENTS.route("gateway", namespace=ns)

    def test_exact_cutover(self):
        for rows in ([FIRST, NEXT], [NEXT, FIRST]):
            self.assertEqual(select_policy(rows, S, CUT - timedelta(microseconds=1)), FIRST)
            self.assertEqual(select_policy(rows, S, CUT), NEXT)
            self.assertEqual(select_policy(rows, S, T, CUT), FIRST)
            self.assertEqual(select_policy(rows, S, CUT, END), NEXT)

    def test_unsplit_window(self):
        for rows in ([FIRST], [NEXT, FIRST]):
            with self.assertRaisesRegex(UsageHold, "AMBIGUOUS_INTERVAL"):
                select_policy(rows, S, T, END)

    def test_conflict_inside_window(self):
        with self.assertRaisesRegex(UsageHold, "AMBIGUOUS_INTERVAL"):
            select_policy([EVENTS, NEXT], S, T, END)

    def test_conflict_at_start(self):
        with self.assertRaisesRegex(UsageHold, "POLICY_CONFLICT"):
            select_policy([EVENTS, FIRST], S, T)

    def test_gaps(self):
        for rows in ([], [NEXT]):
            with self.assertRaisesRegex(UsageHold, "POLICY_GAP"):
                select_policy(rows, S, T, END)

    def test_scope_and_tenant_isolation(self):
        for other in (Scope("other", 1), Scope("tenant", 2)):
            with self.assertRaisesRegex(UsageHold, "POLICY_GAP"):
                select_policy([FIRST], other, T)

    def test_time_validation(self):
        for end in (T, T - timedelta(seconds=1), END.replace(tzinfo=None)):
            with self.assertRaises(ValueError):
                select_policy([FIRST], S, T, end)
        with self.assertRaises(ValueError):
            replace(FIRST, valid_to=T)

    def test_invalid_feeds(self):
        for feeds in ((("gateway", "mirror"),), (("rq", "required"),), (("rq", "mirror"), ("rq", "mirror"))):
            with self.assertRaises(ValueError):
                replace(FIRST, feeds=feeds)
        with self.assertRaises(ValueError):
            replace(EVENTS, feeds=(("rq", "mirror"),))

    def test_invalid_policy(self):
        for values in (dict(revision=0), dict(policy_id=True), dict(event_namespace="other"), dict(mode="legacy")):
            with self.assertRaises(ValueError):
                replace(FIRST, **values)
        with self.assertRaises(ValueError):
            replace(EVENTS, event_namespace=" ")
