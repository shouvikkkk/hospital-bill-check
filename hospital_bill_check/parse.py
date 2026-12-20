"""Parsing messy hospital-bill CSV/JSON into clean lines."""
from __future__ import annotations

import csv
import json
import re
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path

ALIASES = {
    "date": {"date", "bill_date", "service_date", "day"},
    "item": {"item", "description", "particulars", "charge", "service", "name"},
    "category": {"category", "head", "type", "group"},
    "qty": {"qty", "quantity", "units", "nos", "no"},
    "rate": {"rate", "price", "unit_price", "charges_per_unit"},
    "amount": {"amount", "total", "line_total", "net_amount", "value"},
    "mrp": {"mrp", "printed_mrp", "max_retail_price"},
}

CATEGORY_KEYWORDS = [
    ("icu", ["icu", "intensive care", "critical care"]),
    ("room", ["room rent", "bed charges", "boarding", "room charges", "ward charges"]),
    ("nursing", ["nursing"]),
    ("doctor", ["doctor visit", "consultation", "consultant", "rmo", "specialist visit", "physician fee", "visit charges"]),
    ("ot", ["operation theatre", "ot charges", "surgeon", "anaesthetist", "anesthetist", "surgery charges", "procedure charges"]),
    ("pharmacy", ["tab.", "tablet", "inj.", "injection", "capsule", "syrup", "medicine", "pharmacy", "antibiotic", "iv fluid", "drip"]),
    ("diagnostics", ["blood test", "cbc", "x-ray", "xray", "scan", "mri", "ct ", "ultrasound", "usg", "ecg", "pathology", "lab test", "culture", "diagnostic"]),
    ("implant", ["implant", "stent", "lens", "prosthesis", "plate and screw", "pacemaker"]),
    ("consumables", ["gloves", "gauze", "syringe", "mask", "cotton", "bandage", "dressing", "cannula", "catheter", "admission kit", "sanitizer", "ppe kit", "consumable"]),
    ("nonpayable", ["housekeeping", "laundry", "admission charges", "registration charges", "medical record", "discharge summary charges", "attendant charges", "food charges", "diet charges", "telephone", "tv charges"]),
]

# Items insurers commonly treat as non-payable / subsumed in room or procedure
# charges (IRDAI non-payable lists). Flagged as "ask why", never auto-deleted
# from the bill itself.
NONPAYABLE_KEYWORDS = [
    "gloves", "gauze", "admission kit", "housekeeping", "sanitizer",
    "mask", "cotton", "bandage", "laundry", "attendant charges",
    "medical record", "discharge summary charges", "registration charges",
]


@dataclass
class Line:
    row: int
    date: date | None
    item: str
    category: str
    qty: Decimal
    rate: Decimal | None
    amount: Decimal
    mrp: Decimal | None = None

    @property
    def norm_item(self) -> str:
        text = self.item.lower()
        text = re.sub(r"[^a-z0-9]+", " ", text)
        return re.sub(r"\s+", " ", text).strip()


def parse_money(value) -> Decimal:
    if value is None or str(value).strip() == "":
        raise ValueError("empty amount")
    text = str(value).strip()
    text = text.replace("₹", "").replace(",", "")
    text = re.sub(r"(?i)\b(rs\.?|inr)\b", "", text).strip()
    if text.startswith("(") and text.endswith(")"):
        text = "-" + text[1:-1]
    try:
        return Decimal(text)
    except InvalidOperation as exc:
        raise ValueError(f"cannot read amount {value!r}") from exc


def parse_date(value) -> date | None:
    if value is None or str(value).strip() == "":
        return None
    text = str(value).strip()
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d/%m/%y", "%d-%b-%Y",
                "%d %b %Y", "%d %B %Y", "%m/%d/%Y"):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    raise ValueError(f"cannot read date {value!r} (use DD/MM/YYYY or YYYY-MM-DD)")


def infer_category(item: str, given: str | None) -> str:
    if given and str(given).strip():
        cat = re.sub(r"[^a-z]+", "", str(given).lower())
        known = {"room", "nursing", "doctor", "ot", "icu", "pharmacy",
                 "diagnostics", "implant", "consumables", "nonpayable", "other"}
        synonyms = {"medicines": "pharmacy", "medicine": "pharmacy",
                    "tests": "diagnostics", "lab": "diagnostics",
                    "surgery": "ot", "operation": "ot", "implants": "implant",
                    "consumable": "consumables", "nonpayables": "nonpayable"}
        return synonyms.get(cat, cat if cat in known else "other")
    low = " " + item.lower() + " "
    for category, keywords in CATEGORY_KEYWORDS:
        if any(k in low for k in keywords):
            return category
    return "other"


def _line_from(row_no: int, raw: dict) -> Line:
    item = str(raw.get("item") or "").strip()
    if not item:
        raise ValueError(f"row {row_no}: missing item name")
    if raw.get("amount") in (None, ""):
        raise ValueError(f"row {row_no} ({item}): missing amount")
    qty = parse_money(raw["qty"]) if raw.get("qty") not in (None, "") else Decimal(1)
    rate = parse_money(raw["rate"]) if raw.get("rate") not in (None, "") else None
    mrp = parse_money(raw["mrp"]) if raw.get("mrp") not in (None, "") else None
    return Line(row=row_no, date=parse_date(raw.get("date")), item=item,
                category=infer_category(item, raw.get("category")),
                qty=qty, rate=rate, amount=parse_money(raw["amount"]), mrp=mrp)


def load_bill(path: str | Path) -> list[Line]:
    path = Path(path)
    text = path.read_text(encoding="utf-8-sig")
    if path.suffix.lower() == ".json" or text.lstrip().startswith(("[", "{")):
        data = json.loads(text)
        rows = data["lines"] if isinstance(data, dict) else data
        return [_line_from(i + 1, {str(k).lower(): v for k, v in r.items()})
                for i, r in enumerate(rows)]
    sample = text[:2048]
    delimiter = max([",", ";", "\t"], key=sample.count)
    reader = csv.DictReader(text.splitlines(), delimiter=delimiter)
    if not reader.fieldnames:
        raise ValueError("bill file has no header row")
    field_map = {}
    for name in reader.fieldnames:
        key = re.sub(r"[^a-z]+", "_", (name or "").lower()).strip("_")
        for canonical, aliases in ALIASES.items():
            if key in aliases:
                field_map[name] = canonical
    if "item" not in field_map.values() or "amount" not in field_map.values():
        raise ValueError("bill needs at least item and amount columns "
                         "(run the template command to see the format)")
    lines = []
    for i, row in enumerate(reader, start=2):
        if not any((v or "").strip() for v in row.values() if v):
            continue
        raw = {field_map[k]: v for k, v in row.items() if k in field_map}
        lines.append(_line_from(i, raw))
    if not lines:
        raise ValueError("bill file has no charge lines")
    return lines
