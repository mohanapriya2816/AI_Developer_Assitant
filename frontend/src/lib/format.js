// Small pure helpers (no React), so they are easy to test.

export const STEPS = [
  { id: "analysis", label: "Analysis" },
  { id: "review", label: "Review" },
  { id: "suggestions", label: "Suggestions" },
  { id: "approval", label: "Approval" },
  { id: "report", label: "Report" },
];

// state of each progress step: "done" | "now" | "skipped" | "todo"
export function stepStates(status, doneSteps = [], running = false) {
  const done = new Set(doneSteps);
  let nowAssigned = false;
  return STEPS.map(({ id, label }) => {
    if (status === "completed") return { id, label, state: "done" };
    if (status === "rejected" && id === "report") return { id, label, state: "skipped" };
    if (status === "rejected") return { id, label, state: "done" };
    if (done.has(id)) return { id, label, state: "done" };
    const active = running || status === "awaiting_approval";
    if (active && !nowAssigned) {
      nowAssigned = true;
      return { id, label, state: "now" };
    }
    return { id, label, state: "todo" };
  });
}

export const SEVERITY = {
  high: { label: "HIGH", badge: "bg-hi/15 text-hi" },
  medium: { label: "MEDIUM", badge: "bg-med/15 text-med" },
  low: { label: "LOW", badge: "bg-low/15 text-low" },
};
const ORDER = { high: 0, medium: 1, low: 2 };

export function flattenFindings(fileReviews = []) {
  const all = [];
  for (const item of fileReviews) {
    for (const finding of (item.review && item.review.findings) || []) {
      all.push({ ...finding, file: finding.file || item.path });
    }
  }
  return all.sort(
    (a, b) => ORDER[a.severity] - ORDER[b.severity] || a.file.localeCompare(b.file) || (a.line || 0) - (b.line || 0),
  );
}

export function countBySeverity(fileReviews = []) {
  const counts = { high: 0, medium: 0, low: 0, total: 0 };
  for (const f of flattenFindings(fileReviews)) {
    counts[f.severity] += 1;
    counts.total += 1;
  }
  return counts;
}

// line numbers flagged by the review inside one file (shown highlighted in the code viewer)
export function flaggedLinesFor(review, path) {
  if (!review || !path) return [];
  return flattenFindings(review.file_reviews)
    .filter((f) => f.file === path && Number.isInteger(f.line))
    .map((f) => f.line);
}

const BAR_COLORS = ["bg-acc", "bg-med", "bg-ok", "bg-hi", "bg-mute"];

// { Python: 5, JavaScript: 2 } -> [{ name, percent, color }]  (top 4 + "Other")
export function languageBar(languages = {}) {
  const entries = Object.entries(languages).sort((a, b) => b[1] - a[1]);
  const total = entries.reduce((sum, [, n]) => sum + n, 0);
  if (total === 0) return [];
  const top = entries.slice(0, 4);
  const rest = entries.slice(4).reduce((sum, [, n]) => sum + n, 0);
  const rows = rest > 0 ? [...top, ["Other", rest]] : top;
  return rows.map(([name, n], i) => ({ name, percent: Math.round((n / total) * 100), color: BAR_COLORS[i] }));
}

export function safeFileName(name, extension) {
  const base = String(name || "report").replace(/[^A-Za-z0-9._-]+/g, "-").replace(/^-+|-+$/g, "") || "report";
  return `${base}.${extension}`;
}

export function errorMessage(error) {
  return (error && error.message) || "Something went wrong";
}
