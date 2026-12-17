// the online demo's stand-in for the API: same calls as `api`, answered in the browser.
// one session at a time, kept in sessionStorage so a refresh mid-demo lands in the same place.
// nothing here reaches a server, so nothing a visitor does changes the saved results.

import { DEMO_SAMPLE, DEMO_UPLOADS_OFF } from "@/lib/demo";

const DATA_URL = `${import.meta.env.BASE_URL ?? "/"}demo/`;
const STORE_KEY = "sedonaDemoSession";
const SCAN_MS = 4500; // the loading screen runs through every control in about this long
const REPORT_MS = 2500;
const DEMO_USER = {
  id: "demo",
  username: "demo",
  display_name: "Demo visitor",
  role: "assessor",
};

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

export function createDemoApi(ApiError) {
  let dataPromise = null;
  const loadData = () => {
    if (!dataPromise) {
      dataPromise = fetch(`${DATA_URL}sample-assessment.json`).then((r) => {
        if (!r.ok) throw new ApiError(r.status, "Demo data is missing.", r.statusText);
        return r.json();
      });
      dataPromise.catch(() => { dataPromise = null; });
    }
    return dataPromise;
  };

  const read = () => {
    try { return JSON.parse(sessionStorage.getItem(STORE_KEY)) || null; } catch { return null; }
  };
  const write = (s) => {
    if (s) sessionStorage.setItem(STORE_KEY, JSON.stringify(s));
    else sessionStorage.removeItem(STORE_KEY);
    return s;
  };

  const readOnly = (what = "This") =>
    Promise.reject(new ApiError(403, `${what} is turned off in the online demo.`, `${what} is turned off in the online demo.`));
  const uploadsOff = () => Promise.reject(new ApiError(403, DEMO_UPLOADS_OFF, DEMO_UPLOADS_OFF));

  function session(id) {
    const s = read();
    if (!s || (id && s.session_id !== id)) {
      throw new ApiError(404, "This demo session has ended. Start a new one from Upload.", "Session not found.");
    }
    return s;
  }

  // moves the session along by the clock, the way the background run would on the server
  function advance(s) {
    const now = Date.now();
    if ((s.status === "queued" || s.status === "assessing") && now - s.started_ms >= SCAN_MS) {
      s.status = "awaiting_followup";
      s.finished_at = new Date(s.started_ms + SCAN_MS).toISOString();
      s.elapsed_seconds = Math.round(SCAN_MS / 1000);
      write(s);
    } else if (s.status === "queued") {
      s.status = "assessing";
      write(s);
    }
    if (s.status === "resolving" && now - s.resolving_ms >= REPORT_MS) {
      s.status = "complete";
      write(s);
    }
    return s;
  }

  const json = async (fn) => {
    await sleep(120); // a beat of latency, so spinners and transitions behave as they do live
    return fn();
  };

  return {
    login: () => json(() => ({ user: DEMO_USER })),
    signup: () => json(() => ({ user: DEMO_USER })),
    me: () => json(() => ({ user: DEMO_USER })),
    // "sign out" restarts the demo instead
    logout: () => json(() => { write(null); return null; }),
    listUsers: () => json(() => ({ users: [DEMO_USER] })),
    createUser: () => readOnly("Managing accounts"),
    setUserDisabled: () => readOnly("Managing accounts"),
    deleteUser: () => readOnly("Managing accounts"),
    resetUserPassword: () => readOnly("Managing accounts"),
    uploadPolicy: uploadsOff,
    uploadHecvatTemplate: uploadsOff,
    uploadSessionSoc2: uploadsOff,
    uploadSessionVendorDoc: uploadsOff,
    listSessionEvidence: () => json(() => ({ documents: [] })),

    // only the built-in sample can start a session
    uploadVendorHecvat: (file) => json(async () => {
      if (!file?.demoSample) throw new ApiError(403, DEMO_UPLOADS_OFF, DEMO_UPLOADS_OFF);
      const data = await loadData();
      await sleep(500);
      return write({
        session_id: `demo-${Date.now().toString(36)}`,
        service_name: data.service_name ?? DEMO_SAMPLE.serviceName,
        created_at: new Date().toISOString(),
        status: "uploaded",
        answers: {},
        skips: {},
      });
    }),
    kbStats: () => json(() => ({})),
    kbDocuments: () => json(() => ({ documents: [] })),
    deleteKbDocument: () => readOnly("Changing the knowledge base"),

    startAnalysis: (id) => json(async () => {
      await loadData();
      const s = session(id);
      if (!["uploaded", "failed"].includes(s.status)) {
        throw new ApiError(409, "Already started.", `cannot start — session status is '${s.status}'`);
      }
      write({ ...s, status: "queued", started_ms: Date.now(), started_at: new Date().toISOString() });
      return { session_id: id, status: "queued" };
    }),

    getSessionStatus: (id) => json(async () => {
      const data = await loadData();
      const s = advance(session(id));
      const out = {
        status: s.status,
        service_name: s.service_name,
        created_at: s.created_at,
        started_at: s.started_at,
        finished_at: s.finished_at,
        elapsed_seconds: s.elapsed_seconds,
      };
      if (s.status === "assessing" || s.status === "queued") {
        const total = data.controls.length;
        const elapsed = Date.now() - s.started_ms;
        const done = Math.min(total - 1, Math.floor((elapsed / SCAN_MS) * total));
        const control = data.controls[done];
        out.progress = {
          done,
          total,
          control_id: control.control_id,
          section: control.section,
          elapsed: Math.floor(elapsed / 1000),
        };
      }
      if (s.status === "resolving") {
        // report phase: no control count, just its own clock
        out.progress = { elapsed: Math.floor((Date.now() - s.resolving_ms) / 1000) };
      }
      return out;
    }),

    getQuestions: (id) => json(async () => {
      const data = await loadData();
      const s = session(id);
      const items = data.questions.items.map((q) => ({
        ...q,
        answered: q.control_id in s.answers,
        answer: s.answers[q.control_id] ?? null,
        skipped: q.control_id in s.skips,
        skip: s.skips[q.control_id] ?? null,
      }));
      return {
        items,
        total: items.length,
        answered_count: Object.keys(s.answers).length,
        skipped_count: Object.keys(s.skips).length,
      };
    }),
    // answers are kept for this visit only; the saved results never change
    submitAnswer: (id, controlId, answer) => json(() => {
      const s = session(id);
      s.answers[controlId] = answer;
      delete s.skips[controlId];
      write(s);
      return { status: "answered", control_id: controlId };
    }),
    editAnswer: (id, controlId, answer) => json(() => {
      const s = session(id);
      s.answers[controlId] = answer;
      write(s);
      return { status: "answered", control_id: controlId };
    }),
    skipQuestion: (id, controlId, reason = "") => json(() => {
      const s = session(id);
      s.skips[controlId] = { reason: reason.trim() || "Skipped without a reason", skipped_at: new Date().toISOString() };
      delete s.answers[controlId];
      write(s);
      return { status: "skipped", control_id: controlId };
    }),
    submitAnswersBatch: (id, answers) => json(() => {
      const s = session(id);
      answers.forEach(({ controlId, answer }) => { s.answers[controlId] = answer; });
      write(s);
      return { status: "ok" };
    }),
    pauseSession: (id) => json(() => ({ session_id: id, status: session(id).status })),
    resumeSession: (id) => json(() => ({ session_id: id, status: session(id).status })),

    generateReport: (id) => json(() => {
      const s = session(id);
      write({ ...s, status: "resolving", resolving_ms: Date.now() });
      return { session_id: id, status: "resolving" };
    }),

    getResults: (id, severity) => json(async () => {
      const data = await loadData();
      const s = advance(session(id));
      if (s.status !== "complete") {
        throw new ApiError(409, "Results not ready.", `results not ready (status='${s.status}')`);
      }
      const risks = severity
        ? data.results.risks.filter((r) => r.severity === severity)
        : data.results.risks;
      return { ...data.results, risks, service_name: s.service_name };
    }),

    listSessions: () => json(() => {
      const s = read();
      if (!s) return { sessions: [] };
      advance(s);
      return {
        sessions: [{
          session_id: s.session_id,
          service_name: s.service_name,
          status: s.status,
          created_at: s.created_at,
          resumable: s.status === "paused",
          viewable: s.status === "complete",
          error: null,
          owner_user_id: DEMO_USER.id,
          assigned_user_ids: [],
        }],
      };
    }),
    deleteSession: (id) => json(() => {
      const s = read();
      if (s && s.session_id === id) write(null);
      return null;
    }),
    assignSession: () => readOnly("Sharing sessions"),

    // the PDF and slides are the ones Sedona produced for this sample; CSV isn't kept
    downloadReport: async (id, fmt = "pdf") => {
      const data = await loadData();
      session(id);
      const file = data.reports?.[fmt];
      if (!file) {
        const msg = "The CSV export isn't in the online demo. The PDF report and slides are.";
        throw new ApiError(404, msg, msg);
      }
      const res = await fetch(`${DATA_URL}${file}`);
      if (!res.ok) throw new ApiError(res.status, "Download failed.", res.statusText);
      return res.blob();
    },

    health: () => json(() => ({ status: "ok", demo: true })),
  };
}
