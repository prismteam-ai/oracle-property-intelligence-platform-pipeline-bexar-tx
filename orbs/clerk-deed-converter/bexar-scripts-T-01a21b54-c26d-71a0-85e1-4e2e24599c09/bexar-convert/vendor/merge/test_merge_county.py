"""Tests for merge_county.py through its public interface (the CLI and merge_property/batch).

Run:  python3 -m unittest discover -s skills/use-oracle/runtime/counties/bexar/merge -v
Set ELEPHANT_CLI to an Elephant CLI 2 binary to also validate the merged output and check
that a carried-forward shape hashes to its published CID; those tests skip without it.
"""
import json, os, shutil, subprocess, sys, tempfile, unittest, zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "merge_county.py")
FIXTURE = os.path.join(HERE, "..", "..", "..", "fixtures", "bexar-bcad-replay")
sys.path.insert(0, HERE)
import merge_county as mc  # noqa: E402

COUNTY, SEED = mc.COUNTY, mc.SEED
GIS = {"method": "GET", "url": "https://maps.bexar.org/arcgis/rest/services/Parcels/MapServer/0/query",
       "multiValueQueryString": {"resultOffset": ["424000"]}}
DEEDS = {"method": "GET", "url": "https://hgo.harrisgovern.com/bexar/api/property/property-details/property-deed-history",
         "multiValueQueryString": {"propertyId": ["900001"]}}
CLERK = {"method": "GET", "url": "https://bexar.tx.publicsearch.us/results",
         "multiValueQueryString": {"recordedDateRange": ["20140113,20140113"]}}
RID = "900001"


def ent(extra, req=DEEDS):
    return {"source_http_request": req, "request_identifier": RID, **extra}


PERSON_NULLS = {"birth_date": None, "middle_name": None, "prefix_name": None, "suffix_name": None,
                "us_citizenship_status": None, "veteran_status": None}


def person(first, last):
    return ent({"first_name": first, "last_name": last, **PERSON_NULLS})


def link(a, b):
    return {"from": {"/": f"./{a}"}, "to": {"/": f"./{b}"}}


def write_dir(d, files, county_rels):
    os.makedirs(d, exist_ok=True)
    for n, o in list(files.items()) + [(COUNTY, {"label": "County", "relationships": county_rels})]:
        with open(os.path.join(d, n), "w") as f:
            json.dump(o, f)


def bcad_property(d):
    """Two BCAD deeds; owner person_1 with a mailing address; grantee person_2 only on deed 2;
    person_9 written with no edge (an owner file left behind); one CLI-style relationship file
    that no root lists."""
    files = {
        "parcel.json": {"parcel_identifier": RID, "request_identifier": RID, "source_http_request": GIS},
        "address.json": {"country_code": "US", "request_identifier": RID, "source_http_request": GIS, "unnormalized_address": "1 MAIN ST"},
        "address_has_parcel.json": link("address.json", "parcel.json"),
        "property.json": ent({"parcel_identifier": RID, "property_type": "SingleFamily", "property_legal_description_text": "LOT 1"}),
        "sales_history_1.json": ent({"ownership_transfer_date": "2001-03-30"}),
        "deed_1.json": ent({"book": "9483", "page": "2212"}),
        "sales_history_2.json": ent({"ownership_transfer_date": "2014-01-13"}),
        "deed_2.json": ent({"book": "16511", "page": "2423", "instrument_number": "20140005240"}),
        "person_1.json": person("John", "Baker"),
        "person_2.json": person("Old", "Grantee"),
        "person_9.json": person("Left", "Behind"),
        "mailing_address.json": ent({"unnormalized_address": "PO BOX 1"}),
        "relationship_property_address.json": link("property.json", "address.json"),
        "relationship_property_sales_history_1.json": link("property.json", "sales_history_1.json"),
        "relationship_property_sales_history_2.json": link("property.json", "sales_history_2.json"),
        "relationship_sales_history_has_deed_1.json": link("sales_history_1.json", "deed_1.json"),
        "relationship_sales_history_has_deed_2.json": link("sales_history_2.json", "deed_2.json"),
        "relationship_sales_history_has_person_1.json": link("sales_history_1.json", "person_1.json"),
        "relationship_sales_history_has_person_2.json": link("sales_history_2.json", "person_2.json"),
        "relationship_person_has_mailing_address_1.json": link("person_1.json", "mailing_address.json"),
        "relationship_property_deed_1.json": link("property.json", "deed_1.json"),  # no root lists it
        SEED: {"label": "Seed", "relationships": {"address_has_parcel": {"/": "./address_has_parcel.json"}}},
    }
    rels = {
        "property_has_address": {"/": "./relationship_property_address.json"},
        "property_has_sales_history": [{"/": "./relationship_property_sales_history_1.json"}, {"/": "./relationship_property_sales_history_2.json"}],
        "sales_history_has_deed": [{"/": "./relationship_sales_history_has_deed_1.json"}, {"/": "./relationship_sales_history_has_deed_2.json"}],
        "sales_history_has_person": [{"/": "./relationship_sales_history_has_person_1.json"}, {"/": "./relationship_sales_history_has_person_2.json"}],
        "person_has_mailing_address": [{"/": "./relationship_person_has_mailing_address_1.json"}],
    }
    write_dir(d, files, rels)


