import json
import unittest
from pathlib import Path

from scripts import build_funding, validate_data
from scripts.pipeline import registry

ROOT = Path(__file__).resolve().parents[1]

class RosterTransitionTests(unittest.TestCase):
    def setUp(self):
        self.officials = json.loads((ROOT / "data/officials.json").read_text())
        self.districts = json.loads((ROOT / "data/districts.json").read_text())
        self.registry = json.loads((ROOT / "data/sources/registry.json").read_text())

    def test_roster_and_archives(self):
        self.assertEqual(validate_data.roster_problems(self.officials, self.districts, self.registry), [])
        current = registry.current_targets(self.officials)
        self.assertEqual(len(current), 15)
        self.assertEqual(len(self.officials), 19)
        self.assertNotIn("cd4-official", current)
        self.assertIn("mayor-raman", current)
        self.assertIn("cd11-official", current)

    def test_vacancy_does_not_accept_caretaker_as_elected_member(self):
        self.districts["districts"][3]["official_id"] = "cd11-official"
        self.assertTrue(validate_data.roster_problems(self.officials, self.districts, self.registry))

    def test_former_id_cannot_be_current_seat(self):
        self.districts["mayor"]["official_id"] = "mayor-bass"
        self.assertTrue(validate_data.roster_problems(self.officials, self.districts, self.registry))

    def test_funding_identity_must_match(self):
        old = next(o for o in self.officials if o["id"] == "mayor-bass")
        self.assertTrue(validate_data.funding_identity_problems(old, {"official":{"name":"Nithya Raman", "office":"Mayor"}}))

    def test_committee_cannot_be_assigned_to_two_profiles(self):
        self.registry["officials"]["mayor-raman"]["funding"]["committees"].append("Nithya Raman for City Council 2024")
        self.assertTrue(registry.validate_cross_reference(self.officials, self.registry))

    def test_source_employment_fields(self):
        r = build_funding.normalize_api_row({"con_occp":"Teacher", "con_empr":"School"})
        self.assertEqual(r[build_funding.COL_OCCUPATION], "Teacher")
        self.assertEqual(r[build_funding.COL_EMPLOYER], "School")
        self.assertIsNone(build_funding.normalize_api_row({})[build_funding.COL_EMPLOYER])

    def test_verified_committee_ids_fail_on_mismatch(self):
        o = next(o for o in self.officials if o["id"] == "cd3-girvan")
        row = {build_funding.COL_COMMITTEE:"Barri Worth Girvan for City Council 2026", build_funding.COL_COMMITTEE_ID:"wrong"}
        status, *_ = build_funding.build_funding_for_official(o, {o["id"]:[row]}, self.registry, {}, "2026-12-21", "2026-12-21")
        self.assertEqual(status, "failed")

    def test_same_committee_id_different_campaigns_have_separate_filing_links(self):
        rows = [
            {"cmt_id":"1425985", "cmt_name":name, "period_from_date":"2023-01-01",
             "period_to_date":"2023-06-30", "stmt_link": {"url": url}}
            for name,url in [
                ("Nithya Raman for City Council 2020-General","https://ethics.lacity.gov/viewdoc/107774"),
                ("Nithya Raman for City Council 2024","https://ethics.lacity.gov/viewdoc/108498")
            ]
        ]
        links = build_funding.load_statement_links_from_rows(rows)
        self.assertEqual(links[("1425985","2023-01-01","2023-06-30","nithya raman for city council 2024")], "https://ethics.lacity.gov/viewdoc/108498")

    def test_bass_certified_outcome(self):
        data = json.loads((ROOT / "data/officials/mayor-bass/funding.json").read_text())
        self.assertEqual(data["official"]["name"], "Karen Bass")
        self.assertFalse(data["official"]["reelection"]["active"])
        self.assertEqual(data["official"]["reelection"]["result"], "lost")

if __name__ == "__main__":
    unittest.main()
