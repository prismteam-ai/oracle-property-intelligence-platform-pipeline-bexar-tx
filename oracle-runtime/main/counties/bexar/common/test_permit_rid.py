"""Exercise permit_rid.py through its command line: python3 -I test_permit_rid.py"""
import json
import os
import subprocess
import sys
import tempfile
import unittest

SCRIPT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "permit_rid.py")


def write(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        json.dump(obj, f)


def read(path):
    with open(path) as f:
        return json.load(f)


def run(props):
    p = subprocess.run([sys.executable, "-I", SCRIPT, props], capture_output=True, text=True)
    return p.returncode, (json.loads(p.stdout) if p.stdout.strip() else None), p.stderr


class PermitRid(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.props = self.tmp.name

    def tearDown(self):
        self.tmp.cleanup()

    def test_sets_permit_number_only_on_property_improvements(self):
        d = os.path.join(self.props, "1000048")
        write(os.path.join(d, "property_improvement_1.json"), {"permit_number": "1085089", "request_identifier": "1000048"})
        write(os.path.join(d, "property_improvement_2.json"), {"permit_number": " BLD-25-1 ", "request_identifier": "1000048"})
        write(os.path.join(d, "property.json"), {"parcel_identifier": "1000048", "request_identifier": "1000048"})
        write(os.path.join(d, "parcel.json"), {"parcel_identifier": "1000048", "request_identifier": "1000048"})
        code, out, _ = run(self.props)
        self.assertEqual(code, 0)
        self.assertEqual(out["property_improvement_files"], 2)
        self.assertEqual(out["set_to_permit_number"], 2)
        self.assertEqual(read(os.path.join(d, "property_improvement_1.json"))["request_identifier"], "1085089")
        self.assertEqual(read(os.path.join(d, "property_improvement_2.json"))["request_identifier"], "BLD-25-1")
        self.assertEqual(read(os.path.join(d, "property.json"))["request_identifier"], "1000048")
        self.assertEqual(read(os.path.join(d, "parcel.json"))["request_identifier"], "1000048")

    def test_rerun_is_idempotent(self):
        d = os.path.join(self.props, "7")
        write(os.path.join(d, "property_improvement_1.json"), {"permit_number": "P1", "request_identifier": "7"})
        run(self.props)
        before = read(os.path.join(d, "property_improvement_1.json"))
        code, out, _ = run(self.props)
        self.assertEqual(code, 0)
        self.assertEqual(out["set_to_permit_number"], 0)
        self.assertEqual(out["already_permit_number"], 1)
        self.assertEqual(read(os.path.join(d, "property_improvement_1.json")), before)

    def test_missing_permit_number_fails_and_is_left_unchanged(self):
        d = os.path.join(self.props, "9")
        write(os.path.join(d, "property_improvement_1.json"), {"permit_number": None, "request_identifier": "9"})
        code, out, _ = run(self.props)
        self.assertEqual(code, 1)
        self.assertEqual(out["missing_permit_number"], ["9/property_improvement_1.json"])
        self.assertEqual(read(os.path.join(d, "property_improvement_1.json"))["request_identifier"], "9")

    def test_bad_usage(self):
        code, out, err = run(os.path.join(self.props, "missing"))
        self.assertEqual(code, 2)
        self.assertIn("usage", err)


if __name__ == "__main__":
    unittest.main()
