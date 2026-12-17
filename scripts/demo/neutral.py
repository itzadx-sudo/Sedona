"""Makes the online demo's saved assessment neutral before it goes public.

The sample run was scored against a real university's internal policy documents, so its
wording names that university, quotes its policy files and marks the report "internal
confidential". This swaps those for a made-up "Sample University" and generic policy
titles. The findings, statuses, ratings and recommendations are otherwise left as Sedona
produced them.

Used by build_from_report.py, export_session.py and build_demo_reports.py.
"""
import json
import re

ORG = "Sample University"

# order matters: whole policy quotes and file names first, then names inside sentences
REPLACEMENTS = [
    # policy clauses quoted word for word from the university's documents
    (re.compile(r"10\.5\.7 All contractors, consultants, or other non-?\s?empl\s?oyees of Murdoch "
                r"University will only be given appropriate IT resource access privileges if an IT "
                r"resource owner, or their designee, determines there is a legitimate business need\."
                r"(?: These privileges must be)?"),
     "Access Control Standard: contractors, consultants and other non-employees get IT access "
     "only when the resource owner confirms a legitimate business need."),
    (re.compile(r"2\.13\.? Critical IT systems must have disaster recovery plans"),
     "Business Continuity Policy: critical IT systems must have disaster recovery plans"),
    (re.compile(r"5\.3 Storage devices held by Information Technology Services for deployment, "
                r"transfer, repair or disposal will be recorded, securely stored"),
     "Media Handling Policy: storage devices held for deployment, transfer, repair or disposal "
     "must be recorded and securely stored."),
    (re.compile(r"ICT Security Standard 10\.5\.7"), "Access Control Standard"),
    (re.compile(r"Policy 11\.1\.2 and 11\.1\.3 within ICT Security Standard 1\.pdf"),
     "the Secure Development Standard"),
    (re.compile(r"ICT Security Policy 1\.pdf"), "Information Security Policy"),
    (re.compile(r"ICT Security Standard 1\.pdf"), "Information Security Standard"),
    (re.compile(r"IT Conditions of Use Policy 1\.pdf"), "Acceptable Use Policy"),
    (re.compile(r"ICT Security Policy"), "Information Security Policy"),
    (re.compile(r"ICT Security Standard"), "Information Security Standard"),
    (re.compile(r"Information Technology Services"), "the IT department"),
    (re.compile(r"Murdoch\s+University"), ORG),
    (re.compile(r"Murdoch"), ORG),
    (re.compile(r"INTERNAL\s+CONFIDENTIAL"), "DEMO SAMPLE"),
    # the deck still carries the project's old name
    (re.compile(r"\bAEGIS\b"), "SEDONA"),
]

# anything left matching these means a new source slipped something past the list above
LEFTOVERS = re.compile(r"Murdoch|CONFIDENTIAL|Coursedog|ICT Security|\.pdf\b", re.I)


def clean_text(text):
    if not isinstance(text, str):
        return text
    for pattern, replacement in REPLACEMENTS:
        text = pattern.sub(replacement, text)
    return text


def clean_json(value):
    if isinstance(value, dict):
        return {key: clean_json(item) for key, item in value.items()}
    if isinstance(value, list):
        return [clean_json(item) for item in value]
    return clean_text(value)


def leftovers(text):
    return sorted(set(match.group(0) for match in LEFTOVERS.finditer(text)))


def check_json(payload, allow=("RiskAssessment_Acme_Cloud_Services.pdf",)):
    text = json.dumps(payload, ensure_ascii=False)
    for name in allow:
        text = text.replace(name, "")
    return leftovers(text)


def clean_pptx(path):
    """Rewrites the deck's text in place, keeping each paragraph's first run's formatting."""
    from pptx import Presentation

    deck = Presentation(path)

    def frames(shapes):
        for shape in shapes:
            if getattr(shape, "has_text_frame", False) and shape.has_text_frame:
                yield shape.text_frame
            if getattr(shape, "has_table", False) and shape.has_table:
                for row in shape.table.rows:
                    for cell in row.cells:
                        yield cell.text_frame
            if hasattr(shape, "shapes"):
                yield from frames(shape.shapes)

    remaining = []
    for slide in deck.slides:
        for frame in frames(slide.shapes):
            for paragraph in frame.paragraphs:
                runs = paragraph.runs
                if not runs:
                    continue
                before = "".join(run.text for run in runs)
                after = clean_text(before)
                if after != before:
                    runs[0].text = after
                    for run in runs[1:]:
                        run.text = ""
                remaining += leftovers(after)
    deck.save(path)
    return sorted(set(remaining))
