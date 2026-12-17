"""Builds the online demo's saved assessment from a real Sedona run.

Source: BACKEND/RiskAssessment_Acme_Cloud_Services.pdf, the report Sedona produced on
27 July 2026 for BACKEND/HECVAT_Filled.xlsx (saved as "Acme Cloud Services"). Every
finding, status, rating, policy clause and recommendation is read from that report's
"Detailed Findings" table. The HECVAT question text and the vendor's Yes/No answer
come from the sample workbook itself.

That report predates the current risk schema and does not store the model's follow-up
questions, so each follow-up uses Sedona's own no-model wording from
BACKEND/followup.py. University and policy names are swapped for neutral ones by
neutral.py. To replace all of this with a fresh run, see export_session.py.

Usage (needs pdfplumber and openpyxl):
    python3 scripts/demo/build_from_report.py
"""
import json
import re
import sys
from pathlib import Path

import openpyxl
import pdfplumber

from neutral import check_json, clean_json

ROOT = Path(__file__).resolve().parents[2]
REPORT = ROOT / "BACKEND" / "RiskAssessment_Acme_Cloud_Services.pdf"
WORKBOOK = ROOT / "BACKEND" / "HECVAT_Filled.xlsx"
OUT = ROOT / "FRONTEND" / "public" / "demo" / "sample-assessment.json"

SERVICE_NAME = "Acme Cloud Services"
SEV_KEY = {"VERY_HIGH": "vh", "EXTREME": "vh", "HIGH": "h", "MEDIUM": "m",
           "MINOR": "mn", "LOW": "l", "NOT_SCORED": "l"}
# same id shape the parser accepts, e.g. DOCU-03
ID_RE = re.compile(r"^[A-Z]{4}-\d{2}$")


def squash(text):
    return re.sub(r"\s+", "", text or "")


def prose(text):
    return re.sub(r"\s+", " ", text or "").strip()


def read_report_rows():
    rows, sections = [], {}
    with pdfplumber.open(REPORT) as pdf:
        for page in pdf.pages:
            for table in page.extract_tables():
                for raw in table:
                    cells = [(c or "").replace("\n", " ").strip() for c in raw]
                    if len(cells) == 3 and cells[0] not in ("Section", "RMF Level"):
                        sections[squash(cells[0]).lower()] = prose(cells[0])
                    if len(cells) == 11 and ID_RE.match(squash(cells[0])):
                        rows.append(cells)
    return rows, sections


def read_workbook():
    wb = openpyxl.load_workbook(WORKBOOK, read_only=True, data_only=True)
    controls = {}
    for ws in wb.worksheets:
        for row in ws.iter_rows():
            first = row[0].value if row else None
            if isinstance(first, str) and ID_RE.match(first.strip()) and len(row) > 2:
                cid = first.strip()
                if cid in controls:
                    continue
                question = str(row[1].value or "").strip()
                answer = row[2].value
                controls[cid] = {
                    "question": question,
                    # only a short answer (Yes / No / N/A); free-text replies stay out of the demo
                    "answer": str(answer).strip() if answer is not None and len(str(answer)) <= 20 else None,
                    "worksheet": ws.title,
                    "row": row[2].row,
                    "cell": row[2].coordinate,
                }
    return controls


def section_name(raw, sections):
    key = squash(raw).lower()
    if key in sections:
        return sections[key]
    # the findings table cuts long section names at 30 characters
    matches = [name for k, name in sections.items() if k.startswith(key)]
    return matches[0] if len(matches) == 1 else prose(raw)


def fallback_question(requirement):
    # followup.generate_followup_question's no-model wording, with the question cut at 120 like assess.py
    summary = requirement[:120].rstrip(" ?*")
    return ("Can you describe in more detail how your organisation addresses the following "
            f"requirement: {summary}?")


def main():
    rows, sections = read_report_rows()
    workbook = read_workbook()
    controls, questions, risks = [], [], []
    counts = {"vh": 0, "h": 0, "m": 0, "mn": 0, "l": 0}
    status_totals = {}

    for cells in rows:
        cid = squash(cells[0])
        section = section_name(cells[1], sections)
        hecvat_status, policy_status, overall = (squash(c) for c in cells[2:5])
        rmf = squash(cells[5]).replace("EXTREME", "VERY_HIGH")
        likelihood = int(cells[6]) if cells[6].isdigit() else None
        impact = int(cells[7]) if cells[7].isdigit() else None
        gap, clause, recommendation = prose(cells[8]), prose(cells[9]), prose(cells[10])
        source = workbook.get(cid, {})
        requirement = source.get("question") or None

        controls.append({"control_id": cid, "section": section})
        status_totals[overall] = status_totals.get(overall, 0) + 1

        if overall in ("GAP", "PARTIAL", "INSUFFICIENT_EVIDENCE"):
            questions.append({
                "control_id": cid,
                "question": fallback_question(requirement or cid),
                "reference": f"HECVAT · {section}",
                "answered": False,
                "answer": None,
                "skipped": False,
                "skip": None,
                "status": overall,
                "rmf_level": rmf,
                "gap_description": gap or None,
            })

        # the results endpoint drops INSUFFICIENT_EVIDENCE and cards only GAP and PARTIAL
        if overall not in ("GAP", "PARTIAL"):
            continue
        key = SEV_KEY.get(rmf, "l")
        counts[key] += 1
        risks.append({
            "control_id": cid,
            "severity": key,
            "title": section,
            "description": gap or None,
            "source": "HECVAT",
            "recommendation": recommendation or None,
            "policy_alignment": policy_status or None,
            "policy_clause_referenced": clause or None,
            "risk_categories": [],
            "source_workbook": WORKBOOK.name,
            "source_worksheet": source.get("worksheet"),
            "source_row": source.get("row"),
            "source_cell": source.get("cell"),
            "requirement": requirement,
            "vendor_response": source.get("answer"),
            "initial_likelihood": likelihood,
            "initial_impact": impact,
            "initial_risk_rating": rmf if likelihood and impact else None,
            "existing_controls": [],
            "proposed_controls": [],
            "evidence_references": [],
            "hecvat_status": hecvat_status,
            "schema_version": 1,
        })

    if len(controls) != 195:
        sys.exit(f"expected 195 controls in the report, read {len(controls)}")

    payload = {
        "service_name": SERVICE_NAME,
        "hecvat_filename": WORKBOOK.name,
        "source": ("Sedona report generated 27 July 2026 for the sample HECVAT, "
                   "rebuilt by scripts/demo/build_from_report.py"),
        "question_source": "no-model fallback wording (followup.py)",
        "status_totals": status_totals,
        "controls": controls,
        "questions": {"items": questions, "total": len(questions),
                      "answered_count": 0, "skipped_count": 0},
        "results": {"counts": counts, "risks": risks, "service_name": SERVICE_NAME},
        "reports": {"pdf": "RiskAssessment_Acme_Cloud_Services.pdf",
                    "pptx": "RiskBriefing_Acme_Cloud_Services.pptx"},
    }
    # the run was scored against a real university's policies: swap its names out first
    payload = clean_json(payload)
    left = check_json(payload)
    if left:
        sys.exit(f"names still in the demo data: {left}")
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(payload, indent=1, ensure_ascii=False) + "\n")
    print(f"wrote {OUT.relative_to(ROOT)}: {len(controls)} controls, "
          f"{len(questions)} follow-ups, {len(risks)} risk cards, counts {counts}, statuses {status_totals}")


if __name__ == "__main__":
    main()
