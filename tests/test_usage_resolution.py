"""F-01 event union tests. No database or application configuration required."""

from dataclasses import replace
from datetime import UTC, datetime, timedelta
from unittest import TestCase

from ctm.engine.usage_resolution import EventClaim, TokenCounts, UsageEvent, UsageHold, merge_event_claims


def event(name: str, qty: int = 50) -> UsageEvent:
    return UsageEvent("ta", "origin", name, 1, datetime(2026, 12, 1, 10, tzinfo=UTC), "ok",
                      TokenCounts(output_tokens=qty))


class TestEventUnion(TestCase):
    def assert_union(self, second, unique, total, counts=None):
        counts = counts or {}
        claims = [EventClaim(i, event(k, counts.get(k, 50)))
                  for i, ids in ((1, "AB"), (2, second)) for k in ids]
        result = merge_event_claims(claims)
        self.assertEqual("".join(row.event.event_id for row in result), unique)
        self.assertEqual(sum(row.event.tokens.output_tokens for row in result), total)
        self.assertEqual(result, merge_event_claims(reversed(claims)))
        self.assertEqual(result, merge_event_claims(claims + claims))
        return result

    def test_full_overlap(self):
        self.assert_union("AB", "AB", 100)

    def test_partial_overlap_and_lineage(self):
        result = self.assert_union("BC", "ABC", 150)
        self.assertEqual([x.observation_ids for x in result], [(1,), (1, 2), (2,)])

    def test_independent_equal_values(self):
        self.assert_union("CD", "ABCD", 200)

    def test_unequal_contributions(self):
        self.assert_union("BC", "ABC", 150, {"B": 80, "C": 20})

    def test_distinct_tenants_and_namespaces(self):
        a = event("A")
        rows = [a, replace(a, tenant_id="tb", scope_id=2), replace(a, event_namespace="other")]
        self.assertEqual(len(merge_event_claims(EventClaim(i, e) for i, e in enumerate(rows, 1))), 3)

    def test_missing_membership(self):
        with self.assertRaises(UsageHold) as err:
            merge_event_claims([])
        self.assertEqual(err.exception.reason, "MISSING_MEMBERSHIP")

    def test_conflicting_fields(self):
        a = event("A")
        for changed in (event("A", 51), replace(a, scope_id=2), replace(a, outcome="error"),
                        replace(a, occurred_at=a.occurred_at + timedelta(seconds=1)),
                        replace(a, tokens=TokenCounts(input_tokens=50))):
            with self.subTest(changed=changed):
                claims = [EventClaim(1, a), EventClaim(2, changed), EventClaim(3, event("B"))]
                for batch in (claims, claims[::-1]):
                    with self.assertRaises(UsageHold) as err:
                        merge_event_claims(batch)
                    self.assertEqual(err.exception.reason, "EVENT_CONFLICT")
                    self.assertEqual(err.exception.conflicts, (a.key,))

    def test_multiple_conflicts(self):
        claims = [EventClaim(i, event(k, i)) for k in "BA" for i in (1, 2)]
        with self.assertRaises(UsageHold) as err:
            merge_event_claims(claims)
        self.assertEqual(err.exception.conflicts, (event("A").key, event("B").key))

    def test_invalid_claims(self):
        a = event("A")
        for count in (-1, True, 1.5):
            with self.assertRaises(ValueError):
                TokenCounts(reasoning_tokens=count)
        with self.assertRaises(ValueError):
            replace(a, occurred_at=a.occurred_at.replace(tzinfo=None))
        with self.assertRaises(ValueError):
            replace(a, event_id=" ")
        with self.assertRaises(ValueError):
            EventClaim(0, a)

    def test_failed_event_and_all_classes_preserved(self):
        a = replace(event("A"), outcome="error", tokens=TokenCounts(1, 2, 3, 4, 5))
        rows = merge_event_claims([EventClaim(1, a), EventClaim(2, a)])
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0].event, a)
