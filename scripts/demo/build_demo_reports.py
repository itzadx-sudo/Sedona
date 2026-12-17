"""Rebuilds the online demo's PDF report and slide deck with neutral wording.

The PDF Sedona wrote for the sample run names the university whose policies it was scored
against and is marked "internal confidential", and a PDF's text can't be edited in place.
So this reads that report's own numbers and findings table and lays them out again with
BACKEND/report.py's tables, after neutral.py has swapped the names. The deck is copied and
its text cleaned the same way.

Usage (needs pdfplumber, reportlab and python-pptx):
    python3 scripts/demo/build_demo_reports.py
    python3 scripts/demo/build_demo_reports.py --pdf path/to/report.pdf --pptx path/to/deck.pptx
"""
import argparse
import re
import shutil
import sys
from pathlib import Path

import pdfplumber

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "BACKEND"))
sys.path.insert(0, str(HERE))

import report  # noqa: E402  BACKEND/report.py, for its styles and tables
from reportlab.lib import colors  # noqa: E402
from reportlab.lib.pagesizes import A4  # noqa: E402
from reportlab.lib.units import cm  # noqa: E402
from reportlab.platypus import (HRFlowable, PageBreak, Paragraph, SimpleDocTemplate,  # noqa: E402
                                Spacer, Table, TableStyle)

from build_from_report import ID_RE, prose, section_name, squash  # noqa: E402
from neutral import clean_pptx, clean_text, leftovers  # noqa: E402

SERVICE_NAME = "Acme Cloud Services"
OUT_DIR = ROOT / "FRONTEND" / "public" / "demo"
PDF_NAME = "RiskAssessment_Acme_Cloud_Services.pdf"
PPTX_NAME = "RiskBriefing_Acme_Cloud_Services.pptx"

SUMMARY_LABELS = {
    "Total Controls": "total", "Assessed (policy match)": "assessed",
    "Insufficient Evidence": "insufficient", "Coverage": "coverage", "Compliant": "compliant",
    "Partial": "partial", "Gaps": "gaps", "Extreme Risks": "very_high",
    "Very High Risks": "very_high", "High Risks": "high", "RMF Score (assessed)": "score",
    "Overall Risk Band": "band",
}


def read_report(path):
    text, rows, section_scores, sections = "", [], {}, {}
    with pdfplumber.open(path) as pdf:
        for page in pdf.pages:
            text += (page.extract_text() or "") + "\n"
            for table in page.extract_tables():
                for raw in table:
                    cells = [(c or "").replace("\n", " ").strip() for c in raw]
                    if len(cells) == 11 and ID_RE.match(squash(cells[0])):
                        rows.append(cells)
                    elif (len(cells) == 3 and cells[0] not in ("Section", "RMF Level")
                          and re.fullmatch(r"\d+(\.\d+)?", cells[1])):
                        name = prose(cells[0])
                        sections[squash(name).lower()] = name
                        section_scores[name] = float(cells[1])

    summary = {}
    for label, key in SUMMARY_LABELS.items():
        match = re.search(rf"{re.escape(label)}\s+([\w.%]+)", text)
        if match:
            summary[key] = match.group(1)
    generated = re.search(r"Generated: (\d{4}-\d{2}-\d{2} \d{2}:\d{2})", text)
    high_ids = re.findall(r"\[([A-Z]{4}-\d{2})\]", text.split("4. Detailed Findings")[0])
    return {
        "rows": rows, "sections": sections, "section_scores": section_scores,
        "summary": summary, "generated": generated.group(1) if generated else "",
        "high_ids": high_ids,
    }


def findings_from(rows, sections):
    findings = []
    for cells in rows:
        findings.append({
            "control_id": squash(cells[0]),
            "section": section_name(cells[1], sections),
            "hecvat_compliance": squash(cells[2]),
            "policy_alignment": squash(cells[3]),
            "overall_status": squash(cells[4]),
            "rmf_level": squash(cells[5]).replace("EXTREME", "VERY_HIGH"),
            "likelihood": cells[6],
            "impact": cells[7],
            "gap_description": clean_text(prose(cells[8])),
            "policy_clause_referenced": clean_text(prose(cells[9])),
            "recommendation": clean_text(prose(cells[10])),
        })
    return findings


