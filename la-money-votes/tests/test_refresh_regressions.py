"""Offline regression tests for the maintainer checks introduced after PR #29."""
from __future__ import annotations

import copy
import random
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import build_funding as funding
import review_refresh
from pipeline import validation

URL = "https://ethics.lacity.gov/viewdoc/140897"


def source_row(name, amount="1000", date="2026-03-18", employer=None):
    return {
        funding.COL_CONTRIBUTOR: name, funding.COL_AMOUNT: amount,
        funding.COL_DATE: date, funding.COL_TYPE: "Monetary Contributions (Itemized)",
        funding.COL_COMMITTEE_ID: "1480108", funding.COL_PERIOD_BEG: "2026-01-01",
        funding.COL_PERIOD_END: "2026-04-18", funding.COL_EMPLOYER: employer,
    }


def donors(rows):
    return funding.build_donors(rows, {("1480108", "2026-01-01", "2026-04-18"): URL},
                                retrieved_at="2026-12-08", methodology_version="1.0", source_name="Ethics")


class TestFundingRegression(unittest.TestCase):
    def test_equal_totals_and_details_are_stable_under_source_row_shuffle(self):
        rows = [source_row(f"Donor {i:02}") for i in range(40)]
        rows += [source_row("A", "500.00", employer="Z"), source_row("A", "500.00", employer="A")]
        rows += [source_row("a"), source_row("Same day", "0.10"), source_row("Same day", "0.20")]
        # Make Same day fall in the top 30 and exercise same-day ordering.
        rows += [source_row("Same day", "1000")]
        expected = donors(rows)
        self.assertEqual(len(expected), 30)
        self.assertEqual([d["name"] for d in expected[:3]], ["Same day", "A", "a"])
        self.assertEqual(expected[1]["employer"], "Z")
        self.assertEqual(expected[0]["total"], 1000.30)
        for seed in range(20):
            random.Random(seed).shuffle(rows)
            self.assertEqual(donors(rows), expected)

    def test_verified_committee_names_override_individual_fallback(self):
        for name in ("CA Teamsters Public Affairs Council", "Los Angeles League of Conservation Voters"):
            with self.subTest(name=name):
                self.assertEqual(donors([source_row(name)])[0]["type"], "pac")
        self.assertEqual(funding.infer_donor_type("A Person", False), "individual")

    def test_invalid_nonfinite_amount_is_not_published(self):
        self.assertEqual(donors([source_row("A", "NaN"), source_row("B", "inf")]), [])

    def test_totals_allow_corrections_but_reject_mismatch(self):
        rows = [source_row("A", "100.10"), source_row("A", "-0.10")]
        data = donors(rows)
        self.assertEqual(validation.funding_donor_problems(data, "fixture"), [])
        data[0]["total"] = 99
        self.assertTrue(any("sum" in p for p in validation.funding_donor_problems(data, "fixture")))

    def test_verified_type_error_and_invalid_filing_url(self):
        data = donors([source_row("CA Teamsters Public Affairs Council")])
        data[0]["type"] = "individual"
        c = data[0]["contributions"][0]
        c["source_url"] = "https://ethics.lacity.gov/"
        problems = validation.funding_donor_problems(data, "fixture")
        self.assertTrue(any("verified donor type" in p for p in problems))
        self.assertTrue(any("untrusted source_url" in p for p in problems))
        self.assertTrue(any("differs from provenance" in p for p in problems))

    def test_period_inverted_and_missing_link_metadata(self):
        data = donors([source_row("A")]); c = data[0]["contributions"][0]
        c["provenance"]["reporting_period"]["from"] = "2026-05-01"
        c["provenance"]["record_id"] = None
        problems = validation.funding_donor_problems(data, "fixture")
        self.assertTrue(any("later than to" in p for p in problems))
        self.assertTrue(any("committee ID" in p for p in problems))

    def test_official_filing_patterns_and_no_generic_or_spoofed_links(self):
        for valid in (URL, "https://ethics.lacity.org/view/?document_id=140897"):
            self.assertTrue(validation.is_ethics_filing_url(valid))
        for invalid in ("https://ethics.lacity.gov/", "https://ethics.lacity.gov/viewdoc/abc",
                        "https://ethics.lacity.gov.evil.test/viewdoc/140897", "https://evil.test/viewdoc/140897",
                        "https://ethics.lacity.gov@evil.test/viewdoc/140897", "https://ethics.lacity.gov/view/?document_id=1&document_id=2"):
            self.assertFalse(validation.is_ethics_filing_url(invalid))


