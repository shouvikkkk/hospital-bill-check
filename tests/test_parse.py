import tempfile
import unittest
from decimal import Decimal
from pathlib import Path

from hospital_bill_check.parse import infer_category, load_bill, parse_date, parse_money


def write(text, suffix=".csv"):
    handle = tempfile.NamedTemporaryFile("w", suffix=suffix, delete=False, encoding="utf-8")
    handle.write(text)
    handle.close()
    return Path(handle.name)


class ParseTests(unittest.TestCase):
    def test_indian_money(self):
        self.assertEqual(parse_money("Rs 1,10,000"), Decimal("110000"))
        self.assertEqual(parse_money("₹2,450.50"), Decimal("2450.50"))
        self.assertEqual(parse_money("(500)"), Decimal("-500"))

    def test_dates(self):
        self.assertEqual(parse_date("12/12/2026").isoformat(), "2026-12-12")
        self.assertEqual(parse_date("12-Dec-2026").isoformat(), "2026-12-12")
        self.assertIsNone(parse_date(""))

    def test_bad_date_rejected(self):
        with self.assertRaises(ValueError):
            parse_date("32/13/2026")

    def test_semicolon_csv_and_aliases(self):
        path = write("Service Date;Particulars;Qty;Rate;Amount\n"
                     "12/12/2026;Room rent;2;8000;16000\n")
        lines = load_bill(path)
        self.assertEqual(lines[0].category, "room")
        self.assertEqual(lines[0].amount, Decimal("16000"))

    def test_json_input(self):
        path = write('{"lines": [{"date": "2026-12-12", "item": "CBC blood test",'
                     ' "amount": 450}]}', ".json")
        lines = load_bill(path)
        self.assertEqual(lines[0].category, "diagnostics")
        self.assertEqual(lines[0].qty, Decimal(1))

    def test_missing_amount_rejected(self):
        path = write("date,item,amount\n12/12/2026,Room rent,\n")
        with self.assertRaises(ValueError):
            load_bill(path)

    def test_category_inference_and_explicit_wins(self):
        self.assertEqual(infer_category("ICU charges", None), "icu")
        self.assertEqual(infer_category("Inj. Ceftriaxone", None), "pharmacy")
        self.assertEqual(infer_category("Room rent", "diagnostics"), "diagnostics")
        self.assertEqual(infer_category("Mystery charge", None), "other")


if __name__ == "__main__":
    unittest.main()