def clerk_zip(path, deeds):
    """deeds: list of deed dicts; each gets a sales_history, a file and a company grantee."""
    files, rels = {}, {"sales_history_has_deed": [], "deed_has_file": [], "sales_history_has_company": []}
    for i, d in enumerate(deeds, 1):
        files[f"sales_history_{i}.json"] = ent({"ownership_transfer_date": "2014-01-13", "sale_type": "TrusteeNonJudicialForeclosureSale"}, CLERK)
        files[f"deed_{i}.json"] = ent(d, CLERK)
        files[f"file_{i}.json"] = ent({"document_type": "ConveyanceDeed", "name": f"DEED {i}"}, CLERK)
        files[f"company_{i}_1.json"] = ent({"name": "BANK NA", "sunbiz_document_number": None}, CLERK)
        for k, a, b in (("sales_history_has_deed", f"sales_history_{i}", f"deed_{i}"), ("deed_has_file", f"deed_{i}", f"file_{i}"),
                        ("sales_history_has_company", f"sales_history_{i}", f"company_{i}_1")):
            files[f"relationship_{a}_{b}.json"] = link(f"{a}.json", f"{b}.json")
            rels[k].append({"/": f"./relationship_{a}_{b}.json"})
    with zipfile.ZipFile(path, "w") as z:
        for n, o in files.items():
            z.writestr(f"data/{n}", json.dumps(o))
        z.writestr(f"data/{COUNTY}", json.dumps({"label": "County", "relationships": rels}))


def reached(out):
    root = json.load(open(os.path.join(out, COUNTY)))["relationships"]
    files = set()
    for v in root.values():
        for l in mc._links(v):
            o = json.load(open(os.path.join(out, mc._ref(l))))
            files |= {mc._ref(o["from"]), mc._ref(o["to"])}
    return root, files


class MergeTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="bexar-merge-")
        self.bcad = os.path.join(self.tmp, "bcad", RID)
        bcad_property(self.bcad)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def run_cli(self, *args):
        p = subprocess.run([sys.executable, SCRIPT, *args], capture_output=True, text=True)
        self.assertEqual(p.returncode, 0, p.stderr)
        return json.loads(p.stdout)

    def test_clerk_deed_replaces_bcad_deed_by_instrument_and_keeps_its_source(self):
        cz = os.path.join(self.tmp, "clerk.zip")
        clerk_zip(cz, [{"instrument_number": "20140005240", "volume": "16511", "page": "2423", "deed_type": "Trustee's Deed"}])
        out = os.path.join(self.tmp, "out")
        rep = self.run_cli("property", self.bcad, out, "--clerk", cz)
        self.assertEqual(rep["replaced"], [{"clerk_instrument": "20140005240", "bcad_sales_history": "sales_history_2.json"}])
        _, files = reached(out)
        self.assertNotIn("deed_2.json", files)
        self.assertIn("deed_1.json", files)  # unmatched BCAD deed stays
        self.assertIn("clerk_deed_1.json", files)
        self.assertEqual(json.load(open(os.path.join(out, "clerk_deed_1.json")))["source_http_request"], CLERK)
        self.assertEqual(json.load(open(os.path.join(out, "deed_1.json")))["source_http_request"], DEEDS)
        self.assertTrue(any(json.load(open(os.path.join(out, f)))["to"]["/"] == "./clerk_sales_history_1.json"
                            for f in os.listdir(out) if f.startswith("clerk_relationship_property_has_sales_history")))

    def test_match_by_volume_and_page_ignoring_leading_zeros(self):
        cz = os.path.join(self.tmp, "clerk.zip")
        clerk_zip(cz, [{"volume": "09483", "page": "02212"}])
        rep = mc.merge_property(self.bcad, os.path.join(self.tmp, "out"), cz)
        self.assertEqual(rep["replaced"][0]["bcad_sales_history"], "sales_history_1.json")

    def test_unmatched_clerk_deed_is_added_and_bcad_deeds_stay(self):
        cz = os.path.join(self.tmp, "clerk.zip")
        clerk_zip(cz, [{"instrument_number": "20990000001"}])
        out = os.path.join(self.tmp, "out")
        rep = mc.merge_property(self.bcad, out, cz)
        self.assertEqual(rep["replaced"], [])
        self.assertEqual(rep["added_unmatched"], ["20990000001"])
        _, files = reached(out)
        self.assertTrue({"deed_1.json", "deed_2.json", "clerk_deed_1.json"} <= files)

    def test_unreferenced_owner_files_and_relationships_are_removed(self):
        cz = os.path.join(self.tmp, "clerk.zip")
        clerk_zip(cz, [{"instrument_number": "20140005240"}])
        out = os.path.join(self.tmp, "out")
        rep = mc.merge_property(self.bcad, out, cz)
        left = set(os.listdir(out))
        self.assertNotIn("person_9.json", left)   # owner file left behind by the converter
        self.assertNotIn("person_2.json", left)   # grantee of the replaced deed
        self.assertIn("person_1.json", left)      # owner with a mailing address stays
        self.assertIn("mailing_address.json", left)
        self.assertNotIn("relationship_property_deed_1.json", left)
        self.assertEqual(rep["pruned"]["person"], 2)
        _, files = reached(out)
        for f in left - {COUNTY, SEED}:
            if not f.startswith(("relationship_", "clerk_relationship_")) and f not in ("address_has_parcel.json",):
                self.assertIn(f, files | {"parcel.json", "address.json"}, f)

    def test_without_clerk_only_prunes(self):
        rep = mc.merge_property(self.bcad, os.path.join(self.tmp, "out"))
        self.assertEqual(rep["pruned"], {"person": 1, "relationship": 1})

    def test_published_shape_is_carried_onto_the_same_property_only(self):
        shape = {"polygon": [{"latitude": 29.5, "longitude": -98.5}, {"latitude": 29.6, "longitude": -98.5}, {"latitude": 29.5, "longitude": -98.5}],
                 "request_identifier": RID, "source_http_request": GIS}
        other = dict(GIS, multiValueQueryString={"resultOffset": ["999000"]})
        jl = os.path.join(self.tmp, "geometry.jsonl")
        with open(jl, "w") as f:
            for s in ({"parcel_identifier": RID, "seed_request": GIS, "geometry": shape},
                      {"parcel_identifier": RID, "seed_request": GIS, "geometry": dict(shape, latitude=None, longitude=None)},
                      {"parcel_identifier": RID, "seed_request": other, "geometry": shape},  # another published property
                      {"parcel_identifier": "-5", "property_cid": "baguqeeraplaceholder", "seed_request": GIS, "geometry": shape}):
                f.write(json.dumps(s) + "\n")
        out_root = os.path.join(self.tmp, "merged")
        summary = self.run_cli("batch", os.path.dirname(self.bcad), out_root, "--geometry", jl)
        self.assertEqual(summary["published_shapes"], 4)
        self.assertEqual(summary["shapes_carried"], 2)
        self.assertEqual(summary["shapes_rejected_seed_mismatch"], 1)
        self.assertEqual(summary["shapes_without_bcad_property"], 1)
        out = os.path.join(out_root, RID)
        root, files = reached(out)
        self.assertEqual(len(root["parcel_has_geometry"]), 2)
        g = json.load(open(os.path.join(out, "geometry_2.json")))
        self.assertNotIn("latitude", g)  # null coordinates are not written
        self.assertEqual(g["source_http_request"], GIS)
        for l in root["parcel_has_geometry"]:
            self.assertEqual(json.load(open(os.path.join(out, mc._ref(l))))["from"], {"/": "./parcel.json"})
        report = json.load(open(os.path.join(out_root, "merge-report.json")))
        self.assertEqual(report["shapes_without_bcad_property"], [{"parcel_identifier": "-5", "property_cid": "baguqeeraplaceholder"}])


    def test_carried_forward_properties_are_copied_unchanged_with_their_shapes(self):
        """Published properties BCAD does not cover go into the merged set as they are."""
        carry = os.path.join(self.tmp, "carry")
        pcid = "baguqeerapublishedonly"
        src = os.path.join(carry, pcid)
        bcad_property(src)  # stands in for a rebuilt published property
        shape = {"polygon": [{"latitude": 29.5, "longitude": -98.5}], "request_identifier": "-1021", "source_http_request": GIS}
        with open(os.path.join(src, "geometry_1.json"), "w") as f:
            json.dump(shape, f)
        before = {n: open(os.path.join(src, n)).read() for n in os.listdir(src)}
        jl = os.path.join(self.tmp, "geometry.jsonl")
        with open(jl, "w") as f:
            f.write(json.dumps({"parcel_identifier": "-1021", "property_cid": pcid, "seed_request": GIS, "geometry": shape}) + "\n")
            f.write(json.dumps({"parcel_identifier": "-1022", "property_cid": "baguqeeranowhere", "seed_request": GIS, "geometry": shape}) + "\n")
        out_root = os.path.join(self.tmp, "merged")
        summary = self.run_cli("batch", os.path.dirname(self.bcad), out_root, "--geometry", jl, "--carry-forward", carry)
        self.assertEqual(summary["properties"], 1)
        self.assertEqual(summary["carried_forward_properties"], 1)
        self.assertEqual(summary["shapes_on_carried_properties"], 1)
        self.assertEqual(summary["shapes_without_bcad_property"], 1)  # only the one nobody carries
        after = {n: open(os.path.join(out_root, pcid, n)).read() for n in os.listdir(os.path.join(out_root, pcid))}
        self.assertEqual(before, after)  # byte for byte, nothing pruned or rewritten

    def test_carried_property_may_not_shadow_a_bcad_property(self):
        carry = os.path.join(self.tmp, "carry")
        bcad_property(os.path.join(carry, RID))
        with self.assertRaises(ValueError):
            mc.batch(os.path.dirname(self.bcad), os.path.join(self.tmp, "merged"), carry_root=carry)


