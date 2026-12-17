#!/usr/bin/env python3
"""Export one finished Sedona run as the online demo's saved sample.

Run this on the machine where Sedona and its local model run, after you have
done a full assessment of the sample HECVAT in the app (upload, analysis,
answer or skip follow-ups, generate report). It asks the running API for the
same JSON the screens use, so the demo replays the run exactly, including the
model-written follow-up questions.

    python3 scripts/demo/export_session.py --session <session id> --user <username>

The session id is the part after #/results/ in the address bar. The password
is asked for at the prompt. Output goes to FRONTEND/public/demo/:
sample-assessment.json plus the run's PDF report and slides.

Upload the sample under a made-up service name such as "Acme Cloud Services":
the PDF and slides carry that name and get published with the demo.
"""
import argparse
import collections
import getpass
import http.cookiejar
import json
import os
import sys
import urllib.error
import urllib.request

from neutral import check_json, clean_json, clean_pptx

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
OUT_DIR = os.path.join(ROOT, "FRONTEND", "public", "demo")


def reports_dir(override):
    if override:
        return os.path.expanduser(override)
    sys.path.insert(0, os.path.join(ROOT, "BACKEND"))
    import config  # the backend's own idea of where session files live
    return config.REPORTS_DIR


class Client:
    def __init__(self, base):
        self.base = base.rstrip("/")
        self.opener = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar())
        )

    def call(self, path, body=None, raw=False):
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(self.base + path, data=data, method="POST" if body is not None else "GET")
        if data is not None:
            req.add_header("Content-Type", "application/json")
        try:
            with self.opener.open(req, timeout=120) as res:
                payload = res.read()
        except urllib.error.HTTPError as err:
            sys.exit(f"{path}: HTTP {err.code} {err.read().decode(errors='replace')[:300]}")
        except urllib.error.URLError as err:
            sys.exit(f"Can't reach the Sedona API at {self.base} ({err.reason}). Is it running?")
        return payload if raw else json.loads(payload or b"null")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--session", required=True, help="session id of a finished run")
    ap.add_argument("--user", required=True, help="Sedona username to sign in with")
    ap.add_argument("--api", default="http://localhost:8080", help="Sedona API address (default %(default)s)")
    ap.add_argument("--reports-dir", help="where session_<id>.json lives, if not the backend default")
    args = ap.parse_args()

    api = Client(args.api)
    api.call("/auth/login", {"username": args.user, "password": getpass.getpass(f"Password for {args.user}: ")})

    status = api.call(f"/sessions/{args.session}/status")
    if status.get("status") != "complete":
        sys.exit(f"That run is '{status.get('status')}'. Generate its report first, then export it.")

    path = os.path.join(reports_dir(args.reports_dir), f"session_{args.session}.json")
    with open(path, encoding="utf-8") as f:
        session = json.load(f)
    findings = session.get("findings") or []
    if not findings:
        sys.exit(f"{path} has no findings.")
    controls = [{"control_id": f["control_id"], "section": f.get("section", "")} for f in findings]
    totals = collections.Counter(f.get("overall_status") for f in findings if f.get("overall_status"))

    questions = api.call(f"/sessions/{args.session}/questions")
    # a visitor starts the gap analysis fresh, whatever you answered during the real run
    for q in questions.get("items", []):
        q.update(answered=False, answer=None, skipped=False, skip=None)
    questions["answered_count"] = 0
    questions["skipped_count"] = 0

    results = api.call(f"/sessions/{args.session}/results")

    os.makedirs(OUT_DIR, exist_ok=True)
    reports = {}
    for fmt, ext, name in (("pdf", "pdf", "RiskAssessment"), ("pptx", "pptx", "RiskBriefing")):
        blob = api.call(f"/sessions/{args.session}/report/download?fmt={fmt}", raw=True)
        filename = f"{name}_{''.join(c if c.isalnum() else '_' for c in results.get('service_name') or 'Sample')}.{ext}"
        with open(os.path.join(OUT_DIR, filename), "wb") as f:
            f.write(blob)
        reports[fmt] = filename

    sample = {
        "service_name": results.get("service_name") or status.get("service_name"),
        "hecvat_filename": status.get("hecvat_filename") or "HECVAT_Filled.xlsx",
        "source": f"Sedona session {args.session}, exported by scripts/demo/export_session.py",
        "question_source": "model-written follow-ups from the real run",
        "status_totals": dict(totals),
        "controls": controls,
        "questions": questions,
        "results": results,
        "reports": reports,
    }
    # the run is scored against the institution's own policies: swap their names out before it goes public
    sample = clean_json(sample)
    left = check_json(sample, allow=tuple(reports.values()))
    if left:
        print(f"Check the demo data by hand, these are still in it: {left}")
    deck_left = clean_pptx(os.path.join(OUT_DIR, reports["pptx"]))
    if deck_left:
        print(f"Check the slides by hand, these are still in them: {deck_left}")
    print("The PDF still carries the institution's names. Rebuild it neutrally with:\n"
          f"  python3 scripts/demo/build_demo_reports.py --pdf FRONTEND/public/demo/{reports['pdf']} "
          f"--pptx FRONTEND/public/demo/{reports['pptx']}")
    out = os.path.join(OUT_DIR, "sample-assessment.json")
    with open(out, "w", encoding="utf-8") as f:
        json.dump(sample, f, indent=1, ensure_ascii=False)
        f.write("\n")
    print(f"Wrote {out}: {len(controls)} controls, {len(questions.get('items', []))} follow-ups, "
          f"{len(results.get('risks', []))} risk cards. Reports: {', '.join(reports.values())}")
    print("Delete the older PDF and slides in FRONTEND/public/demo if their names changed.")


if __name__ == "__main__":
    main()
