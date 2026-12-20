import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from hospital_bill_check.cli import main

BILL = ("date,item,category,qty,rate,amount,mrp\n"
        "12/12/2026,Room rent,room,4,8000,32000,\n"
        "13/12/2026,Tab. Paracetamol,pharmacy,12,15,180,12\n")


def run(argv):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = main(argv)
    return code, out.getvalue(), err.getvalue()


class CliTests(unittest.TestCase):
    def setUp(self):
        handle = tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False)
        handle.write(BILL)
        handle.close()
        self.bill = handle.name

    def test_check_exit_1_with_findings(self):
        code, out, _ = run(["check", self.bill])
        self.assertEqual(code, 1)
        self.assertIn("Above printed MRP", out)

    def test_json_format(self):
        code, out, _ = run(["check", self.bill, "--format", "json",
                            "--room-limit", "5000", "--room-actual", "8000"])
        data = json.loads(out)
        self.assertEqual(data["total"], "32180.00")
        self.assertIsNotNone(data["insurance_estimate"])

    def test_template(self):
        code, out, _ = run(["template"])
        self.assertEqual(code, 0)
        self.assertIn("date,item,category", out)

    def test_room_args_must_pair(self):
        code, _, err = run(["check", self.bill, "--room-limit", "5000"])
        self.assertEqual(code, 2)
        self.assertIn("both", err)

    def test_missing_file_exit_2(self):
        code, _, err = run(["check", "/nonexistent/bill.csv"])
        self.assertEqual(code, 2)
        self.assertIn("error", err)

    def test_out_file(self):
        target = Path(tempfile.mkdtemp()) / "report.md"
        code, _, _ = run(["check", self.bill, "--format", "md", "--out", str(target)])
        self.assertIn("Hospital bill check", target.read_text())


if __name__ == "__main__":
    unittest.main()
