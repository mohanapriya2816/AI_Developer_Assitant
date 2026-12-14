// All calls to the Python backend. The browser never sees an API key: the backend holds them.
// URLs are relative ("/api/..."); the Vite dev server forwards them to http://127.0.0.1:8000.

const BASE = (typeof import.meta !== "undefined" && import.meta.env && import.meta.env.VITE_API_BASE) || "";

export class ApiError extends Error {
  constructor(message, status) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

// FastAPI sends `detail` as a string for our own errors and as a list for validation errors.
function detailMessage(data, status) {
  const detail = data && data.detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail) && detail.length > 0 && detail[0].msg) return `Invalid request: ${detail[0].msg}`;
  return `Request failed (${status})`;
}

async function request(path, { method = "GET", body, params } = {}) {
  const query = params ? "?" + new URLSearchParams(params).toString() : "";
  let response;
  try {
    response = await fetch(BASE + path + query, {
      method,
      headers: body ? { "Content-Type": "application/json" } : undefined,
      body: body ? JSON.stringify(body) : undefined,
    });
  } catch {
    throw new ApiError("Cannot reach the backend. Is `python run.py` running?", 0);
  }
  let data = null;
  try {
    data = await response.json();
  } catch {
    /* empty or non-JSON body */
  }
  if (!response.ok) throw new ApiError(detailMessage(data, response.status), response.status);
  return data;
}

export const getHealth = () => request("/health");
export const getProjects = () => request("/api/projects");
export const getSummary = (repo) => request("/api/repo/summary", { method: "POST", body: { repo } });
export const listFiles = (repo, dir = ".") => request("/api/repo/files", { params: { repo, dir } });
export const readFile = (repo, path) => request("/api/repo/file", { params: { repo, path } });
export const askChat = (repo, question) => request("/api/chat", { method: "POST", body: { repo, question } });
export const explainFile = (repo, file, focus = "") =>
  request("/api/explain", { method: "POST", body: { repo, file, focus } });
export const makeDocs = (repo) => request("/api/docs", { method: "POST", body: { repo } });
export const startReview = (repo) => request("/api/review/start", { method: "POST", body: { repo } });
export const decideReview = (threadId, approved, note = "") =>
  request(`/api/review/${threadId}/decision`, { method: "POST", body: { approved, note } });
export const getReview = (threadId) => request(`/api/review/${threadId}`);
