"""Plain-language report rendering (text / markdown / json)."""
from __future__ import annotations

import json
from decimal import Decimal

from .audit import Report


def _rs(value) -> str:
    return f"Rs {Decimal(value):,.2f}"


def render_text(report: Report) -> str:
    out = ["Hospital bill check", "=" * 19, ""]
    out.append(f"Lines checked : {len(report.lines)}")
    out.append(f"Lines add to  : {_rs(report.total)}")
    out.append("")
    out.append("Where the money went:")
    for cat, amount in report.category_totals.items():
        out.append(f"  {cat:<14} {_rs(amount)}")
    out.append("")
    if report.findings:
        out.append("Questions to ask the billing desk (numbered — take this list):")
        for i, finding in enumerate(report.findings, 1):
            amount = f"  [amount in question: {_rs(finding.questioned)}]" if finding.questioned else ""
            out.append(f"{i}. [{finding.level}] {finding.title}{amount}")
            out.append(f"   {finding.detail}")
        out.append("")
        out.append(f"Total amount covered by the flags above: {_rs(report.questioned_total)} "
                   "(flags can overlap, so this is not a promised refund).")
    else:
        out.append("No problems found in the lines given. This checks maths, "
                   "duplicates, MRP and common non-payables only — it cannot "
                   "tell whether a treatment was needed.")
    if report.estimate:
        est = report.estimate
        out.append("")
        out.append("Insurance estimate (from the policy numbers you gave):")
        for label, cut in est["steps"]:
            out.append(f"  - {_rs(cut)}  {label}")
        out.append(f"  Insurer may pay : {_rs(est['insurer_pays'])}")
        out.append(f"  You may pay     : {_rs(est['you_pay'])}")
        out.append("  This is an estimate from your inputs, not the insurer's "
                   "decision. Your policy wording decides.")
    return "\n".join(out) + "\n"


def render_markdown(report: Report) -> str:
    lines = ["# Hospital bill check", "",
             f"- Lines checked: {len(report.lines)}",
             f"- Lines add to: {_rs(report.total)}", "",
             "## Where the money went", ""]
    for cat, amount in report.category_totals.items():
        lines.append(f"- {cat}: {_rs(amount)}")
    lines += ["", "## Questions for the billing desk", ""]
    if report.findings:
        for i, finding in enumerate(report.findings, 1):
            amount = f" (amount in question: {_rs(finding.questioned)})" if finding.questioned else ""
            lines.append(f"{i}. **[{finding.level}] {finding.title}**{amount} — {finding.detail}")
    else:
        lines.append("No problems found in the lines given.")
    if report.estimate:
        est = report.estimate
        lines += ["", "## Insurance estimate", ""]
        for label, cut in est["steps"]:
            lines.append(f"- minus {_rs(cut)}: {label}")
        lines.append(f"- **Insurer may pay: {_rs(est['insurer_pays'])}**")
        lines.append(f"- **You may pay: {_rs(est['you_pay'])}**")
    return "\n".join(lines) + "\n"


def render_json(report: Report) -> str:
    data = {
        "lines": len(report.lines),
        "total": str(report.total),
        "category_totals": {k: str(v) for k, v in report.category_totals.items()},
        "findings": [{"level": f.level, "title": f.title, "detail": f.detail,
                      "questioned": str(f.questioned)} for f in report.findings],
        "questioned_total": str(report.questioned_total),
        "insurance_estimate": None,
    }
    if report.estimate:
        est = report.estimate
        data["insurance_estimate"] = {
            "steps": [{"label": label, "cut": str(cut)} for label, cut in est["steps"]],
            "insurer_pays": str(est["insurer_pays"]),
            "you_pay": str(est["you_pay"]),
            "proportionate_ratio": est["ratio"],
        }
    return json.dumps(data, indent=2) + "\n"
