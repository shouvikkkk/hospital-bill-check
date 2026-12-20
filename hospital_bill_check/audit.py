"""Bill audit checks and insurance-deduction estimate.

Assumptions (stated in the README too):
1. A flag means "question this line", never "this is fraud".
2. Proportionate deduction (room above policy limit) is applied only to
   room-linked heads: room, nursing, doctor, OT. Pharmacy, diagnostics,
   implants, ICU and consumables are not cut this way, matching the
   definition many Indian policy wordings use. Your wording decides.
3. Deduction order: non-payables out, consumables out (if not covered),
   proportionate cut, disease sub-limit cap, deductible, then co-pay.
4. Duplicate = same date + same item + same amount. The extra copies are
   questioned; the first copy is not.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from decimal import Decimal, ROUND_HALF_UP

from .parse import Line, NONPAYABLE_KEYWORDS

PAISE = Decimal("0.01")
ASSOCIATED = {"room", "nursing", "doctor", "ot"}
EXEMPT = {"pharmacy", "diagnostics", "implant", "icu", "consumables"}
OUTLIER_LIMITS = {"gloves": 20, "syringe": 20, "mask": 20, "gauze": 30}


def money(value: Decimal) -> Decimal:
    return value.quantize(PAISE, rounding=ROUND_HALF_UP)


@dataclass
class Finding:
    level: str  # QUESTION or CHECK
    title: str
    detail: str
    questioned: Decimal = Decimal(0)


@dataclass
class Policy:
    room_limit: Decimal | None = None      # eligible room rent per day
    room_actual: Decimal | None = None     # room rent charged per day
    copay_percent: Decimal = Decimal(0)
    deductible: Decimal = Decimal(0)
    sublimit: Decimal | None = None        # disease/treatment sub-limit
    consumables_covered: bool = True

    def any_set(self) -> bool:
        return (self.room_limit is not None or self.copay_percent > 0
                or self.deductible > 0 or self.sublimit is not None
                or not self.consumables_covered)


@dataclass
class Report:
    lines: list[Line]
    total: Decimal
    findings: list[Finding] = field(default_factory=list)
    category_totals: dict[str, Decimal] = field(default_factory=dict)
    estimate: dict | None = None

    @property
    def questioned_total(self) -> Decimal:
        return money(sum((f.questioned for f in self.findings), Decimal(0)))


def audit(lines: list[Line], bill_total: Decimal | None = None,
          estimate_given: Decimal | None = None,
          policy: Policy | None = None) -> Report:
    total = money(sum((ln.amount for ln in lines), Decimal(0)))
    report = Report(lines=lines, total=total)
    cats: dict[str, Decimal] = defaultdict(Decimal)
    for ln in lines:
        cats[ln.category] += ln.amount
    report.category_totals = {k: money(v) for k, v in sorted(cats.items())}
    f = report.findings

    if bill_total is not None and abs(bill_total - total) > Decimal(1):
        f.append(Finding("QUESTION", "Lines do not add up to the bill total",
                         f"Lines add to Rs {total:,} but the printed total is "
                         f"Rs {money(bill_total):,} — difference "
                         f"Rs {money(abs(bill_total - total)):,} . Ask which lines are missing or extra.",
                         money(abs(bill_total - total))))

    for ln in lines:
        if ln.rate is not None and ln.amount >= 0:
            expected = money(ln.qty * ln.rate)
            if abs(expected - ln.amount) > Decimal(1):
                f.append(Finding("QUESTION", f"Maths does not match: {ln.item}",
                                 f"Row {ln.row}: {ln.qty} x Rs {ln.rate:,} = Rs {expected:,}, "
                                 f"but the bill charges Rs {money(ln.amount):,}.",
                                 money(abs(ln.amount - expected))))
        if ln.mrp is not None and ln.rate is not None and ln.rate > ln.mrp:
            excess = money((ln.rate - ln.mrp) * ln.qty)
            f.append(Finding("QUESTION", f"Above printed MRP: {ln.item}",
                             f"Row {ln.row}: charged Rs {ln.rate:,}/unit, printed MRP "
                             f"Rs {ln.mrp:,}. Medicines cannot be sold above MRP.",
                             excess))
        if ln.amount < 0:
            f.append(Finding("CHECK", f"Credit / reversal line: {ln.item}",
                             f"Row {ln.row}: Rs {money(ln.amount):,} — confirm this "
                             "credit is also reflected in the printed total."))

    seen: dict[tuple, Line] = {}
    for ln in lines:
        key = (ln.date, ln.norm_item, ln.amount)
        if ln.amount > 0 and key in seen:
            first = seen[key]
            f.append(Finding("QUESTION", f"Possible duplicate: {ln.item}",
                             f"Rows {first.row} and {ln.row} have the same date, item "
                             f"and amount (Rs {money(ln.amount):,}). If it was given "
                             "twice, ask for the record; otherwise one copy should go.",
                             money(ln.amount)))
        else:
            seen.setdefault(key, ln)

    for ln in lines:
        low = ln.item.lower()
        if any(k in low for k in NONPAYABLE_KEYWORDS) and ln.amount > 0:
            f.append(Finding("CHECK", f"Usually included, billed separately: {ln.item}",
                             f"Row {ln.row}: Rs {money(ln.amount):,}. Items like this are "
                             "commonly treated as non-payable/subsumed in room or "
                             "procedure charges — ask why it is billed separately, and "
                             "expect insurance to cut it even if the hospital keeps it.",
                             money(ln.amount)))

    per_day: dict[tuple, Decimal] = defaultdict(Decimal)
    for ln in lines:
        low = ln.item.lower()
        for word, limit in OUTLIER_LIMITS.items():
            if word in low and ln.date is not None:
                per_day[(ln.date, word)] += ln.qty
    for (day, word), qty in sorted(per_day.items()):
        if qty > OUTLIER_LIMITS[word]:
            f.append(Finding("CHECK", f"Very high quantity: {word} on {day.isoformat()}",
                             f"{qty} {word} charged in one day. Ask for the "
                             "consumables sheet showing where they were used."))

    if estimate_given is not None and estimate_given > 0 and total > estimate_given:
        over = money(total - estimate_given)
        pct = (over / estimate_given * 100).quantize(Decimal("0.1"))
        f.append(Finding("CHECK", "Final bill is above the admission estimate",
                         f"Estimate Rs {money(estimate_given):,}, final Rs {total:,} "
                         f"({pct}% over). Ask which lines were not in the estimate "
                         "and when you were told.", over))

    unknown = [ln for ln in lines if ln.category == "other" and ln.amount > 0]
    if unknown:
        names = ", ".join(ln.item for ln in unknown[:5])
        f.append(Finding("CHECK", "Lines this tool could not classify",
                         f"{len(unknown)} line(s) ({names}) — add a category column "
                         "so the insurance estimate treats them correctly."))

    if policy is not None and policy.any_set():
        report.estimate = estimate_insurance(lines, total, policy, f)
    return report


def estimate_insurance(lines, total, policy: Policy, findings) -> dict:
    steps = []
    eligible = total

    nonpay = money(sum((ln.amount for ln in lines
                        if ln.category == "nonpayable" and ln.amount > 0), Decimal(0)))
    if nonpay:
        eligible -= nonpay
        steps.append(("Non-payable heads removed (housekeeping, admission, food etc.)", nonpay))

    if not policy.consumables_covered:
        cons = money(sum((ln.amount for ln in lines
                          if ln.category == "consumables" and ln.amount > 0), Decimal(0)))
        if cons:
            eligible -= cons
            steps.append(("Consumables removed (your policy does not cover them)", cons))

    ratio = None
    if policy.room_limit and policy.room_actual and policy.room_actual > policy.room_limit:
        ratio = policy.room_limit / policy.room_actual
        associated = sum((ln.amount for ln in lines
                          if ln.category in ASSOCIATED and ln.amount > 0), Decimal(0))
        cut = money(associated * (1 - ratio))
        if cut:
            eligible -= cut
            steps.append((f"Proportionate cut: room Rs {policy.room_actual:,}/day vs "
                          f"eligible Rs {policy.room_limit:,}/day, applied only to "
                          f"room/nursing/doctor/OT (Rs {money(associated):,})", cut))
        exempt = money(sum((ln.amount for ln in lines
                            if ln.category in EXEMPT and ln.amount > 0), Decimal(0)))
        if exempt:
            findings.append(Finding(
                "CHECK", "Heads that should NOT get the proportionate cut",
                f"Pharmacy, diagnostics, implants, ICU and consumables here total "
                f"Rs {exempt:,}. Many policy wordings bar cutting these for a room "
                "upgrade — if the settlement letter cuts them, ask for the clause."))

    if policy.sublimit is not None and eligible > policy.sublimit:
        cut = money(eligible - policy.sublimit)
        eligible = policy.sublimit
        steps.append((f"Disease/treatment sub-limit cap Rs {money(policy.sublimit):,}", cut))

    if policy.deductible and eligible > 0:
        cut = money(min(policy.deductible, eligible))
        eligible -= cut
        steps.append(("Deductible you pay first", cut))

    if policy.copay_percent and eligible > 0:
        cut = money(eligible * policy.copay_percent / 100)
        eligible -= cut
        steps.append((f"Co-pay {policy.copay_percent}% of the remaining eligible amount", cut))

    insurer = money(max(eligible, Decimal(0)))
    return {"steps": steps, "insurer_pays": insurer,
            "you_pay": money(total - insurer),
            "ratio": str(ratio.quantize(Decimal('0.0001'))) if ratio else None}