@unittest.skipUnless(os.environ.get("ELEPHANT_CLI"), "set ELEPHANT_CLI to an Elephant CLI 2 binary")
class CliTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="bexar-merge-cli-")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_merged_output_validates(self):
        bcad = os.path.join(self.tmp, "bcad", RID)
        bcad_property(bcad)
        cz = os.path.join(self.tmp, "clerk.zip")
        clerk_zip(cz, [{"instrument_number": "20140005240", "volume": "16511", "page": "2423", "deed_type": "Trustee's Deed"}])
        out_root = os.path.join(self.tmp, "merged")
        mc.merge_property(bcad, os.path.join(out_root, RID), cz)
        p = subprocess.run([os.environ["ELEPHANT_CLI"], "validate", out_root, "--output-csv", os.path.join(self.tmp, "e.csv")],
                           capture_output=True, text=True)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)

    def test_carried_shape_hashes_to_its_published_cid(self):
        """348368's published GIS shape on its published seed parcel keeps its geometry and link CIDs."""
        line = json.loads(open(os.path.join(FIXTURE, "published-geometry.jsonl")).readline())
        d = os.path.join(self.tmp, "bcad", "348368")
        parcel = json.load(open(os.path.join(FIXTURE, "parcel.json")))
        address = json.load(open(os.path.join(FIXTURE, "address.json")))
        prop = {"source_http_request": parcel["source_http_request"], "request_identifier": "348368", "parcel_identifier": "348368",
                "property_type": "SingleFamily", "property_legal_description_text": "CB 5682E CHCB 100 OR BLK 1 LOT 17"}
        write_dir(d, {"parcel.json": parcel, "address.json": address, "property.json": prop,
                      "address_has_parcel.json": link("address.json", "parcel.json"),
                      "relationship_property_address.json": link("property.json", "address.json"),
                      SEED: {"label": "Seed", "relationships": {"address_has_parcel": {"/": "./address_has_parcel.json"}}}},
                  {"property_has_address": {"/": "./relationship_property_address.json"}})
        out_root = os.path.join(self.tmp, "merged")
        rep = mc.merge_property(d, os.path.join(out_root, "348368"), shapes=[line])
        self.assertEqual(rep["geometry_added"], 1)
        cli = os.environ["ELEPHANT_CLI"]
        hashed = os.path.join(self.tmp, "hashed")
        p = subprocess.run([cli, "hash", out_root, "--linked", "--output-zip", hashed, "--output-csv", os.path.join(self.tmp, "h.csv")],
                           capture_output=True, text=True)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        names = []
        for root, _, fs in os.walk(hashed):
            for f in fs:
                if f.endswith(".zip"):
                    names += zipfile.ZipFile(os.path.join(root, f)).namelist()
                names.append(f)
        blob = " ".join(names)
        csv_text = open(os.path.join(self.tmp, "h.csv")).read()
        self.assertIn(line["property_cid"], csv_text)        # same property as in Atlas
        self.assertIn(line["geometry_cid"], blob)             # same shape record
        contents = ""
        for root, _, fs in os.walk(hashed):
            for f in fs:
                if f.endswith(".zip"):
                    z = zipfile.ZipFile(os.path.join(root, f))
                    contents += " ".join(z.read(n).decode() for n in z.namelist() if n.endswith(".json"))
        self.assertIn(line["parcel_has_geometry_cid"], contents)  # same parcel_has_geometry link


if __name__ == "__main__":
    unittest.main()