def snapshot(data=None, period="2026-04-18", reviewed=None):
    data = donors([source_row("A", employer="Employer")]) if data is None else data
    return {
        "officials": {"official-a": {"funding": {"donors": data}, "record": {"items": []}, "fixture": {}}},
        "freshness": {"generated_at": "2026-12-08T04:14:00Z", "officials": {"official-a": {
            "funding": {"latest_reporting_period_end": period, "matched_row_count": 10,
                        "displayed_donor_count": len(data), "source_retrieved_at": "2026-12-08T04:13:00Z", "status": "ok"},
            "record": {"reviewed_through": reviewed, "item_count": 0, "status": "ok"},
        }}},
        "attestations": {},
    }


class TestSnapshotComparison(unittest.TestCase):
    def test_retrieval_and_sort_order_only_do_not_change_donor(self):
        a = snapshot(donors([source_row("A", "500"), source_row("A", "500", date="2026-03-19")]))
        b = copy.deepcopy(a)
        contributions = b["officials"]["official-a"]["funding"]["donors"][0]["contributions"]
        contributions.reverse(); contributions[0]["provenance"]["retrieved_at"] = "2026-12-10"
        report = review_refresh.compare(a, b)
        self.assertEqual(report["errors"], [])
        self.assertEqual(report["officials"][0]["changed"], [])

    def test_warns_for_donor_churn_and_employer_occupation_loss(self):
        a = snapshot(donors([source_row("A", employer="Employer"), source_row("B")])); b = copy.deepcopy(a)
        a["officials"]["official-a"]["funding"]["donors"][0]["occupation"] = "Engineer"
        b["officials"]["official-a"]["funding"]["donors"] = donors([source_row("A"), source_row("C")])
        report = review_refresh.compare(a, b); row = report["officials"][0]
        self.assertEqual(row["added"], ["C"]); self.assertEqual(row["removed"], ["B"])
        self.assertEqual(row["employer_losses"], ["A"]); self.assertEqual(row["occupation_losses"], ["A"])
        self.assertEqual(report["errors"], []); self.assertEqual(len(report["warnings"]), 2)

    def test_new_period_outside_display_requires_verified_filing_attestation(self):
        a, b = snapshot(), snapshot(period="2026-06-30")
        self.assertTrue(review_refresh.compare(a, b)["errors"])
        b["attestations"]["official-a"] = {"period_end": "2026-06-30", "source_url": URL}
        self.assertEqual(review_refresh.compare(a, b)["errors"], [])
        b["attestations"]["official-a"]["source_url"] = "https://evil.test/"
        self.assertTrue(review_refresh.compare(a, b)["errors"])

    def test_new_period_with_linked_displayed_row_is_evidenced(self):
        a = snapshot(period="2026-03-01"); b = snapshot()
        self.assertEqual(review_refresh.compare(a, b)["errors"], [])

    def test_reporting_period_cannot_be_earlier_than_published_rows(self):
        a, b = snapshot(), snapshot(period="2026-02-01")
        self.assertTrue(review_refresh.compare(a, b)["errors"])

    def test_review_date_needs_matching_curated_fixture(self):
        a, b = snapshot(), snapshot(reviewed="2026-12-07")
        self.assertTrue(review_refresh.compare(a, b)["errors"])
        b["officials"]["official-a"]["fixture"]["reviewed_through"] = "2026-12-07"
        self.assertEqual(review_refresh.compare(a, b)["errors"], [])
        b["freshness"]["officials"]["official-a"]["record"]["status"] = "failed"
        self.assertTrue(review_refresh.compare(a, b)["errors"])

    def test_failed_funding_cannot_claim_new_matched_rows(self):
        a, b = snapshot(), snapshot()
        f = b["freshness"]["officials"]["official-a"]["funding"]
        f.update(status="failed", matched_row_count=11)
        self.assertTrue(review_refresh.compare(a, b)["errors"])

    def test_same_period_new_retrieval_warns_not_fails(self):
        a, b = snapshot(), snapshot()
        b["freshness"]["officials"]["official-a"]["funding"]["source_retrieved_at"] = "2026-12-08T04:13:30Z"
        report = review_refresh.compare(a, b)
        self.assertEqual(report["errors"], [])
        self.assertTrue(any("did not advance" in s for s in report["warnings"]))

    def test_existing_freshness_cannot_be_removed(self):
        a, b = snapshot(), snapshot()
        b["freshness"] = {}
        self.assertTrue(review_refresh.compare(a, b)["errors"])

    def test_invalid_attestations_are_rejected(self):
        a, b = snapshot(), snapshot()
        b["attestations"] = []
        self.assertTrue(review_refresh.compare(a, b)["errors"])

    def test_markdown_escapes_untrusted_names(self):
        a, b = snapshot(), snapshot(donors([source_row("<script>|\n@everyone")]))
        report = review_refresh.markdown(review_refresh.compare(a, b))
        self.assertNotIn("<script>", report)
        self.assertNotIn("@everyone", report)
        self.assertIn("&#124;", report)


if __name__ == "__main__":
    unittest.main()
