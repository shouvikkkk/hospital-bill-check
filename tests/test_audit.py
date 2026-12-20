import unittest
from datetime import date
from decimal import Decimal

from hospital_bill_check.audit import Policy, audit
from hospital_bill_check.parse import Line


def line(row, item, category, amount, qty=1, rate=None, mrp=None, day=date(2026, 12, 12)):
    return Line(row=row, date=day, item=item, category=category,
                qty=Decimal(qty), rate=Decimal(rate) if rate else None,
                amount=Decimal(amount), mrp=Decimal(mrp) if mrp else None)


class AuditTests(unittest.TestCase):
    def test_maths_mismatch_flagged(self):
        report = audit([line(2, "Room rent", "room", 17000, qty=2, rate=8000)])
        self.assertTrue(any("Maths does not match" in f.title for f in report.findings))
        self.assertEqual(report.findings[0].questioned, Decimal("1000.00"))

    def test_above_mrp(self):
        report = audit([line(2, "Tab. X", "pharmacy", 180, qty=12, rate=15, mrp=12)])
        self.assertTrue(any("Above printed MRP" in f.title for f in report.findings))
        self.assertEqual(report.questioned_total, Decimal("36.00"))

    def test_duplicate_extra_copy_only(self):
        lines = [line(2, "CBC blood test", "diagnostics", 450),
                 line(3, "CBC  blood test", "diagnostics", 450),
                 line(4, "CBC blood test", "diagnostics", 450, day=date(2026, 12, 13))]
        report = audit(lines)
        dups = [f for f in report.findings if "duplicate" in f.title]
        self.assertEqual(len(dups), 1)
        self.assertEqual(dups[0].questioned, Decimal("450.00"))

    def test_bill_total_mismatch_and_estimate_overrun(self):
        report = audit([line(2, "Room rent", "room", 32000)],
                       bill_total=Decimal(33000), estimate_given=Decimal(25000))
        titles = [f.title for f in report.findings]
        self.assertTrue(any("do not add up" in t for t in titles))
        self.assertTrue(any("above the admission estimate" in t for t in titles))

    def test_nonpayable_and_outlier(self):
        report = audit([line(2, "Gloves (pair)", "consumables", 1000, qty=40, rate=25)])
        titles = [f.title for f in report.findings]
        self.assertTrue(any("billed separately" in t for t in titles))
        self.assertTrue(any("Very high quantity" in t for t in titles))

    def test_clean_bill_no_findings(self):
        report = audit([line(2, "Room rent", "room", 16000, qty=2, rate=8000)])
        self.assertEqual(report.findings, [])

    def test_proportionate_cut_only_associated(self):
        lines = [line(2, "Room rent", "room", 32000),
                 line(3, "Nursing", "nursing", 6000),
                 line(4, "Medicines", "pharmacy", 10000),
                 line(5, "ICU charges", "icu", 20000),
                 line(6, "Stent implant", "implant", 60000)]
        policy = Policy(room_limit=Decimal(5000), room_actual=Decimal(8000))
        report = audit(lines, policy=policy)
        # Associated 38,000 cut by 3/8 = 14,250; exempt heads untouched.
        self.assertEqual(report.estimate["insurer_pays"], Decimal("113750.00"))
        self.assertEqual(report.estimate["you_pay"], Decimal("14250.00"))

    def test_deduction_order_sublimit_deductible_copay(self):
        lines = [line(2, "Surgery charges", "ot", 100000),
                 line(3, "Housekeeping", "nonpayable", 2000),
                 line(4, "Gloves", "consumables", 3000)]
        policy = Policy(copay_percent=Decimal(10), deductible=Decimal(5000),
                        sublimit=Decimal(80000), consumables_covered=False)
        report = audit(lines, policy=policy)
        # 105,000 - 2,000 - 3,000 = 100,000 -> cap 80,000 -> -5,000 -> -10% = 67,500
        self.assertEqual(report.estimate["insurer_pays"], Decimal("67500.00"))
        self.assertEqual(report.estimate["you_pay"], Decimal("37500.00"))

    def test_no_room_upgrade_no_cut(self):
        lines = [line(2, "Room rent", "room", 16000)]
        policy = Policy(room_limit=Decimal(8000), room_actual=Decimal(8000),
                        copay_percent=Decimal(10))
        report = audit(lines, policy=policy)
        self.assertEqual(report.estimate["insurer_pays"], Decimal("14400.00"))


if __name__ == "__main__":
    unittest.main()
