// online demo mode: built with VITE_DEMO_MODE=1, the app runs with no API, model or database.
// it replays one saved assessment of the sample HECVAT (public/demo/sample-assessment.json).
export const DEMO_MODE = import.meta.env.VITE_DEMO_MODE === "1";

// matches public/demo/sample-assessment.json, so the upload screen can show it before the data loads
export const DEMO_SAMPLE = {
  fileName: "HECVAT_Filled.xlsx",
  serviceName: "Acme Cloud Services",
};

export const DEMO_UPLOADS_OFF =
  "Uploads are off in the online demo. It runs on a sample HECVAT so nothing you add is checked.";
