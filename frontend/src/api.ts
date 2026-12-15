// Every call from the web app to the Sentinel FastAPI backend lives here.
import { askLogin, authHeader, logout } from "./auth";

export type Finding = { reason: string; points: number };
export type Action = { id: number; action: string; needs_approval: boolean; status: string; label: string };   // label = what really happened
export type Step = { tool: string; input: Record<string, unknown>; result: string };
export type Result = {
  agent: string;
  title: string;
  verdict: string;
  score: number;
  findings: Finding[];
  summary: string;
  actions: Action[];
  steps: Step[];          // the agent's thinking: which tools it called and what came back
  decided_by: string;     // "LLM agent", "LLM agent + guardrail" or "rules (offline)"
  extra: Record<string, any>;
  time: string;
};
export type AskAnswer = { agent: string; route_reason: string; result: Result; messages: string[] };

async function send(path: string, options: RequestInit = {}) {
  return fetch(`/api${path}`, { ...options, headers: { ...authHeader(), ...(options.headers as Record<string, string>) } });
}

async function read<T>(response: Response): Promise<T> {
  if (response.ok) return response.json();
  const detail = await response.json().then((body) => body.detail).catch(() => null);
  throw new Error(typeof detail === "string" ? detail : `The server answered with error ${response.status}`);
}

async function request<T>(path: string, options?: RequestInit): Promise<T> {
  let response = await send(path, options);
  if (response.status === 401) {          // needs a login: show the login screen, then try once more
    logout();
    if (await askLogin()) response = await send(path, options);
  }
  return read<T>(response);
}

const post = <T,>(path: string, body?: unknown) =>
  request<T>(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: body ? JSON.stringify(body) : undefined,
  });

export const api = {
  checkToken: (token: string) => send("/auth/check", { headers: { Authorization: `Bearer ${token}` } }).then((r) => read<{ ok: boolean }>(r)),
  health: () => request<any>("/health"),
  graph: () => request<{ mermaid: string }>("/system/graph"),

  overview: () => request<any>("/overview"),
  ask: (text: string) => post<AskAnswer>("/ask", { text }),
  runAll: () => post<any>("/run-all"),

  emails: () => request<{ demo: string[]; real: string[] }>("/phishing/emails"),
  preview: (source: string, name: string) => request<any>(`/phishing/preview?source=${source}&name=${name}`),
  analyze: (source: string, name: string) => post<Result>("/phishing/analyze", { source, name }),
  upload: (file: File) => {
    const form = new FormData();
    form.append("file", file);
    return request<Result>("/phishing/upload", { method: "POST", body: form });
  },
  scan: (count: number) => request<any>(`/phishing/scan?count=${count}`),

  incidentStats: () => request<any>("/incident/stats"),
  incidentRun: () => post<Result>("/incident/run"),

  costStats: (model: string, budget: number) => request<any>(`/costs/stats?model=${model}&budget=${budget}`),
  costRun: (model: string, budget: number) => post<Result>("/costs/run", { model, budget }),

  vocStats: () => request<any>("/voc/stats"),
  vocReviews: (topic: string, sentiment: string) => request<any>(`/voc/reviews?topic=${encodeURIComponent(topic)}&sentiment=${sentiment}`),
  vocRun: () => post<Result>("/voc/run"),

  approvals: () => request<any[]>("/approvals"),
  decide: (id: number, decision: "approved" | "rejected") =>
    post<{ id: number; status: string; label: string }>("/approvals", { id, decision }),
  decisions: () => request<any[]>("/decisions"),

  evaluation: () => request<any>("/evaluation"),
  compareLlm: (emails_each: number) => post<any[]>("/evaluation/llm", { emails_each }),
  brief: () => request<{ subject: string; html: string }>("/reports/brief"),
  sendBrief: () => post<{ status: string }>("/reports/send"),
  results: () => request<Result[]>("/results"),
  outbox: () => request<{ name: string; html: string }[]>("/outbox"),
};
