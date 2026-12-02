"""Tests for swap_seeds.py. Run: python3 -m unittest discover -s skills/use-oracle/runtime/counties/bexar/bcad/scripts -p 'test_*.py'"""
import json, os, shutil, subprocess, sys, tempfile, unittest, zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
FIXTURE = os.path.join(HERE, "..", "..", "..", "..", "fixtures", "bexar-bcad-replay")


class SwapSeedsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="swap-")
        cap = os.path.join(self.tmp, "captures", "368")
        os.makedirs(cap)
        self.payload = open(os.path.join(FIXTURE, "input.json"), "rb").read()
        listing = {"method": "GET", "url": "https://hgo.harrisgovern.com/bexar/api/property/property-search/advanced-search-zip",
                   "multiValueQueryString": {"taxYear": ["2026"], "neighborhoodCode": ["92404"]}}
        for rid in ("348368", "999368"):
            with zipfile.ZipFile(os.path.join(cap, f"{rid}.zip"), "w") as z:
                z.writestr(f"{rid}.json", self.payload)
                z.writestr("parcel.json", json.dumps({"parcel_identifier": rid, "request_identifier": rid, "source_http_request": listing}))
                z.writestr("address.json", json.dumps({"country_code": "US", "request_identifier": rid, "source_http_request": listing,
                                                       "unnormalized_address": "205 ANTLER DR CASTLE HILLS, TX 78213"}))
        self.seeds = os.path.join(self.tmp, "seeds.jsonl")
        with open(self.seeds, "w") as f:
            f.write(json.dumps({"parcel_identifier": "348368", "property_cid": "baguqeera6xmvhguvjx4a2t4vlch2lj4rss4tamejl23a36nr4iqo72qblk5a",
                                "parcel": json.load(open(os.path.join(FIXTURE, "parcel.json"))),
                                "address": json.load(open(os.path.join(FIXTURE, "address.json")))}) + "\n")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_published_seed_replaces_account_list_seed_and_payload_is_untouched(self):
        out = os.path.join(self.tmp, "out")
        p = subprocess.run([sys.executable, os.path.join(HERE, "swap_seeds.py"), os.path.join(self.tmp, "captures"), self.seeds, out],
                           capture_output=True, text=True)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(json.loads(p.stdout), {"published": 1, "account-list": 1})
        with zipfile.ZipFile(os.path.join(out, "368", "348368.zip")) as z:
            self.assertEqual(json.loads(z.read("parcel.json")), json.load(open(os.path.join(FIXTURE, "parcel.json"))))
            self.assertEqual(json.loads(z.read("address.json")), json.load(open(os.path.join(FIXTURE, "address.json"))))
            self.assertEqual(z.read("348368.json"), self.payload)
        with zipfile.ZipFile(os.path.join(out, "368", "999368.zip")) as z:
            self.assertIn("advanced-search-zip", z.read("parcel.json").decode())  # not in Atlas: keeps its seed
        with zipfile.ZipFile(os.path.join(self.tmp, "captures", "368", "348368.zip")) as z:
            self.assertIn("advanced-search-zip", z.read("parcel.json").decode())  # capture unchanged

    @unittest.skipUnless(os.environ.get("ELEPHANT_CLI"), "set ELEPHANT_CLI")
    def test_swapped_input_transforms_to_the_published_property_cid(self):
        out = os.path.join(self.tmp, "out")
        subprocess.run([sys.executable, os.path.join(HERE, "swap_seeds.py"), os.path.join(self.tmp, "captures"), self.seeds, out], check=True,
                       capture_output=True)
        cli = os.environ["ELEPHANT_CLI"]
        t = os.path.join(HERE, "..", "transforms")
        sz = os.path.join(self.tmp, "s.zip")
        with zipfile.ZipFile(sz, "w") as z:
            for n in ("ownerMapping", "structureMapping", "layoutMapping", "utilityMapping", "data_extractor"):
                z.write(os.path.join(t, f"{n}.js"), f"{n}.js")
        tz = os.path.join(self.tmp, "t.zip")
        subprocess.run([cli, "transform", "--input-zip", os.path.join(out, "368", "348368.zip"), "--scripts-zip", sz, "--output-zip", tz],
                       check=True, capture_output=True)
        d = os.path.join(self.tmp, "samples", "348368")
        os.makedirs(d)
        with zipfile.ZipFile(tz) as z:
            for n in z.namelist():
                if n.startswith("data/") and n.endswith(".json"):
                    open(os.path.join(d, n[5:]), "wb").write(z.read(n))
        p = subprocess.run([cli, "hash", os.path.join(self.tmp, "samples"), "--output-zip", os.path.join(self.tmp, "h"), "--output-csv",
                            os.path.join(self.tmp, "h.csv")], capture_output=True, text=True)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertIn("baguqeera6xmvhguvjx4a2t4vlch2lj4rss4tamejl23a36nr4iqo72qblk5a", open(os.path.join(self.tmp, "h.csv")).read())


if __name__ == "__main__":
    unittest.main()
