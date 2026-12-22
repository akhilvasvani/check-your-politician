"""The reviewed CD12 Schedule A overlap is not a general deduplication rule."""
import unittest

from scripts import build_funding as f


class CarryoverTests(unittest.TestCase):
    def setUp(self):
        self.config = f.reg.load_registry()["officials"]["cd12-official"]["funding"]
        self.review = self.config["schedule_a_carryover"]
        self.links = {
            ("1453331", "2024-01-01", end, "john lee for city council 2024"):
                "https://ethics.lacity.org/view/?document_id=" + doc
            for end, doc in [("2024-01-20", "113193"), ("2024-02-17", "115698")]
        }

    def row(self, end="2024-01-20", **changes):
        raw = dict(cmt_nm="John Lee for City Council 2024", cmt_id="1453331",
                   con_name="Jerry E Weeks", con_amount="250.00", con_date="2024-01-09",
                   con_city_nm="Los Angeles", con_state_nm="CA", con_zip_cd="91311",
                   con_occp="Retired", con_empr="Retired", election_date="2024-03-05",
                   form="CA460", schedule="A", con_type="Monetary Contributions (Itemized)",
                   per_beg_date="2024-01-01", per_end_date=end)
        return f.normalize_api_row({**raw, **changes})

    def donors(self, rows):
        return f.build_donors(rows, self.links, carryover=self.review)

    def test_distinct_dates_provenance_and_input_order(self):
        rows = [self.row("2024-02-17", con_date="2024-02-01"), self.row("2024-02-17"), self.row()]
        result = self.donors(rows)
        self.assertEqual(result, self.donors(rows[::-1]))
        self.assertEqual(result[0]["total"], 500)
        jan, feb = result[0]["contributions"]
        self.assertEqual(jan["date"], "2024-01-09")
        self.assertEqual(f.filing_document_id(jan["source_url"]), "113193")
        self.assertEqual(f.filing_document_id(jan["also_reported_in"]["source_url"]), "115698")
        self.assertEqual(jan["also_reported_in"]["reporting_period"]["to"], "2024-02-17")
        self.assertNotIn("also_reported_in", feb)
        self.assertEqual(feb["date"], "2024-02-01")

    def test_preserve_multiplicity_and_cap_at_reviewed_count(self):
        a, b = self.row(), self.row("2024-02-17")
        for rows, expected in [([a, a], 2), ([b, b], 2), ([a, a, b], 2),
                               ([a, b, b], 2), ([a, b, a, b], 3), ([b], 1)]:
            result = self.donors(rows)
            self.assertEqual(result[0]["total"], expected * 250)
            self.assertEqual(result, self.donors(rows[::-1]))
        self.assertEqual(f.build_donors([a, b], self.links)[0]["total"], 500)

    def assert_unpaired(self, links):
        rows = [self.row(), self.row("2024-02-17")]
        for ordered in (rows, rows[::-1]):
            result = f.build_donors(ordered, statement_links=links, carryover=self.review)
            self.assertEqual(result, f.build_donors(ordered, statement_links=links))
            self.assertEqual(result[0]["total"], 500)
            items = result[0]["contributions"]
            self.assertEqual([c["amount"] for c in items], [250, 250])
            self.assertCountEqual([c["source_url"] for c in items if c.get("source_url")], links.values())
            self.assertFalse(any("also_reported_in" in c for c in items))

    def test_zero_statement_links(self):
        self.assert_unpaired({})

    def test_either_statement_link_missing(self):
        for key, url in self.links.items():
            with self.subTest(only_link=url):
                self.assert_unpaired({key: url})

    def test_missing_provenance_cannot_pair(self):
        rows = [self.row(), self.row("2024-02-17")]
        entries = [(row, 250) for row in rows]
        for fields in (("source_url", "provenance"), ("provenance",)):
            items = f.build_donors(rows, self.links)[0]["contributions"]
            for field in fields:
                items[0].pop(field)
            result = f.reconcile_carryover("Jerry E Weeks", entries, items, self.review, self.links)
            self.assertEqual(len(result), 2)
            self.assertFalse(any("also_reported_in" in c for c in result))

    def test_no_inference_when_identity_scope_or_link_changes(self):
        for field, value in dict(con_zip_cd=None, con_city_nm="Other", con_state_nm="NY",
                                 con_occp="Other", con_empr="Other", cmt_id="1", cmt_nm="Other",
                                 form="CA497", schedule="C", election_date="2024-11-05",
                                 per_beg_date="2024-01-21", memo="correction", int_name="Agent",
                                 con_type="Non-monetary Contributions (Itemized)",
                                 con_date="2024-01-10", con_amount="200", con_name="Other").items():
            with self.subTest(field=field):
                rows = [self.row(end, **{field: value}) for end in ("2024-01-20", "2024-02-17")]
                self.assertEqual(len(self.donors(rows)[0]["contributions"]), 2)
        rows = [self.row(), self.row("2024-02-17")]
        key = next(iter(self.links))
        self.links[key] = "https://ethics.lacity.org/view/?document_id=115144"
        self.assertEqual(self.donors(rows)[0]["total"], 500)
        self.links[key[:3]] = self.links.pop(key).replace("115144", "113193")
        self.assertEqual(self.donors(rows)[0]["total"], 500)

    def test_reviewed_schedule_signed_net_and_attestation(self):
        rows = []
        for name, date, amount, city, state, zipcode, job, employer in self.review["witnesses"]:
            for end in ("2024-01-20", "2024-02-17"):
                rows.append(self.row(end, con_name=name, con_date=date, con_amount=str(amount),
                                     con_city_nm=city, con_state_nm=state, con_zip_cd=zipcode,
                                     con_occp=job, con_empr=employer))
        donors = {d["name"]: d for d in self.donors(rows)}
        self.assertEqual(sum(d["total"] for d in donors.values()), 5700)
        self.assertEqual(sum(len(d["contributions"]) for d in donors.values()), 12)
        arcos = donors["Robert Arcos"]
        self.assertEqual([c["amount"] for c in arcos["contributions"]], [500, -500])
        self.assertEqual(arcos["total"], 0)
        self.assertEqual(self.donors([rows[-1]])[0]["total"], -500)
        for name in ("Valley Seafood Market", "Asian American Hotel Owners Association"):
            review = self.config["donor_type_attestations"][name]
            self.assertTrue(f.attestation_applies(donors[name], review))
            donors[name]["contributions"][0].pop("also_reported_in")
            self.assertFalse(f.attestation_applies(donors[name], review))

    def test_reconcile_before_top_30(self):
        rows = [self.row(), self.row("2024-02-17")]
        rows.extend(self.row(con_name=f"Donor {i:02}", con_amount="300") for i in range(31))
        self.assertEqual([d["name"] for d in self.donors(rows)], [f"Donor {i:02}" for i in range(30)])