def summary_table(summary):
    band = report.config.rmf_display(summary.get("band", ""))
    data = [
        ["Metric", "Value"],
        ["Total Controls", summary.get("total", "")],
        ["Assessed (policy match)", summary.get("assessed", "")],
        ["Insufficient Evidence", summary.get("insufficient", "")],
        ["Coverage", summary.get("coverage", "")],
        ["Compliant", summary.get("compliant", "")],
        ["Partial", summary.get("partial", "")],
        ["Gaps", summary.get("gaps", "")],
        ["Very High Risks", summary.get("very_high", "")],
        ["High Risks", summary.get("high", "")],
        ["RMF Score (assessed)", summary.get("score", "")],
        ["Overall Risk Band", band],
    ]
    table = Table(data, colWidths=[10 * cm, 5 * cm])
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1A1A2E")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.HexColor("#F8F9FA"), colors.white]),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#DEE2E6")),
        ("FONTNAME", (0, 10), (-1, -1), "Helvetica-Bold"),
        ("LEFTPADDING", (0, 0), (-1, -1), 8),
        ("RIGHTPADDING", (0, 0), (-1, -1), 8),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]))
    return table


def build_pdf(source, out_path):
    styles = report._styles()
    findings = findings_from(source["rows"], source["sections"])
    by_id = {f["control_id"]: f for f in findings}
    story = [
        Paragraph("IT Vendor Risk Assessment Report", styles["title"]),
        Paragraph(f"Service: {report._esc(SERVICE_NAME)}", styles["h2"]),
        Paragraph(
            f"Generated: {source['generated']} | Classification: DEMO SAMPLE | "
            "Framework: Sample University Risk Management Framework",
            styles["small"]),
        HRFlowable(width="100%", thickness=1, color=colors.HexColor("#1A1A2E")),
        Spacer(1, 0.3 * cm),
        Paragraph(
            "Assessment scope: Sample University policy documents and HECVAT template only. "
            "No external frameworks (NIST, ISO, GDPR etc.) applied. Risk scored via the "
            "Sample University RMF likelihood × impact matrix on assessed controls only. Controls "
            "marked INSUFFICIENT_EVIDENCE reflect policy knowledge-base coverage gaps, not vendor "
            "compliance status. This is a sample report for Sedona's online demo; the vendor and "
            "institution names are placeholders.",
            styles["body"]),
        Spacer(1, 0.3 * cm),
        Paragraph("1. Executive Summary", styles["h1"]),
        summary_table(source["summary"]),
        Spacer(1, 0.5 * cm),
        Paragraph("2. Sample University RMF Risk Legend", styles["h1"]),
        report._rmf_legend_table(styles),
        Spacer(1, 0.5 * cm),
    ]
    sec_table = report._section_scores_table({"section_rmf_scores": source["section_scores"]}, styles)
    if sec_table:
        story += [Paragraph("3. Risk by Section (Assessed Controls Only)", styles["h1"]),
                  sec_table, Spacer(1, 0.5 * cm)]
    high = [by_id[cid] for cid in source["high_ids"] if cid in by_id]
    if high:
        story.append(Paragraph("HIGH Risks \u2014 Senior Management Attention", styles["h2"]))
        for finding in high:
            story.append(Paragraph(
                f"&#x2022; [{report._esc(finding['control_id'])}] "
                f"{report._esc(report._summarise(finding['gap_description'], 200))}",
                styles["body"]))
        story.append(Spacer(1, 0.3 * cm))
    story += [PageBreak(), Paragraph("4. Detailed Findings", styles["h1"]), Spacer(1, 0.2 * cm),
              report._findings_table(findings, styles)]

    doc = SimpleDocTemplate(str(out_path), pagesize=A4, rightMargin=1.5 * cm,
                            leftMargin=1.5 * cm, topMargin=2 * cm, bottomMargin=2 * cm,
                            title="IT Vendor Risk Assessment Report: Acme Cloud Services",
                            author="Sedona demo")
    doc.build(story)
    return findings


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pdf", default=str(ROOT / "BACKEND" / PDF_NAME))
    ap.add_argument("--pptx", default=str(ROOT / "BACKEND" / PPTX_NAME))
    args = ap.parse_args()

    source = read_report(args.pdf)
    if not source["rows"]:
        sys.exit(f"no findings table rows found in {args.pdf}")
    pdf_out = OUT_DIR / PDF_NAME
    findings = build_pdf(source, pdf_out)

    pptx_out = OUT_DIR / PPTX_NAME
    if Path(args.pptx).resolve() != pptx_out.resolve():
        shutil.copyfile(args.pptx, pptx_out)
    deck_left = clean_pptx(pptx_out)

    with pdfplumber.open(pdf_out) as pdf:
        pdf_text = "\n".join(page.extract_text() or "" for page in pdf.pages)
        pages = len(pdf.pages)
    pdf_left = leftovers(pdf_text)
    print(f"wrote {pdf_out.relative_to(ROOT)} ({pages} pages, {len(findings)} findings) "
          f"and {pptx_out.relative_to(ROOT)}")
    if pdf_left or deck_left:
        sys.exit(f"still in the reports: pdf {pdf_left}, deck {deck_left}")


if __name__ == "__main__":
    main()
