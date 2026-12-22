"""Offline regression tests for the December filing review."""
import copy
import unittest

from scripts import build_funding as f
from scripts.pipeline import registry

DATE = "2026-12-21"
SOURCE = "https://ethics.lacity.org/viewdoc/137788"
LEGACY = "https://ethics.lacity.org/view/?document_id=137788"
KEY = ("1477992", "2025-07-01", "2025-12-31", "tim mcosker for city council 2026")


class SourceCorrectionTests(unittest.TestCase):
    def setUp(self):
        self.registry = registry.load_registry()["officials"]
        self.cd15 = self.registry["cd15-official"]["funding"]["filing_link_attestations"]

    def test_both_viewer_observations_are_preserved(self):
        review = self.cd15["137788"]
        old = review["previous_observation"]
        new = review["reviewed_observation"]
        self.assertEqual((old["document_id"], old["committee_id"], old["response_rows"]), ("133962", "1471359", 355))
        self.assertEqual((new["document_id"], new["committee_id"], new["response_rows"]), ("137788", "1477992", 137))
        self.assertEqual(len(review["previously_unmatched_displayed_contributions"]), 12)
        self.assertEqual(len({r["name"] for r in review["previously_unmatched_displayed_contributions"]}), 10)
        self.assertEqual(review["itemized_rows_matched"], 135)
        self.assertEqual(review["unmatched_itemized_rows"], [])

    def test_disputed_link_only_restored_with_matching_named_statement_and_review(self):
        self.assertEqual(f.reviewed_filing_link(SOURCE, KEY, SOURCE, self.cd15), SOURCE)
        self.assertEqual(f.reviewed_filing_link(LEGACY, KEY, LEGACY, self.cd15), LEGACY)
        self.assertIsNone(f.reviewed_filing_link(SOURCE, KEY, SOURCE, {}))
        self.assertIsNone(f.reviewed_filing_link(SOURCE, KEY, None, self.cd15))
        self.assertIsNone(f.reviewed_filing_link(SOURCE, (*KEY[:3], "another campaign"), SOURCE, self.cd15))
        self.assertIsNone(f.reviewed_filing_link(SOURCE, (KEY[0], KEY[1], "2026-06-30", KEY[3]), SOURCE, self.cd15))
        wrong = copy.deepcopy(self.cd15)
        wrong["137788"]["reviewed_observation"] = wrong["137788"]["previous_observation"]
        self.assertIsNone(f.reviewed_filing_link(SOURCE, KEY, SOURCE, wrong))
        unrelated = "https://ethics.lacity.gov/viewdoc/138588"
        self.assertEqual(f.reviewed_filing_link(unrelated, KEY, unrelated, {}), unrelated)

    def test_cd15_build_restores_previously_unmatched_contribution(self):
        row = {
            f.COL_CONTRIBUTOR: "Adam Thomas",
            f.COL_DATE: "2025-10-15", f.COL_AMOUNT: "143",
            f.COL_COMMITTEE: "Tim McOsker for City Council 2026", f.COL_COMMITTEE_ID: KEY[0],
            f.COL_PERIOD_BEG: KEY[1], f.COL_PERIOD_END: KEY[2],
            f.COL_TYPE: "Monetary Contributions (Itemized)",
        }
        notes = []
        restored = f.build_donors([row], {KEY: LEGACY}, source_notes=notes, filing_link_attestations=self.cd15)
        self.assertEqual(restored[0]["contributions"][0]["source_url"], LEGACY)
        self.assertTrue(any("earlier response returned Bass document 133962" in note for note in notes))
        withheld = f.build_donors([row], {KEY[:3]: LEGACY}, filing_link_attestations=self.cd15)
        self.assertNotIn("source_url", withheld[0]["contributions"][0])

    def test_all_reviewed_classifications_are_scoped_and_match_exact_contributions(self):
        current = registry.current_targets(registry.load_officials())
        count = 0
        for profile, entry in self.registry.items():
            for name, attestation in entry["funding"].get("donor_type_attestations", {}).items():
                if "reviewed_contributions" not in attestation:
                    continue
                with self.subTest(profile=profile, donor=name):
                    count += 1
                    self.assertIn(profile, current)
                    self.assertIn(profile, {"cd1-official", "cd5-official", "cd6-official", "cd7-official", "cd10-official", "cd12-official", "cd13-official", "cd14-official", "cd15-official"})
                    contributions = [{
                        "date": r["date"], "amount": r["amount"],
                        "source_url": "https://ethics.lacity.gov/viewdoc/" + r["document_id"],
                        "provenance": {"record_id": r["committee_id"], "reporting_period": {"from": r["period_from"], "to": r["period_to"]}},
                    } for r in attestation["reviewed_contributions"]]
                    donor = {"name": name, "contributions": contributions}
                    self.assertTrue(f.attestation_applies(donor, attestation))
                    changed = copy.deepcopy(donor)
                    changed["contributions"][0]["amount"] += 1
                    self.assertFalse(f.attestation_applies(changed, attestation))
                    duplicate = copy.deepcopy(donor)
                    duplicate["contributions"].append(contributions[0])
                    self.assertFalse(f.attestation_applies(duplicate, attestation))
                    changed = copy.deepcopy(donor)
                    changed["contributions"][0]["provenance"]["record_id"] = "other"
                    self.assertFalse(f.attestation_applies(changed, attestation))
        self.assertEqual(count, 25)

    def test_cd12_newly_ranked_nonindividuals_require_reviewed_filing(self):
        oid = "cd12-official"
        entry = self.registry[oid]
        official = next(o for o in registry.load_officials() if o["id"] == oid)
        for name, doc, page, date, start, end in [
            ("BCD Restaurants", "115701", 4, "2024-02-27", "2024-02-18", "2024-02-28"),
            ("Best Western Hollywood Plaza Inn", "108704", 6, "2023-06-10", "2023-01-01", "2023-06-30"),
        ]:
            with self.subTest(donor=name):
                review = entry["funding"]["donor_type_attestations"][name]
                self.assertEqual(review["filing_categories"], ["Other: Non-Individual"])
                witness, = review["reviewed_contributions"]
                self.assertEqual((witness["schedule"], witness["page"]), ("A", page))
                committee = "John Lee for City Council 2024"
                key = ("1453331", start, end, committee.casefold())
                row = f.normalize_api_row(dict(
                    con_name=name, con_date=date, con_amount="900.00", cmt_id="1453331",
                    cmt_nm=committee, per_beg_date=start, per_end_date=end,
                    con_type="Monetary Contributions (Itemized)", election_date="2024-03-05",
                    form="CA460", schedule="A"))
                url = "https://ethics.lacity.gov/viewdoc/" + doc
                for links in ({key: url}, {}, {key: SOURCE}):
                    donor, = f.build_funding_payload(official, [row], entry, links, DATE, DATE, [])["donors"]
                    self.assertEqual(donor["total"], 900)
                    if links.get(key) == url:
                        self.assertEqual(donor["type"], "business")
                        self.assertEqual(donor["type_sources"], [url])
                    else:
                        self.assertNotIn("type_sources", donor)

    def test_reviewed_numeric_occupation_only_omits_exact_scoped_value(self):
        oid = "cd1-official"
        entry = self.registry[oid]
        name = "Building A Stronger CA sponsored by Western States Regional Council of Carpenters"
        attestation = entry["funding"]["donor_type_attestations"][name]
        witness = attestation["reviewed_contributions"][0]
        committee = "Eunisses Hernandez for City Council 2026"
        row = {
            f.COL_CONTRIBUTOR: name, f.COL_DATE: witness["date"], f.COL_AMOUNT: str(witness["amount"]),
            f.COL_COMMITTEE: committee, f.COL_COMMITTEE_ID: witness["committee_id"],
            f.COL_PERIOD_BEG: witness["period_from"], f.COL_PERIOD_END: witness["period_to"],
            f.COL_TYPE: "Monetary Contributions (Itemized)", f.COL_OCCUPATION: "870169",
        }
        link_key = (witness["committee_id"], witness["period_from"], witness["period_to"], committee.casefold())
        links = {link_key: attestation["sources"][0]}
        official = next(o for o in registry.load_officials() if o["id"] == oid)
        notes = []
        d = f.build_funding_payload(official, [row], entry, links, DATE, DATE, notes)["donors"][0]
        self.assertEqual(d["type"], "pac")
        self.assertNotIn("occupation", d)
        self.assertTrue(any("numeric occupation omitted" in note for note in notes))
        self.assertEqual(attestation["occupation_review"]["source_value"], "870169")
        changed = dict(row, **{f.COL_OCCUPATION: "Different source value"})
        d = f.build_funding_payload(official, [changed], entry, links, DATE, DATE, [])["donors"][0]
        self.assertEqual(d["occupation"], "Different source value")
        changed = dict(row, **{f.COL_AMOUNT: "1"})
        d = f.build_funding_payload(official, [changed], entry, links, DATE, DATE, [])["donors"][0]
        self.assertEqual(d["occupation"], "870169")
        self.assertNotIn("type_sources", d)

    def test_classification_applies_in_payload_and_not_to_unreviewed_campaign(self):
        oid = "cd1-official"
        entry = self.registry[oid]
        name, attestation = next(iter(entry["funding"]["donor_type_attestations"].items()))
        witness = attestation["reviewed_contributions"][0]
        committee = "Eunisses Hernandez for City Council 2026"
        row = {
            f.COL_CONTRIBUTOR: name, f.COL_DATE: witness["date"], f.COL_AMOUNT: str(witness["amount"]),
            f.COL_COMMITTEE: committee, f.COL_COMMITTEE_ID: witness["committee_id"],
            f.COL_PERIOD_BEG: witness["period_from"], f.COL_PERIOD_END: witness["period_to"],
            f.COL_TYPE: "Monetary Contributions (Itemized)",
        }
        link_key = (witness["committee_id"], witness["period_from"], witness["period_to"], committee.casefold())
        link = attestation["sources"][0]
        official = next(o for o in registry.load_officials() if o["id"] == oid)
        payload = f.build_funding_payload(official, [row], entry, {link_key: link}, DATE, DATE, [])
        self.assertEqual(payload["donors"][0]["type"], "pac")
        self.assertEqual(payload["donors"][0]["type_sources"], [link])
        notes = []
        changed = dict(row, **{f.COL_AMOUNT: "1"})
        payload = f.build_funding_payload(official, [changed], entry, {link_key: link}, DATE, DATE, notes)
        self.assertNotIn("type_sources", payload["donors"][0])
        self.assertTrue(any("category needs filing review" in note for note in notes))


if __name__ == "__main__":
    unittest.main()
