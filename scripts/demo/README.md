# Sedona online demo

The `demo-mode` branch can build Sedona as a static site that needs no model, no
API and no database. It replays one saved assessment of the sample HECVAT, so a
visitor can click through the whole flow:

1. The app opens straight on the upload page (no sign-in) with the sample HECVAT
   already loaded. Uploads are off.
2. **Start analysis** runs the scan screen for about five seconds.
3. The gap analysis shows the saved follow-up questions. Answers and skips are
   kept in the browser tab only and change nothing.
4. **Generate report** shows the saved results, with the PDF report and slides.

A "Demo mode: sample results" banner stays at the bottom of every page.

## Build it

```bash
cd FRONTEND
npm ci
npm run build:demo   # same as VITE_DEMO_MODE=1 vite build, output in dist/
npm run preview      # look at it locally
```

`npm run build` without the flag builds the normal app, unchanged.

For Vercel, `FRONTEND/vercel.json` already sets the build. Point a project at
this branch with **Root Directory** set to `FRONTEND`.

## Where the saved results come from

`FRONTEND/public/demo/sample-assessment.json`, plus the PDF and slides next to it.

The current file was rebuilt by `build_from_report.py` from the real report that
Sedona produced for `BACKEND/HECVAT_Filled.xlsx` in July 2026
(`BACKEND/RiskAssessment_Acme_Cloud_Services.pdf`): every status, rating,
gap description, recommendation and policy reference comes from that report.
That report doesn't hold the model's follow-up questions, so the gap analysis
uses the app's own no-model wording for them, and the results carry the older
risk schema note.

To replace it with a fresh run that has the model's own follow-up questions, do
a full run of the sample in the app on your laptop (name the service
"Acme Cloud Services"), then from the repo root:

```bash
python3 scripts/demo/export_session.py --session <session id> --user <username>
```

The session id is the part after `#/results/` in the address bar.
